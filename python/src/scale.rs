//! music21's `scale` module over `music21-rs`: the concrete scales, with
//! music21's names, properties and `repr`.
//!
//! music21 splits a scale in two — an `AbstractScale`, which is the pattern
//! of steps, and a `ConcreteScale`, which is that pattern standing on a
//! tonic. The crate's [`music21::scale::Scale`] is the second, and its
//! `ScaleType` is the first; the twenty concrete classes music21 names are
//! built here from that one pair rather than written out twenty times.

#![allow(non_snake_case)]

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

use crate::Walkable;
use crate::spelling::music21_name;
use pyo3::types::{PyDict, PyTuple, PyType};

use music21::scale::intervalnetwork::{IntervalNetwork as RsNetwork, Octaves as NetworkOctaves};
use music21::scale::{
    DegreeComparison as RsDegreeComparison, Scale as RsScale, ScaleType as RsScaleType,
    Simplification as RsSimplification, SolfegVariant as RsSolfegVariant,
};
use music21::{Interval as RsInterval, Pitch as RsPitch, StepScale as RsStepScale};

use crate::interval::interval_from_any;
use crate::pitch::{Pitch, pitch_from_any};
use crate::scalewrite::{Kind, show_scale, write_scale};

/// The names the `scale` facade replaces in `music21.scale`.
///
/// The twenty concrete classes are named here rather than derived from
/// `ScaleType::ALL` because this has to be a constant, and a test below
/// keeps the two lists in step.
///
/// music21's subclasses of `AbstractScale`, `AbstractDiatonicScale` and the
/// rest, are `abstractscale`'s and are provided, not installed: music21's
/// own build their networks through its own `intervalNetwork`.
pub const NAMES: &[&str] = &[
    "Scale",
    "AbstractScale",
    "ConcreteScale",
    "DiatonicScale",
    "ScaleException",
    "MajorScale",
    "MinorScale",
    "DorianScale",
    "PhrygianScale",
    "LydianScale",
    "MixolydianScale",
    "LocrianScale",
    "HypodorianScale",
    "HypophrygianScale",
    "HypolydianScale",
    "HypomixolydianScale",
    "HypolocrianScale",
    "HypoaeolianScale",
    "HarmonicMinorScale",
    "MelodicMinorScale",
    "ChromaticScale",
    "WholeToneScale",
    "OctatonicScale",
    "RagAsawari",
    "RagMarwa",
    "OctaveRepeatingScale",
    "CyclicalScale",
    "SieveScale",
    "ScalaScale",
    // The helpers music21's own abstract scales call, which its tests and
    // docstrings call too; they are `abstractscale`'s.
    "_closeOnTonic",
    "_toIntervals",
    "_intervalListOrMode",
];

pyo3::create_exception!(music21_rs_facade, ScaleException, crate::Music21Exception);
// music21 raises this one from the interval network underneath a scale, and
// names it after that module rather than after `scale` itself.
pyo3::create_exception!(
    music21_rs_facade,
    IntervalNetworkException,
    crate::Music21Exception
);

error_into!(scale_error, ScaleException);

/// music21's `scale.Scale`: the root of the hierarchy, which says only that
/// something is a scale and whether it stands on a tonic.
#[pyclass(
    name = "Scale",
    module = "music21.scale",
    extends = crate::base::Music21Object,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct Scale;

#[pymethods]
impl Scale {
    /// Refuses a member nothing here defines, as Python refuses it.
    fn __getattr__(slf: &Bound<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        crate::stream::no_site(slf.as_any(), name)
    }

    #[new]
    #[pyo3(signature = (*_arguments, **_keywords))]
    fn new(
        _arguments: &Bound<'_, PyTuple>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyClassInitializer<Self> {
        crate::base::built(Self)
    }

    /// music21's `isConcrete`: whether the scale stands on a tonic. A bare
    /// `Scale` does not.
    #[getter]
    fn isConcrete(&self) -> bool {
        false
    }

    #[getter]
    fn name(&self) -> &'static str {
        "Scale"
    }

    /// music21's `type`: what kind of scale this is. A bare `Scale` is only
    /// a scale.
    #[getter]
    fn r#type(&self) -> &'static str {
        "Scale"
    }

    /// music21's `extractPitchList`: the pitches out of anything that has
    /// them — a scale, a chord or a stream, or a list of pitches, names or
    /// notes.
    ///
    /// Duplicates go by default, judged on whichever attribute is named, and
    /// what survives is given octave 4 if it had none. Keeping the list as
    /// given is what `removeDuplicates=False` is for, and that skips the
    /// octave too, exactly as upstream.
    #[staticmethod]
    #[pyo3(signature = (other, comparisonAttribute = "nameWithOctave", removeDuplicates = true))]
    fn extractPitchList(
        other: &Bound<'_, PyAny>,
        comparisonAttribute: &str,
        #[pyo3(from_py_with = crate::truthy)] removeDuplicates: bool,
    ) -> PyResult<Vec<Pitch>> {
        let read = pitch_list(other)?;
        if !removeDuplicates {
            return Ok(wrap_pitches(read));
        }
        let mut pitches = Vec::new();
        let mut seen: Vec<String> = Vec::new();
        for pitch in read {
            let key = match comparisonAttribute {
                "name" => pitch.name(),
                // A pitch's step is the letter its name starts with.
                "step" => pitch.name().chars().take(1).collect(),
                "pitchClass" => pitch.pitch_class().number().to_string(),
                // music21's own spelling, so that `B-1` meets `B-1`.
                _ => music21_name(&pitch.name_with_octave()),
            };
            if seen.contains(&key) {
                continue;
            }
            seen.push(key);
            pitches.push(pitch);
        }
        // What survives is heard in octave 4 if it had no octave of its own.
        for pitch in &mut pitches {
            if pitch.octave().is_none() {
                pitch.set_octave(Some(4));
            }
        }
        Ok(wrap_pitches(pitches))
    }
}

/// music21's `scale.AbstractScale`: a pattern of steps with no tonic, such
/// as "major" or "dorian". A `ConcreteScale` hands its pattern out as
/// `abstract`.
#[pyclass(
    name = "AbstractScale",
    module = "music21.scale",
    extends = Scale,
    subclass,
    skip_from_py_object
)]
pub struct AbstractScale {
    scale_type: Option<RsScaleType>,
    /// Whether the pattern comes back to where it began an octave up. A
    /// collection given by its notes may take two octaves to do that, and
    /// music21 says so.
    octave_duplicating: bool,
    /// How many degrees a pattern with no name has before it repeats: a
    /// cycle a caller gave, or a collection given by its notes. A named
    /// pattern answers from its type.
    unnamed_degrees: usize,
    /// The steps of a pattern with no name, and how it spells what it
    /// realizes, which is what its network is built from.
    unnamed_steps: Vec<RsInterval>,
    unnamed_simplification: Option<&'static str>,
    /// A mode given as a number, as music21's `AbstractOctatonicScale`
    /// keeps the `1` or `2` it was built with.
    numbered_mode: Option<i64>,
    /// The network one of music21's subclasses builds in its constructor,
    /// which `_net` hands out and every realization walks.
    network: Option<Py<PyAny>>,
    /// The degree the tonic stands on: music21's `tonicDegree`.
    #[pyo3(get, set)]
    tonicDegree: i64,
    /// Whether the network takes one way at every branch: music21's
    /// `deterministic`, read by nothing here.
    #[pyo3(get, set)]
    deterministic: bool,
}

impl AbstractScale {
    fn object(
        py: Python<'_>,
        scale_type: Option<RsScaleType>,
        octave_duplicating: bool,
        unnamed: Option<&RsScale>,
        numbered_mode: Option<i64>,
    ) -> PyResult<Py<PyAny>> {
        Ok(Py::new(
            py,
            crate::base::built(Scale).add_subclass(Self {
                scale_type,
                numbered_mode,
                octave_duplicating,
                unnamed_degrees: unnamed.map_or(0, RsScale::degree_count),
                unnamed_steps: unnamed
                    .and_then(RsScale::custom_steps)
                    .map(<[RsInterval]>::to_vec)
                    .unwrap_or_default(),
                unnamed_simplification: unnamed
                    .and_then(|scale| scale.simplification().music21_name()),
                network: None,
                tonicDegree: 1,
                deterministic: true,
            }),
        )?
        .into_any())
    }

    /// The pattern stood on C4: the concrete scale whose steps are this
    /// pattern's, as a Scala file lists them. `None` for a pattern with no
    /// steps at all.
    fn on_middle_c<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyAny>>> {
        if let Some(scale_type) = self.scale_type {
            let tonic = RsPitch::from_name("C4").map_err(scale_error)?;
            let scale = ConcreteScale::object(py, RsScale::new(scale_type, tonic))?;
            return Ok(Some(scale.into_bound(py)));
        }

        // A pattern of steps a caller gave, stood on the way the scales
        // built from steps stand on theirs.
        if self.unnamed_steps.is_empty() {
            return Ok(None);
        }
        let steps: Vec<crate::interval::Interval> = self
            .unnamed_steps
            .iter()
            .cloned()
            .map(crate::interval::Interval::wrap)
            .collect();
        let scale = py.get_type::<ConcreteScale>().call1(("C4",))?;
        scale.call_method1(
            "_standOnSteps",
            (steps, self.octave_duplicating, self.unnamed_simplification),
        )?;
        Ok(Some(scale))
    }

    /// An abstract scale standing on a network one of music21's subclasses
    /// built: `scale_type` where the crate has the pattern by name, so a
    /// concrete scale given it walks the crate's own.
    pub(crate) fn standing(
        py: Python<'_>,
        network: RsNetwork,
        scale_type: Option<RsScaleType>,
    ) -> PyResult<Self> {
        let mut made = Self {
            scale_type: None,
            octave_duplicating: true,
            unnamed_degrees: 0,
            unnamed_steps: Vec::new(),
            unnamed_simplification: None,
            numbered_mode: None,
            network: None,
            tonicDegree: 1,
            deterministic: true,
        };
        made.stand(py, network, scale_type)?;
        Ok(made)
    }

    /// The initializer a subclass extends.
    pub(crate) fn initializer(self) -> PyClassInitializer<Self> {
        crate::base::built(Scale).add_subclass(self)
    }

    /// Stands this on a network built afresh: music21's `buildNetwork`.
    pub(crate) fn stand(
        &mut self,
        py: Python<'_>,
        network: RsNetwork,
        scale_type: Option<RsScaleType>,
    ) -> PyResult<()> {
        self.octave_duplicating = network.octaves == NetworkOctaves::Duplicating;
        self.deterministic =
            network.pathways == music21::scale::intervalnetwork::Pathways::Deterministic;
        self.scale_type = scale_type;
        self.network = Some(crate::intervalnetwork::IntervalNetwork::object(
            py, network,
        )?);
        Ok(())
    }

    /// The degree the tonic stands on.
    pub(crate) fn set_tonic_degree(&mut self, degree: i64) {
        self.tonicDegree = degree;
    }

    /// The mode a subclass was built in, where it was given as a number.
    pub(crate) fn set_numbered_mode(&mut self, mode: Option<i64>) {
        self.numbered_mode = mode;
    }

    /// `_net`, or music21's complaint that there is none.
    fn net<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyAny>> {
        slf.getattr("_net").map_err(|_| {
            ScaleException::new_err("no IntervalNetwork is defined by this \"scale\".")
        })
    }

    /// A method of `_net` called with these arguments, keywords left
    /// unsaid where they are `None`, as music21's own defaults then apply.
    fn on_net<'py>(
        slf: &Bound<'py, Self>,
        method: &str,
        arguments: impl pyo3::call::PyCallArgs<'py>,
        keywords: &[(&str, Option<&Bound<'py, PyAny>>)],
    ) -> PyResult<Bound<'py, PyAny>> {
        let given = PyDict::new(slf.py());
        for (name, value) in keywords {
            if let Some(value) = value.filter(|value| !value.is_none()) {
                given.set_item(name, value)?;
            }
        }
        Self::net(slf)?.call_method(method, arguments, Some(&given))
    }

    /// The pattern named by an abstract scale of any kind — one of these, or
    /// music21's own, which says which it is in its class name.
    pub(crate) fn scale_type_of(value: &Bound<'_, PyAny>) -> Option<RsScaleType> {
        if let Ok(ours) = value.extract::<PyRef<'_, Self>>() {
            return ours.scale_type;
        }
        if let Ok(name) = value.extract::<String>() {
            return named_scale_type(&name);
        }
        // music21 names the mode separately from the class for the diatonic
        // ones: `AbstractDiatonicScale('major')`.
        if let Ok(mode) = value.getattr("mode")
            && let Ok(mode) = mode.extract::<String>()
            && let Some(scale_type) = named_scale_type(&mode)
        {
            return Some(scale_type);
        }
        let name = value.get_type().name().ok()?.extract::<String>().ok()?;
        // music21's octatonic pattern in its first mode starts with a half
        // step, which no pattern here does; its own network answers for it.
        if name == "AbstractOctatonicScale" && is_half_whole(value.getattr("mode").ok().as_ref()) {
            return None;
        }
        named_scale_type(&name)
    }
}

#[pymethods]
impl AbstractScale {
    /// What it holds, shown to Python's collector.
    fn __traverse__(
        &self,
        visit: pyo3::pyclass::PyVisit<'_>,
    ) -> Result<(), pyo3::pyclass::PyTraverseError> {
        visit.call(&self.network)
    }

    fn __clear__(&mut self) {
        self.network = None;
    }
    #[new]
    #[pyo3(signature = (mode = None, *_arguments, **_keywords))]
    fn new(
        mode: Option<&Bound<'_, PyAny>>,
        _arguments: &Bound<'_, PyTuple>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        let scale_type = mode
            .filter(|value| !value.is_none())
            .and_then(|value| Self::scale_type_of(value));
        Ok(crate::base::built(Scale).add_subclass(Self {
            scale_type,
            numbered_mode: mode.and_then(|value| value.extract::<i64>().ok()),
            // A pattern named by mode alone repeats at the octave.
            octave_duplicating: true,
            unnamed_degrees: 0,
            unnamed_steps: Vec::new(),
            unnamed_simplification: None,
            network: None,
            tonicDegree: 1,
            deterministic: true,
        }))
    }

    /// music21's `buildNetwork`: sets the pattern this abstract scale stands
    /// for from a mode name. With no mode it leaves the pattern unchanged.
    #[pyo3(signature = (mode = None))]
    fn buildNetwork(&mut self, mode: Option<&Bound<'_, PyAny>>) {
        if let Some(mode) = mode.filter(|mode| !mode.is_none())
            && let Some(scale_type) = Self::scale_type_of(mode)
        {
            self.scale_type = Some(scale_type);
        }
    }

    /// music21's `buildNetworkFromPitches`: sets the pattern to the steps
    /// between `pitchList`'s notes, closed back onto the first where the
    /// last does not already carry its name. The notes may be pitches, notes
    /// or names, and those given with no octave are given one so that the
    /// collection rises, in place.
    fn buildNetworkFromPitches(
        slf: &Bound<'_, Self>,
        pitchList: &Bound<'_, PyAny>,
    ) -> PyResult<()> {
        let py = slf.py();
        let music21_note = crate::real_music21(py, "music21.note")
            .and_then(|module| module.getattr("Note"))
            .ok();
        let real = pyo3::types::PyList::empty(py);
        for item in pitchList.walk()? {
            let item = item?;
            if let Ok(name) = item.extract::<String>() {
                let pitch = RsPitch::from_name(name).map_err(crate::pitch::pitch_error)?;
                real.append(crate::installed_new(
                    py,
                    "music21.pitch",
                    "Pitch",
                    Pitch::wrap(pitch, false),
                )?)?;
            } else if item.extract::<PyRef<'_, crate::note::Note>>().is_ok()
                || music21_note
                    .as_ref()
                    .is_some_and(|class| item.is_instance(class).unwrap_or(false))
            {
                real.append(item.getattr("pitch")?)?;
            } else {
                real.append(item)?;
            }
        }
        Self::fixDefaultOctaveForPitchList(real.as_any())?;
        if real.is_empty() {
            return Err(ScaleException::new_err(format!(
                "Cannot build a network from this pitch list: {}",
                real.repr()?
            )));
        }
        let scale = RsScale::from_pitches(&pitch_list(real.as_any())?).map_err(scale_error)?;
        let mut me = slf.borrow_mut();
        me.scale_type = None;
        me.octave_duplicating = scale.octave_duplicating();
        me.unnamed_degrees = scale.degree_count();
        me.unnamed_steps = scale
            .custom_steps()
            .map(<[RsInterval]>::to_vec)
            .unwrap_or_default();
        me.unnamed_simplification = scale.simplification().music21_name();
        Ok(())
    }

    /// music21's `fixDefaultOctaveForPitchList`: gives each pitch in
    /// `pitchList` written with no octave the lowest one that keeps the
    /// collection rising, in place, and hands the same list back.
    #[staticmethod]
    fn fixDefaultOctaveForPitchList<'py>(
        pitchList: &Bound<'py, PyAny>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let objects = pitchList.walk()?.collect::<PyResult<Vec<_>>>()?;
        let values = objects
            .iter()
            .map(pitch_from_any)
            .collect::<PyResult<Vec<_>>>()?;
        let risen = music21::scale::fix_default_octave_for_pitch_list(&values);
        for (object, (given, filled)) in objects.iter().zip(values.iter().zip(&risen)) {
            if given.octave().is_none()
                && let Some(octave) = filled.octave()
            {
                object.setattr("octave", octave)?;
            }
        }
        Ok(pitchList.clone())
    }

    /// music21's `getDegreeMaxUnique`: how many degrees the pattern has
    /// before it repeats.
    fn getDegreeMaxUnique(&self, py: Python<'_>) -> PyResult<usize> {
        if let Some(network) = &self.network {
            return network.bind(py).getattr("degreeMaxUnique")?.extract();
        }
        Ok(self
            .scale_type
            .map_or(self.unnamed_degrees, RsScaleType::degree_count))
    }

    /// music21's `getRealization`: the pattern realized from `pitchObj`,
    /// standing on `stepOfPitch`, over a range.
    #[pyo3(signature = (pitchObj, stepOfPitch, minPitch = None, maxPitch = None, direction = None, reverse = None))]
    fn getRealization<'py>(
        slf: &Bound<'py, Self>,
        pitchObj: &Bound<'py, PyAny>,
        stepOfPitch: &Bound<'py, PyAny>,
        minPitch: Option<&Bound<'py, PyAny>>,
        maxPitch: Option<&Bound<'py, PyAny>>,
        direction: Option<&Bound<'py, PyAny>>,
        reverse: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let keywords = [
            ("minPitch", minPitch),
            ("maxPitch", maxPitch),
            ("direction", direction),
            ("reverse", reverse),
        ];
        Self::on_net(slf, "realizePitch", (pitchObj, stepOfPitch), &keywords)
    }

    /// music21's `getIntervals`: the steps of a realization.
    #[pyo3(signature = (stepOfPitch = None, minPitch = None, maxPitch = None, direction = None, reverse = None))]
    fn getIntervals<'py>(
        slf: &Bound<'py, Self>,
        stepOfPitch: Option<&Bound<'py, PyAny>>,
        minPitch: Option<&Bound<'py, PyAny>>,
        maxPitch: Option<&Bound<'py, PyAny>>,
        direction: Option<&Bound<'py, PyAny>>,
        reverse: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let keywords = [
            ("nodeId", stepOfPitch),
            ("minPitch", minPitch),
            ("maxPitch", maxPitch),
            ("direction", direction),
            ("reverse", reverse),
        ];
        Self::on_net(slf, "realizeIntervals", (), &keywords)
    }

    /// music21's `getPitchFromNodeDegree`: the pitch of a degree, on a
    /// realization from `pitchReference` standing on `nodeName`.
    #[pyo3(signature = (pitchReference, nodeName, nodeDegreeTarget, direction = None, minPitch = None, maxPitch = None, equateTermini = None))]
    #[allow(clippy::too_many_arguments)]
    fn getPitchFromNodeDegree<'py>(
        slf: &Bound<'py, Self>,
        pitchReference: &Bound<'py, PyAny>,
        nodeName: &Bound<'py, PyAny>,
        nodeDegreeTarget: &Bound<'py, PyAny>,
        direction: Option<&Bound<'py, PyAny>>,
        minPitch: Option<&Bound<'py, PyAny>>,
        maxPitch: Option<&Bound<'py, PyAny>>,
        equateTermini: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let keywords = [
            ("direction", direction),
            ("minPitch", minPitch),
            ("maxPitch", maxPitch),
            ("equateTermini", equateTermini),
        ];
        Self::on_net(
            slf,
            "getPitchFromNodeDegree",
            (pitchReference, nodeName, nodeDegreeTarget),
            &keywords,
        )
    }

    /// music21's `realizePitchByDegree`: every pitch of the degrees given
    /// over a range.
    #[pyo3(signature = (pitchReference, nodeId, nodeDegreeTargets, direction = None, minPitch = None, maxPitch = None))]
    fn realizePitchByDegree<'py>(
        slf: &Bound<'py, Self>,
        pitchReference: &Bound<'py, PyAny>,
        nodeId: &Bound<'py, PyAny>,
        nodeDegreeTargets: &Bound<'py, PyAny>,
        direction: Option<&Bound<'py, PyAny>>,
        minPitch: Option<&Bound<'py, PyAny>>,
        maxPitch: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let keywords = [
            ("direction", direction),
            ("minPitch", minPitch),
            ("maxPitch", maxPitch),
        ];
        Self::on_net(
            slf,
            "realizePitchByDegree",
            (pitchReference, nodeId, nodeDegreeTargets),
            &keywords,
        )
    }

    /// music21's `getRelativeNodeDegree`: the degree `pitchTarget` stands
    /// on, or `None`.
    #[pyo3(signature = (pitchReference, nodeName, pitchTarget, comparisonAttribute = None, direction = None, *, randomGenerator = None))]
    fn getRelativeNodeDegree<'py>(
        slf: &Bound<'py, Self>,
        pitchReference: &Bound<'py, PyAny>,
        nodeName: &Bound<'py, PyAny>,
        pitchTarget: &Bound<'py, PyAny>,
        comparisonAttribute: Option<&Bound<'py, PyAny>>,
        direction: Option<&Bound<'py, PyAny>>,
        randomGenerator: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        // music21's own default here is the pitch class, not the network's.
        let compared = match comparisonAttribute {
            Some(given) => given.clone(),
            None => pyo3::types::PyString::new(slf.py(), "pitchClass").into_any(),
        };
        let keywords = [
            ("comparisonAttribute", Some(&compared)),
            ("direction", direction),
            ("randomGenerator", randomGenerator),
        ];
        Self::on_net(
            slf,
            "getRelativeNodeDegree",
            (pitchReference, nodeName, pitchTarget),
            &keywords,
        )
    }

    /// music21's `nextPitch`: the pitch `stepSize` steps on from
    /// `pitchOrigin`, on a realization from `pitchReference`.
    #[pyo3(signature = (pitchReference, nodeName, pitchOrigin, direction = None, stepSize = None, getNeighbor = None, *, randomGenerator = None))]
    #[allow(clippy::too_many_arguments)]
    fn nextPitch<'py>(
        slf: &Bound<'py, Self>,
        pitchReference: &Bound<'py, PyAny>,
        nodeName: &Bound<'py, PyAny>,
        pitchOrigin: &Bound<'py, PyAny>,
        direction: Option<&Bound<'py, PyAny>>,
        stepSize: Option<&Bound<'py, PyAny>>,
        getNeighbor: Option<&Bound<'py, PyAny>>,
        randomGenerator: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let keywords = [
            ("direction", direction),
            ("stepSize", stepSize),
            ("getNeighbor", getNeighbor),
            ("randomGenerator", randomGenerator),
        ];
        Self::on_net(
            slf,
            "nextPitch",
            (pitchReference, nodeName, pitchOrigin),
            &keywords,
        )
    }

    /// music21's `getNewTonicPitch`: the pitch of the first degree.
    #[pyo3(signature = (pitchReference, nodeName, direction = None, minPitch = None, maxPitch = None))]
    fn getNewTonicPitch<'py>(
        slf: &Bound<'py, Self>,
        pitchReference: &Bound<'py, PyAny>,
        nodeName: &Bound<'py, PyAny>,
        direction: Option<&Bound<'py, PyAny>>,
        minPitch: Option<&Bound<'py, PyAny>>,
        maxPitch: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let keywords = [
            ("direction", direction),
            ("minPitch", minPitch),
            ("maxPitch", maxPitch),
        ];
        Self::on_net(
            slf,
            "getPitchFromNodeDegree",
            (pitchReference, nodeName, 1),
            &keywords,
        )
    }

    /// music21's `octaveDuplicating`: whether the pattern repeats at the
    /// octave.
    #[getter]
    fn octaveDuplicating(&self) -> bool {
        self.octave_duplicating
    }

    /// music21's `_net`: the interval network the pattern is realized
    /// through, built from the steps. A pattern with neither a name nor
    /// steps has none.
    #[getter]
    fn _net(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        if let Some(network) = &self.network {
            return Ok(network.clone_ref(py));
        }
        let network = match self.scale_type {
            Some(scale_type) => scale_type.network().map_err(scale_error)?,
            None if self.unnamed_steps.is_empty() => {
                return Err(pyo3::exceptions::PyAttributeError::new_err(
                    "'music21.scale.AbstractScale' object has no attribute '_net'",
                ));
            }
            // The network music21's `AbstractCyclicalScale` and
            // `AbstractOctaveRepeatingScale` build: the steps in order, and
            // the spelling they are told.
            None => {
                let mut network = RsNetwork::default();
                network.fill_bidirected(&self.unnamed_steps);
                network.simplification =
                    RsSimplification::from_music21_name(self.unnamed_simplification)
                        .unwrap_or(RsSimplification::MaxAccidental);
                network
            }
        };
        let mut network = network;
        network.octaves = if self.octave_duplicating {
            NetworkOctaves::Duplicating
        } else {
            NetworkOctaves::Distinct
        };
        crate::intervalnetwork::IntervalNetwork::object(py, network)
    }

    #[getter]
    fn r#type(&self) -> String {
        match self.scale_type {
            Some(scale_type) => format!("Abstract {}", scale_type.music21_descriptive_name()),
            None => "Abstract".to_string(),
        }
    }

    /// music21's `name`, which is the `type` a subclass gives.
    #[getter]
    fn name<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyAny>> {
        slf.getattr("type")
    }

    /// music21's `mode`: a diatonic pattern's mode name, the number an
    /// octatonic one was built with, and `None` for the rest (a0358751c).
    #[getter]
    fn mode(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        if let Some(number) = self.numbered_mode {
            return Ok(number.into_pyobject(py)?.into_any().unbind());
        }
        match self.scale_type.filter(|kind| is_diatonic_mode(*kind)) {
            Some(kind) => Ok(kind
                .music21_descriptive_name()
                .into_pyobject(py)?
                .into_any()
                .unbind()),
            None => Ok(py.None()),
        }
    }

    /// The same pattern: music21 compares the class, `tonicDegree`,
    /// `octaveDuplicating` and the network, which for a pattern with no
    /// network of its own is its name.
    fn __eq__(slf: &Bound<'_, Self>, other: &Bound<'_, PyAny>) -> PyResult<bool> {
        let Ok(theirs) = other.extract::<PyRef<'_, Self>>() else {
            return Ok(Self::scale_type_of(other) == slf.borrow().scale_type);
        };
        let me = slf.borrow();
        if me.network.is_none() && theirs.network.is_none() {
            return Ok(theirs.scale_type == me.scale_type);
        }
        if !other.get_type().is(slf.get_type())
            || me.tonicDegree != theirs.tonicDegree
            || me.octave_duplicating != theirs.octave_duplicating
        {
            return Ok(false);
        }
        drop((me, theirs));
        slf.getattr("_net")?.eq(other.getattr("_net")?)
    }

    /// music21's `write`: the pattern written in `fmt` to `fp`, or to a
    /// temporary file, and the path written. Having no tonic it has no
    /// pitches for MusicXML; `'scala'` lists its steps in `direction`.
    #[pyo3(signature = (fmt = None, fp = None, direction = None, **keywords))]
    fn write(
        slf: &Bound<'_, Self>,
        fmt: Option<&str>,
        fp: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        let scale = slf.borrow().on_middle_c(slf.py())?;
        let scale = scale.as_ref();
        write_scale(
            slf.as_any(),
            scale,
            Kind::Abstract,
            fmt,
            fp,
            direction,
            keywords,
        )
    }

    /// music21's `show`: `'text'` prints the pattern's `repr` and
    /// `'textline'` answers it. A format opened in another program is
    /// refused.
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

    /// music21 restores hashing on identity where it defines equality, so
    /// that a set or a dictionary can hold one of these however it compares.
    fn __hash__(slf: &Bound<'_, Self>) -> isize {
        crate::base::identity(slf.as_any())
    }
}

/// The scale type music21 calls by this name, whether it is written as a
/// class name (`MajorScale`, `AbstractHarmonicMinorScale`) or as a mode
/// (`major`, `harmonic minor`).
fn named_scale_type(name: &str) -> Option<RsScaleType> {
    // A diatonic mode is named as music21's `AbstractDiatonicScale` takes
    // it, in any case: `dorian`, `ionian`, `aeolian`.
    let lower = name.to_lowercase();
    match lower.as_str() {
        "ionian" => return Some(RsScaleType::Major),
        "aeolian" => return Some(RsScaleType::Minor),
        _ => {}
    }
    // A mode is one word; a class name (`MajorScale`) has a capital inside.
    if !name.chars().skip(1).any(char::is_uppercase)
        && let Some(first) = lower.chars().next()
        && let Some(found) = RsScaleType::from_music21_name(&format!(
            "{}{}Scale",
            first.to_ascii_uppercase(),
            &lower[first.len_utf8()..]
        ))
    {
        return Some(found);
    }
    let bare = name.strip_prefix("Abstract").unwrap_or(name);
    RsScaleType::from_music21_name(bare)
        .or_else(|| RsScaleType::from_music21_name(&format!("{bare}Scale")))
        .or_else(|| {
            RsScaleType::ALL.into_iter().find(|scale_type| {
                scale_type
                    .music21_descriptive_name()
                    .eq_ignore_ascii_case(bare)
            })
        })
}

/// Gives a pitch object the microtone of a crate pitch, which its name does
/// not carry. A pitch with none is left with none.
fn write_cents(written: &Bound<'_, PyAny>, tuned: &RsPitch) -> PyResult<()> {
    if let Some(microtone) = tuned.microtone()
        && microtone.cents() != 0.0
    {
        written.setattr("microtone", microtone.cents())?;
    }
    Ok(())
}

/// The note a scale stands on.
///
/// music21 takes a pitch, a note or the name of one, and refuses anything
/// else by name — a number is not a pitch, however much it looks like a MIDI
/// value.
fn tonic_pitch(value: &Bound<'_, PyAny>) -> PyResult<RsPitch> {
    if value.extract::<f64>().is_ok() && value.extract::<String>().is_err() {
        let kind = value.get_type();
        return Err(PyValueError::new_err(format!(
            "Tonic must be a Pitch, Note, or str, not {kind}"
        )));
    }
    pitch_from_any(value)
}

/// The `Pitch` object music21 keeps as a scale's tonic when given one: the
/// pitch itself, or a note's own pitch for a note.
fn held_tonic(value: &Bound<'_, PyAny>) -> Option<Py<Pitch>> {
    if let Ok(pitch) = value.extract::<Py<Pitch>>() {
        return Some(pitch);
    }
    if value.extract::<PyRef<'_, crate::note::Note>>().is_err() {
        return None;
    }
    value.getattr("pitch").ok()?.extract::<Py<Pitch>>().ok()
}

/// music21's `scale.ConcreteScale`: a pattern of steps standing on a tonic.
///
/// The named scales (`MajorScale`, `DorianScale`, `OctatonicScale`, ...) are
/// subclasses of this with the pattern fixed.
#[pyclass(
    name = "ConcreteScale",
    module = "music21.scale",
    extends = Scale,
    subclass,
    skip_from_py_object
)]
pub struct ConcreteScale {
    pub(crate) inner: RsScale,
    /// What music21 calls a scale of this shape when it has no pattern of
    /// its own: `Concrete` for a bare `ConcreteScale`, `diatonic` for a bare
    /// `DiatonicScale`.
    family: String,
    /// Whether the class this was built as fixes the pattern of steps.
    ///
    /// A bare `ConcreteScale` does not, which is why music21 calls its type
    /// `Concrete` while a `HarmonicMinorScale` with no tonic still knows it
    /// is a harmonic minor.
    named_pattern: bool,
    /// A name a caller wrote over the one the pattern gives.
    ///
    /// music21's `type` is a plain attribute, and `key.Key` writes its mode
    /// into it, so a caller may too.
    named_type: Option<String>,
    /// Whether a tonic was ever given.
    ///
    /// music21's `ConcreteScale` can be built without one, and then it is
    /// not concrete at all: it is a pattern of steps waiting for a note to
    /// stand on, which is what `isConcrete` and the `Abstract …` name say.
    /// Anything that needs an actual pitch raises until it has one.
    has_tonic: bool,
    /// The `Pitch` object the scale stands on, once something has asked for
    /// it or handed one over. music21 keeps what it was given and hands the
    /// same object back.
    tonic_object: Option<Py<Pitch>>,
    /// A pattern of music21's own that this crate has no counterpart for.
    ///
    /// music21's `SieveScale` and `ScalaScale` build their own interval
    /// networks and assign them here, and a scale standing on one of those
    /// is realized by asking it rather than by walking a pattern the crate
    /// knows. Nothing here reads such a network; it is handed straight back
    /// to the code that made it.
    abstract_scale: Option<Py<PyAny>>,
    /// The mode an `OctatonicScale` was built in, `1` or `2`, which its
    /// abstract scale reports as music21's does; `None` where none was said.
    octatonic_mode: Option<i64>,
}

impl ConcreteScale {
    pub(crate) fn of(scale_type: RsScaleType, tonic: RsPitch) -> Self {
        Self {
            inner: RsScale::new(scale_type, tonic),
            family: "Concrete".to_string(),
            named_pattern: true,
            named_type: None,
            has_tonic: true,
            tonic_object: None,
            abstract_scale: None,
            octatonic_mode: None,
        }
    }

    /// What `__new__` builds, for a subclass written in Rust.
    pub(crate) fn initializer(
        tonic: Option<&Bound<'_, PyAny>>,
        arguments: &Bound<'_, PyTuple>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        Self::new(tonic, arguments, keywords)
    }

    /// What `__init__` settles, for a subclass written in Rust.
    pub(crate) fn settle(slf: &Bound<'_, Self>, tonic: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        Self::__init__(slf, tonic, None)
    }

    /// Stands the scale on an abstract scale of music21's kind, realized
    /// through its network, under the name `kind`.
    pub(crate) fn stand_on(slf: &Bound<'_, Self>, pattern: &Bound<'_, PyAny>, kind: &str) {
        let mut me = slf.borrow_mut();
        me.abstract_scale = Some(pattern.clone().unbind());
        me.named_type = Some(kind.to_string());
        me.named_pattern = false;
    }

    /// music21's `nextPitch` through an abstract scale's network: a whole
    /// number as the direction is a count of steps up or down, and a pitch
    /// off the scale is first moved onto it against the way the step goes.
    #[allow(clippy::too_many_arguments)]
    fn foreign_next(
        &self,
        py: Python<'_>,
        pattern: &Bound<'_, PyAny>,
        origin: &Bound<'_, PyAny>,
        direction: Option<&Bound<'_, PyAny>>,
        stepSize: usize,
        getNeighbor: Option<&Bound<'_, PyAny>>,
        randomGenerator: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<Option<Pitch>> {
        use music21::scale::intervalnetwork::Direction as RsDirection;

        let counted = direction.and_then(|given| given.extract::<i64>().ok());
        if counted == Some(0) {
            return Err(ScaleException::new_err("direction cannot be zero"));
        }
        let descending = is_descending(direction);
        let way = if descending {
            RsDirection::Descending
        } else {
            RsDirection::Ascending
        };
        let scalar = counted.map_or(1, i64::unsigned_abs) as usize;
        let way_object = match counted {
            Some(_) => crate::intervalnetwork::direction_to_py(py, way)?,
            None => match direction.filter(|given| !given.is_none()) {
                Some(given) => given.clone(),
                None => crate::intervalnetwork::direction_to_py(py, way)?,
            },
        };
        // A plain yes comes onto the scale from the side the step leaves.
        let neighbor = match getNeighbor.filter(|given| !given.is_none()) {
            Some(given) if given.extract::<bool>().is_ok_and(|said| !said) => given.clone(),
            Some(given) if given.extract::<bool>().is_err() => given.clone(),
            _ => {
                let against = if descending {
                    RsDirection::Ascending
                } else {
                    RsDirection::Descending
                };
                crate::intervalnetwork::direction_to_py(py, against)?
            }
        };

        let tonic = Bound::new(py, Pitch::wrap(self.current().tonic().clone(), false))?;
        let keywords = PyDict::new(py);
        keywords.set_item("direction", way_object)?;
        keywords.set_item("stepSize", stepSize * scalar)?;
        keywords.set_item("getNeighbor", neighbor)?;
        if let Some(draw) = randomGenerator.filter(|given| !given.is_none()) {
            keywords.set_item("randomGenerator", draw)?;
        }
        let degree = pattern.getattr("tonicDegree")?;
        let found = pattern.call_method("nextPitch", (tonic, degree, origin), Some(&keywords))?;
        if found.is_none() {
            return Ok(None);
        }
        Ok(Some(found.extract::<PyRef<'_, Pitch>>()?.clone()))
    }

    /// The scale as it sounds in the direction asked for — a melodic minor
    /// lets its raised degrees fall coming down.
    fn heard(&self, direction: Option<&Bound<'_, PyAny>>) -> PyResult<RsScale> {
        let scale = self.realized()?;
        Ok(if is_descending(direction) {
            scale.descending()
        } else {
            scale
        })
    }

    /// The step from each degree to the next over an octave, the lines of
    /// the scale's Scala file.
    pub(crate) fn scala_steps(
        &self,
        direction: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<Vec<crate::interval::Interval>> {
        let pitches = self.heard(direction)?.pitches().map_err(scale_error)?;
        let mut steps = Vec::with_capacity(pitches.len().saturating_sub(1));
        for pair in pitches.windows(2) {
            steps.push(crate::interval::Interval::wrap(
                RsInterval::between_pitches(&pair[0], &pair[1]).map_err(scale_error)?,
            ));
        }
        Ok(steps)
    }

    /// music21's complaint about a collection that rises and falls back to
    /// where it began: a pattern that goes nowhere cannot be walked over a
    /// range, however many times it is walked.
    fn must_be_realizable(slf: &Bound<'_, Self>) -> PyResult<()> {
        if slf.borrow().inner.is_realizable() {
            return Ok(());
        }
        let said = "Cannot realize these pitches; is your scale well-formed?              (especially check if you're giving notes without octaves)";
        // music21's own class where music21 is there to be asked, since its
        // own code and its own tests catch that one by name.
        let py = slf.py();
        if let Ok(class) = crate::real_music21(py, "music21.scale.intervalNetwork")
            .and_then(|module| module.getattr("IntervalNetworkException"))
        {
            return Err(PyErr::from_value(class.call1((said,))?));
        }
        Err(IntervalNetworkException::new_err(said))
    }

    /// The scale realized by music21's own network, where the pattern is one
    /// of its own that this crate has no counterpart for.
    fn foreign_realization(
        &self,
        py: Python<'_>,
        minimum: Option<&Bound<'_, PyAny>>,
        maximum: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<Option<Vec<Pitch>>> {
        let Some(pattern) = &self.abstract_scale else {
            return Ok(None);
        };
        let pattern = pattern.bind(py);
        let tonic = Bound::new(py, Pitch::wrap(self.current().tonic().clone(), false))?;
        let degree = pattern.getattr("tonicDegree")?;
        // As pitch objects, which is what music21 hands its own network:
        // a range written as text is read into one first.
        let bound = |value: Option<&Bound<'_, PyAny>>| -> PyResult<Option<Py<Pitch>>> {
            value
                .filter(|value| !value.is_none())
                .map(|value| {
                    Ok(Bound::new(py, Pitch::wrap(pitch_from_any(value)?, false))?.unbind())
                })
                .transpose()
        };
        let keywords = PyDict::new(py);
        keywords.set_item("minPitch", bound(minimum)?)?;
        keywords.set_item("maxPitch", bound(maximum)?)?;
        if let Some(direction) = direction.filter(|value| !value.is_none()) {
            keywords.set_item("direction", direction)?;
        }
        // Coming down, music21 hands the realization back highest first.
        if is_descending(direction) {
            keywords.set_item("reverse", true)?;
        }
        let realized = pattern.call_method("getRealization", (tonic, degree), Some(&keywords))?;
        let mut pitches = Vec::new();
        for item in realized.walk()? {
            pitches.push(item?.extract::<PyRef<'_, Pitch>>()?.clone());
        }
        Ok(Some(pitches))
    }

    /// The scale as it stands: its value on the tonic object as that is
    /// now. music21's tonic is a plain attribute holding the `Pitch` it was
    /// given, so `sc.tonic.name = 'D'` moves every answer to D.
    ///
    /// `Python::attach` rather than a threaded-through token so that
    /// music21's methods keep their shapes; this is only ever reached from
    /// Python, so the interpreter is already there.
    pub(crate) fn current(&self) -> RsScale {
        let mut scale = self.inner.clone();
        let Some(object) = &self.tonic_object else {
            return scale;
        };
        let tonic = Python::attach(|py| object.borrow(py).inner.clone());
        if tonic != *scale.tonic() {
            scale.set_tonic(tonic);
        }
        scale
    }

    /// The scale as something that can actually be realized, or music21's
    /// complaint that it has no note to stand on.
    fn realized(&self) -> PyResult<RsScale> {
        if !self.has_tonic {
            return Err(IntervalNetworkException::new_err(
                "pitchReference cannot be None",
            ));
        }
        Ok(self.current())
    }

    /// The same, but a scale nobody gave a tonic to sounds from middle C.
    ///
    /// music21 asks a scale with no tonic for its notes and gets them, since
    /// the pattern is a pattern whatever it stands on; only the questions
    /// that name a degree refuse.
    fn realized_anywhere(&self) -> RsScale {
        self.current()
    }

    /// A Python object of the class music21 names this scale type, when one
    /// has been registered, and a plain `ConcreteScale` otherwise.
    pub(crate) fn object(py: Python<'_>, scale: RsScale) -> PyResult<Py<PyAny>> {
        // A scale given by its notes has no class to be built as.
        if scale.is_custom() {
            let mut built = Self {
                inner: scale,
                family: "Concrete".to_string(),
                named_pattern: false,
                named_type: None,
                has_tonic: true,
                tonic_object: None,
                abstract_scale: None,
                octatonic_mode: None,
            };
            built.named_pattern = false;
            return Ok(Py::new(py, crate::base::built(Scale).add_subclass(built))?.into_any());
        }
        let name = scale.scale_type().music21_name();
        let module = py
            .import("music21_rs_facade")
            .or_else(|_| py.import("music21_rs"))?;
        if let Ok(class) = module.getattr(name)
            && let Ok(class) = class.cast_into::<PyType>()
        {
            let built = class.call1((Pitch::wrap(scale.tonic().clone(), false),))?;
            return Ok(built.unbind());
        }
        Ok(Py::new(
            py,
            crate::base::built(Scale).add_subclass(Self {
                inner: scale,
                family: "Concrete".to_string(),
                named_pattern: true,
                named_type: None,
                has_tonic: true,
                tonic_object: None,
                abstract_scale: None,
                octatonic_mode: None,
            }),
        )?
        .into_any())
    }

    /// The scale type a subclass stands for, read off the class the way
    /// music21 reads its `_abstract` off its own.
    fn scale_type_of(class: &Bound<'_, PyType>) -> PyResult<RsScaleType> {
        let Ok(name) = class.getattr("scaleTypeName") else {
            return Ok(RsScaleType::Major);
        };
        let name: String = name.extract()?;
        RsScaleType::from_music21_name(&name)
            .ok_or_else(|| ScaleException::new_err(format!("no such scale type: {name}")))
    }
}

#[pymethods]
impl ConcreteScale {
    /// The Python objects this holds, shown to the cycle collector. A note
    /// and the pitch it hands out point at each other through Rust, and
    /// without this neither of them is ever freed.
    fn __traverse__(
        &self,
        visit: pyo3::pyclass::PyVisit<'_>,
    ) -> Result<(), pyo3::pyclass::PyTraverseError> {
        visit.call(&self.tonic_object)?;
        visit.call(&self.abstract_scale)?;
        Ok(())
    }

    fn __clear__(&mut self) {
        self.tonic_object = None;
        self.abstract_scale = None;
    }

    /// A scale is written out as text and read back.
    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        let me = slf.borrow();
        let written = (
            me.current(),
            me.family.clone(),
            me.named_pattern,
            me.has_tonic,
        );
        drop(me);
        crate::pickled(slf, &written)
    }

    fn __setstate__(slf: &Bound<'_, Self>, state: &Bound<'_, PyAny>) -> PyResult<()> {
        type State = (RsScale, String, bool, bool);
        let Some((inner, family, named_pattern, has_tonic)) =
            crate::unpickled::<_, State>(slf, state)?
        else {
            return Ok(());
        };
        let mut me = slf.borrow_mut();
        me.inner = inner;
        me.family = family;
        me.named_pattern = named_pattern;
        me.has_tonic = has_tonic;
        Ok(())
    }

    /// music21's `ConcreteScale(tonic)`, where the pattern of steps comes
    /// from the class and only the tonic is given. No tonic means C, as it
    /// does upstream.
    #[new]
    #[pyo3(signature = (tonic = None, *_arguments, **keywords))]
    fn new(
        tonic: Option<&Bound<'_, PyAny>>,
        _arguments: &Bound<'_, PyTuple>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        let mut built = Self::of(
            RsScaleType::Major,
            RsPitch::from_name("C").map_err(scale_error)?,
        );
        built.named_pattern = false;
        match tonic.filter(|value| !value.is_none()) {
            // A subclass hands this its own first argument, which need not be
            // a tonic at all -- `ScalaScale('mbira banda')` names a file -- so
            // one that does not read as a note is left for `__init__`, which
            // is handed the same argument by a direct caller and refuses it
            // there.
            Some(value) => {
                if let Ok(pitch) = tonic_pitch(value) {
                    built.inner = RsScale::new(RsScaleType::Major, pitch);
                }
            }
            None => built.has_tonic = false,
        }
        // music21 also takes the notes themselves, which is a scale nobody
        // has a name for.
        if let Some(keywords) = keywords
            && let Some(pitches) = keywords.get_item("pitches")?
            && !pitches.is_none()
        {
            built.inner = RsScale::from_pitches(&pitch_list(&pitches)?).map_err(scale_error)?;
            built.has_tonic = true;
        }
        Ok(crate::base::built(Scale).add_subclass(built))
    }

    /// The pattern of steps is only known once the class is, which is why it
    /// is settled here rather than in `__new__`: a Python subclass hands
    /// `__new__` its own arguments, and only `__init__` is told what class
    /// it is building.
    #[pyo3(signature = (tonic = None, **_keywords))]
    fn __init__(
        slf: &Bound<'_, Self>,
        tonic: Option<&Bound<'_, PyAny>>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<()> {
        let class = slf.as_any().get_type();
        let named = class.hasattr("scaleTypeName")?;
        let family: String = match class.getattr("scaleFamilyName") {
            Ok(family) => family.extract()?,
            Err(_) => "Concrete".to_string(),
        };
        // A scale given by its notes keeps them; only the tonic is settled
        // here, and it already has one.
        if slf.borrow().inner.is_custom() {
            return Ok(());
        }
        let scale_type = Self::scale_type_of(&class)?;
        let given = tonic.filter(|value| !value.is_none());
        let tonic = match given {
            Some(value) => tonic_pitch(value)?,
            None => RsPitch::from_name("C").map_err(scale_error)?,
        };
        let mode = match _keywords {
            Some(keywords) => keywords.get_item("mode")?.filter(|mode| !mode.is_none()),
            None => None,
        };
        let held = given.and_then(held_tonic);
        let mut me = slf.borrow_mut();
        me.inner = RsScale::new(scale_type, tonic.clone());
        me.family = family.clone();
        me.named_pattern = named;
        me.has_tonic = given.is_some();
        me.tonic_object = held;
        let Some(mode) = mode else {
            return Ok(());
        };
        if scale_type == RsScaleType::Octatonic {
            me.octatonic_mode = mode.extract::<i64>().ok();
        }
        if !named && family == "diatonic" {
            // `DiatonicScale(tonic, mode=...)`: the mode names the pattern,
            // and the scale is still called diatonic.
            let written: String = mode.str()?.extract()?;
            let scale_type = named_scale_type(&written).ok_or_else(|| {
                ScaleException::new_err(format!(
                    "cannot create a scale of the following mode: {written}"
                ))
            })?;
            me.inner = RsScale::new(scale_type, tonic);
            me.named_pattern = true;
            me.named_type = Some(family);
        } else if scale_type == RsScaleType::Octatonic && is_half_whole(Some(&mode)) {
            // The octatonic scale's first mode starts with the half step.
            let steps = ["m2", "M2", "m2", "M2", "m2", "M2", "m2", "M2"]
                .iter()
                .map(RsInterval::from_name)
                .collect::<music21::Result<Vec<_>>>()
                .map_err(scale_error)?;
            me.inner = RsScale::from_steps(tonic, steps)
                .map_err(scale_error)?
                .with_simplification(RsSimplification::MaxAccidental);
            me.named_type = Some("Octatonic".to_string());
        }
        Ok(())
    }

    /// Stands the scale on a cycle of steps in place of a named pattern,
    /// which is what music21's `OctaveRepeatingScale` and `CyclicalScale` do
    /// by building an abstract scale of their own. `closes` says whether the
    /// cycle is carried on to the octave.
    #[pyo3(signature = (intervalList, closes, pitchSimplification = None))]
    fn _standOnSteps(
        slf: &Bound<'_, Self>,
        intervalList: &Bound<'_, PyAny>,
        #[pyo3(from_py_with = crate::truthy)] closes: bool,
        pitchSimplification: Option<&str>,
    ) -> PyResult<()> {
        let mut steps = Vec::new();
        for step in intervalList.walk()? {
            steps.push(interval_from_any(&step?)?);
        }
        let mut me = slf.borrow_mut();
        let tonic = me.current().tonic().clone();
        let stepped = if closes {
            RsStepScale::octave_repeating_of(tonic, steps).map_err(scale_error)?
        } else {
            RsStepScale::cyclical_of(tonic, steps).map_err(scale_error)?
        };
        let mut scale = stepped.scale().map_err(scale_error)?;
        if let Some(named) = pitchSimplification {
            scale = scale.with_simplification(match named {
                "mostCommon" => RsSimplification::MostCommon,
                "maxAccidental" => RsSimplification::MaxAccidental,
                "none" => RsSimplification::Exact,
                other => {
                    return Err(ScaleException::new_err(format!(
                        "no such pitch simplification: {other}"
                    )));
                }
            });
        }
        me.inner = scale;
        Ok(())
    }

    /// Stands the scale on the cycle a Xenakis sieve makes, counted in `eld`
    /// semitones: what music21's `SieveScale` builds out of a `PitchSieve`.
    fn _standOnSieve(slf: &Bound<'_, Self>, sieveString: &str, eld: f64) -> PyResult<()> {
        let mut me = slf.borrow_mut();
        let tonic = me.current().tonic().clone();
        me.inner = RsStepScale::sieve_by(tonic, sieveString, eld)
            .and_then(|stepped| stepped.scale())
            .map_err(scale_error)?;
        Ok(())
    }

    /// music21's `isConcrete`: whether the scale has a note to stand on.
    #[getter]
    fn isConcrete(&self) -> bool {
        self.has_tonic
    }

    /// music21's `type`: what kind of scale this is, which for a concrete
    /// one is the pattern it stands on and for a vague one is `"Concrete"`.
    #[getter]
    fn r#type(&self) -> String {
        if let Some(named) = &self.named_type {
            return named.clone();
        }
        if !self.named_pattern || self.inner.is_custom() {
            return self.family.clone();
        }
        self.inner
            .scale_type()
            .music21_descriptive_name()
            .to_string()
    }

    /// music21's `type` is a plain attribute, so a caller may name a scale
    /// whatever it likes and the name comes back with it.
    #[setter]
    fn set_type(&mut self, value: &str) {
        self.named_type = Some(value.to_string());
    }

    /// music21's `name`: the tonic and the pattern, `"D major"`, and
    /// `"Abstract Concrete"` while there is no tonic to name.
    #[getter]
    fn name(&self) -> String {
        if !self.has_tonic {
            return format!("Abstract {}", self.r#type());
        }
        format!(
            "{} {}",
            music21_name(&self.current().tonic().name()),
            self.r#type()
        )
    }

    /// The scale's tonic `Pitch`, or `None` for a scale with no tonic.
    /// Assigning a `Pitch` keeps that very object.
    #[getter]
    fn get_tonic(slf: &Bound<'_, Self>, py: Python<'_>) -> PyResult<Option<Py<Pitch>>> {
        if !slf.borrow().has_tonic {
            return Ok(None);
        }
        if let Some(object) = &slf.borrow().tonic_object {
            return Ok(Some(object.clone_ref(py)));
        }
        let wanted = slf.borrow().inner.tonic().clone();
        let object =
            crate::installed_new(py, "music21.pitch", "Pitch", Pitch::wrap(wanted, false))?;
        slf.borrow_mut().tonic_object = Some(object.clone_ref(py));
        Ok(Some(object))
    }

    #[setter]
    fn set_tonic(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        match value.filter(|value| !value.is_none()) {
            Some(value) => {
                self.inner = RsScale::new(self.inner.scale_type(), pitch_from_any(value)?);
                self.has_tonic = true;
                self.tonic_object = value.extract::<Py<Pitch>>().ok();
            }
            None => {
                self.has_tonic = false;
                self.tonic_object = None;
            }
        }
        Ok(())
    }

    /// music21's `pitches`: the scale from its tonic through the octave, the
    /// closing octave included.
    #[getter]
    fn pitches(&self, py: Python<'_>) -> PyResult<Vec<Pitch>> {
        if let Some(realized) = self.foreign_realization(py, None, None, None)? {
            return Ok(realized);
        }
        Ok(self
            .realized_anywhere()
            .pitches()
            .map_err(scale_error)?
            .into_iter()
            .map(|pitch| Pitch::wrap(pitch, false))
            .collect())
    }

    /// music21's `tune`: every note and chord in a stream respelled to the
    /// nearest pitch of this scale that carries its name, or an enharmonic
    /// of it, keeping its octave. A pitch the scale has no spelling of is
    /// left alone.
    #[pyo3(signature = (streamObj, minPitch = None, maxPitch = None, direction = None))]
    fn tune(
        slf: &Bound<'_, Self>,
        py: Python<'_>,
        streamObj: &Bound<'_, PyAny>,
        minPitch: Option<&Bound<'_, PyAny>>,
        maxPitch: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<()> {
        let collection: Vec<RsPitch> = slf
            .call_method1("getPitches", (minPitch, maxPitch, direction))?
            .walk()?
            .map(|pitch| pitch_from_any(&pitch?))
            .collect::<PyResult<_>>()?;
        let names: Vec<String> = collection.iter().map(RsPitch::name).collect();
        let tuned = |pitch: &RsPitch| -> Option<RsPitch> {
            let mut candidates = pitch.all_common_enharmonics(2);
            candidates.push(pitch.clone());
            for candidate in candidates {
                let Some(index) = names.iter().position(|name| *name == candidate.name()) else {
                    continue;
                };
                let mut target = collection[index].clone();
                target.set_octave(candidate.octave());
                let spelled = target
                    .all_common_enharmonics(2)
                    .into_iter()
                    .find(|spelling| spelling.name() == pitch.name());
                return Some(spelled.unwrap_or(target));
            }
            None
        };
        let notes = streamObj.call_method0("recurse")?.getattr("notes")?;
        for element in notes.walk()? {
            let element = element?;
            if element.getattr("isChord")?.extract::<bool>()? {
                let pitches: Vec<Bound<'_, PyAny>> = element
                    .getattr("pitches")?
                    .walk()?
                    .collect::<PyResult<_>>()?;
                // The retuned pitches go in by name, so a music21 note takes
                // them as readily as one of ours, and then take the cents a
                // name does not say -- a scale read from a Scala file is
                // mostly cents.
                let mut retuned = Vec::with_capacity(pitches.len());
                for pitch in &pitches {
                    if let Some(tuned) = tuned(&pitch_from_any(pitch)?) {
                        retuned.push(tuned);
                    }
                }
                if !retuned.is_empty() {
                    let names: Vec<String> =
                        retuned.iter().map(RsPitch::name_with_octave).collect();
                    element.setattr("pitches", PyTuple::new(py, names)?)?;
                    for (written, tuned) in element.getattr("pitches")?.walk()?.zip(&retuned) {
                        write_cents(&written?, tuned)?;
                    }
                }
            } else if let Some(tuned) = tuned(&pitch_from_any(&element.getattr("pitch")?)?) {
                let written = element.getattr("pitch")?;
                written.setattr("nameWithOctave", tuned.name_with_octave())?;
                write_cents(&written, &tuned)?;
            }
        }
        Ok(())
    }

    /// music21's `getPitches`: the scale over a range of pitches, or over
    /// the octave above the tonic when no range is given.
    #[pyo3(signature = (minPitch = None, maxPitch = None, direction = None, **_keywords))]
    fn getPitches(
        &self,
        py: Python<'_>,
        minPitch: Option<&Bound<'_, PyAny>>,
        maxPitch: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Vec<Pitch>> {
        if let Some(realized) = self.foreign_realization(py, minPitch, maxPitch, direction)? {
            return Ok(realized);
        }
        if is_bidirectional(direction) {
            let scale = self.realized_anywhere();
            let up = scale.pitches().map_err(scale_error)?;
            let mut down = scale.descending().pitches().map_err(scale_error)?;
            down.sort_by(|left, right| {
                left.ps()
                    .partial_cmp(&right.ps())
                    .unwrap_or(std::cmp::Ordering::Equal)
            });
            let mut both = Vec::with_capacity(up.len() * 2);
            for (index, rising) in up.iter().enumerate() {
                let falling = down.get(index);
                both.push(rising.clone());
                if let Some(falling) = falling
                    && falling.name_with_octave() != rising.name_with_octave()
                {
                    both.push(falling.clone());
                }
            }
            let range = (
                minPitch.filter(|value| !value.is_none()),
                maxPitch.filter(|value| !value.is_none()),
            );
            if let (Some(low), Some(high)) = range {
                let (low, high) = (pitch_from_any(low)?, pitch_from_any(high)?);
                both.retain(|pitch| pitch.ps() >= low.ps() && pitch.ps() <= high.ps());
            }
            return Ok(wrap_pitches(both));
        }
        let descending = is_descending(direction);
        let (Some(low), Some(high)) = (
            minPitch.filter(|value| !value.is_none()),
            maxPitch.filter(|value| !value.is_none()),
        ) else {
            if descending {
                return Ok(wrap_pitches(
                    self.realized_anywhere()
                        .pitches_descending()
                        .map_err(scale_error)?,
                ));
            }
            return self.pitches(py);
        };
        let (low, high) = (pitch_from_any(low)?, pitch_from_any(high)?);
        // Told which way to go, music21 does not turn a range given top first
        // round, and nothing lies between.
        if descending && low.ps() > high.ps() {
            return Ok(wrap_pitches(Vec::new()));
        }
        // A scale nobody gave a tonic to still has a pattern, and music21
        // sounds it from middle C rather than refusing: "could raise an
        // error here, but instead will use a pseudo-tonic".
        let scale = self.realized_anywhere();
        Ok(wrap_pitches(if descending {
            scale
                .pitches_between_descending(&low, &high)
                .map_err(scale_error)?
        } else {
            scale.pitches_between(&low, &high).map_err(scale_error)?
        }))
    }

    /// music21's `getTonic`: the note the scale comes to rest on, as it
    /// sounds — so a scale built on a bare `C` answers `C4`, and a plagal
    /// mode answers its final rather than the bottom of its range.
    fn getTonic(&self) -> PyResult<Pitch> {
        self.realized()?
            .final_pitch()
            .map(|pitch| Pitch::wrap(pitch, false))
            .map_err(scale_error)
    }

    /// music21's `getDominant`: the reciting tone.
    fn getDominant(&self) -> PyResult<Pitch> {
        self.realized()?
            .dominant()
            .map(|pitch| Pitch::wrap(pitch, false))
            .map_err(scale_error)
    }

    /// music21's `getLeadingTone`: the seventh degree raised or lowered to
    /// sit a semitone below the final, which in a minor scale is not the
    /// seventh degree the scale itself has.
    fn getLeadingTone(&self) -> PyResult<Pitch> {
        self.realized()?
            .leading_tone()
            .map(|pitch| Pitch::wrap(pitch, false))
            .map_err(scale_error)
    }

    /// music21's `getScalaData`: this scale written out as a Scala file
    /// would write it, one interval per degree.
    ///
    /// Returns a music21 `ScalaData` object, so music21 must be installed.
    #[pyo3(signature = (direction = None))]
    fn getScalaData(
        slf: &Bound<'_, Self>,
        direction: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<Py<PyAny>> {
        let py = slf.py();
        let steps = slf.borrow().scala_steps(direction)?;
        let data = crate::real_music21(py, "music21.scale.scala")?
            .getattr("ScalaData")?
            .call0()?;
        data.call_method1("setIntervalSequence", (steps,))?;
        data.setattr("description", slf.repr()?)?;
        Ok(data.unbind())
    }

    /// music21's `write`: the scale written in `fmt` to `fp`, or to a
    /// temporary file, and the path written.
    ///
    /// `'musicxml'` (the default) is a measure of the scale's degrees,
    /// `'midi'` a file sounding nothing, `'text'` and `'textline'` its
    /// `repr`, and `'scala'` the file of its steps in `direction`.
    #[pyo3(signature = (fmt = None, fp = None, direction = None, **keywords))]
    fn write(
        slf: &Bound<'_, Self>,
        fmt: Option<&str>,
        fp: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        let kind = match slf.is_instance_of::<DiatonicScale>() {
            true => Kind::Diatonic,
            false => Kind::Concrete,
        };
        let scale = Some(slf.as_any());
        write_scale(slf.as_any(), scale, kind, fmt, fp, direction, keywords)
    }

    /// music21's `show`: `'text'` prints the scale's `repr` and
    /// `'textline'` answers it. A format opened in another program is
    /// refused; write it and open the file instead.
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

    /// music21's `abstract`: the pattern of steps this scale stands on,
    /// which here is the scale type it was built with.
    ///
    /// Setting it changes the pattern and keeps the tonic, which is how
    /// music21 turns a scale of one kind into a scale of another.
    #[getter]
    fn get_abstract(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        // A pattern of music21's own is handed straight back, since it is
        // the thing that knows what this scale is.
        if let Some(pattern) = &self.abstract_scale {
            return Ok(pattern.clone_ref(py));
        }
        AbstractScale::object(
            py,
            self.named_pattern.then(|| self.inner.scale_type()),
            self.inner.octave_duplicating(),
            self.inner.is_custom().then_some(&self.inner),
            self.octatonic_mode,
        )
    }

    /// music21 keeps the pattern in a private slot and its own code reaches
    /// for it — `key.Key.__init__` builds its network through the slot — so
    /// the slot answers here too.
    #[getter]
    fn _abstract(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        self.get_abstract(py)
    }

    #[setter]
    fn set__abstract(&mut self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.set_abstract(value)
    }

    #[setter]
    fn set_abstract(&mut self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        // A pattern this crate has one of its own for is read as that
        // pattern; anything else is music21's own network, kept as it stands
        // and asked whenever the scale is realized.
        let Some(scale_type) = AbstractScale::scale_type_of(value) else {
            self.abstract_scale = Some(value.clone().unbind());
            return Ok(());
        };
        self.inner = RsScale::new(scale_type, self.current().tonic().clone());
        self.named_pattern = true;
        self.abstract_scale = None;
        Ok(())
    }

    /// music21's `octaveDuplicating`: whether the pattern repeats at the
    /// octave, which every one of these does.
    #[getter]
    fn octaveDuplicating(&self) -> bool {
        true
    }

    /// music21's `deriveRanked`: the scales of this pattern containing the
    /// most of the given pitches, best first, each with how many it matched.
    ///
    /// Only the first four by default, as in music21, and matched by sounding
    /// note unless asked for written ones.
    #[pyo3(signature = (other, *, resultsReturned = 4, comparisonAttribute = "pitchClass", removeDuplicates = false, **_keywords))]
    fn deriveRanked(
        slf: &Bound<'_, Self>,
        other: &Bound<'_, PyAny>,
        resultsReturned: Option<usize>,
        comparisonAttribute: &str,
        #[pyo3(from_py_with = crate::truthy)] removeDuplicates: bool,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Vec<(usize, Py<PyAny>)>> {
        Self::must_be_realizable(slf)?;
        let comparison = comparison_of(comparisonAttribute);
        let mut pitches = pitch_list(other)?;
        if removeDuplicates {
            pitches = without_duplicates(pitches, comparison);
        }
        let ranked = slf
            .borrow()
            .current()
            .derive_ranked_by(&pitches, resultsReturned, comparison)
            .map_err(scale_error)?;
        ranked
            .into_iter()
            .map(|(matched, scale)| Ok((matched, Self::object(slf.py(), scale)?)))
            .collect()
    }

    /// music21's `derive`: the scale of this pattern that contains the most
    /// of the given pitches.
    #[pyo3(signature = (other, *, comparisonAttribute = "pitchClass", **_keywords))]
    fn derive(
        slf: &Bound<'_, Self>,
        other: &Bound<'_, PyAny>,
        comparisonAttribute: &str,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        Self::must_be_realizable(slf)?;
        let pitches = pitch_list(other)?;
        let mut ranked = slf
            .borrow()
            .current()
            .derive_ranked_by(&pitches, Some(1), comparison_of(comparisonAttribute))
            .map_err(scale_error)?;
        let derived = ranked
            .pop()
            .map(|(_, scale)| scale)
            .ok_or_else(|| ScaleException::new_err("no candidate tonics"))?;
        Self::object(slf.py(), derived)
    }

    /// music21's `deriveAll`: every scale of this pattern that contains all
    /// of the given pitches.
    #[pyo3(signature = (other, *, comparisonAttribute = "pitchClass", **_keywords))]
    fn deriveAll(
        slf: &Bound<'_, Self>,
        other: &Bound<'_, PyAny>,
        comparisonAttribute: &str,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Vec<Py<PyAny>>> {
        Self::must_be_realizable(slf)?;
        let pitches = pitch_list(other)?;
        let wanted = pitches.len();
        let ranked = slf
            .borrow()
            .current()
            .derive_ranked_by(&pitches, None, comparison_of(comparisonAttribute))
            .map_err(scale_error)?;
        ranked
            .into_iter()
            .filter(|(matched, _)| *matched == wanted)
            .map(|(_, scale)| Self::object(slf.py(), scale))
            .collect()
    }

    /// music21's `solfeg`: the syllable for a pitch's degree in this scale.
    #[pyo3(signature = (pitchTarget = None, *, variant = "music21", chromatic = true, **_keywords))]
    fn solfeg(
        &self,
        pitchTarget: Option<&Bound<'_, PyAny>>,
        variant: &str,
        #[pyo3(from_py_with = crate::truthy)] chromatic: bool,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<String> {
        let pitch = match pitchTarget.filter(|value| !value.is_none()) {
            Some(value) => pitch_from_any(value)?,
            None => self.current().tonic().clone(),
        };
        let variant = match variant {
            "humdrum" => RsSolfegVariant::Humdrum,
            _ => RsSolfegVariant::Music21,
        };
        self.realized()?
            .solfeg(&pitch, variant, chromatic)
            .map_err(scale_error)
    }

    /// music21's `pitchesFromScaleDegrees`.
    #[pyo3(signature = (degreeTargets, minPitch = None, maxPitch = None, direction = None, **_keywords))]
    fn pitchesFromScaleDegrees(
        &self,
        degreeTargets: Vec<usize>,
        minPitch: Option<&Bound<'_, PyAny>>,
        maxPitch: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Vec<Pitch>> {
        let scale = self.heard(direction)?;
        let (Some(low), Some(high)) = (
            minPitch.filter(|value| !value.is_none()),
            maxPitch.filter(|value| !value.is_none()),
        ) else {
            return Ok(wrap_pitches(
                scale
                    .pitches_from_scale_degrees(&degreeTargets)
                    .map_err(scale_error)?,
            ));
        };
        Ok(wrap_pitches(
            scale
                .pitches_from_scale_degrees_between(
                    &degreeTargets,
                    &pitch_from_any(low)?,
                    &pitch_from_any(high)?,
                )
                .map_err(scale_error)?,
        ))
    }

    /// music21's `romanNumeral`: the roman numeral on a degree of this
    /// scale, which is the plain triad on it.
    fn romanNumeral(
        slf: &Bound<'_, Self>,
        py: Python<'_>,
        degree: &Bound<'_, PyAny>,
    ) -> PyResult<Py<crate::roman::RomanNumeral>> {
        let numeral = crate::roman::RomanNumeral::build(Some(degree), Some(slf.as_any()), None)?;
        crate::roman::RomanNumeral::object(py, numeral)
    }

    /// music21's `isNext`: whether one pitch is so many degrees above another
    /// in this scale.
    #[pyo3(signature = (
        other,
        pitchOrigin,
        direction = None,
        stepSize = 1,
        getNeighbor = None,
        comparisonAttribute = "name",
        **_keywords
    ))]
    fn isNext(
        &self,
        other: &Bound<'_, PyAny>,
        pitchOrigin: &Bound<'_, PyAny>,
        direction: Option<&Bound<'_, PyAny>>,
        stepSize: usize,
        getNeighbor: Option<&Bound<'_, PyAny>>,
        comparisonAttribute: &str,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<bool> {
        let py = other.py();
        // Anything that is not a pitch is simply not the next one: music21
        // says no rather than raising, and its own scale search asks about
        // the note after the last one in a part, which is nothing at all.
        let Ok(value) = pitch_from_any(other) else {
            return Ok(false);
        };
        let Some(next) = self.nextPitch(
            py,
            Some(pitchOrigin),
            direction,
            stepSize,
            getNeighbor,
            None,
            None,
        )?
        else {
            return Ok(false);
        };
        // Compared on whatever music21 was told to compare on: two pitches
        // may share a name and stand an octave apart, and a search for a
        // run of scale steps says so.
        let asked = Bound::new(py, Pitch::wrap(value, false))?;
        let next = Bound::new(py, next)?;
        next.getattr(comparisonAttribute)?
            .eq(asked.getattr(comparisonAttribute)?)
    }

    /// music21's `pitchFromDegree`: the pitch at a scale degree, counting the
    /// tonic as one.
    ///
    /// Given `minPitch` and `maxPitch`, the degree is read off the range
    /// realized. `direction` matters for scales that descend differently
    /// from how they ascend. A pattern of music21's own is asked itself.
    #[pyo3(signature = (
        degree,
        minPitch = None,
        maxPitch = None,
        direction = None,
        equateTermini = true,
    ))]
    fn pitchFromDegree(
        &self,
        py: Python<'_>,
        degree: i32,
        minPitch: Option<&Bound<'_, PyAny>>,
        maxPitch: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        #[pyo3(from_py_with = crate::truthy)] equateTermini: bool,
    ) -> PyResult<Option<Pitch>> {
        if let Some(pattern) = &self.abstract_scale {
            let pattern = pattern.bind(py);
            let tonic = Bound::new(py, Pitch::wrap(self.current().tonic().clone(), false))?;
            let keywords = PyDict::new(py);
            keywords.set_item("pitchReference", tonic)?;
            keywords.set_item("nodeName", pattern.getattr("tonicDegree")?)?;
            keywords.set_item("nodeDegreeTarget", degree)?;
            if let Some(direction) = direction.filter(|value| !value.is_none()) {
                keywords.set_item("direction", direction)?;
            }
            for (name, value) in [("minPitch", minPitch), ("maxPitch", maxPitch)] {
                if let Some(value) = value.filter(|value| !value.is_none()) {
                    keywords.set_item(
                        name,
                        Bound::new(py, Pitch::wrap(pitch_from_any(value)?, false))?,
                    )?;
                }
            }
            keywords.set_item("equateTermini", equateTermini)?;
            let found = pattern.call_method("getPitchFromNodeDegree", (), Some(&keywords))?;
            if found.is_none() {
                return Ok(None);
            }
            return Ok(Some(
                pitch_from_any(&found).map(|pitch| Pitch::wrap(pitch, false))?,
            ));
        }
        // Given a range, the degree is read off the range realized, which is
        // where a scale that respells as it goes spells it.
        if let (Some(low), Some(high)) = (
            minPitch.filter(|value| !value.is_none()),
            maxPitch.filter(|value| !value.is_none()),
        ) {
            return Ok(self
                .heard(direction)?
                .pitch_on_degree_between(degree, &pitch_from_any(low)?, &pitch_from_any(high)?)
                .map_err(scale_error)?
                .map(|pitch| Pitch::wrap(pitch, false)));
        }
        // A scale need not have the degree asked for: Rag Asawari's ascent
        // leaves out the third and the seventh, and music21 answers nothing
        // rather than the note that would be third in line.
        Ok(self
            .heard(direction)?
            .pitch_on_degree(degree)
            .map_err(scale_error)?
            .map(|pitch| Pitch::wrap(pitch, false)))
    }

    /// music21's `getChord`: the scale's own notes, sounded together.
    #[pyo3(signature = (minPitch = None, maxPitch = None, direction = None, **keywords))]
    fn getChord(
        &self,
        py: Python<'_>,
        minPitch: Option<&Bound<'_, PyAny>>,
        maxPitch: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        // A scale nobody gave a tonic to still sounds, from middle C, as it
        // does for `getPitches`.
        let pitches = match (minPitch, maxPitch) {
            (Some(low), Some(high)) if !low.is_none() && !high.is_none() => self
                .realized_anywhere()
                .pitches_between(&pitch_from_any(low)?, &pitch_from_any(high)?)
                .map_err(scale_error)?,
            _ => self.realized_anywhere().pitches().map_err(scale_error)?,
        };
        let _ = direction;
        // Whatever else was asked for goes to the chord, which is how
        // music21 lets `getChord(..., quarterLength=0.5)` say how long the
        // chord sounds.
        let names: Vec<String> = pitches
            .iter()
            .map(|pitch| pitch.name_with_octave())
            .collect();
        // The wheel's own chord where music21's is not installed: the wheel
        // needs no music21 to answer.
        let class = crate::installed_class(py, "music21.chord", "Chord")
            .unwrap_or_else(|| py.get_type::<crate::chord::Chord>().into_any());
        Ok(class.call((names.join(" "),), keywords)?.unbind())
    }

    /// music21's `chord`: the chord of the scale's pitches over its default
    /// range, as `getChord()` with nothing asked makes it.
    #[getter]
    fn chord<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyAny>> {
        slf.call_method0("getChord")
    }

    /// music21's `usePitchDegreeCache`: whether pitches are cached by
    /// degree. A concrete scale does not; the diatonic, octatonic and
    /// chromatic ones say they do.
    #[classattr]
    fn usePitchDegreeCache() -> bool {
        false
    }

    /// music21's `getScaleDegreeFromPitch`: which degree a pitch is, or
    /// nothing when it is not in the scale. A pitch the scale stands on
    /// more than one degree is the lowest of them: Rag Marwa's A is its
    /// fifth degree and its seventh, and is answered as the fifth. A
    /// `randomGenerator` (a function returning a number from 0 to 1) picks
    /// among them instead, each degree weighted equally.
    #[pyo3(signature = (
        pitchTarget,
        direction = None,
        comparisonAttribute = "name",
        *,
        randomGenerator = None,
        **_keywords
    ))]
    fn getScaleDegreeFromPitch(
        &self,
        pitchTarget: &Bound<'_, PyAny>,
        direction: Option<&Bound<'_, PyAny>>,
        comparisonAttribute: &str,
        randomGenerator: Option<&Bound<'_, PyAny>>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Option<usize>> {
        // A pattern of music21's kind is asked through its own network.
        if let Some(pattern) = &self.abstract_scale {
            let py = pitchTarget.py();
            let pattern = pattern.bind(py);
            let tonic = Bound::new(py, Pitch::wrap(self.current().tonic().clone(), false))?;
            let keywords = PyDict::new(py);
            keywords.set_item("comparisonAttribute", comparisonAttribute)?;
            if let Some(direction) = direction.filter(|given| !given.is_none()) {
                keywords.set_item("direction", direction)?;
            }
            if let Some(draw) = randomGenerator.filter(|given| !given.is_none()) {
                keywords.set_item("randomGenerator", draw)?;
            }
            let degree = pattern.getattr("tonicDegree")?;
            return pattern
                .call_method(
                    "getRelativeNodeDegree",
                    (tonic, degree, pitchTarget),
                    Some(&keywords),
                )?
                .extract();
        }
        let pitch = pitch_from_any(pitchTarget)?;
        let comparison = comparison_of(comparisonAttribute);
        // Read in both directions, a degree is whichever of the two spellings
        // the pitch matches: `G` and `G#` are both the seventh of A melodic
        // minor.
        if is_bidirectional(direction) {
            let scale = self.realized_anywhere();
            if let Some(degree) = scale
                .degree_of_by(&pitch, comparison)
                .map_err(scale_error)?
            {
                return Ok(Some(degree));
            }
            return scale
                .descending()
                .degree_of_by(&pitch, comparison)
                .map_err(scale_error);
        }
        let mut degrees = self
            .heard(direction)?
            .degrees_of_by(&pitch, comparison)
            .map_err(scale_error)?;
        degrees.sort_unstable();
        degrees.dedup();
        let chosen = chosen_index(randomGenerator, degrees.len())?;
        Ok(degrees.get(chosen).copied())
    }

    /// music21's `getScaleDegreeAndAccidentalFromPitch`: the degree and how
    /// far the pitch is altered from it.
    #[pyo3(signature = (pitchTarget, direction = None, **_keywords))]
    fn getScaleDegreeAndAccidentalFromPitch(
        &self,
        py: Python<'_>,
        pitchTarget: &Bound<'_, PyAny>,
        direction: Option<&Bound<'_, PyAny>>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        let pitch = pitch_from_any(pitchTarget)?;
        let (degree, accidental) = self
            .heard(direction)?
            .degree_and_accidental_of(&pitch)
            .map_err(scale_error)?;
        let accidental = accidental.map(crate::pitch::Accidental::from_inner);
        Ok(PyTuple::new(py, [degree.into_pyobject(py)?.into_any()])?
            .as_any()
            .add(PyTuple::new(
                py,
                [match accidental {
                    Some(accidental) => accidental.into_pyobject(py)?.into_any(),
                    None => py.None().into_bound(py),
                }],
            )?)?
            .unbind())
    }

    /// music21's `nextPitch`: the pitch so many steps along the scale. A
    /// pitch the scale stands on more than one degree is read as the lowest
    /// of them: coming down from Rag Marwa's `D-`, its second degree, the
    /// next note is `C`. A `randomGenerator` (a function returning a number
    /// from 0 to 1) picks among them instead, each weighted equally.
    #[pyo3(signature = (
        pitchOrigin = None,
        direction = None,
        stepSize = 1,
        getNeighbor = None,
        *,
        randomGenerator = None,
        **_keywords
    ))]
    #[allow(clippy::too_many_arguments)]
    fn nextPitch(
        &self,
        py: Python<'_>,
        pitchOrigin: Option<&Bound<'_, PyAny>>,
        direction: Option<&Bound<'_, PyAny>>,
        stepSize: usize,
        getNeighbor: Option<&Bound<'_, PyAny>>,
        randomGenerator: Option<&Bound<'_, PyAny>>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Option<Pitch>> {
        // A pattern of music21's kind is walked through its own network.
        if let Some(pattern) = &self.abstract_scale
            && let Some(origin) = pitchOrigin.filter(|value| !value.is_none())
        {
            let pattern = pattern.bind(py);
            return self.foreign_next(
                py,
                pattern,
                origin,
                direction,
                stepSize,
                getNeighbor,
                randomGenerator,
            );
        }
        let origin = match pitchOrigin.filter(|value| !value.is_none()) {
            Some(value) => pitch_from_any(value)?,
            None => self.current().tonic().clone(),
        };
        // Coming down, a scale that falls differently is read in its falling
        // form: the note below G in A melodic minor is F, not F sharp.
        let scale = self.heard(direction)?;
        // music21's `getNeighbor` names which side of a pitch outside the
        // scale to come onto it at. A plain yes or no leaves it to the way
        // the move is going; a direction says the side outright, and the
        // whole step is then taken from there.
        let beside = getNeighbor
            .filter(|value| !value.is_none() && value.extract::<bool>().is_err())
            .map(|value| is_descending(Some(value)));
        let moved = match beside {
            Some(below) => {
                let steps = i32::try_from(stepSize).unwrap_or(1);
                let steps = if is_descending(direction) {
                    -steps
                } else {
                    steps
                };
                scale.next_pitch_beside(&origin, steps, below)
            }
            // A scale may stand this note on more than one of its places —
            // Rag Marwa's `D-` is both its second degree and the seventh it
            // passes through coming down from the octave — and where the
            // next note is depends on which was meant. The places are
            // numbered from the lowest degree.
            None => {
                let places = scale.places_of(&origin).map_err(scale_error)?;
                let place = chosen_index(randomGenerator, places)?;
                if is_descending(direction) {
                    scale.next_pitch_below_from(&origin, stepSize, place)
                } else {
                    scale.next_pitch_above_from(&origin, stepSize, place)
                }
            }
        };
        moved
            .map(|pitch| Some(Pitch::wrap(pitch, false)))
            .map_err(scale_error)
    }

    /// music21's `transpose`: the same pattern on a tonic moved by an
    /// interval.
    #[pyo3(signature = (value, *, inPlace = false))]
    fn transpose(
        slf: &Bound<'_, Self>,
        value: &Bound<'_, PyAny>,
        #[pyo3(from_py_with = crate::truthy)] inPlace: bool,
    ) -> PyResult<Option<Py<PyAny>>> {
        let interval: RsInterval = interval_from_any(value)?;
        // music21 transposes the tonic, and a scale that has none is given
        // middle C first: "could raise an error; just assume a 'c'".
        let standing = {
            let me = slf.borrow();
            if me.has_tonic {
                me.current()
            } else {
                RsScale::new(
                    me.inner.scale_type(),
                    RsPitch::from_name("C4").map_err(scale_error)?,
                )
            }
        };
        let moved = standing.transpose(&interval).map_err(scale_error)?;
        if inPlace {
            // music21 transposes the tonic object itself, so a caller
            // holding it sees it move.
            let held = slf
                .borrow()
                .tonic_object
                .as_ref()
                .map(|t| t.clone_ref(slf.py()));
            if let Some(held) = held {
                let keywords = PyDict::new(slf.py());
                keywords.set_item("inPlace", true)?;
                held.bind(slf.py())
                    .call_method("transpose", (value,), Some(&keywords))?;
            }
            let mut me = slf.borrow_mut();
            me.inner = moved;
            me.has_tonic = true;
            return Ok(None);
        }
        Ok(Some(Self::object(slf.py(), moved)?))
    }

    /// music21's `deriveByDegree`: the scale of this pattern that has the
    /// given pitch at the given degree.
    fn deriveByDegree(
        slf: &Bound<'_, Self>,
        degree: usize,
        pitchRef: &Bound<'_, PyAny>,
    ) -> PyResult<Py<PyAny>> {
        let pitch = pitch_from_any(pitchRef)?;
        let derived = slf
            .borrow()
            .current()
            .derive_by_degree(degree, &pitch)
            .map_err(scale_error)?;
        Self::object(slf.py(), derived)
    }

    /// music21's `match`: which of the given pitches are in the scale and
    /// which are not.
    #[pyo3(name = "match", signature = (other, comparisonAttribute = "name", **_keywords))]
    fn match_pitches(
        &self,
        py: Python<'_>,
        other: &Bound<'_, PyAny>,
        comparisonAttribute: &str,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyDict>> {
        let comparison = comparison_of(comparisonAttribute);
        let pitches = without_duplicates(pitch_list(other)?, comparison);
        let (matched, unmatched) = self
            .realized()?
            .match_pitches_by(&pitches, comparison)
            .map_err(scale_error)?;
        let answer = PyDict::new(py);
        answer.set_item("matched", wrap_pitches(matched))?;
        answer.set_item("notMatched", wrap_pitches(unmatched))?;
        Ok(answer.unbind())
    }

    /// music21's `findMissing`: the scale's pitches that are not among the
    /// ones given.
    #[pyo3(signature = (other, **_keywords))]
    fn findMissing(
        &self,
        other: &Bound<'_, PyAny>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Vec<Pitch>> {
        let pitches = pitch_list(other)?;
        Ok(wrap_pitches(
            self.current().find_missing(&pitches).map_err(scale_error)?,
        ))
    }

    /// music21's `intervalBetweenDegrees`.
    fn intervalBetweenDegrees(
        &self,
        py: Python<'_>,
        degreeStart: usize,
        degreeEnd: usize,
    ) -> PyResult<crate::interval::Interval> {
        // A pattern of music21's kind: the pitches of the two degrees, which
        // a network that branches may not reach.
        if self.abstract_scale.is_some() {
            let mut ends = Vec::with_capacity(2);
            for degree in [degreeStart, degreeEnd] {
                let degree = i32::try_from(degree).unwrap_or(i32::MAX);
                let Some(found) = self.pitchFromDegree(py, degree, None, None, None, true)? else {
                    return Err(ScaleException::new_err(
                        "cannot get a pitch for scale degree: None",
                    ));
                };
                ends.push(found.inner.clone());
            }
            return RsInterval::between_pitches(&ends[0], &ends[1])
                .map(crate::interval::Interval::wrap)
                .map_err(scale_error);
        }
        self.realized()?
            .interval_between_degrees(degreeStart, degreeEnd)
            .map(crate::interval::Interval::wrap)
            .map_err(scale_error)
    }

    /// music21's `getDegreeMaxUnique`: how many degrees the scale has before
    /// it repeats.
    fn getDegreeMaxUnique(&self) -> usize {
        self.inner.degree_count()
    }

    fn __repr__(slf: &Bound<'_, Self>) -> PyResult<String> {
        Ok(format!(
            "<music21.scale.{} {}>",
            slf.as_any().get_type().qualname()?,
            slf.borrow().name()
        ))
    }

    /// Two scales are the same when they are the same pattern on the same
    /// tonic — and a scale with no tonic is compared on its pattern alone,
    /// which is music21's implicit abstract comparison.
    fn __eq__(&self, other: &Bound<'_, PyAny>) -> bool {
        other.extract::<PyRef<'_, Self>>().is_ok_and(|other| {
            if other.inner.scale_type() != self.inner.scale_type() {
                return false;
            }
            if !other.has_tonic || !self.has_tonic {
                return true;
            }
            other.current().tonic().name_with_octave() == self.current().tonic().name_with_octave()
        })
    }

    /// music21 restores hashing on identity where it defines equality, so
    /// that a set or a dictionary can hold one of these however it compares.
    fn __hash__(slf: &Bound<'_, Self>) -> isize {
        crate::base::identity(slf.as_any())
    }
}

/// music21's `scale.DiatonicScale`: the seven-note scales, which is what
/// every mode and both minors are.
#[pyclass(
    name = "DiatonicScale",
    module = "music21.scale",
    extends = ConcreteScale,
    subclass,
    skip_from_py_object
)]
pub struct DiatonicScale;

#[pymethods]
impl DiatonicScale {
    /// What music21 calls a diatonic scale that has no pattern of its own.
    #[classattr]
    #[allow(non_upper_case_globals)]
    const scaleFamilyName: &'static str = "diatonic";

    /// music21's diatonic scales cache their pitches by degree.
    #[classattr]
    fn usePitchDegreeCache() -> bool {
        true
    }

    #[new]
    #[pyo3(signature = (tonic = None, *_arguments, **keywords))]
    fn new(
        tonic: Option<&Bound<'_, PyAny>>,
        _arguments: &Bound<'_, PyTuple>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        Ok(ConcreteScale::new(tonic, _arguments, keywords)?.add_subclass(Self))
    }

    /// music21's `getRelativeMajor`: the major scale written with the same
    /// key signature, so D dorian answers C major.
    fn getRelativeMajor(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let relative = slf
            .as_super()
            .borrow()
            .realized()?
            .relative_major()
            .map_err(scale_error)?;
        ConcreteScale::object(slf.py(), relative)
    }

    /// music21's `getRelativeMinor`.
    fn getRelativeMinor(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let relative = slf
            .as_super()
            .borrow()
            .realized()?
            .relative_minor()
            .map_err(scale_error)?;
        ConcreteScale::object(slf.py(), relative)
    }

    /// music21's `getParallelMajor`: the major scale on the same tonic.
    fn getParallelMajor(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let parallel = slf.as_super().borrow().current().parallel_major();
        ConcreteScale::object(slf.py(), parallel)
    }

    /// music21's `getParallelMinor`.
    fn getParallelMinor(slf: &Bound<'_, Self>) -> PyResult<Py<PyAny>> {
        let parallel = slf.as_super().borrow().current().parallel_minor();
        ConcreteScale::object(slf.py(), parallel)
    }
}

/// Which of `count` equally weighted choices `randomGenerator` makes, as
/// music21's `common.weightedSelection` makes it from the number the
/// generator returns. With no generator, or nothing to choose between, the
/// first.
fn chosen_index(random_generator: Option<&Bound<'_, PyAny>>, count: usize) -> PyResult<usize> {
    let Some(generator) = random_generator.filter(|value| !value.is_none()) else {
        return Ok(0);
    };
    if count < 2 {
        return Ok(0);
    }
    let drawn: f64 = generator.call0()?.extract()?;
    Ok(((drawn * count as f64).floor().max(0.0) as usize).min(count - 1))
}

/// The pitches with duplicates removed, judged on whichever attribute is
/// named — music21 runs every list of targets through this before matching
/// or deriving from it.
fn without_duplicates(pitches: Vec<RsPitch>, comparison: RsDegreeComparison) -> Vec<RsPitch> {
    let mut seen: Vec<String> = Vec::new();
    let mut kept = Vec::new();
    for pitch in pitches {
        let key = comparison.key(&pitch);
        if seen.contains(&key) {
            continue;
        }
        seen.push(key);
        kept.push(pitch);
    }
    kept
}

/// A scale read as the crate holds one: this package's own scale where it
/// is one, and otherwise the notes music21 realizes, which is the whole of
/// what a scale of music21's own says to a reader here.
///
/// # Errors
///
/// A scale whose notes cannot be worked out, or an object that is no
/// scale at all.
pub(crate) fn crate_scale(object: &Bound<'_, PyAny>) -> PyResult<RsScale> {
    if let Ok(facade) = object.extract::<PyRef<ConcreteScale>>() {
        return Ok(facade.current());
    }
    let mut pitches = Vec::new();
    for pitch in object.call_method0("getPitches")?.walk()? {
        pitches.push(pitch_from_any(&pitch?)?);
    }
    RsScale::from_pitches(&pitches).map_err(scale_error)
}

/// music21's `comparisonAttribute`: whether a pitch matches a degree by
/// sounding note or by written one.
pub(crate) fn comparison_of(attribute: &str) -> RsDegreeComparison {
    match attribute {
        "step" => RsDegreeComparison::Step,
        "name" | "nameWithOctave" => RsDegreeComparison::Name,
        _ => RsDegreeComparison::PitchClass,
    }
}

/// Whether a `direction` argument says downwards. music21 passes its own
/// `Direction` enum, a name, or a signed number.
fn is_descending(direction: Option<&Bound<'_, PyAny>>) -> bool {
    direction.is_some_and(|direction| {
        direction
            .str()
            .map(|name| name.to_string_lossy().to_lowercase().contains("descending"))
            .unwrap_or(false)
            || direction.extract::<i32>().is_ok_and(|value| value < 0)
    })
}

/// Whether the caller asked for the scale in both directions at once:
/// music21's `Direction.BI`, which realizes a scale that rises and falls
/// differently as both, with each degree named the ascending way and then
/// the descending way where the two disagree.
fn is_bidirectional(direction: Option<&Bound<'_, PyAny>>) -> bool {
    direction.is_some_and(|direction| {
        direction
            .str()
            .map(|name| name.to_string_lossy().to_lowercase().ends_with(".bi"))
            .unwrap_or(false)
    })
}

/// Reads pitches out of whatever holds them.
///
/// Anything with a `pitches` list — another scale, a chord, a stream — is
/// asked for that first, which is how music21 lets one scale be matched
/// against another; then a sequence of pitches, names or notes; then a
/// single thing with a pitch.
fn pitch_list(value: &Bound<'_, PyAny>) -> PyResult<Vec<RsPitch>> {
    if let Ok(pitches) = value.getattr("pitches")
        && !pitches.is_none()
    {
        return pitches
            .walk()?
            .map(|pitch| pitch_from_any(&pitch?))
            .collect();
    }
    let Ok(items) = value.walk() else {
        return Ok(vec![pitch_from_any(&value.getattr("pitch")?)?]);
    };
    let mut pitches = Vec::new();
    for item in items {
        let item = item?;
        match item.getattr("pitch") {
            Ok(pitch) if !pitch.is_none() => pitches.push(pitch_from_any(&pitch)?),
            _ => pitches.push(pitch_from_any(&item)?),
        }
    }
    Ok(pitches)
}

fn wrap_pitches(pitches: Vec<RsPitch>) -> Vec<Pitch> {
    pitches
        .into_iter()
        .map(|pitch| Pitch::wrap(pitch, false))
        .collect()
}

/// The Python source that builds music21's twenty concrete scale classes.
///
/// Each is `ConcreteScale` with the pattern of steps fixed, which is what
/// music21's own subclasses are — they differ only in the `AbstractScale`
/// they carry. Writing them as Rust types would be twenty near-identical
/// `#[pyclass]`es for no gain.
const SUBCLASSES: &str = r#"
def build(base, diatonic_base, names):
    built = {}
    for class_name, is_diatonic in names:
        parent = diatonic_base if is_diatonic else base
        namespace = {
            '__module__': 'music21.scale',
            '__qualname__': class_name,
            'scaleTypeName': class_name,
        }
        # music21 caches pitches by degree for the diatonic scales, which
        # inherit the flag, and for these two.
        if class_name in ('OctatonicScale', 'ChromaticScale'):
            namespace['usePitchDegreeCache'] = True
        built[class_name] = type(class_name, (parent,), namespace)
    return built


def build_stepped(base, module):
    def read_named(name):
        # This build's own archive where it carries one, and otherwise the
        # archive of the music21 this is installed over.
        parse = getattr(module, 'parse', None)
        if parse is None:
            try:
                from music21.scale import scala
            except ImportError:
                raise module.ScaleException(
                    f'there is no Scala archive in this build to find {name} in; '
                    'hand ScalaScale the text of the .scl file instead')
            parse = scala.parse
        return parse(name)

    class ScalaScale(base):
        def __init__(self, tonic=None, scalaString=None, **keywords):
            if (tonic is not None
                    and scalaString is None
                    and isinstance(tonic, str)
                    and (len(tonic) >= 4 or tonic.endswith('scl'))):
                scalaString = tonic
                tonic = 'C4'
            super().__init__(tonic=tonic, **keywords)
            self._scalaData = None
            self.description = None
            if scalaString is not None and scalaString.count('\n') > 3:
                data = module.ScalaData(scalaString)
                data.parse()
            elif scalaString is not None:
                data = read_named(scalaString)
                if data is None:
                    raise module.ScaleException(
                        f'Could not find a file named {scalaString} in the scala database')
            else:
                data = read_named('fj-12tet.scl')
                if data is None:
                    raise module.ScaleException(
                        'Could not find the default scala file fj-12tet.scl in the scala database')
            self._scalaData = data
            self._standOnSteps(data.getIntervalSequence(), False, 'mostCommon')
            self.type = f'Scala: {data.fileName}'

    class OctaveRepeatingScale(base):
        def __init__(self, tonic=None, intervalList=None, **keywords):
            super().__init__(tonic=tonic, **keywords)
            self._standOnSteps(intervalList if intervalList else ['m2'], True)
            self.type = 'Octave Repeating'

    class CyclicalScale(base):
        def __init__(self, tonic=None, intervalList=None, **keywords):
            super().__init__(tonic=tonic, **keywords)
            self._standOnSteps(intervalList if intervalList else ['m2'], False)
            self.type = 'Cyclical'

    class SieveScale(base):
        def __init__(self, tonic=None, sieveString='2@0', eld=1, **keywords):
            super().__init__(tonic=tonic, **keywords)
            self._standOnSieve(sieveString, eld)
            self.type = 'Sieve'

    built = {
        'OctaveRepeatingScale': OctaveRepeatingScale,
        'CyclicalScale': CyclicalScale,
        'SieveScale': SieveScale,
        'ScalaScale': ScalaScale,
    }
    for name, made in built.items():
        made.__module__ = 'music21.scale'
        made.__qualname__ = name
    return built
"#;

pub(crate) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let py = m.py();
    m.add_class::<Scale>()?;
    m.add_class::<AbstractScale>()?;
    m.add_class::<ConcreteScale>()?;
    m.add_class::<DiatonicScale>()?;

    let builder = PyModule::from_code(
        py,
        &std::ffi::CString::new(SUBCLASSES)?,
        c"music21_rs_scale_classes.py",
        c"music21_rs_scale_classes",
    )?;
    let names = PyTuple::new(
        py,
        RsScaleType::ALL
            .into_iter()
            .map(|scale_type| (scale_type.music21_name(), is_diatonic(scale_type))),
    )?;
    let built = builder
        .getattr("build")?
        .call1((
            m.getattr("ConcreteScale")?,
            m.getattr("DiatonicScale")?,
            names,
        ))?
        .cast_into::<PyDict>()?;
    for (name, class) in built.iter() {
        m.add(name.extract::<String>()?.as_str(), class)?;
    }
    // The scales that take their steps as an argument, which a name alone
    // cannot build.
    let stepped = builder
        .getattr("build_stepped")?
        .call1((m.getattr("ConcreteScale")?, m))?
        .cast_into::<PyDict>()?;
    for (name, class) in stepped.iter() {
        m.add(name.extract::<String>()?.as_str(), class)?;
    }
    Ok(())
}

/// Whether music21 builds this scale on its `DiatonicScale`: the ones of
/// seven steps, but for the rag music21 builds on `ConcreteScale`.
fn is_diatonic(kind: RsScaleType) -> bool {
    kind.degree_count() == 7 && !matches!(kind, RsScaleType::RagMarwa)
}

/// Whether music21 builds this pattern as an `AbstractDiatonicScale`, the
/// one kind that names its mode.
fn is_diatonic_mode(kind: RsScaleType) -> bool {
    match kind {
        RsScaleType::Major
        | RsScaleType::Minor
        | RsScaleType::Dorian
        | RsScaleType::Phrygian
        | RsScaleType::Lydian
        | RsScaleType::Mixolydian
        | RsScaleType::Locrian
        | RsScaleType::Hypodorian
        | RsScaleType::Hypophrygian
        | RsScaleType::Hypolydian
        | RsScaleType::Hypomixolydian
        | RsScaleType::Hypolocrian
        | RsScaleType::Hypoaeolian => true,
        RsScaleType::HarmonicMinor
        | RsScaleType::MelodicMinor
        | RsScaleType::Chromatic
        | RsScaleType::WholeTone
        | RsScaleType::Octatonic
        | RsScaleType::RagAsawari
        | RsScaleType::RagMarwa => false,
        // A pattern added to the crate later is not one of music21's modes.
        _ => false,
    }
}

/// Whether an octatonic mode is music21's first, which starts with the half
/// step: `1` or `'m2'`.
fn is_half_whole(mode: Option<&Bound<'_, PyAny>>) -> bool {
    let Some(mode) = mode else {
        return false;
    };
    mode.extract::<i64>().is_ok_and(|number| number == 1)
        || mode.extract::<String>().is_ok_and(|name| name == "m2")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_scale_type_is_named_in_the_swap_list() {
        for scale_type in RsScaleType::ALL {
            let name = scale_type.music21_name();
            assert!(
                NAMES.contains(&name),
                "{name} is a scale type the facade builds but does not install"
            );
        }
    }
}
