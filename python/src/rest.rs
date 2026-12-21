//! music21's `note.Rest`: a length with nothing sounding in it.
//!
//! Everything a rest has beyond its length is music21's `GeneralNote` — the
//! words under it, the tie, the ornaments and marks, how it is drawn — and
//! the facade answers all of it, since an installed class blocks whatever
//! the facade leaves out. The length and the words are the crate's `Rest`;
//! the rest are Python objects held as music21 holds them.
#![allow(non_snake_case)]

use pyo3::prelude::*;

use crate::Walkable;
use pyo3::types::{PyDict, PyList, PyTuple};

use music21::{Duration as RsDuration, FullMeasure, Rest as RsRest};

use crate::duration::{
    Duration, adopt_duration, copied_duration, duration_from_any, duration_object_for,
    duration_value_of, op_frac, told_sites,
};
use crate::notation::{Lyric, Tie, tie_from_any};
use crate::note::{
    augment_or_diminish_note, copied_list, fold_lyric_objects, grace_note, lyric_objects,
    lyric_objects_from, lyric_text, note_error, same_kinds, settle_lyric_objects,
};

/// music21's `note.Rest`.
#[pyclass(
    name = "Rest",
    module = "music21.note",
    extends = crate::base::GeneralNote,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct Rest {
    pub(crate) inner: RsRest,
    /// The `Duration` object handed out from `.duration`, once asked for:
    /// the same object every time, so `r.duration.type = 'half'` lengthens
    /// the rest, and one of music21's own kinds of duration if that is what
    /// was given.
    duration: Option<Py<PyAny>>,
    /// The verses as the list object itself, since music21's MusicXML reader
    /// appends to the list it is handed.
    lyrics: Option<Py<PyList>>,
    /// The tie as the object itself, which music21's note splitting writes
    /// through.
    tie: Option<Py<Tie>>,
    expressions: Option<Py<PyList>>,
    articulations: Option<Py<PyList>>,
    /// Where an analysis leaves what it worked out about this rest:
    /// music21's `editorial`, made on first asking. Braille writes what
    /// each of its signs says there, as music21 does.
    editorial: Option<Py<PyAny>>,
    /// music21's `Style` object, made on first asking; the page is not
    /// something this crate models.
    style: Option<Py<PyAny>>,
    /// music21's `stepShift`: how many lines or spaces the rest is drawn
    /// above or below where it would be. Layout, so the facade's alone.
    step_shift: i32,
    /// Whether a stream has read this rest's length and keeps it: a
    /// change to the length is then told to every stream.
    pub(crate) watched: bool,
}

/// music21's `fullMeasure` value for the crate's: `True`, `False`, `'auto'`
/// or `'always'`.
fn full_measure_object(py: Python<'_>, said: FullMeasure) -> PyResult<Py<PyAny>> {
    let made = match said {
        FullMeasure::Yes => true.into_pyobject(py)?.to_owned().into_any(),
        FullMeasure::No => false.into_pyobject(py)?.to_owned().into_any(),
        FullMeasure::Auto => "auto".into_pyobject(py)?.into_any(),
        FullMeasure::Always => "always".into_pyobject(py)?.into_any(),
    };
    Ok(made.unbind())
}

/// The crate's value for music21's `fullMeasure`. Anything but its four is
/// refused: music21 takes anything and its writers then read it as `'auto'`
/// or not at all.
fn full_measure_from(value: &Bound<'_, PyAny>) -> PyResult<FullMeasure> {
    if value.is_instance_of::<pyo3::types::PyBool>() {
        return Ok(match value.extract::<bool>()? {
            true => FullMeasure::Yes,
            false => FullMeasure::No,
        });
    }
    match value.extract::<String>().ok().as_deref() {
        Some("auto") => Ok(FullMeasure::Auto),
        Some("always") => Ok(FullMeasure::Always),
        _ => Err(pyo3::exceptions::PyValueError::new_err(format!(
            "fullMeasure is True, False, 'auto' or 'always', not {}",
            value.repr()?
        ))),
    }
}

impl Rest {
    pub(crate) fn wrap(_py: Python<'_>, inner: RsRest) -> Self {
        // Where a reader found it shown, which the facade keeps.
        let step_shift = inner.step_shift();
        Self {
            inner,
            duration: None,
            editorial: None,
            lyrics: None,
            tie: None,
            expressions: None,
            articulations: None,
            style: None,
            step_shift,
            watched: false,
        }
    }

    /// The duration this rest has: the object a caller may have edited, and
    /// the value otherwise.
    fn duration_value(&self, py: Python<'_>) -> RsDuration {
        self.duration
            .as_ref()
            .and_then(|object| duration_value_of(py, object))
            .unwrap_or_else(|| self.inner.duration().clone())
    }

    /// How long the rest lasts, read without making its `Duration` object:
    /// `None` when the one it holds is not the package's own.
    pub(crate) fn held_quarter_length(&self, py: Python<'_>) -> Option<f64> {
        let Some(object) = &self.duration else {
            return Some(self.inner.duration().quarter_length());
        };
        let ours = object.bind(py).cast::<Duration>().ok()?.try_borrow().ok()?;
        Some(ours.inner.quarter_length())
    }

    /// Marks this rest and its duration as read by a stream, so that a
    /// change to its length is told to every stream.
    pub(crate) fn watch(&mut self, py: Python<'_>) {
        self.watched = true;
        if let Some(duration) = &self.duration {
            crate::duration::watch(py, duration);
        }
    }

    /// Tells every stream this rest's length has changed, where one has
    /// read it, and marks the duration it now holds.
    fn tell_streams(&mut self, py: Python<'_>) {
        if self.watched {
            crate::stream::length_changed();
            self.watch(py);
        }
    }

    fn duration_object(&mut self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        if let Some(object) = &self.duration {
            return Ok(object.clone_ref(py));
        }
        let created = Duration::object(py, self.inner.duration().clone())?;
        self.duration = Some(created.clone_ref(py));
        Ok(created)
    }

    fn attach_duration(&mut self, py: Python<'_>, value: &Bound<'_, PyAny>) -> PyResult<Py<PyAny>> {
        let inner = duration_from_any(value)?;
        let object = duration_object_for(py, value, &inner)?;
        self.inner.set_duration(inner);
        self.duration = Some(object.clone_ref(py));
        Ok(object)
    }

    /// Folds the verse objects into the value and lets them go, so the
    /// crate's verse rules work on what Python actually holds.
    fn settle_lyrics(&mut self, py: Python<'_>) {
        settle_lyric_objects(py, &mut self.lyrics, self.inner.lyrics_mut());
    }

    /// The rest with whatever its objects now say written into it.
    pub(crate) fn synced(&self, py: Python<'_>) -> RsRest {
        let mut rest = self.inner.clone();
        rest.set_duration(self.duration_value(py));
        // The tie object is the one a caller holds, and music21's note
        // splitting writes through it.
        if let Some(tie) = &self.tie {
            rest.set_tie(Some(tie.borrow(py).inner.clone()));
        }
        if let Some(lyrics) = &self.lyrics {
            fold_lyric_objects(py, lyrics, rest.lyrics_mut());
        }
        // music21 keeps the colour on the style, so an edit through
        // `r.style.color` is an edit to the rest.
        if self.style.is_some() {
            rest.set_color(crate::notation::style_colour(py, self.style.as_ref()));
        }
        rest
    }

    fn copied(&self, py: Python<'_>) -> PyResult<Self> {
        let mut copy = Self::wrap(py, self.synced(py));
        copy.expressions = copied_list(py, self.expressions.as_ref())?;
        copy.articulations = copied_list(py, self.articulations.as_ref())?;
        copy.style = crate::notation::copied_style(py, self.style.as_ref());
        copy.step_shift = self.step_shift;
        if let Some(duration) = &self.duration {
            copy.duration = Some(copied_duration(py, duration)?);
        }
        if let Some(tie) = &self.tie {
            let inner = tie.borrow(py).inner.clone();
            copy.tie = Some(crate::installed_new(
                py,
                "music21.tie",
                "Tie",
                Tie::wrap(inner),
            )?);
        }
        Ok(copy)
    }

    /// music21's `_reprInternal`: the length's name, hyphenated, or the
    /// quarter length where the name would be too long to read.
    fn repr_internal(slf: &Bound<'_, Self>) -> PyResult<String> {
        let duration = Self::get_duration(slf)?;
        let duration = duration.bind(slf.py());
        let name: String = duration.getattr("fullName")?.extract()?;
        let name = name.to_lowercase();
        if name.len() < 15 {
            return Ok(name.replace(' ', "-"));
        }
        // Written as Python writes the length, which is a fraction where
        // music21 keeps one: a triplet half rest is `4/3ql`.
        let length = duration.getattr("quarterLength")?;
        let whole = length
            .extract::<f64>()
            .ok()
            .filter(|value| *value == value.trunc());
        Ok(match whole {
            Some(value) => format!("{}ql", value as i64),
            None => format!("{}ql", length.str()?),
        })
    }
}

/// Reads a rest argument: one of these, or a length.
#[allow(dead_code)]
pub(crate) fn rest_from_any(value: &Bound<'_, PyAny>) -> PyResult<RsRest> {
    if let Ok(rest) = value.extract::<PyRef<'_, Rest>>() {
        return Ok(rest.synced(value.py()));
    }
    Ok(RsRest::new(duration_from_any(value)?))
}

#[pymethods]
impl Rest {
    /// Refuses a member nothing here defines, as Python refuses it.
    fn __getattr__(slf: &Bound<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        crate::stream::no_site(slf.as_any(), name)
    }

    /// What music21 says this is: its own class and every class it is a
    /// kind of, as music21's `classes` answers -- so a note is a
    /// `NotRest`, a `GeneralNote` and a `Music21Object` besides.
    #[getter]
    fn classes(slf: &Bound<'_, Self>) -> PyResult<Vec<String>> {
        crate::stream::lineage_of(slf.as_any())
    }
    fn __traverse__(
        &self,
        visit: pyo3::pyclass::PyVisit<'_>,
    ) -> Result<(), pyo3::pyclass::PyTraverseError> {
        visit.call(&self.duration)?;
        visit.call(&self.lyrics)?;
        visit.call(&self.tie)?;
        visit.call(&self.expressions)?;
        visit.call(&self.articulations)?;
        visit.call(&self.style)?;
        visit.call(&self.editorial)?;
        Ok(())
    }

    fn __clear__(&mut self) {
        self.editorial = None;
        self.duration = None;
        self.lyrics = None;
        self.tie = None;
        self.expressions = None;
        self.articulations = None;
        self.style = None;
    }

    /// music21's `Rest(length=None, *, stepShift=0, fullMeasure='auto',
    /// **keywords)`: a length written as a note value's name is its type,
    /// and anything else its quarter length.
    #[new]
    #[pyo3(signature = (length = None, *, stepShift = 0, fullMeasure = None, **keywords))]
    fn new(
        py: Python<'_>,
        length: Option<&Bound<'_, PyAny>>,
        stepShift: i32,
        fullMeasure: Option<&Bound<'_, PyAny>>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        let keywords = match keywords {
            Some(keywords) => keywords.copy()?,
            None => PyDict::new(py),
        };
        if let Some(length) = length.filter(|value| !value.is_none()) {
            if length.extract::<String>().is_ok() && !keywords.contains("type")? {
                keywords.set_item("type", length)?;
            } else if !keywords.contains("quarterLength")? {
                keywords.set_item("quarterLength", length)?;
            }
        }
        let mut rest = Self::wrap(py, RsRest::default());
        if Duration::keywords_say_duration(Some(&keywords))? {
            let duration = match crate::duration::given_keyword(&keywords, "duration")? {
                Some(value) => value,
                None => crate::installed_new(
                    py,
                    "music21.duration",
                    "Duration",
                    Duration::new(None, Some(&keywords))?,
                )?
                .into_bound(py)
                .into_any(),
            };
            rest.attach_duration(py, &duration)?;
        }
        if let Some(lyric) = keywords.get_item("lyric")?.filter(|value| !value.is_none()) {
            rest.inner.set_lyric(Some(&lyric.str()?.to_string()));
        }
        rest.step_shift = stepShift;
        if let Some(full) = fullMeasure.filter(|value| !value.is_none()) {
            rest.inner.set_full_measure(full_measure_from(full)?);
        }
        Ok(crate::base::built(rest))
    }

    /// A rest is written out as text and read back; what the crate does not
    /// model is frozen beside it.
    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        let py = slf.py();
        let extra = PyDict::new(py);
        {
            let rest = slf.borrow();
            extra.set_item("expressions", rest.expressions.as_ref())?;
            extra.set_item("articulations", rest.articulations.as_ref())?;
            extra.set_item("duration", rest.duration.as_ref())?;
            extra.set_item("tie", rest.tie.as_ref())?;
            extra.set_item("style", rest.style.as_ref())?;
            extra.set_item("stepShift", rest.step_shift)?;
        }
        crate::pickled_extra(slf, &slf.borrow().synced(py), Some(&extra))
    }

    fn __setstate__(
        slf: &Bound<'_, Self>,
        py: Python<'_>,
        state: &Bound<'_, PyAny>,
    ) -> PyResult<()> {
        let (inner, extra) = crate::unpickled_extra::<_, RsRest>(slf, state)?;
        let Some(inner) = inner else {
            return Ok(());
        };
        *slf.borrow_mut() = Self::wrap(py, inner);
        if let Some(extra) = extra {
            let extra = extra.bind(py);
            let present = |name: &str| -> PyResult<Option<Bound<'_, PyAny>>> {
                Ok(extra.get_item(name).ok().filter(|value| !value.is_none()))
            };
            let mut rest = slf.borrow_mut();
            rest.expressions = present("expressions")?.and_then(|value| value.extract().ok());
            rest.articulations = present("articulations")?.and_then(|value| value.extract().ok());
            rest.duration = present("duration")?.map(Bound::unbind);
            rest.tie = present("tie")?.and_then(|value| value.extract().ok());
            rest.style = present("style")?.map(Bound::unbind);
            if let Some(shift) = present("stepShift")? {
                rest.step_shift = shift.extract()?;
            }
            // A pickle from before the crate held it.
            if let Some(full) = present("fullMeasure")? {
                rest.inner.set_full_measure(full_measure_from(&full)?);
            }
        }
        Ok(())
    }

    /// music21's `name`, which for a rest is always `'rest'`, so that every
    /// member of `.notesAndRests` has one.
    #[getter]
    fn name(&self) -> &'static str {
        "rest"
    }

    /// music21's `fullName`: the length's name and the word, `Dotted Quarter
    /// Rest`. Read off the duration object, which is where a grace length or
    /// a tuplet a caller wrote lives.
    #[getter]
    fn fullName(slf: &Bound<'_, Self>) -> PyResult<String> {
        let duration = Self::get_duration(slf)?;
        let name: String = duration.bind(slf.py()).getattr("fullName")?.extract()?;
        Ok(format!("{name} Rest"))
    }

    #[getter]
    fn get_duration(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let py = slf.py();
        let duration = slf.borrow_mut().duration_object(py)?;
        adopt_duration(py, &duration, slf.as_any())?;
        Ok(duration)
    }

    #[setter]
    fn set_duration(slf: &Bound<'_, Self>, value: &Bound<'_, PyAny>) -> PyResult<()> {
        crate::duration::require_duration(value)?;
        let py = slf.py();
        let had_one = slf.borrow().duration.is_some();
        let duration = slf.borrow_mut().attach_duration(py, value)?;
        adopt_duration(py, &duration, slf.as_any())?;
        slf.borrow_mut().tell_streams(py);
        if had_one {
            told_sites(slf.as_any(), &duration.bind(py).getattr("quarterLength")?)?;
        }
        Ok(())
    }

    #[getter]
    fn get_quarterLength<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        op_frac(py, self.duration_value(py).quarter_length())
    }

    #[setter]
    fn set_quarterLength(&mut self, py: Python<'_>, value: f64) -> PyResult<()> {
        let inner = RsDuration::new(crate::common::finite(value)?).map_err(note_error)?;
        match &self.duration {
            Some(duration) => duration.bind(py).setattr("quarterLength", value)?,
            None => {
                self.duration = Some(Duration::object(py, inner.clone())?);
            }
        }
        // After the duration object, which refuses a new length where it is
        // a FrozenDuration, so the note keeps the length it has.
        self.inner.set_duration(inner);
        self.tell_streams(py);
        Ok(())
    }

    #[getter]
    fn isRest(&self) -> bool {
        true
    }

    #[getter]
    fn isNote(&self) -> bool {
        false
    }

    #[getter]
    fn isChord(&self) -> bool {
        false
    }

    /// music21's `pitches`: a rest sounds none.
    #[getter]
    fn get_pitches<'py>(&self, py: Python<'py>) -> Bound<'py, PyTuple> {
        PyTuple::empty(py)
    }

    /// Assigning pitches to a rest does nothing, as it does in music21.
    #[setter]
    fn set_pitches(&self, _value: &Bound<'_, PyAny>) {}

    #[getter]
    fn get_stepShift(&self) -> i32 {
        self.step_shift
    }

    #[setter]
    fn set_stepShift(&mut self, value: i32) {
        self.step_shift = value;
    }

    #[getter]
    fn get_fullMeasure(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        full_measure_object(py, self.inner.full_measure())
    }

    #[setter]
    fn set_fullMeasure(&mut self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.inner.set_full_measure(full_measure_from(value)?);
        Ok(())
    }

    /// The `Tie` holding this rest over to the next, or `None`: the value's
    /// own, as an object made on first asking and kept after that.
    #[getter]
    fn get_tie(slf: &Bound<'_, Self>) -> PyResult<Option<Py<Tie>>> {
        let py = slf.py();
        if let Some(tie) = &slf.borrow().tie {
            return Ok(Some(tie.clone_ref(py)));
        }
        let Some(value) = slf.borrow().inner.tie().cloned() else {
            return Ok(None);
        };
        let tie = crate::installed_new(py, "music21.tie", "Tie", Tie::wrap(value))?;
        slf.borrow_mut().tie = Some(tie.clone_ref(py));
        Ok(Some(tie))
    }

    #[setter]
    fn set_tie(slf: &Bound<'_, Self>, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        let py = slf.py();
        let Some(value) = value.filter(|value| !value.is_none()) else {
            let mut rest = slf.borrow_mut();
            rest.inner.set_tie(None);
            rest.tie = None;
            return Ok(());
        };
        let inner = tie_from_any(value)?;
        let tie = match value.extract::<Py<Tie>>() {
            Ok(object) => object,
            Err(_) => crate::installed_new(py, "music21.tie", "Tie", Tie::wrap(inner.clone()))?,
        };
        let mut rest = slf.borrow_mut();
        rest.inner.set_tie(Some(inner));
        rest.tie = Some(tie);
        Ok(())
    }

    /// Whether an editorial has been made for it yet: music21's
    /// `hasEditorialInformation`, which asks without making one.
    #[getter]
    fn hasEditorialInformation(slf: &Bound<'_, Self>) -> PyResult<bool> {
        if let Some(answer) = crate::music21_has_editorial(slf.as_any())? {
            return Ok(answer);
        }
        Ok(slf.borrow().editorial.is_some())
    }

    /// Where an analysis leaves what it worked out about this rest:
    /// music21's `editorial`, the same object every time it is asked for,
    /// built when it is first wanted.
    #[getter]
    fn get_editorial(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let py = slf.py();
        // Where this class stands in for music21's, music21's own is the
        // one that answers: see `music21_editorial`.
        if let Some(found) = crate::music21_editorial(slf.as_any())? {
            return Ok(found.unbind());
        }
        if let Some(held) = &slf.borrow().editorial {
            return Ok(held.clone_ref(py));
        }
        let made = Bound::new(py, crate::editorial::Editorial::new(py))?
            .into_any()
            .unbind();
        slf.borrow_mut().editorial = Some(made.clone_ref(py));
        Ok(made)
    }

    #[setter]
    fn set_editorial(&mut self, value: Option<&Bound<'_, PyAny>>) {
        self.editorial = value
            .filter(|value| !value.is_none())
            .map(|value| value.clone().unbind());
    }

    #[getter]
    fn get_style(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let colour = slf.borrow().inner.color().map(str::to_string);
        crate::notation::style_of(slf, |me| &mut me.style, colour)
    }

    #[setter]
    fn set_style(&mut self, value: &Bound<'_, PyAny>) {
        self.style = Some(value.clone().unbind());
    }

    #[getter]
    fn hasStyleInformation(&self) -> bool {
        self.style.is_some()
    }

    /// The words under the rest, one `Lyric` per verse; the same list every
    /// time.
    #[getter]
    fn get_lyrics<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyList>> {
        let py = slf.py();
        if let Some(lyrics) = &slf.borrow().lyrics {
            return Ok(lyrics.bind(py).clone());
        }
        let list = lyric_objects(py, slf.borrow().inner.lyrics().to_vec())?;
        slf.borrow_mut().lyrics = Some(list.clone().unbind());
        Ok(list)
    }

    #[setter]
    fn set_lyrics(slf: &Bound<'_, Self>, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        let list = lyric_objects_from(slf.py(), value)?;
        let mut rest = slf.borrow_mut();
        rest.inner.lyrics_mut().clear();
        rest.lyrics = Some(list.unbind());
        Ok(())
    }

    #[getter]
    fn get_lyric(&self, py: Python<'_>) -> Option<String> {
        self.synced(py).lyric()
    }

    #[setter]
    fn set_lyric(&mut self, py: Python<'_>, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.settle_lyrics(py);
        let Some(value) = value.filter(|value| !value.is_none()) else {
            self.inner.set_lyric(None);
            return Ok(());
        };
        if let Ok(lyric) = value.extract::<PyRef<'_, Lyric>>() {
            self.inner.set_lyric(None);
            self.inner.lyrics_mut().push(lyric.inner.clone());
            return Ok(());
        }
        self.inner.set_lyric(Some(&value.str()?.to_string()));
        Ok(())
    }

    /// music21's `insertLyric`.
    #[pyo3(signature = (text, index = 0, *, applyRaw = false, identifier = None))]
    fn insertLyric(
        &mut self,
        text: &Bound<'_, PyAny>,
        index: usize,
        #[pyo3(from_py_with = crate::truthy)] applyRaw: bool,
        identifier: Option<String>,
    ) -> PyResult<()> {
        self.settle_lyrics(text.py());
        let text = lyric_text(text)?;
        self.inner.insert_lyric(&text, index, applyRaw);
        if identifier.is_some()
            && let Some(lyric) = self.inner.lyrics_mut().get_mut(index)
        {
            lyric.set_identifier(identifier);
        }
        Ok(())
    }

    /// music21's `addLyric`.
    #[pyo3(signature = (text, lyricNumber = None, *, applyRaw = false, lyricIdentifier = None))]
    fn addLyric(
        &mut self,
        text: &Bound<'_, PyAny>,
        lyricNumber: Option<i32>,
        #[pyo3(from_py_with = crate::truthy)] applyRaw: bool,
        lyricIdentifier: Option<String>,
    ) -> PyResult<()> {
        self.settle_lyrics(text.py());
        let text = lyric_text(text)?;
        self.inner.add_lyric(&text, lyricNumber, applyRaw);
        if lyricIdentifier.is_some()
            && let Some(lyric) = self.inner.lyrics_mut().last_mut()
        {
            lyric.set_identifier(lyricIdentifier);
        }
        Ok(())
    }

    /// music21's `expressions`: the ornaments written over the rest — a
    /// fermata, most often.
    #[getter]
    fn get_expressions(&mut self, py: Python<'_>) -> Py<PyList> {
        self.expressions
            .get_or_insert_with(|| PyList::empty(py).unbind())
            .clone_ref(py)
    }

    #[setter]
    fn set_expressions(&mut self, py: Python<'_>, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.expressions = Some(list_holding(py, value)?);
        Ok(())
    }

    /// music21's `articulations`.
    #[getter]
    fn get_articulations(&mut self, py: Python<'_>) -> Py<PyList> {
        self.articulations
            .get_or_insert_with(|| PyList::empty(py).unbind())
            .clone_ref(py)
    }

    #[setter]
    fn set_articulations(&mut self, py: Python<'_>, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.articulations = Some(list_holding(py, value)?);
        Ok(())
    }

    /// music21's `GeneralNote.augmentOrDiminish`.
    #[pyo3(signature = (scalar, *, inPlace = false))]
    fn augmentOrDiminish<'py>(
        slf: &Bound<'py, Self>,
        scalar: f64,
        #[pyo3(from_py_with = crate::truthy)] inPlace: bool,
    ) -> PyResult<Option<Bound<'py, PyAny>>> {
        augment_or_diminish_note(slf.as_any(), scalar, inPlace)
    }

    /// music21's `GeneralNote.getGrace`.
    #[pyo3(signature = (*, appoggiatura = false, inPlace = false))]
    fn getGrace<'py>(
        slf: &Bound<'py, Self>,
        #[pyo3(from_py_with = crate::truthy)] appoggiatura: bool,
        #[pyo3(from_py_with = crate::truthy)] inPlace: bool,
    ) -> PyResult<Option<Bound<'py, PyAny>>> {
        grace_note(slf.as_any(), appoggiatura, inPlace)
    }

    /// Two rests are equal when they last as long, are tied alike and carry
    /// the same kinds of ornament and mark; a rest is never equal to a note.
    fn __eq__(&self, py: Python<'_>, other: &Bound<'_, PyAny>) -> PyResult<bool> {
        let Ok(other) = other.extract::<PyRef<'_, Rest>>() else {
            return Ok(false);
        };
        let tie = |rest: &Rest| rest.tie.as_ref().map(|tie| tie.borrow(py).inner.clone());
        if self.duration_value(py) != other.duration_value(py) || tie(self) != tie(&other) {
            return Ok(false);
        }
        Ok(
            same_kinds(py, self.expressions.as_ref(), other.expressions.as_ref())?
                && same_kinds(
                    py,
                    self.articulations.as_ref(),
                    other.articulations.as_ref(),
                )?,
        )
    }

    fn __hash__(slf: &Bound<'_, Self>) -> isize {
        crate::base::identity(slf.as_any())
    }

    fn __repr__(slf: &Bound<'_, Self>) -> PyResult<String> {
        Ok(format!(
            "<music21.note.{} {}>",
            slf.get_type().qualname()?,
            Self::repr_internal(slf)?
        ))
    }

    fn __deepcopy__<'py>(
        slf: &Bound<'py, Self>,
        py: Python<'py>,
        _memo: &Bound<'py, PyAny>,
    ) -> PyResult<Bound<'py, PyAny>> {
        crate::copy_as_same_type(slf, slf.borrow().copied(py)?)
    }

    fn __copy__<'py>(slf: &Bound<'py, Self>, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        let copied = slf.borrow().copied(py)?;
        crate::copy_as_same_type(slf, copied).and_then(crate::base::shallow(slf))
    }
}

/// A Python list holding whatever the value iterates over.
fn list_holding(py: Python<'_>, value: &Bound<'_, PyAny>) -> PyResult<Py<PyList>> {
    let list = PyList::empty(py);
    if !value.is_none() {
        for item in value.walk()? {
            list.append(item?)?;
        }
    }
    Ok(list.unbind())
}

pub(crate) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Rest>()?;
    Ok(())
}
