//! music21's `key` module: `KeySignature`, `Key` and the module functions,
//! over `music21-rs`. `Key` extends `KeySignature` as it does upstream.

#![allow(non_snake_case)]

use pyo3::exceptions::{PyKeyError, PyValueError};
use pyo3::prelude::*;

use crate::Walkable;
use crate::spelling::{music21_description, music21_name};
use pyo3::types::{PyDict, PyList, PyTuple};

use music21::scale::{
    Scale as RsScale, ScaleType as RsScaleType, SolfegVariant as RsSolfegVariant,
};

use crate::scale::ConcreteScale;
use crate::scalewrite::{Kind, show_scale, write_scale};

use music21::{
    Key as RsKey, KeySignature as RsKeySignature, Pitch as RsPitch,
    convert_key_string_to_music21_key_string,
    key::{pitch_to_sharps, sharps_to_pitch},
};

use crate::pitch::{Accidental, Pitch, interval_from_any, pitch_from_any};

pub const NAMES: &[&str] = &[
    "KeySignature",
    "Key",
    "KeySignatureException",
    "KeyException",
    "sharpsToPitch",
    "_sharpsToPitchCache",
    "pitchToSharps",
    "convertKeyStringToMusic21KeyString",
];

pyo3::create_exception!(
    music21_rs_facade,
    KeySignatureException,
    crate::Music21Exception
);
pyo3::create_exception!(music21_rs_facade, KeyException, crate::Music21Exception);

error_into!(key_error, KeyException);

error_into!(signature_error, KeySignatureException);

/// music21's `key.KeySignature`.
#[pyclass(
    name = "KeySignature",
    module = "music21.key",
    extends = crate::base::Music21Object,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct KeySignature {
    pub(crate) signature: RsKeySignature,
}

impl KeySignature {
    fn inner(&self) -> RsKeySignature {
        self.signature.clone()
    }

    fn of(sharps: i32) -> Self {
        Self {
            signature: RsKeySignature::new(sharps),
        }
    }
}

fn mode_of(value: Option<&Bound<'_, PyAny>>) -> PyResult<Option<String>> {
    match value {
        Some(value) if !value.is_none() => Ok(Some(value.extract::<String>()?.to_lowercase())),
        _ => Ok(None),
    }
}

/// The sharp count of the major key on this tonic, which is the half of the
/// mode lookup that music21 does before its table miss raises.
fn unsolved_mode_lookup(tonic: &str) -> Option<i32> {
    pitch_to_sharps(&RsPitch::from_name(tonic).ok()?, None).ok()
}

/// music21's deprecation warning for `sharps=None`: turning
/// `isNonTraditional` on is how a non-traditional signature is asked for.
fn warn_sharps_none(py: Python<'_>) -> PyResult<()> {
    let Ok(category) = py
        .import("music21.exceptions21")
        .and_then(|module| module.getattr("Music21DeprecationWarning"))
    else {
        return Ok(());
    };
    py.import("warnings")?.call_method1(
        "warn",
        (
            "sharps=None is deprecated: set isNonTraditional to True instead.",
            category,
            2,
        ),
    )?;
    Ok(())
}

/// music21's warning that a tonic given beside a mode says nothing: the mode
/// alone decides the key, so the tonic is dropped.
fn warn_ignored_tonic(py: Python<'_>, tonic: &str) -> PyResult<()> {
    let Ok(module) = crate::real_music21(py, "music21.key") else {
        return Ok(());
    };
    let Ok(category) = module.getattr("KeyWarning") else {
        return Ok(());
    };
    py.import("warnings")?.call_method1(
        "warn",
        (format!("ignoring provided tonic: {tonic}"), category, 2),
    )?;
    Ok(())
}

fn tonic_name(value: &Bound<'_, PyAny>) -> PyResult<String> {
    if let Ok(text) = value.extract::<String>() {
        return Ok(text);
    }
    if let Ok(pitch) = value.getattr("pitch") {
        return Ok(pitch_from_any(&pitch)?.name());
    }
    Ok(pitch_from_any(value)?.name())
}

/// The `Pitch` object a key given this as its tonic keeps: a pitch itself,
/// or a note's own pitch, as music21's `Key(n)` keeps `n.pitch`.
fn given_pitch(value: &Bound<'_, PyAny>) -> Option<Py<Pitch>> {
    if let Ok(pitch) = value.extract::<Py<Pitch>>() {
        return Some(pitch);
    }
    value.getattr("pitch").ok()?.extract::<Py<Pitch>>().ok()
}

#[pymethods]
impl KeySignature {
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
    /// music21's sort order for a key signature among things at one offset:
    /// after the clef and before the meter.
    #[classattr]
    fn classSortOrder() -> i32 {
        2
    }

    /// A key signature is written out as text and read back.
    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        crate::pickled(slf, &slf.borrow().signature)
    }

    fn __setstate__(slf: &Bound<'_, Self>, state: &Bound<'_, PyAny>) -> PyResult<()> {
        let Some(signature) = crate::unpickled::<_, RsKeySignature>(slf, state)? else {
            return Ok(());
        };
        slf.borrow_mut().signature = signature;
        Ok(())
    }

    #[new]
    #[pyo3(signature = (sharps = crate::Given(None), **kwargs))]
    fn new(
        py: Python<'_>,
        sharps: crate::Given<'_>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        let _ = kwargs;
        // `sharps=None` asks for a non-traditional signature, with music21's
        // deprecation warning, rather than for a count of nought.
        if sharps.written_as_none() {
            warn_sharps_none(py)?;
            let mut signature = Self::of(0);
            signature.signature.set_non_traditional(true);
            return Ok(crate::base::built(signature));
        }
        let sharps = match sharps.value() {
            None => 0,
            Some(value) => match value.extract::<f64>() {
                Ok(number) if number.fract() == 0.0 && value.extract::<String>().is_err() => {
                    number as i32
                }
                _ => {
                    return Err(KeySignatureException::new_err(format!(
                        "Cannot get a KeySignature from this \"number\" of sharps: {}; did you mean to use a key.Key() object instead?",
                        value.repr()?
                    )));
                }
            },
        };
        Ok(crate::base::built(Self::of(sharps)))
    }

    /// A mode given the signature by hand, which a MusicXML key writes
    /// beside its count; `None` until one is set. A `Key` has its own.
    #[getter]
    fn mode(&self) -> Option<String> {
        self.signature.mode().map(str::to_string)
    }

    #[setter]
    fn set_mode(&mut self, value: Option<String>) {
        self.signature.set_mode(value);
    }

    /// The number of sharps, negative for flats. Always an `int`, a
    /// non-traditional signature's too (see `isNonTraditional`).
    #[getter]
    fn sharps(&self) -> i32 {
        self.signature.sharps()
    }

    #[setter]
    fn set_sharps(&mut self, value: i32) {
        self.signature.set_sharps(value);
    }

    #[setter]
    fn set_alteredPitches(&mut self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.signature
            .set_altered_pitches(crate::pitch::pitch_list(Some(value))?);
        Ok(())
    }

    #[getter]
    fn accidentalsApplyOnlyToOctave(&self) -> bool {
        self.signature.accidentals_apply_only_to_octave()
    }

    #[setter]
    fn set_accidentalsApplyOnlyToOctave(
        &mut self,
        #[pyo3(from_py_with = crate::truthy)] value: bool,
    ) {
        self.signature.set_accidentals_apply_only_to_octave(value);
    }

    #[getter]
    fn alteredPitches(&self) -> PyResult<Vec<Pitch>> {
        Ok(self
            .inner()
            .altered_pitches()
            .map_err(signature_error)?
            .into_iter()
            .map(|pitch| Pitch::wrap(pitch, false))
            .collect())
    }

    /// Whether this signature is a list of altered pitches rather than a
    /// count of sharps or flats. Set on its own: the count and any pitches
    /// stay as they are.
    #[getter]
    fn isNonTraditional(&self) -> bool {
        self.signature.is_non_traditional()
    }

    #[setter]
    fn set_isNonTraditional(&mut self, #[pyo3(from_py_with = crate::truthy)] value: bool) {
        self.signature.set_non_traditional(value);
    }

    fn accidentalByStep(&self, step: &str) -> PyResult<Option<Accidental>> {
        let letter = step
            .chars()
            .next()
            .ok_or_else(|| KeySignatureException::new_err("step cannot be empty"))?
            .to_ascii_uppercase();
        Ok(self
            .inner()
            .accidental_by_step(letter)
            .map_err(signature_error)?
            .map(Accidental::from_inner))
    }

    #[pyo3(signature = (mode = None, tonic = None))]
    fn asKey(
        &self,
        py: Python<'_>,
        mode: Option<&Bound<'_, PyAny>>,
        tonic: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<Py<PyAny>> {
        let mode = mode_of(mode)?;
        let tonic = tonic
            .filter(|value| !value.is_none())
            .map(tonic_name)
            .transpose()?;
        // A mode says which key this signature is; a tonic asks for the mode
        // to be solved from it. Given both, the mode wins and the tonic is
        // ignored — which music21 says out loud rather than silently.
        if let (Some(_), Some(tonic)) = (&mode, &tonic) {
            warn_ignored_tonic(py, tonic)?;
        }
        let key = self
            .inner()
            .try_as_key(mode.as_deref(), tonic.as_deref())
            .map_err(|error| {
                let raised = key_error(error);
                // music21 solves the mode by looking the sharp difference up
                // in a table, and lets the `KeyError` that a miss raises
                // stand as what caused the failure. Its own tests catch the
                // pair, so the cause is carried across here too.
                if mode.is_none()
                    && let Some(missing) = tonic
                        .as_deref()
                        .and_then(unsolved_mode_lookup)
                        .map(|major| self.signature.sharps() - major)
                {
                    raised.set_cause(py, Some(PyKeyError::new_err(missing)));
                }
                raised
            })?;
        Key::object(py, key)
    }

    #[pyo3(signature = (value, *, inPlace = false))]
    fn transpose(
        mut slf: PyRefMut<'_, Self>,
        py: Python<'_>,
        value: &Bound<'_, PyAny>,
        #[pyo3(from_py_with = crate::truthy)] inPlace: bool,
    ) -> PyResult<Option<Py<PyAny>>> {
        let interval = interval_from_any(value)?;
        let transposed = slf.inner().transpose(&interval).map_err(signature_error)?;
        if inPlace {
            slf.signature = transposed;
            Ok(None)
        } else {
            Ok(Some(
                Py::new(
                    py,
                    crate::base::built(KeySignature {
                        signature: transposed,
                    }),
                )?
                .into_any(),
            ))
        }
    }

    #[pyo3(signature = (p, *, inPlace = false))]
    fn transposePitchFromC(
        &self,
        p: &Bound<'_, PyAny>,
        #[pyo3(from_py_with = crate::truthy)] inPlace: bool,
    ) -> PyResult<Option<Pitch>> {
        let transposed = self
            .inner()
            .transpose_pitch_from_c(&pitch_from_any(p)?)
            .map_err(signature_error)?;
        if inPlace {
            if let Ok(mut facade) = p.extract::<PyRefMut<Pitch>>() {
                facade.inner = transposed;
            }
            Ok(None)
        } else {
            Ok(Some(Pitch::wrap(transposed, false)))
        }
    }

    fn __repr__(slf: &Bound<'_, Self>) -> PyResult<String> {
        if let Ok(key) = slf.extract::<PyRef<Key>>() {
            return Ok(format!("<music21.key.Key of {}>", key.__str__(slf.py())));
        }
        Ok(format!(
            "<music21.key.KeySignature of {}>",
            music21_description(&slf.borrow().signature)
        ))
    }

    fn __str__(slf: &Bound<'_, Self>) -> PyResult<String> {
        if let Ok(key) = slf.extract::<PyRef<Key>>() {
            return Ok(key.__str__(slf.py()));
        }
        Self::__repr__(slf)
    }

    fn __eq__(slf: &Bound<'_, Self>, other: &Bound<'_, PyAny>) -> PyResult<bool> {
        if let Ok(key) = slf.extract::<PyRef<Key>>() {
            return Ok(other
                .extract::<PyRef<Key>>()
                .is_ok_and(|other| Key::same_key(&key, &other)));
        }
        if other.extract::<PyRef<Key>>().is_ok() {
            return Ok(false);
        }
        Ok(other
            .extract::<PyRef<KeySignature>>()
            // music21's `equalityAttributes`: the count and the flag.
            .is_ok_and(|other| other.signature == slf.borrow().signature))
    }

    fn __hash__(slf: &Bound<'_, Self>) -> u64 {
        (slf.as_ptr() as usize >> 4) as u64
    }

    /// music21's `getScale`: the major or minor scale this signature stands
    /// for. Only those two, as in music21: a signature says nothing about the
    /// other modes.
    #[pyo3(signature = (mode = "major"))]
    fn getScale(&self, py: Python<'_>, mode: Option<&str>) -> PyResult<Py<PyAny>> {
        let scale_type = match mode {
            None | Some("major") => RsScaleType::Major,
            Some("minor") => RsScaleType::Minor,
            Some(other) => {
                return Err(KeySignatureException::new_err(format!(
                    "No mapping to a scale exists for this mode yet: {other}"
                )));
            }
        };
        let key = self
            .signature
            .try_as_key(mode, None)
            .map_err(signature_error)?;
        ConcreteScale::object(py, RsScale::new(scale_type, key.tonic()))
    }

    /// A copy that is an instance of the class it was asked on, so that a
    /// key installed into music21 copies as one music21 can still hold.
    fn __deepcopy__<'py>(
        slf: &Bound<'py, Self>,
        _py: Python<'py>,
        _memo: &Bound<'py, PyAny>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let class = slf.as_any().get_type();
        let copy = class.call_method1("__new__", (&class,))?;
        if let Ok(key) = slf.extract::<PyRef<Key>>()
            && let Ok(target) = copy.cast::<Key>()
        {
            let stored = key.current(slf.py());
            let signature = key.as_super().signature.clone();
            let mut target = target.borrow_mut();
            target.as_super().signature = signature;
            target.stored = stored;
            target.named_type = key.named_type.clone();
            return Ok(copy);
        }
        if let Ok(target) = copy.cast::<Self>() {
            target.borrow_mut().signature = slf.borrow().signature.clone();
        }
        crate::base::copied_from(slf.as_any(), &copy)?;
        Ok(copy)
    }
}

/// music21's `key.Key`: a key signature with a tonic and a mode.
#[pyclass(name = "Key", module = "music21.key", extends = KeySignature, subclass)]
pub struct Key {
    /// The key as last built. Read it through [`Key::current`]: the tonic
    /// object handed out may have been edited since.
    stored: RsKey,
    /// How well this key fitted the music it was analysed from, and the
    /// keys that fitted less well, best first.
    ///
    /// music21 fills both in when a key comes out of `analyze('key')`, and
    /// reads them back for `tonalCertainty`. A key that was simply named
    /// carries no ranking, which is what makes asking one how certain it is
    /// an error.
    correlation_coefficient: f64,
    /// Held as the Python list itself, not as a copy of it: music21's own
    /// key analysis fills the list by appending to what the getter hands
    /// back, so handing back a fresh one each time would lose every
    /// alternative it found.
    alternate_interpretations: Option<Py<PyList>>,
    /// music21's `abstract`: the pattern of steps this key reads its degrees
    /// by, when a caller has replaced the one its mode implies.
    ///
    /// The seventh degree of a minor key is a whole tone below the tonic in
    /// the natural form and a semitone below it in the harmonic form, and
    /// music21 lets a caller say which by assigning an `AbstractScale` here.
    /// The object is kept as it was given; which pattern it stands for is
    /// read off its class name.
    abstract_scale: Option<Py<PyAny>>,
    /// The `Pitch` object the key stands on, once something has asked for it
    /// or handed one over. music21 keeps what it was given and hands the
    /// same object back, so `k.tonic = b` leaves `k.tonic is b` true, and an
    /// edit to that object moves the key's tonic.
    tonic_object: Option<Py<Pitch>>,
    /// A type name a caller wrote over the mode's.
    ///
    /// music21's `type` is a plain attribute, which a key writes its mode
    /// into when made and when its mode is set; anything else written there
    /// comes back until then.
    named_type: Option<String>,
}

impl Key {
    pub(crate) fn object(py: Python<'_>, inner: RsKey) -> PyResult<Py<PyAny>> {
        let signature = KeySignature::of(inner.sharps());
        let key = Key {
            stored: inner,
            correlation_coefficient: 0.0,
            alternate_interpretations: None,
            abstract_scale: None,
            tonic_object: None,
            named_type: None,
        };
        // Where the class has been installed over music21's, the object has
        // to be one of those: music21 will hold nothing else, and a pickle
        // looking the class up by name finds that one.
        if let Some(class) = crate::installed_class(py, "music21.key", "Key") {
            let object = crate::blank_installed(&class)?;
            {
                let cell = object.cast::<Key>()?;
                let mut me = cell.borrow_mut();
                *me = key;
                *me.into_super() = signature;
            }
            return Ok(object.unbind());
        }
        let init = crate::base::built(signature).add_subclass(key);
        Ok(Py::new(py, init)?.into_any())
    }

    /// The key as it stands now: on the tonic object as that reads now, in
    /// the stored mode.
    ///
    /// music21's tonic is a plain attribute, so `k.tonic.name = 'B'` moves
    /// every answer read off the tonic. The signature is not touched; it
    /// lives in the `KeySignature` this extends, and music21 leaves it too.
    pub(crate) fn current(&self, py: Python<'_>) -> RsKey {
        let Some(object) = &self.tonic_object else {
            return self.stored.clone();
        };
        let tonic = object.bind(py).borrow().inner.clone();
        if tonic == *self.stored.tonic_pitch() {
            return self.stored.clone();
        }
        let Ok(mut key) = RsKey::from_tonic_mode(&tonic.name(), self.stored.mode()) else {
            return self.stored.clone();
        };
        key.set_color(self.stored.color().map(str::to_string));
        key
    }

    /// The key as it stands now, under the sharps its signature holds:
    /// what music21 reads a key's `sharps` off, which a tonic edited by
    /// hand leaves where it was.
    pub(crate) fn written(slf: &Bound<'_, Self>) -> RsKey {
        let sharps = slf.as_super().borrow().signature.sharps();
        slf.borrow().current(slf.py()).with_sharps(sharps)
    }

    /// The list of alternatives, made on first asking and then kept, so
    /// that appending to what a caller was handed reaches this key.
    fn interpretations(&mut self, py: Python<'_>) -> PyResult<&Py<PyList>> {
        if self.alternate_interpretations.is_none() {
            self.alternate_interpretations = Some(PyList::empty(py).unbind());
        }
        Ok(self
            .alternate_interpretations
            .as_ref()
            .expect("just set when missing"))
    }

    /// The pattern of steps the assigned abstract scale stands for, read off
    /// its class name — music21 names them `AbstractHarmonicMinorScale` and
    /// so on, for the concrete `HarmonicMinorScale` they belong to.
    fn abstract_scale_type(&self, py: Python<'_>) -> Option<RsScaleType> {
        let name: String = self
            .abstract_scale
            .as_ref()?
            .bind(py)
            .get_type()
            .name()
            .ok()?
            .extract()
            .ok()?;
        RsScaleType::from_music21_name(name.strip_prefix("Abstract")?)
    }

    /// The scale of the key's mode, as the object music21 would hand back
    /// for it: a key is that scale, and answers what it answers.
    fn scale_object<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        Ok(ConcreteScale::object(py, self.current(py).scale())?.into_bound(py))
    }

    /// Asks the key's scale a question a key inherits from it.
    fn ask_scale(
        &self,
        py: Python<'_>,
        name: &str,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        Ok(self
            .scale_object(py)?
            .call_method(name, args, kwargs)?
            .unbind())
    }

    /// A scale the key's scale derived, as a key of the same class on its
    /// tonic: music21 builds `self.__class__(tonic=...)`, which for a key is
    /// a major key whatever the mode it was derived in.
    fn as_key<'py>(
        slf: &Bound<'py, Self>,
        scale: &Bound<'py, PyAny>,
    ) -> PyResult<Bound<'py, PyAny>> {
        slf.get_type().call1((scale.getattr("tonic")?,))
    }

    /// music21's key equality: the signatures' count and flag, then the
    /// tonic's name and the mode.
    fn same_key(slf: &PyRef<'_, Self>, other: &PyRef<'_, Self>) -> bool {
        let (mine, theirs) = (&slf.as_super().signature, &other.as_super().signature);
        if mine.sharps() != theirs.sharps()
            || mine.is_non_traditional() != theirs.is_non_traditional()
        {
            return false;
        }
        let (mine, theirs) = (slf.current(slf.py()), other.current(slf.py()));
        mine.tonic().name() == theirs.tonic().name() && mine.mode() == theirs.mode()
    }
}

#[pymethods]
impl Key {
    /// The Python objects this holds, shown to the cycle collector. A note
    /// and the pitch it hands out point at each other through Rust, and
    /// without this neither of them is ever freed.
    fn __traverse__(
        &self,
        visit: pyo3::pyclass::PyVisit<'_>,
    ) -> Result<(), pyo3::pyclass::PyTraverseError> {
        visit.call(&self.alternate_interpretations)?;
        visit.call(&self.abstract_scale)?;
        visit.call(&self.tonic_object)?;
        Ok(())
    }

    fn __clear__(&mut self) {
        self.alternate_interpretations = None;
        self.abstract_scale = None;
        self.tonic_object = None;
    }

    /// A key is written out as text and read back, and its signature is made
    /// again from what it says: its sharps, which a tonic edited by hand
    /// leaves behind.
    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        crate::pickled(slf, &Key::written(slf))
    }

    /// music21's state: what the class it stands on keeps, and the key's
    /// tonic, sharps and mode under music21's names. A pickle goes through
    /// `__reduce__`; this is for code that reads the state itself.
    fn __getstate__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyDict>> {
        let py = slf.py();
        let inherited = pyo3::types::PySuper::new(&py.get_type::<Self>(), slf)
            .and_then(|parent| parent.call_method0("__getstate__"))
            .ok()
            .filter(|state| !state.is_none());
        let state = match inherited {
            Some(state) => state.cast_into::<PyDict>()?,
            None => PyDict::new(py),
        };
        // In this order, so that `__setstate__` sets the mode last.
        state.set_item("tonic", slf.getattr("tonic")?)?;
        state.set_item("_sharps", slf.getattr("sharps")?)?;
        state.set_item("_mode", slf.getattr("mode")?)?;
        Ok(state)
    }

    fn __setstate__(slf: &Bound<'_, Self>, state: &Bound<'_, PyAny>) -> PyResult<()> {
        let Some(inner) = crate::unpickled::<_, RsKey>(slf, state)? else {
            return Ok(());
        };
        let sharps = inner.sharps();
        let stored = RsKey::from_tonic_mode(&inner.tonic().name(), inner.mode()).unwrap_or(inner);
        let mut me = slf.borrow_mut();
        me.stored = stored;
        me.tonic_object = None;
        me.as_super().signature = RsKeySignature::new(sharps);
        Ok(())
    }

    /// music21's `correlationCoefficient`: how well this key fitted the
    /// music it was analysed from. Zero until an analysis says otherwise.
    #[getter]
    fn get_correlationCoefficient(&self) -> f64 {
        self.correlation_coefficient
    }

    #[setter]
    fn set_correlationCoefficient(&mut self, value: f64) {
        self.correlation_coefficient = value;
    }

    /// music21's `alternateInterpretations`: the keys that fitted less well
    /// than this one, best first.
    #[getter]
    fn get_alternateInterpretations(&mut self, py: Python<'_>) -> PyResult<Py<PyList>> {
        Ok(self.interpretations(py)?.clone_ref(py))
    }

    #[setter]
    fn set_alternateInterpretations(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        let Some(value) = value.filter(|value| !value.is_none()) else {
            self.alternate_interpretations = None;
            return Ok(());
        };
        let list = PyList::empty(value.py());
        for item in value.walk()? {
            list.append(item?)?;
        }
        self.alternate_interpretations = Some(list.unbind());
        Ok(())
    }

    /// music21's `tonalCertainty`: how decisively this key won the analysis
    /// it came out of. A key that was simply named never ran one, which is
    /// why asking is an error rather than a zero.
    #[pyo3(signature = (method = "correlationCoefficient"))]
    fn tonalCertainty(&mut self, py: Python<'_>, method: &str) -> PyResult<f64> {
        if method != "correlationCoefficient" {
            return Err(PyValueError::new_err(format!("Unknown method: {method}")));
        }
        let alternatives = self.interpretations(py)?.bind(py).clone();
        if alternatives.is_empty() {
            return Err(KeySignatureException::new_err(
                "cannot process ambiguity without a list of .alternateInterpretations",
            ));
        }
        let mut scores = vec![self.correlation_coefficient];
        for key in alternatives.iter() {
            let score = key.getattr("correlationCoefficient")?.extract::<f64>()?;
            if score > 0.0 {
                scores.push(score);
            }
        }
        Ok(music21::tonal_certainty_from_scores(&scores))
    }

    #[new]
    #[pyo3(signature = (tonic = None, mode = None, **kwargs))]
    fn new(
        tonic: Option<&Bound<'_, PyAny>>,
        mode: Option<&Bound<'_, PyAny>>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        let _ = kwargs;
        let tonic_object = tonic.and_then(given_pitch);
        let tonic = match tonic {
            Some(value) if !value.is_none() => tonic_name(value)?,
            _ => "C".to_string(),
        };
        let mode = mode_of(mode)?;
        let stored = RsKey::from_tonic_mode(&tonic, mode.as_deref()).map_err(key_error)?;
        Ok(
            crate::base::built(KeySignature::of(stored.sharps())).add_subclass(Key {
                stored,
                correlation_coefficient: 0.0,
                alternate_interpretations: None,
                abstract_scale: None,
                tonic_object,
                named_type: None,
            }),
        )
    }

    /// The key's tonic `Pitch`: the very object it was given or last handed
    /// out, so an edit to it moves the key's tonic.
    #[getter]
    fn tonic(slf: &Bound<'_, Self>, py: Python<'_>) -> PyResult<Py<Pitch>> {
        if let Some(object) = &slf.borrow().tonic_object {
            return Ok(object.clone_ref(py));
        }
        let wanted = slf.borrow().stored.tonic();
        let object =
            crate::installed_new(py, "music21.pitch", "Pitch", Pitch::wrap(wanted, false))?;
        slf.borrow_mut().tonic_object = Some(object.clone_ref(py));
        Ok(object)
    }

    /// Assigning a `Pitch` keeps that very object. As in music21, the
    /// signature stays as it was: `Key('C')` given a D tonic is D major
    /// with no sharps.
    #[setter]
    fn set_tonic(slf: &Bound<'_, Self>, value: &Bound<'_, PyAny>) -> PyResult<()> {
        let py = slf.py();
        let name = tonic_name(value)?;
        let mode = slf.borrow().stored.mode().to_string();
        let tonic = RsKey::from_tonic_mode(&name, Some(mode.as_str()))
            .map_err(key_error)?
            .tonic();
        let object = match given_pitch(value) {
            Some(object) => object,
            None => crate::installed_new(py, "music21.pitch", "Pitch", Pitch::wrap(tonic, false))?,
        };
        slf.borrow_mut().tonic_object = Some(object);
        Ok(())
    }

    #[getter]
    fn mode(&self) -> String {
        self.stored.mode().to_string()
    }

    /// music21's `type`, which a key inherits from `ConcreteScale` and
    /// writes its own mode into: a key *is* a scale of that mode.
    #[getter]
    fn get_type(&self) -> String {
        match &self.named_type {
            Some(named) => named.clone(),
            None => self.stored.mode().to_string(),
        }
    }

    #[setter]
    fn set_type(&mut self, value: &str) {
        self.named_type = Some(value.to_string());
    }

    /// music21's `name`, which for a scale is its tonic and its type:
    /// `E- major`.
    #[getter]
    fn name(&self, py: Python<'_>) -> String {
        format!(
            "{} {}",
            music21_name(&self.current(py).tonic().name()),
            self.get_type()
        )
    }

    /// As in music21, the scale and the type follow the new mode and the
    /// signature stays: `Key('B')` set to minor is b minor with five sharps.
    #[setter]
    fn set_mode(mut slf: PyRefMut<'_, Self>, value: &str) -> PyResult<()> {
        let tonic = slf.current(slf.py()).tonic().name();
        let rebuilt = RsKey::from_tonic_mode(&tonic, Some(value)).map_err(key_error)?;
        slf.named_type = None;
        slf.stored = rebuilt;
        Ok(())
    }

    #[getter]
    fn pitches(&self, py: Python<'_>) -> PyResult<Vec<Pitch>> {
        Ok(self
            .current(py)
            .pitches()
            .map_err(key_error)?
            .into_iter()
            .map(|pitch| Pitch::wrap(pitch, false))
            .collect())
    }

    #[getter]
    fn tonicPitchNameWithCase(&self, py: Python<'_>) -> String {
        music21_name(&self.current(py).tonic_pitch_name_with_case())
    }

    /// The relative key, read off the sharps as music21 reads it: a tonic
    /// edited by hand leaves it where it was.
    #[getter]
    fn relative(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let relative = Key::written(slf).relative().map_err(key_error)?;
        Key::object(slf.py(), relative)
    }

    #[getter]
    fn parallel(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Key::object(py, self.current(py).parallel().map_err(key_error)?)
    }

    // music21's Key is a DiatonicScale, and every scale question below is
    // answered by the scale of the key's mode: `Key('c').getPitches()` is
    // `MinorScale('c').getPitches()`.

    #[pyo3(signature = (*args, **kwargs))]
    fn getPitches(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getPitches", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getTonic(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getTonic", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getDominant(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getDominant", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getLeadingTone(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getLeadingTone", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn nextPitch(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "nextPitch", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn pitchesFromScaleDegrees(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "pitchesFromScaleDegrees", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn intervalBetweenDegrees(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "intervalBetweenDegrees", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getDegreeMaxUnique(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getDegreeMaxUnique", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn isNext(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "isNext", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getChord(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getChord", args, kwargs)
    }

    #[pyo3(name = "match", signature = (*args, **kwargs))]
    fn match_pitches(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "match", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn findMissing(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "findMissing", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn extractPitchList(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "extractPitchList", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getRelativeMinor(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getRelativeMinor", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getRelativeMajor(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getRelativeMajor", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getParallelMinor(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getParallelMinor", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getParallelMajor(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getParallelMajor", args, kwargs)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn getScalaData(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "getScalaData", args, kwargs)
    }

    /// music21's `write`: the key written in `fmt` to `fp`, or to a
    /// temporary file, and the path written.
    ///
    /// A key is written as its scale is — `'musicxml'` (the default) a
    /// measure of its degrees, `'scala'` the file of its steps — except that
    /// in `'midi'` it is a key signature, and `'text'` and `'textline'`
    /// write its own `repr`.
    #[pyo3(signature = (fmt = None, fp = None, direction = None, **keywords))]
    fn write(
        slf: &Bound<'_, Self>,
        fmt: Option<&str>,
        fp: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        let scale = slf.borrow().scale_object(slf.py())?;
        write_scale(
            slf.as_any(),
            Some(&scale),
            Kind::Diatonic,
            fmt,
            fp,
            direction,
            keywords,
        )
    }

    /// music21's `show`: `'text'` prints the key's `repr` and `'textline'`
    /// answers it. A format opened in another program is refused; write it
    /// and open the file instead.
    #[pyo3(signature = (fmt = None, app = None, direction = None, **keywords))]
    fn show(
        slf: &Bound<'_, Self>,
        fmt: Option<&str>,
        app: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Option<String>> {
        let _ = (app, direction, keywords);
        show_scale(slf.as_any(), fmt)
    }

    #[pyo3(signature = (*args, **kwargs))]
    fn tune(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        self.ask_scale(py, "tune", args, kwargs)
    }

    #[getter]
    fn chord(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Ok(self.scale_object(py)?.getattr("chord")?.unbind())
    }

    #[getter]
    fn isConcrete(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Ok(self.scale_object(py)?.getattr("isConcrete")?.unbind())
    }

    #[getter]
    fn usePitchDegreeCache(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Ok(self
            .scale_object(py)?
            .getattr("usePitchDegreeCache")?
            .unbind())
    }

    /// music21's `romanNumeral`: the numeral on a degree, read in this key.
    fn romanNumeral<'py>(
        slf: &Bound<'py, Self>,
        degree: &Bound<'py, PyAny>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let py = slf.py();
        let numeral_class = crate::installed_class(py, "music21.roman", "RomanNumeral")
            .unwrap_or_else(|| py.get_type::<crate::roman::RomanNumeral>().into_any());
        numeral_class.call1((degree, slf))
    }

    /// music21's `derive`: the key of this class whose scale best holds
    /// `other`.
    #[pyo3(signature = (*args, **kwargs))]
    fn derive<'py>(
        slf: &Bound<'py, Self>,
        args: &Bound<'py, PyTuple>,
        kwargs: Option<&Bound<'py, PyDict>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let derived = slf.borrow().ask_scale(slf.py(), "derive", args, kwargs)?;
        Self::as_key(slf, derived.bind(slf.py()))
    }

    /// music21's `deriveAll`: every such key, in order.
    #[pyo3(signature = (*args, **kwargs))]
    fn deriveAll<'py>(
        slf: &Bound<'py, Self>,
        args: &Bound<'py, PyTuple>,
        kwargs: Option<&Bound<'py, PyDict>>,
    ) -> PyResult<Bound<'py, PyList>> {
        let py = slf.py();
        let derived = slf.borrow().ask_scale(py, "deriveAll", args, kwargs)?;
        let keys = derived
            .bind(py)
            .try_iter()?
            .map(|scale| Self::as_key(slf, &scale?))
            .collect::<PyResult<Vec<_>>>()?;
        PyList::new(py, keys)
    }

    /// music21's `deriveRanked`: each key with how many pitches it holds.
    #[pyo3(signature = (*args, **kwargs))]
    fn deriveRanked<'py>(
        slf: &Bound<'py, Self>,
        args: &Bound<'py, PyTuple>,
        kwargs: Option<&Bound<'py, PyDict>>,
    ) -> PyResult<Bound<'py, PyList>> {
        let py = slf.py();
        let derived = slf.borrow().ask_scale(py, "deriveRanked", args, kwargs)?;
        let ranked = derived
            .bind(py)
            .try_iter()?
            .map(|pair| {
                let pair = pair?;
                PyTuple::new(
                    py,
                    [pair.get_item(0)?, Self::as_key(slf, &pair.get_item(1)?)?],
                )
            })
            .collect::<PyResult<Vec<_>>>()?;
        PyList::new(py, ranked)
    }

    /// music21's `getScaleDegreeFromPitch`: which degree of this key a pitch
    /// is, or nothing when it is not in it.
    ///
    /// A key is a scale (music21's `Key` inherits from
    /// `DiatonicScale`), so it answers the same questions a scale does.
    #[pyo3(signature = (pitchTarget, comparisonAttribute = "name", **_keywords))]
    fn getScaleDegreeFromPitch(
        &self,
        py: Python<'_>,
        pitchTarget: &Bound<'_, PyAny>,
        comparisonAttribute: &str,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Option<usize>> {
        let scale = self.current(py).scale();
        let pitch = pitch_from_any(pitchTarget)?;
        scale
            .degree_of_by(&pitch, crate::scale::comparison_of(comparisonAttribute))
            .map_err(key_error)
    }

    /// music21's `getScaleDegreeAndAccidentalFromPitch`: the degree, and how
    /// far the pitch is altered from it.
    #[pyo3(signature = (pitchTarget, **_keywords))]
    fn getScaleDegreeAndAccidentalFromPitch(
        &self,
        py: Python<'_>,
        pitchTarget: &Bound<'_, PyAny>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        let scale = self.current(py).scale();
        let (degree, accidental) = scale
            .degree_and_accidental_of(&pitch_from_any(pitchTarget)?)
            .map_err(key_error)?;
        let accidental = match accidental {
            Some(accidental) => crate::pitch::Accidental::from_inner(accidental)
                .into_pyobject(py)?
                .into_any(),
            None => py.None().into_bound(py),
        };
        Ok(
            PyTuple::new(py, [degree.into_pyobject(py)?.into_any(), accidental])?
                .into_any()
                .unbind(),
        )
    }

    /// music21's `solfeg`: the syllable for a pitch's degree in this key.
    #[pyo3(signature = (pitchTarget = None, *, variant = "music21", chromatic = true, **_keywords))]
    fn solfeg(
        &self,
        py: Python<'_>,
        pitchTarget: Option<&Bound<'_, PyAny>>,
        variant: &str,
        #[pyo3(from_py_with = crate::truthy)] chromatic: bool,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<String> {
        let key = self.current(py);
        let scale = key.scale();
        let pitch = match pitchTarget.filter(|value| !value.is_none()) {
            Some(value) => pitch_from_any(value)?,
            None => key.tonic(),
        };
        let variant = match variant {
            "humdrum" => RsSolfegVariant::Humdrum,
            _ => RsSolfegVariant::Music21,
        };
        scale.solfeg(&pitch, variant, chromatic).map_err(key_error)
    }

    /// music21's `abstract`: the pattern of steps the key reads its degrees
    /// by, when one has been put here in place of the mode's own.
    #[getter]
    fn get_abstract(&self, py: Python<'_>) -> Option<Py<PyAny>> {
        self.abstract_scale
            .as_ref()
            .map(|scale| scale.clone_ref(py))
    }

    /// music21 keeps the pattern in a private slot and its own `__init__`
    /// reaches for it, so the slot answers here too.
    #[getter]
    fn _abstract(&self, py: Python<'_>) -> Option<Py<PyAny>> {
        self.get_abstract(py)
    }

    #[setter]
    fn set__abstract(&mut self, value: Option<&Bound<'_, PyAny>>) {
        self.set_abstract(value);
    }

    #[setter]
    fn set_abstract(&mut self, value: Option<&Bound<'_, PyAny>>) {
        self.abstract_scale = value
            .filter(|value| !value.is_none())
            .map(|value| value.clone().unbind());
    }

    fn deriveByDegree(
        &self,
        py: Python<'_>,
        degree: usize,
        pitchRef: &Bound<'_, PyAny>,
    ) -> PyResult<Py<PyAny>> {
        let pitch = pitch_from_any(pitchRef)?;
        let key = self.current(py);
        let derived = match self.abstract_scale_type(py) {
            Some(scale_type) => key
                .derive_by_degree_of(scale_type, degree, &pitch)
                .map_err(key_error)?,
            None => key.derive_by_degree(degree, &pitch).map_err(key_error)?,
        };
        Key::object(py, derived)
    }

    #[pyo3(signature = (degree, *args, **kwargs))]
    fn pitchFromDegree(
        &self,
        py: Python<'_>,
        degree: usize,
        args: &Bound<'_, pyo3::types::PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Pitch> {
        let _ = (args, kwargs);
        // A degree past the octave is the same degree again, in the octave
        // the key stands in: music21 asks its network for the node at that
        // degree, and the nodes go round. Its own roman-numeral code counts
        // a thirteenth as degree seventeen and expects the third back.
        let wrapped = degree.checked_sub(1).map_or(degree, |below| below % 7 + 1);
        Ok(Pitch::wrap(
            self.current(py)
                .pitch_from_degree(wrapped)
                .map_err(key_error)?,
            false,
        ))
    }

    #[pyo3(signature = (value, *, inPlace = false))]
    fn transpose(
        slf: &Bound<'_, Self>,
        py: Python<'_>,
        value: &Bound<'_, PyAny>,
        #[pyo3(from_py_with = crate::truthy)] inPlace: bool,
    ) -> PyResult<Option<Py<PyAny>>> {
        let interval = interval_from_any(value)?;
        // music21 moves the signature and reads the key off it: the tonic,
        // edited or not, plays no part.
        let transposed = Key::written(slf).transpose(&interval).map_err(key_error)?;
        if inPlace {
            let sharps = transposed.sharps();
            let mut me = slf.borrow_mut();
            me.stored = transposed;
            me.tonic_object = None;
            me.as_super().signature = RsKeySignature::new(sharps);
            Ok(None)
        } else {
            Ok(Some(Key::object(py, transposed)?))
        }
    }

    fn __str__(&self, py: Python<'_>) -> String {
        let key = self.current(py);
        format!(
            "{} {}",
            music21_name(&key.tonic_pitch_name_with_case()),
            key.mode()
        )
    }
}

/// music21's `key.sharpsToPitch`: the tonic of the major key with this many
/// sharps (negative for flats), so `sharpsToPitch(-3)` is `E-`.
#[pyfunction]
#[pyo3(name = "sharpsToPitch", signature = (sharpCount))]
fn sharps_to_pitch_facade<'py>(py: Python<'py>, sharpCount: i32) -> PyResult<Bound<'py, PyAny>> {
    // A count is an `int`: music21 dropped reading `None` as C major in
    // 14acfa0f2, and a `None` here is a `TypeError`.
    let sharp_count = sharpCount;
    let cache = sharps_to_pitch_cache(py)?;
    if let Some(cached) = cache.get_item(sharp_count)? {
        return Ok(cached);
    }
    let pitch = Pitch::wrap(sharps_to_pitch(sharp_count).map_err(key_error)?, false)
        .into_pyobject(py)?
        .into_any();
    cache.set_item(sharp_count, &pitch)?;
    Ok(pitch)
}

/// The dictionary `sharpsToPitch` remembers its answers in, made once and
/// then kept on the facade module so that it is the same object music21's
/// `key._sharpsToPitchCache` names once the facade is installed.
fn sharps_to_pitch_cache<'py>(py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
    // Where music21 keeps it once these are installed, since that is the
    // dictionary its own doctest reads back; the facade module's otherwise.
    if let Ok(key) = crate::real_music21(py, "music21.key")
        && let Ok(cache) = key.getattr("_sharpsToPitchCache")
        && let Ok(cache) = cache.cast_into::<PyDict>()
    {
        return Ok(cache);
    }
    let facade = py
        .import("music21_rs_facade")
        .or_else(|_| py.import("music21_rs"))?;
    Ok(facade
        .getattr("_sharpsToPitchCache")?
        .cast_into::<PyDict>()?)
}

/// music21's `key.pitchToSharps`.
#[pyfunction]
#[pyo3(name = "pitchToSharps", signature = (value, mode = None))]
fn pitch_to_sharps_facade(
    value: &Bound<'_, PyAny>,
    mode: Option<&Bound<'_, PyAny>>,
) -> PyResult<i32> {
    let pitch = pitch_from_any(value)?;
    let mode = mode_of(mode)?;
    pitch_to_sharps(&pitch, mode.as_deref()).map_err(key_error)
}

/// music21's `key.convertKeyStringToMusic21KeyString`.
#[pyfunction]
#[pyo3(name = "convertKeyStringToMusic21KeyString")]
fn convert_key_string(textString: &str) -> String {
    convert_key_string_to_music21_key_string(textString)
}

/// Adds the key facades to the module.
pub(crate) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let py = m.py();
    m.add_class::<KeySignature>()?;
    m.add_class::<Key>()?;
    m.add_function(wrap_pyfunction!(sharps_to_pitch_facade, m)?)?;
    m.add("_sharpsToPitchCache", PyDict::new(py))?;
    m.add_function(wrap_pyfunction!(pitch_to_sharps_facade, m)?)?;
    m.add_function(wrap_pyfunction!(convert_key_string, m)?)?;
    Ok(())
}
