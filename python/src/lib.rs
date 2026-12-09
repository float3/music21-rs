//! `music21_rs`: music21-shaped Python classes over the `music21-rs` crate.
//!
//! Each class here carries music21's name, module string, constructor
//! keywords, property names and `repr`, and holds a `music21-rs` value
//! underneath. That makes the module two things at once: a Python package for
//! callers who want the crate's analysis without a Rust toolchain, and the
//! subject of `python-parity`, which imports the real music21 and runs its
//! own doctests against these classes.
//!
//! The classes are deliberately thin. Anything music21 does that the crate
//! does not is left to fail rather than reimplemented here in Python-shaped
//! Rust — the point is to expose the crate, not to build a second music21.
//!
//! The crate itself forbids unsafe code. This one cannot: music21 catches its
//! own exception base all over, and standing on a class that music21 imports
//! rather than one built here is what `Music21Exception` needs an
//! implementation by hand for. That one is the only one allowed.
#![deny(unsafe_code)]

use pyo3::prelude::*;

/// The function each facade module writes to hand a crate error to Python
/// as that module's exception class.
macro_rules! error_into {
    ($vis:vis $name:ident, $exception:ty) => {
        $vis fn $name(error: music21::Error) -> PyErr {
            // An accidental no name spells, a microtone that cannot be read
            // and an argument that was never a value raise music21's class
            // for them whichever module they came out of.
            $crate::pitch::specific_error(&error)
                .unwrap_or_else(|| <$exception>::new_err($crate::pitch::message(&error)))
        }
    };
}

/// A class of music21's that stands between its subclasses and the class
/// it extends and carries nothing of its own here: `chord.ChordBase`,
/// `tempo.TempoIndication`. It is there so that `isinstance` and
/// `issubclass` answer as in music21; built bare, it is music21's bare one.
macro_rules! middle_class {
    ($(#[$doc:meta])* $class:ident, $name:literal, $module:literal, $parent:ty) => {
        $(#[$doc])*
        #[pyo3::pyclass(name = $name, module = $module, extends = $parent, subclass)]
        #[derive(Default)]
        pub struct $class;

        #[pyo3::pymethods]
        impl $class {
            #[new]
            #[pyo3(signature = (*_arguments, **_keywords))]
            fn new(
                _arguments: &pyo3::Bound<'_, pyo3::types::PyTuple>,
                _keywords: Option<&pyo3::Bound<'_, pyo3::types::PyDict>>,
            ) -> pyo3::PyClassInitializer<Self> {
                $crate::base::built(Self)
            }
        }

        impl $crate::base::Footing for $class {
            fn under<T: pyo3::PyClass<BaseType = Self>>(value: T) -> pyo3::PyClassInitializer<T> {
                $crate::base::built(Self).add_subclass(value)
            }
        }
    };
}

mod abcformat;
mod abctranslate;
pub mod abstractscale;
pub mod aligner;
pub mod alphasearch;
pub mod analysis;
pub mod articulations;
pub mod audiosearch;
pub mod bar;
pub mod base;
pub mod base40;
pub mod braillebasic;
pub mod braillelookup;
pub mod braillenotegrouping;
pub mod brailleobjects;
pub mod braillesegment;
pub mod brailletext;
pub mod brailletranslate;
mod bundles;
mod caching;
mod chorales;
pub mod chord;
pub mod chordtables;
mod chordtools;
pub mod clef;
pub mod clercqtemperley;
mod common;
pub mod commontest;
mod converter;
pub mod converters;
mod corpora;
mod corpus;
mod corpuswork;
pub mod correlate;
pub mod defaults;
pub mod derivation;
pub mod discrete;
mod draws;
pub mod duration;
pub mod dynamics;
pub mod editorial;
pub mod enharmonics;
pub mod environment;
pub mod exceptions21;
pub mod expressions;
pub mod extractors;
mod fbchecker;
pub mod fbrules;
pub mod features;
pub mod figuredbass;
pub mod filters;
pub mod fixer;
pub mod formats;
mod freezethaw;
pub(crate) mod graph;
pub mod harmonicfunction;
pub mod harmony;
pub mod harmparser;
pub mod hartelabel;
pub mod hasher;
mod homes;
pub mod humdruminstruments;
pub mod instrument;
mod instrument_kinds;
pub mod interval;
pub mod intervalnetwork;
pub mod key;
pub mod layout;
mod lilyobjects;
mod lilytranslate;
mod m21toxml;
pub mod makenotation;
mod meibase;
pub mod metadata;
mod metadataproperties;
pub mod meter;
mod metertools;
pub mod midibase;
pub mod midipercussion;
pub mod miditranslate;
mod musedatapkg;
mod musedatatranslate;
mod musescore;
mod musicxml;
pub mod naturallanguage;
pub mod neoriemannian;
pub mod notation;
pub mod note;
mod noteworthy;
mod nwcbinary;
mod nwctranslate;
pub mod omrcorrectors;
pub mod ornamentrecognizer;
mod pedals;
pub mod percussion;
pub mod pitch;
mod plumbing;
pub mod possibility;
pub mod prebase;
pub mod primitives;
mod provide;
pub mod realizer;
pub mod realizerscale;
mod recording;
pub mod reducechords;
pub mod reduction;
pub mod repeat;
pub mod resolution;
pub mod rest;
mod richmetadata;
pub mod roman;
pub mod rtobjects;
pub mod scala;
pub mod scale;
mod scalewrite;
pub mod searchbase;
pub mod searchlyrics;
pub mod searchsegment;
pub mod searchserial;
pub mod segment;
pub mod serial;
pub mod sieve;
pub mod sites;
pub mod sorting;
pub mod spanner;
mod spelling;
pub mod spineparser;
pub mod stream;
pub mod streamenums;
pub mod streamstatus;
pub mod style;
pub mod subconverters;
pub mod tablature;
pub mod tempo;
pub mod text;
mod transcriber;
pub mod transposition;
pub mod tree;
pub mod tsvconverter;
pub mod unpitched;
pub mod variant;
mod virtualcorpus;
pub mod voiceleading;
pub mod windowed;
mod xmlsoundparser;
mod xmltom21;

pub use pitch::{Accidental, Microtone, Pitch};

/// The names each music21 module has a counterpart for here, which is what
/// [`install_into_music21`] replaces and what `python-parity`'s doctest
/// harness swaps one module at a time.
const MUSIC21_MODULES: [(&str, &[&str]); 36] = [
    ("music21.pitch", pitch::NAMES),
    ("music21.interval", interval::NAMES),
    ("music21.note", note::NAMES),
    ("music21.duration", duration::NAMES),
    ("music21.chord", chord::NAMES),
    ("music21.chord.tables", chordtables::NAMES),
    ("music21.key", key::NAMES),
    ("music21.serial", serial::NAMES),
    ("music21.tie", notation::TIE_NAMES),
    ("music21.volume", notation::VOLUME_NAMES),
    ("music21.beam", notation::BEAM_NAMES),
    ("music21.scale", scale::NAMES),
    ("music21.roman", roman::NAMES),
    ("music21.figuredBass.notation", figuredbass::NAMES),
    ("music21.figuredBass.possibility", possibility::NAMES),
    ("music21.figuredBass.realizerScale", realizerscale::NAMES),
    ("music21.figuredBass.rules", fbrules::NAMES),
    ("music21.figuredBass.resolution", resolution::NAMES),
    ("music21.figuredBass.segment", segment::NAMES),
    ("music21.tempo", tempo::NAMES),
    ("music21.voiceLeading", voiceleading::NAMES),
    ("music21.harmony", harmony::INSTALLED_NAMES),
    ("music21.dynamics", dynamics::NAMES),
    ("music21.sieve", sieve::NAMES),
    ("music21.meter.core", meter::CORE_NAMES),
    ("music21.meter.base", meter::NAMES),
    ("music21.instrument", instrument::NAMES),
    ("music21.midi.percussion", midipercussion::NAMES),
    ("music21.clef", clef::NAMES),
    ("music21.articulations", articulations::NAMES),
    ("music21.expressions", expressions::NAMES),
    ("music21.analysis.neoRiemannian", neoriemannian::NAMES),
    ("music21.analysis.enharmonics", enharmonics::NAMES),
    ("music21.analysis.harmonicFunction", harmonicfunction::NAMES),
    ("music21.analysis.transposition", transposition::NAMES),
    ("music21.text", text::INSTALLED_NAMES),
];

/// music21's `Music21DeprecationWarning` where music21 is there, and
/// Python's `DeprecationWarning` where not.
fn deprecation_category(py: Python<'_>) -> PyResult<Bound<'_, PyAny>> {
    py.import("music21.exceptions21")
        .and_then(|module| module.getattr("Music21DeprecationWarning"))
        .or_else(|_| {
            py.import("builtins")
                .and_then(|module| module.getattr("DeprecationWarning"))
        })
}

/// A deprecation warning on every call, as music21 gives one from inside a
/// member rather than through `common.deprecated`.
pub(crate) fn warn_deprecated(py: Python<'_>, message: &str) -> PyResult<()> {
    py.import("warnings")?
        .call_method1("warn", (message, deprecation_category(py)?, 2))?;
    Ok(())
}

/// Writes an attribute as `object.__setattr__` does: through the first
/// data descriptor the class chain has under the name, else into the
/// object's dictionary. Python 3.9 and 3.10 refuse `object.__setattr__`
/// itself on an object whose class sets attributes in Rust.
pub(crate) fn plain_setattr(
    object: &Bound<'_, PyAny>,
    name: &str,
    value: &Bound<'_, PyAny>,
) -> PyResult<()> {
    let classes = object.get_type().getattr("__mro__")?;
    for class in classes.try_iter()? {
        let members = class?.getattr("__dict__")?;
        if !members.contains(name)? {
            continue;
        }
        let found = members.get_item(name)?;
        if let Some(setter) = found.get_type().getattr_opt("__set__")? {
            setter.call1((found, object, value))?;
            return Ok(());
        }
        break;
    }
    object.getattr("__dict__")?.set_item(name, value)
}

/// A flag read for its truth, as music21 reads one with `if inPlace:`, so
/// `1`, `0` and `None` do for `True` and `False`. A string is refused:
/// `'False'` is true in Python, and taking it would hide the mistake.
pub(crate) fn truthy(value: &Bound<'_, PyAny>) -> PyResult<bool> {
    if value.is_instance_of::<pyo3::types::PyString>()
        || value.is_instance_of::<pyo3::types::PyBytes>()
    {
        let shown = value.repr()?.to_string();
        return Err(pyo3::exceptions::PyTypeError::new_err(format!(
            "a flag is True or False, not the text {shown}"
        )));
    }
    value.is_truthy()
}

/// [`truthy`] for a flag whose `None` means it was not said.
pub(crate) fn truthy_or_none(value: &Bound<'_, PyAny>) -> PyResult<Option<bool>> {
    if value.is_none() {
        return Ok(None);
    }
    truthy(value).map(Some)
}

/// music21's `common.deprecated`: one warning per process, the first time
/// the member is called.
pub(crate) fn warn_deprecated_once(
    py: Python<'_>,
    warned: &std::sync::atomic::AtomicBool,
    message: &str,
) -> PyResult<()> {
    if warned.swap(true, std::sync::atomic::Ordering::Relaxed) {
        return Ok(());
    }
    warn_deprecated(py, message)
}

/// An argument that may not have been given at all, which is not the same
/// thing as one given as `None`.
///
/// pyo3 hands `None` for both, and normally that is exactly right. It is not
/// where music21 has deprecated passing `None` — `KeySignature(sharps=None)`
/// warns and `KeySignature()` does not — so those keywords take one of these
/// instead, and the default in the signature is the argument nobody wrote.
pub(crate) struct Given<'py>(pub(crate) Option<Bound<'py, PyAny>>);

impl<'py> FromPyObject<'_, 'py> for Given<'py> {
    type Error = PyErr;

    fn extract(value: pyo3::Borrowed<'_, 'py, PyAny>) -> Result<Self, Self::Error> {
        Ok(Self(Some(value.to_owned())))
    }
}

impl<'py> Given<'py> {
    /// Whether the argument was written as `None`, rather than left out.
    pub(crate) fn written_as_none(&self) -> bool {
        self.0.as_ref().is_some_and(|value| value.is_none())
    }

    /// The argument, where one was given and it says something.
    pub(crate) fn value(&self) -> Option<&Bound<'py, PyAny>> {
        self.0.as_ref().filter(|value| !value.is_none())
    }
}

/// music21's own coercion of a number written some other way.
///
/// Its setters are `int(value)` and `float(value)`, so a score reader that
/// hands an octave over as the string it read from the file gets a number.
/// Refusing one where music21 accepts it is a difference nobody asked for.
pub(crate) fn as_int(value: &Bound<'_, PyAny>) -> PyResult<i32> {
    if let Ok(number) = value.extract::<i32>() {
        return Ok(number);
    }
    value
        .py()
        .import("builtins")?
        .getattr("int")?
        .call1((value,))?
        .extract()
}

/// A copy of a facade value as an instance of the class it was asked on,
/// so that a Python subclass of a facade class copies as itself.
///
/// A pyo3 method returning `Self` builds the base class, which for an
/// installed facade would drop the music21 half of the object and leave a
/// copy no stream would take. Allocating through `cls.__new__(cls)` keeps
/// the class, and the state is written into it afterwards.
pub(crate) fn copy_as_same_type<'py, T>(
    slf: &Bound<'py, T>,
    value: T,
) -> PyResult<Bound<'py, PyAny>>
where
    T: pyo3::PyClass<Frozen = pyo3::pyclass::boolean_struct::False>,
    T::BaseType: base::Footing,
{
    let py = slf.py();
    let class = slf.as_any().get_type();
    // A plain facade object is the whole of itself: nothing was installed into
    // music21, so there is no music21 half to start. Going through the helper
    // for one would import music21, and the wheel has to work for someone who
    // installed only the wheel.
    if class.is(T::type_object(py)) {
        let copy = Bound::new(py, base::built(value))?.into_any();
        base::copied_from(slf.as_any(), &copy)?;
        return Ok(copy);
    }
    // Through the helper, so that the copy gets the music21 half started as
    // a fresh object of that class would: `__new__` alone leaves an object
    // with no sites for a stream to hold it by.
    let copy = blank_installed(class.as_any())?;
    *copy.cast::<T>()?.borrow_mut() = value;
    base::copied_from(slf.as_any(), &copy)?;
    carry_attributes(slf.as_any(), &copy)?;
    Ok(copy)
}

/// Gives a copy of a Python subclass's object the attributes that subclass
/// set on the original, as music21's `deepcopy` does: `Harte('C:maj')`
/// transposed is still a `Harte` with a label. Only a class from outside
/// music21 has attributes of its own to carry, and only what the copy does
/// not already have is carried, so a music21 half started fresh for the copy
/// keeps its own sites and offset; `_cache` is left behind as music21's
/// `deepcopy` leaves it.
fn carry_attributes(source: &Bound<'_, PyAny>, copy: &Bound<'_, PyAny>) -> PyResult<()> {
    let py = source.py();
    let module: String = source.get_type().getattr("__module__")?.extract()?;
    if module == "music21" || module.starts_with("music21.") || module.starts_with("music21_rs") {
        return Ok(());
    }
    let (Ok(from), Ok(into)) = (source.getattr("__dict__"), copy.getattr("__dict__")) else {
        return Ok(());
    };
    let deepcopy = py.import("copy")?.getattr("deepcopy")?;
    for (key, value) in from.cast::<pyo3::types::PyDict>()?.iter() {
        if key.ne("_cache")? && !into.contains(&key)? {
            into.set_item(key, deepcopy.call1((value,))?)?;
        }
    }
    Ok(())
}

/// Records where a new object came from, as music21's own methods do.
///
/// `n.transpose('P5')` hands back a copy, and music21 writes on the copy
/// what it was made from and how; its own streams read that back — a
/// deepcopy of a stream moves its spanners onto the copies by it — and the
/// context search follows it. A thing no stream holds keeps no derivation,
/// and nothing is written on one.
pub(crate) fn derived_from(
    made: &Bound<'_, PyAny>,
    origin: &Bound<'_, PyAny>,
    method: &str,
) -> PyResult<()> {
    let Ok(derivation) = made.getattr("derivation") else {
        return Ok(());
    };
    if derivation.is_none() {
        return Ok(());
    }
    derivation.setattr("origin", origin)?;
    derivation.setattr("method", method)?;
    Ok(())
}

/// The class music21 now has under a name, where one of ours was installed
/// there.
///
/// A facade that builds a new object of its own kind has to build one of
/// these: music21 will only hold the installed class, and a pickle looking
/// the class up by name finds it and not the bare facade.
/// music21's own class for one of its light named tuples, or one built
/// here where music21 cannot be asked for it.
///
/// Two of music21's modules have a `SearchMatch`, and a named tuple of a
/// few values is nothing musical, so neither is replaced: the better class
/// is music21's own -- it carries music21's `repr` and its `_DOC_ATTR` --
/// and a wheel with no music21 beside it answers a plain `namedtuple` of
/// the same name and fields, which is what music21 builds its own out of.
pub(crate) fn music21_or_namedtuple<'py>(
    py: Python<'py>,
    module: &str,
    name: &str,
    fields: &str,
    built: &'static pyo3::sync::PyOnceLock<Py<PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    if let Some(installed) = installed_class(py, module, name) {
        return Ok(installed);
    }
    if let Ok(found) = py.import(module).and_then(|module| module.getattr(name)) {
        return Ok(found);
    }
    let class = built.get_or_try_init(py, || -> PyResult<Py<PyAny>> {
        let made = py
            .import("collections")?
            .getattr("namedtuple")?
            .call1((name, fields))?;
        made.setattr("__module__", module)?;
        Ok(made.unbind())
    })?;
    Ok(class.bind(py).clone())
}

pub(crate) fn installed_class<'py>(
    py: Python<'py>,
    module: &str,
    name: &str,
) -> Option<Bound<'py, PyAny>> {
    let helper = built_helper(py)?;
    if let Some(found) = known_installed()
        .get(module)
        .and_then(|names| names.get(name))
    {
        return found.as_ref().map(|class| class.bind(py).clone());
    }
    let found = helper
        .getattr("installed")
        .ok()?
        .get_item((module, name))
        .ok();
    known_installed()
        .entry(module.to_owned())
        .or_default()
        .insert(
            name.to_owned(),
            found.as_ref().map(|class| class.clone().unbind()),
        );
    found
}

/// Whether `install_into_music21` has run: music21's own classes have
/// been replaced, so music21's code is what reads the package's answers.
pub(crate) fn music21_installed(py: Python<'_>) -> bool {
    built_helper(py)
        .and_then(|helper| helper.getattr("installed").ok())
        .is_some_and(|installed| installed.len().is_ok_and(|count| count > 0))
}

/// What [`installed_class`] has found, by module and name, absent ones
/// included.
///
/// Every object a facade hands out asks, and asking the helper's dictionary
/// builds two strings, hashes them and a tuple of them each time: a tenth of
/// what a chord's notes cost. Installing a class forgets all of it.
static INSTALLED_BY_NAME: std::sync::LazyLock<std::sync::Mutex<InstalledByName>> =
    std::sync::LazyLock::new(Default::default);

type InstalledByName =
    std::collections::HashMap<String, std::collections::HashMap<String, Option<Py<PyAny>>>>;

/// The table [`INSTALLED_BY_NAME`] holds, locked.
fn known_installed() -> std::sync::MutexGuard<'static, InstalledByName> {
    INSTALLED_BY_NAME
        .lock()
        .unwrap_or_else(|held| held.into_inner())
}

/// Forgets what [`installed_class`] found, since a class has been installed.
fn forget_installed() {
    known_installed().clear();
}

/// A class music21's own streams will hold for this name, where nothing
/// has been installed.
///
/// The installed class where there is one. Otherwise, and **only where
/// music21 has already been imported**, the same subclass installing would
/// build -- built once and bound into nothing, so music21 is untouched.
/// The guard is that music21 is already in `sys.modules` rather than that
/// it could be imported: a wheel standing on its own must not pull the
/// whole of music21 in to build a note, which is the point of it.
pub(crate) fn holdable_class<'py>(
    py: Python<'py>,
    module: &str,
    name: &str,
) -> Option<Bound<'py, PyAny>> {
    if let Some(installed) = installed_class(py, module, name) {
        return Some(installed);
    }
    let modules = py.import("sys").ok()?.getattr("modules").ok()?;
    if !modules.contains(module).unwrap_or(false) {
        return None;
    }
    let facade = py
        .import("music21_rs")
        .or_else(|_| py.import("music21_rs_facade"))
        .ok()?
        .getattr(name)
        .ok()?;
    let module = modules.get_item(module).ok()?;
    if is_provided(&module) {
        return None;
    }
    let original = module.getattr(name).ok()?;
    install_helper(py)
        .ok()?
        .getattr("holdable_class")
        .ok()?
        .call1((facade, original))
        .ok()
}

/// music21's own module of this name, and an `ImportError` where music21
/// has none to give.
///
/// Every member that asks music21 for something of its own -- `roman`'s
/// cache of keys, `base`'s `Groups` -- asks through this. Where
/// `provide_music21` answers `import music21`, the module that comes back
/// is this package's classes and not music21's, and has none of what was
/// asked for; it is passed over, so the member does what it does with no
/// music21 at all.
pub(crate) fn real_music21<'py>(py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyModule>> {
    let module = py.import(name)?;
    if is_provided(&module) {
        return Err(pyo3::exceptions::PyImportError::new_err(format!(
            "{name} is music21-rs's own, provided for music21"
        )));
    }
    Ok(module)
}

/// music21's own module of this name where music21 is already loaded,
/// and not one `provide_music21` built. Asking costs no import: a wheel
/// standing alone must not load music21 just to see whether it could.
pub(crate) fn loaded_music21<'py>(py: Python<'py>, name: &str) -> Option<Bound<'py, PyModule>> {
    let module = py
        .import("sys")
        .ok()?
        .getattr("modules")
        .ok()?
        .get_item(name)
        .ok()?;
    if is_provided(&module) {
        return None;
    }
    module.cast_into::<PyModule>().ok()
}

/// The package pickles reach this one's helpers through, set as the
/// module registers: `music21_rs` for the wheel and for the crate linked
/// in as `music21_rs`, the facade's own name under `python-parity`.
static PACKAGE_NAME: std::sync::OnceLock<String> = std::sync::OnceLock::new();

/// The name [`PACKAGE_NAME`] holds, `music21_rs` before registration.
pub(crate) fn package_name(_py: Python<'_>) -> &'static str {
    PACKAGE_NAME.get().map_or("music21_rs", String::as_str)
}

/// Whether a module is one `provide_music21` built rather than music21's.
fn is_provided(module: &Bound<'_, PyAny>) -> bool {
    module
        .getattr("__spec__")
        .and_then(|spec| spec.getattr("origin"))
        .and_then(|origin| origin.extract::<String>())
        .is_ok_and(|origin| origin == "music21-rs")
}

/// music21's own `editorial` for an object that really is one of its
/// `Music21Object`s, which is what an installed class's object is.
///
/// **music21's `Editorial` is the better class and must be the one that
/// answers wherever music21 is there to ask.** It is a dict subclass
/// carrying the whole dict API -- music21's own `tsvConverter` calls
/// `update` on one -- and music21 keeps it in `_editorial`, which its
/// copying carries along; the package's own stand-in has neither, so a
/// copied note lost what was written on it and music21's figured-bass
/// realizer could not read back the `notationString` it had just written.
/// The package's `Editorial` is for a caller with no music21 at all, which
/// is the same bargain `style.Style` strikes.
pub(crate) fn music21_editorial<'py>(
    object: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let py = object.py();
    let Ok(base) = crate::real_music21(py, "music21.base") else {
        return Ok(None);
    };
    let class = base.getattr("Music21Object")?;
    if !object.is_instance(&class)? {
        return Ok(None);
    }
    // The property itself, read off the class, so music21's getter runs
    // rather than whichever member stands first in the installed class's
    // own chain -- which is this package's.
    Ok(Some(
        class
            .getattr("editorial")?
            .call_method1("__get__", (object,))?,
    ))
}

/// Whether an object has editorial information as music21's own
/// `hasEditorialInformation` answers, where the object is one of music21's
/// elements: `None` where it is this package's own, which answers itself.
pub(crate) fn music21_has_editorial(object: &Bound<'_, PyAny>) -> PyResult<Option<bool>> {
    let py = object.py();
    let Ok(base) = crate::real_music21(py, "music21.base") else {
        return Ok(None);
    };
    let class = base.getattr("Music21Object")?;
    if !object.is_instance(&class)? {
        return Ok(None);
    }
    let answer = class
        .getattr("hasEditorialInformation")?
        .call_method1("__get__", (object,))?;
    Ok(Some(answer.is_truthy()?))
}

/// The class a module of music21's names: the installed one where this
/// package stands in for music21's, and the package's own otherwise.
///
/// Building an object by *calling* the class rather than filling a blank
/// one in is how a member hands back something a caller built: music21's
/// `Interval(n1, n2)` reads the two notes and keeps them, and that is the
/// object `Segmenter.getIntervalList` answers with.
pub(crate) fn class_of<'py>(
    py: Python<'py>,
    module: &str,
    name: &str,
) -> PyResult<Bound<'py, PyAny>> {
    match installed_class(py, module, name) {
        Some(class) => Ok(class),
        None => py
            .import("music21_rs")
            .or_else(|_| py.import("music21_rs_facade"))?
            .getattr(name),
    }
}

/// A Python object's items, one at a time, never asking how many there are.
///
/// Collecting pyo3's own iterator asks the object for its length after the
/// first item, and music21's `StreamIterator` answers by walking itself from
/// the start -- so its first item came out twice: `Chord(s.notes)` held its
/// first note twice. Everything here iterates a Python object through this.
pub(crate) struct Walk<'py>(Bound<'py, pyo3::types::PyIterator>);

impl<'py> Iterator for Walk<'py> {
    type Item = PyResult<Bound<'py, PyAny>>;

    fn next(&mut self) -> Option<Self::Item> {
        self.0.next()
    }
}

/// [`Walk`] for any Python object.
pub(crate) trait Walkable<'py> {
    /// The object's items, one at a time; an error for an object that has
    /// none to give.
    fn walk(&self) -> PyResult<Walk<'py>>;
}

impl<'py> Walkable<'py> for Bound<'py, PyAny> {
    fn walk(&self) -> PyResult<Walk<'py>> {
        Ok(Walk(self.try_iter()?))
    }
}

/// music21's own `Music21Exception`, as a type these classes can be built on.
///
/// Every exception music21 raises is one of these, and its own code catches
/// that base all over: its MusicXML reader tries the mode a score names for
/// its key signature and lets a bad one go by catching it. An exception of
/// ours that was not one of these would not be caught, and the reader would
/// fail on a score it can read. Where music21 is not there to be imported —
/// the wheel used on its own — a plain `Exception` stands in.
pub struct Music21Exception;

#[allow(deprecated)]
#[allow(unsafe_code)]
unsafe impl pyo3::type_object::PyTypeInfo for Music21Exception {
    const NAME: &'static str = "Music21Exception";
    const MODULE: Option<&'static str> = Some("music21.exceptions21");

    fn type_object_raw(py: Python<'_>) -> *mut pyo3::ffi::PyTypeObject {
        static TYPE_OBJECT: pyo3::sync::PyOnceLock<Py<pyo3::types::PyType>> =
            pyo3::sync::PyOnceLock::new();
        TYPE_OBJECT
            .get_or_init(py, || {
                py.import("music21.exceptions21")
                    .and_then(|module| module.getattr("Music21Exception"))
                    .and_then(|class| Ok(class.cast_into::<pyo3::types::PyType>()?))
                    .map(pyo3::Bound::unbind)
                    .unwrap_or_else(|_| py.get_type::<pyo3::exceptions::PyException>().unbind())
            })
            .as_ptr()
            .cast()
    }
}

/// What `__reduce__` hands back: the function that makes a blank object of
/// the right class, the module and name to make it under, and the state to
/// write into it.
pub(crate) type Pickled = (Py<PyAny>, (String, String), Py<PyAny>);

/// A facade object's musical half, written out as text a pickle can carry.
///
/// music21 freezes a score by pickling it, and an object of one of these
/// classes carries its state in Rust where a pickle cannot see it. Writing
/// it out is how it survives the round trip; the Python half of an installed
/// object, which is the offset and the sites, pickles itself as it always
/// did.
pub(crate) fn written_state<T>(value: &T) -> PyResult<String>
where
    T: serde::Serialize,
{
    serde_json::to_string(value).map_err(|error| {
        pyo3::exceptions::PyValueError::new_err(format!("cannot write this out: {error}"))
    })
}

/// The same read back.
pub(crate) fn read_state<T>(text: &str) -> PyResult<T>
where
    T: serde::de::DeserializeOwned,
{
    serde_json::from_str(text).map_err(|error| {
        pyo3::exceptions::PyValueError::new_err(format!("cannot read this back: {error}"))
    })
}

/// How a facade object is pickled: rebuilt by calling its own class with no
/// arguments, then told what it was.
///
/// The musical half lives in Rust where a pickle cannot see it, so it is
/// written out as text; the Python half of an installed object — the offset,
/// the sites, everything music21 keeps — goes along as its own dictionary.
pub(crate) fn pickled<T, V>(slf: &Bound<'_, T>, value: &V) -> PyResult<Pickled>
where
    T: pyo3::PyClass,
    V: serde::Serialize,
{
    pickled_extra(slf, value, None)
}

/// The same, for a facade that holds Python objects of its own.
///
/// A note's ornaments and marks are plain Python objects the crate does not
/// model, kept in the facade rather than in the object's `__dict__`, so a
/// pickle that carried only the two halves would thaw a note with no
/// articulations on it — and music21 freezes every score it parses.
pub(crate) fn pickled_extra<T, V>(
    slf: &Bound<'_, T>,
    value: &V,
    extra: Option<&Bound<'_, pyo3::types::PyDict>>,
) -> PyResult<Pickled>
where
    T: pyo3::PyClass,
    V: serde::Serialize,
{
    let py = slf.py();
    // Not the class itself: a pickle carrying a class carries its module
    // and its name, and in another process — joblib starts one to measure a
    // score's features — that name is still music21's own class, which
    // cannot read what this wrote. So the pickle carries the name and a
    // function of ours that puts the class there before reading it.
    let class = slf.as_any().get_type();
    let module = class
        .getattr("__module__")
        .and_then(|module| module.extract::<String>())
        .unwrap_or_default();
    let name = class
        .getattr("__qualname__")
        .and_then(|name| name.extract::<String>())
        .unwrap_or_default();
    let thaw = py
        .import("music21_rs")
        .or_else(|_| py.import("music21_rs_facade"))?
        .getattr("_thawed")?
        .unbind();
    let written = written_state(value)?;
    // The Python half is music21's own: everything it keeps on the object,
    // with the two fields it never freezes emptied, as `Music21Object`
    // freezes it.
    let carried = match slf.as_any().getattr("__dict__") {
        Ok(carried) => {
            let copied = carried.call_method0("copy")?;
            copied.set_item("_derivation", py.None())?;
            copied.set_item("_activeSite", py.None())?;
            copied.unbind()
        }
        Err(_) => py.None(),
    };
    let extra = match extra {
        Some(extra) => extra.clone().into_any().unbind(),
        None => py.None(),
    };
    let state = (written, carried, extra)
        .into_pyobject(py)?
        .into_any()
        .unbind();
    Ok((thaw, (module, name), state))
}

/// The other end of a pickle: a blank object of the class music21 has under
/// that name, with these classes put in place first if they are not there.
///
/// A score frozen with the crate installed can only be read back with the
/// crate installed — the objects in it are these classes — so a process that
/// has not installed them installs them now. That is what lets a score cross
/// into a worker process, which is how music21's own feature extraction runs.
#[pyfunction]
#[pyo3(name = "_thawed")]
fn thawed(py: Python<'_>, module: &str, name: &str) -> PyResult<Py<PyAny>> {
    // With no music21 to import the module from, the class is this wheel's
    // own, under the name it was written with.
    if py.import(module).is_err() {
        let wheel = py
            .import("music21_rs")
            .or_else(|_| py.import("music21_rs_facade"))?;
        let class = wheel.getattr(name)?;
        return Ok(blank_installed(&class)?.unbind());
    }
    // **Nothing is installed to read a pickle.** This used to install the
    // whole of `MUSIC21_MODULES` wherever nothing was installed yet, on the
    // grounds that a process which had never installed them — joblib starts
    // one to measure a score's features — could not read a score at all
    // otherwise. `holdable_class` below is that, one name at a time and
    // bound into nothing, so the score reads and music21 is left as it was.
    //
    // Installing was far too much for what a thaw needs. One
    // `pickle.loads` of a single note reconfigured the whole process: every
    // object built afterwards came back an installed class carrying
    // music21's machinery, so `analysis.attributeCount` over a measure
    // began counting its clef and its meter as lengths of nought, and the
    // wheel's own answers changed under a caller who had installed nothing
    // and asked for nothing.
    // A class of ours that was registered but never installed — music21
    // does something with it that this does not — is still the class the
    // module has under that name, and still what was written out.
    // Then a class of this wheel's own under that module and name, which
    // music21 has one of too but which was never installed over it -- an
    // instrument -- and only then music21's.
    let wheel = py
        .import("music21_rs")
        .or_else(|_| py.import("music21_rs_facade"))?;
    let ours = wheel.getattr(name).ok().filter(|class| {
        class
            .getattr("__module__")
            .and_then(|written| written.extract::<String>())
            .is_ok_and(|written| written == module)
    });
    // `holdable_class` and not `installed_class`: a module
    // `install_into_music21` does not carry has nothing installed under it,
    // and the bare facade this would otherwise fall back to is not a
    // `Music21Object` -- so music21's own streams refuse it and a score
    // cached while that class was swapped into music21 could be thawed by
    // nobody. A suite swapping `music21.bar` and parsing a corpus score did
    // exactly that, and `zz_corpus_cache` is what reads it back.
    let Some(class) = holdable_class(py, module, name).or(ours).or_else(|| {
        py.import(module)
            .and_then(|module| module.getattr(name))
            .ok()
    }) else {
        return Err(pyo3::exceptions::PyValueError::new_err(format!(
            "{module}.{name} is not one of these classes"
        )));
    };
    Ok(blank_installed(&class)?.unbind())
}

/// The other half of that: what the object was, read back, with the Python
/// half put where it was.
pub(crate) fn unpickled<T, V>(slf: &Bound<'_, T>, state: &Bound<'_, PyAny>) -> PyResult<Option<V>>
where
    T: pyo3::PyClass,
    V: serde::de::DeserializeOwned,
{
    unpickled_extra(slf, state).map(|(value, _)| value)
}

/// The same, handing back whatever Python objects the facade froze beside
/// its two halves.
#[allow(clippy::type_complexity)]
pub(crate) fn unpickled_extra<T, V>(
    slf: &Bound<'_, T>,
    state: &Bound<'_, PyAny>,
) -> PyResult<(Option<V>, Option<Py<PyAny>>)>
where
    T: pyo3::PyClass,
    V: serde::de::DeserializeOwned,
{
    let py = slf.py();
    let read = state
        .extract::<(String, Py<PyAny>, Py<PyAny>)>()
        .or_else(|_| {
            state
                .extract::<(String, Py<PyAny>)>()
                .map(|(written, carried)| (written, carried, py.None()))
        });
    let Ok((written, carried, extra)) = read else {
        // Not one of ours: music21 freezes its own state as a plain
        // dictionary of attributes, which is what this is.
        music21_state(slf.as_any(), state)?;
        return Ok((None, None));
    };
    if !carried.is_none(py)
        && let Ok(own) = slf.as_any().getattr("__dict__")
    {
        own.call_method1("update", (carried,))?;
    }
    let extra = (!extra.is_none(py)).then_some(extra);
    read_state(&written).map(|value| (Some(value), extra))
}

/// music21's own pickled state put on an installed object: each attribute
/// the class keeps behind a property of its name, or of its name without
/// music21's leading underscore (`_duration` for `duration`), goes through
/// that property, so the value reaches the Rust side; the rest goes in
/// `__dict__`, as music21 keeps it.
fn music21_state(object: &Bound<'_, PyAny>, state: &Bound<'_, PyAny>) -> PyResult<()> {
    let Ok(state) = state.cast::<pyo3::types::PyDict>() else {
        return Ok(());
    };
    let own = object.getattr("__dict__").ok();
    let class = object.get_type();
    for (key, value) in state.iter() {
        let name: String = key.extract()?;
        let through = [name.as_str(), name.trim_start_matches('_')]
            .into_iter()
            .find(|candidate| is_data_property(&class, candidate));
        if let Some(through) = through
            && object.setattr(through, &value).is_ok()
        {
            continue;
        }
        if let Some(own) = &own {
            own.set_item(&key, &value)?;
        }
    }
    Ok(())
}

/// Whether `class` has a property of this name that can be set: a data
/// descriptor, such as a pyo3 getter and setter or a Python `property`.
fn is_data_property(class: &Bound<'_, pyo3::types::PyType>, name: &str) -> bool {
    if name.is_empty() {
        return false;
    }
    let Ok(found) = class.getattr(name) else {
        return false;
    };
    let kind = found.get_type();
    kind.hasattr("__set__").unwrap_or(false) && !found.is_callable()
}

/// A new facade object, as the class music21 now has under that name.
///
/// Every object a facade builds has to be one of the installed classes where
/// there is one: music21 will hold nothing else, `isinstance` reads it as
/// what it replaced, and a pickle looking the class up by module and name
/// finds the installed one and refuses anything else. Where nothing has been
/// installed — the wheel on its own — the bare facade is what there is.
pub(crate) fn installed_new<T>(
    py: Python<'_>,
    module: &str,
    name: &str,
    value: T,
) -> PyResult<Py<T>>
where
    T: pyo3::PyClass<Frozen = pyo3::pyclass::boolean_struct::False>,
    T::BaseType: base::Footing,
{
    let Some(class) = installed_class(py, module, name) else {
        return Py::new(py, base::built(value));
    };
    filled_blank(&class, value)
}

/// A blank of `class` holding `value`.
///
/// The facade's `__new__` builds a default object for the blank, which is
/// then thrown away: for a note, a pitch parsed and a second installed
/// object built around it. So `value` waits in [`PENDING`] for a `__new__`
/// that knows to take it, and is written in afterwards only where nothing
/// took it.
fn filled_blank<T>(class: &Bound<'_, PyAny>, value: T) -> PyResult<Py<T>>
where
    T: pyo3::PyClass<Frozen = pyo3::pyclass::boolean_struct::False>,
{
    // Whatever an outer blank left waiting is put back: a `__new__` that
    // does not take its value may build objects of its own.
    let outer = PENDING.replace(Some(Box::new(value)));
    let object = blank_installed(class);
    let left = PENDING.replace(outer);
    let object = object?;
    let cell = object.cast::<T>()?;
    if let Some(Ok(value)) = left.map(|left| left.downcast::<T>()) {
        *cell.borrow_mut() = *value;
    }
    Ok(cell.clone().unbind())
}

thread_local! {
    /// The value [`filled_blank`] is building an object around.
    static PENDING: std::cell::Cell<Option<Box<dyn std::any::Any>>> =
        const { std::cell::Cell::new(None) };
}

/// The value an installed object is being built around, for a facade's
/// `__new__` to take instead of building a default one; `None` when it is
/// called for anything else.
pub(crate) fn take_pending<T: 'static>() -> Option<T> {
    let held = PENDING.take()?;
    match held.downcast::<T>() {
        Ok(value) => Some(*value),
        Err(other) => {
            PENDING.set(Some(other));
            None
        }
    }
}

/// The same as [`installed_new`], but building a class music21's own
/// streams will hold where nothing has been installed.
///
/// Only the builder of music21's streams asks for this: everywhere else a
/// facade builds an object of its own kind, and the object it builds should
/// be of the class music21 *has*, which with nothing installed is the bare
/// one. Handing those paths a subclass of music21's instead broke copying a
/// chord symbol, whose `__deepcopy__` then took music21's branch for a half
/// the copy had not been given.
pub(crate) fn holdable_new<T>(py: Python<'_>, module: &str, name: &str, value: T) -> PyResult<Py<T>>
where
    T: pyo3::PyClass<Frozen = pyo3::pyclass::boolean_struct::False>,
    T::BaseType: base::Footing,
{
    let Some(class) = holdable_class(py, module, name) else {
        return Py::new(py, base::built(value));
    };
    filled_blank(&class, value)
}

/// A blank instance of an installed class, with its music21 half started.
///
/// The helper is built on music21 being there to import. Where it is not —
/// the wheel on its own — nothing can have been installed either, since
/// installing reads music21's own classes to build on; so the class here is
/// the bare facade, whose whole blank is `__new__`. A copy made in that
/// process must not fail for the want of a half it does not have.
pub(crate) fn blank_installed<'py>(class: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let py = class.py();
    let Some(helper) = built_helper(py) else {
        return class.getattr("__new__")?.call1((class,));
    };
    BLANK
        .get_or_try_init(py, || helper.getattr("blank").map(Bound::unbind))?
        .bind(py)
        .call1((class,))
}

/// The helper's `blank`, looked up once rather than on every object built.
static BLANK: pyo3::sync::PyOnceLock<Py<PyAny>> = pyo3::sync::PyOnceLock::new();

/// The Python half of installing a facade class into music21.
///
/// music21 keeps a score as `Stream`s of `Music21Object`s, and refuses to
/// hold anything else: an object with no offset, no sites and no place in a
/// class hierarchy is not something it can put at a point in time. That
/// machinery — sites, contexts, derivations, offsets relative to a container
/// — is exactly what this crate does not model and does not want to, so a
/// facade class is installed as a Python subclass of the facade *and* of the
/// music21 class it replaces.
///
/// Inheriting the class being replaced is what makes music21's own
/// `isinstance` checks work — `Stream.pitches` asks whether each element is a
/// `GeneralNote` — but it would also let a member the facade has not ported
/// fall through to music21's implementation of it, and the doctest scores
/// would stop meaning what they say. So it does not: every public member
/// music21 defines below `Music21Object` that the facade does not define is
/// *blocked* on the installed class, and raises `AttributeError` as it did
/// when the facade replaced the class outright.
///
/// `Music21Object` itself is never blocked. Sites, contexts, derivations and
/// offsets are the container machinery, and using music21's is the whole
/// point of inheriting from it.
const INSTALL_HELPER: &str = r#"
import copy as _copy
import sys

from music21 import base as _base
from music21 import derivation as _derivation
from music21 import style as _style

# What `Music21Object._deepcopySubclassable` leaves behind: where the object
# sat, what it was derived from, and what it had worked out about both.
_NOT_COPIED = frozenset(('_derivation', '_activeSite', '_sites', '_cache'))

# music21's own plumbing, which every one of its classes is built on and
# none of which says anything musical: what an object reports itself as,
# where it is drawn, what an editor wrote about it, and the slots machinery
# underneath both. Inheriting it is the point of installing a class at all —
# it is `Music21Object` for the things a stream does not hold.
_MACHINERY = frozenset((
    'ProtoM21Object',
    'StyleMixin',
    'SlottedObjectMixin',
    'EqualSlottedObjectMixin',
))


def machinery_of(original, facade):
    """The plumbing classes `original` is built on, in its own order.

    One at a time, because not all of them can be a base of a pyo3 class:
    `StyleMixin` has real `__slots__` and will not share an instance layout
    with one. Taking the rest anyway is the difference between a beam that
    knows its own slots and one that knows nothing.
    """
    taken = (facade,)
    for ancestor in original.__mro__:
        if ancestor.__name__ not in _MACHINERY:
            continue
        if not getattr(ancestor, '__module__', '').startswith('music21'):
            continue
        try:
            type('probe', taken + (ancestor,), {})
        except TypeError:
            continue
        taken += (ancestor,)
    return taken


def rebind(original, installed):
    """Replace a class everywhere music21 has already bound it.

    music21 is fully imported before any of this runs, and a module that
    wrote `from music21.duration import Duration` at the top holds the class
    it had then — `music21.base` is one of them, and every object it builds
    would go on being the old class. Those bindings are replaced too.
    """
    for module in list(sys.modules.values()):
        if module is None:
            continue
        if not getattr(module, '__name__', '').startswith('music21'):
            continue
        for name, value in list(vars(module).items()):
            if value is original:
                setattr(module, name, installed)
            # A table built at import holds the class as a value --
            # musicxml.xmlObjects.ARTICULATION_MARKS names each mark's class --
            # and what it builds from there has to be the installed class too.
            # A class used as a key needs nothing: the installed one hashes
            # and compares equal to it.
            elif isinstance(value, dict):
                for key, held in list(value.items()):
                    if held is original:
                        value[key] = installed
            elif isinstance(value, list):
                for index, held in enumerate(value):
                    if held is original:
                        value[index] = installed


# The classes installed over music21's, by module and name. A facade that
# builds a new object of its own kind looks here first: music21 will only
# hold the installed class, so an object built as the bare facade is one no
# stream can take and no pickle can find.
installed = {}

# music21's own class for each one installed over it.
replaced = {}

# A class music21 will hold, built for a process that has installed
# nothing. Kept apart from `installed` on purpose: that one says what this
# package has *replaced* in music21, which `_thawed` reads to decide
# whether a pickle needs the classes installing, and building a class to
# hand music21 replaces nothing.
holdable = {}


def holdable_class(facade, original):
    """The class to build so that music21's own streams will hold this.

    music21 refuses to hold anything that is not a `Music21Object`, and a
    bare facade class is not one -- so a wheel standing beside music21 with
    nothing installed could not build music21 a score at all. This is the
    same subclass `make_class` builds for installing, built once per name
    and never bound into music21: music21 is left exactly as it was, and
    what changes is only that an object this package hands it is one it can
    hold.
    """
    key = (original.__module__, original.__name__)
    built = holdable.get(key)
    if built is None:
        built = make_class(facade, original)
        holdable[key] = built
    return built

# The classes of ours that an installed class is built on. They are the
# other half of a class music21 has, not a kind of thing in their own right,
# so `classes` and `classSet` do not name them.
_facades = set()

# What `classes` and `classSet` answer for a class, worked out once.
_lineages = {}


def refresh_class_sets():
    """Forget what was worked out, since there is a new class in the world."""
    _lineages.clear()


def lineage(cls):
    """What `cls` is, and everything it is a kind of, in music21's order.

    An installed class stands in for one of music21's own, so the chain it
    reports is that class's chain and not the arrangement of bases that put
    it there: an accidental of ours is still a `StyleMixin` as far as
    anything reading `classes` is concerned, and a `ChordSymbol` built on an
    installed `Chord` is still a `Chord`.
    """
    # Keyed by the class's id, with the class kept beside what it is: an
    # installed class hashes in Python, through its metaclass, and this is
    # asked every time anything reads `classes` or `classSet`.
    held = _lineages.get(id(cls))
    if held is not None and held[0] is cls:
        return held[1]
    walked = []
    for ancestor in (cls,) + cls.__mro__:
        # Kept in a tuple rather than as the class itself: `DocTestFinder`
        # recurses into any class-valued attribute of a class, so a bare one
        # here made music21's own docstring collectable a second time, under
        # the name `music21.key.KeySignature._replaces`. Those are tests that
        # exist only because these classes are installed, and every one of
        # them that failed counted against the crate in a comparison it was
        # never part of.
        stands_for = ancestor.__dict__.get('_replaces')
        stands_for = stands_for[0] if stands_for else None
        if stands_for is None and ancestor in _facades:
            # The facade under an installed class is that class's other
            # half, not a kind of thing music21 knows about.
            continue
        for member in (stands_for.__mro__ if stands_for is not None else (ancestor,)):
            if member not in walked:
                walked.append(member)
    names = []
    for member in walked:
        if member.__name__ not in names:
            names.append(member.__name__)
    members = set(walked)
    for member in walked:
        members.add(member.__name__)
        qualified = member.__module__ + '.' + member.__name__
        members.add(qualified)
        if qualified.startswith('music21.'):
            members.add(qualified[len('music21.'):])
        # `getElementsByClass` matches on the classes themselves, and the
        # name it is given now means the installed class. Both are listed:
        # music21's own default arguments hold the class it had when the
        # module was read, which is the one being replaced, while anything
        # asking by name today gets the one standing in for it. Dropping the
        # replaced class costs 250 of music21's own tests, which is the price
        # of the one `prebase.classSet` doctest that counts the classes and
        # finds one more than music21 has.
        if member in replaced:
            members.add(replaced[member])
    known = (tuple(names), frozenset(members), tuple(walked))
    _lineages[id(cls)] = (cls, known)
    return known


def slots_of(cls):
    """The slots music21 keeps this kind of object's values in.

    They live in Rust here rather than in slots, but music21's own code asks
    what the slots are — its pickling of a slotted object does — and the
    answer is the one the class being replaced would give.
    """
    names = set()
    for ancestor in lineage(cls)[2]:
        names.update(getattr(ancestor, '__slots__', ()))
    # Where a frozen object keeps its hash, which music21 leaves out too.
    names.discard('_frozenHash')
    return names


def style_and_editorial(original):
    """What `StyleMixin` gives a class that a stream does not hold.

    Its `__slots__` cannot share an instance layout with a pyo3 class, so
    what it defines is put on the installed class rather than inherited. The
    style half is the facade's own — the crate models the colour — and the
    editorial half is music21's, which the crate models nothing of.
    """
    if not issubclass(original, _style.StyleMixin):
        return {}
    members = {
        name: getattr(_style.StyleMixin, name)
        for name in ('editorial', 'hasEditorialInformation')
    }
    members['_styleClass'] = original._styleClass
    return members


def blank(cls):
    """An instance of an installed class with nothing said about it yet.

    `__new__` alone leaves the music21 half unstarted, which is where the
    offset and the sites live, so that half is started here. The caller
    writes the musical half in afterwards.
    """
    made = cls.__new__(cls)
    # Only the classes music21 keeps in a stream have a music21 half to
    # start; a pitch or a duration is not one of those.
    if issubclass(cls, _base.Music21Object):
        _base.Music21Object.__init__(made)
    elif hasattr(cls, 'editorial'):
        made._editorial = None
    return made


class NotPorted:
    """A member music21 has and the facade does not.

    It reads as absent, so nothing can quietly reach music21's own
    implementation of something this crate has not ported.
    """

    def __init__(self, owner, name):
        self.owner = owner
        self.name = name

    def __get__(self, instance, owner=None):
        raise AttributeError(
            f'{self.owner!r} object has no attribute {self.name!r}: '
            'not ported to music21-rs'
        )

    def __set__(self, instance, value):
        raise AttributeError(
            f'{self.owner!r} object has no attribute {self.name!r}: '
            'not ported to music21-rs'
        )


def unported_members(facade, original):
    """Every public member music21 defines below `Music21Object` that the
    facade does not."""
    blocked = {}
    for ancestor in original.__mro__:
        if ancestor is _base.Music21Object or ancestor is object:
            continue
        if ancestor.__name__ in _MACHINERY:
            continue
        for name in vars(ancestor):
            if name.startswith('_') or name in blocked:
                continue
            if hasattr(facade, name):
                continue
            blocked[name] = NotPorted(original.__name__, name)
    return blocked


class _OwnAttribute:
    """A name each object keeps in its own dictionary: reading it off the
    class finds nothing."""

    def __get__(self, instance, owner=None):
        raise AttributeError


def make_class(facade, original):
    def __init__(self, *arguments, **keywords):
        # A class music21 derived from the one replaced, before it was
        # replaced, may still call it by name to build itself:
        # `tablature.ChordWithFretBoard` writes `harmony.ChordSymbol.__init__
        # (self, ...)`. Such an object is music21's own all the way down, and
        # music21's own constructor is the one that can build it.
        if not isinstance(self, facade):
            original.__init__(self, *arguments, **keywords)
            return
        if issubclass(original, _base.Music21Object):
            _base.Music21Object.__init__(self)
        elif hasattr(type(self), 'editorial'):
            self._editorial = None
        if facade.__init__ is not object.__init__:
            facade.__init__(self, *arguments, **keywords)

    def __deepcopy__(self, memo=None):
        # The facade copies as whatever class it was asked on, so this is
        # already one of these; it just has no music21 half yet.
        copier = getattr(facade, '__deepcopy__', None)
        if copier is not None:
            copied = copier(self, memo)
        else:
            # A facade with no copy of its own is copied the way a pickle of
            # it is read back — but into a blank of *this* class rather than
            # through the name the pickle carries, since looking a class up
            # by name would install the classes afresh if a test had reloaded
            # the module underneath, and every object made before that would
            # stop being of the class its module now names.
            copied = blank(type(self))
            copied.__setstate__(self.__reduce__()[2])
        if isinstance(copied, _base.Music21Object):
            _base.Music21Object.__init__(copied)
        elif hasattr(type(copied), 'editorial'):
            copied._editorial = None
        # The music21 half comes across as music21 copies it — the offset,
        # the editorial, the labels — and what tied the object to where it
        # sat does not: a copy belongs to no stream until something puts it
        # in one.
        for name, value in vars(self).items():
            if name in _NOT_COPIED:
                continue
            try:
                setattr(copied, name, _copy.deepcopy(value, memo if memo is not None else {}))
            except (AttributeError, TypeError, RecursionError):
                # What music21 keeps here that a copy cannot take: a read-only
                # attribute, something holding a lock or a module, a structure
                # deep enough to run the stack out. Anything else is this
                # class's own fault and is worth hearing about.
                pass
        # music21 records where a copy came from, and a stream's own deepcopy
        # reads that back to move its spanners onto the copies. Without it a
        # crescendo would still point at the notes of the original and would
        # be written out over nothing. Only the things a stream holds have
        # any of that; a pitch or an accidental is not one of them.
        if isinstance(copied, _base.Music21Object):
            derived = _derivation.Derivation(client=copied)
            derived.origin = self
            derived.method = '__deepcopy__'
            copied._derivation = derived
            copied.purgeOrphans()
        return copied

    def __copy__(self):
        return __deepcopy__(self)

    # The wheel's own bases under the facade -- its `GeneralNote`, its
    # `Music21Object` -- are that half too: music21's are what the class
    # reports.
    for ancestor in facade.__mro__:
        if ancestor is not object:
            _facades.add(ancestor)
    namespace = dict(unported_members(facade, original))
    namespace.update(style_and_editorial(original))
    namespace.update({
        '__init__': __init__,
        '__deepcopy__': __deepcopy__,
        '__copy__': __copy__,
        '__module__': original.__module__,
        '__qualname__': original.__qualname__,
        # Worked out per class rather than fixed, so that a Python subclass
        # of one of these reports itself and not the class it was built on.
        'classes': property(lambda self: lineage(type(self))[0]),
        'classSet': property(lambda self: lineage(type(self))[1]),
        '_getSlotsRecursive': lambda self: slots_of(type(self)),
        # A one-element tuple; see `lineage` for why it is not the class.
        '_replaces': (original,),
    })
    # The wheel's `ProtoM21Object` is the facade's plumbing, not the
    # class's: where the facade says nothing of its own about how it is
    # shown, music21's class says it, as it did before that base was there.
    for name in ('__repr__', '_reprInternal'):
        for ancestor in facade.__mro__:
            if name in vars(ancestor):
                if ancestor.__module__ == 'music21.prebase' and ancestor in _facades:
                    namespace.setdefault(name, getattr(original, name))
                break
    # Likewise the wheel's `Music21Object`, which keeps a style and a
    # duration for a class with none of its own: installed, music21's class
    # keeps them, in the `_style` and `_duration` its own code writes.
    for name in ('duration', 'style', 'hasStyleInformation'):
        for ancestor in facade.__mro__:
            if name in vars(ancestor):
                if (ancestor.__name__ == 'Music21Object'
                        and ancestor in _facades
                        and hasattr(original, name)):
                    namespace.setdefault(name, getattr(original, name))
                break
    if issubclass(original, _base.Music21Object):
        # music21 tells an element's sites of a new priority or length
        # through `informSites`, which reaches music21's streams alone. The
        # package's streams are told first, and keep what they worked out
        # until then.
        inform = original.informSites

        def informSites(self, changedInformation=None):
            tell_streams(changedInformation)
            return inform(self, changedInformation)

        namespace['informSites'] = informSites
        namespace['_tellsPackageStreams'] = True
        # The package's own elements answer these through its own sites;
        # an installed one stands in music21's streams, so music21's
        # members answer, read off the class replaced.
        # `sites` is no member of music21's class but of each object, kept
        # in its dictionary, which the package's member must not stand in
        # front of.
        for name in site_members:
            for ancestor in original.__mro__:
                if name in vars(ancestor):
                    namespace.setdefault(name, vars(ancestor)[name])
                    break
            else:
                namespace.setdefault(name, _OwnAttribute())
        # music21 keeps `groups` in each object's dictionary too, where the
        # package keeps its own on its `Music21Object`; music21's copying and
        # freezing carry the dictionary, so that is where it has to be.
        namespace.setdefault('groups', _OwnAttribute())
    for name in ('isNote', 'isRest', 'isChord', 'classSortOrder', 'equalityAttributes',
                 # What music21 says about its own attributes, which its test
                 # runner reads off the class to build a doctest per entry.
                 '_DOC_ATTR', '_DOC_ORDER'):
        if hasattr(original, name):
            namespace[name] = getattr(original, name)
    class Stands(type):
        """Metaclass under which the class replaced still counts as this one.

        music21's own subclasses — `harmony.ChordSymbol` and the rest — were
        built on the class this replaces and go on inheriting from it, so a
        plain `isinstance(chordSymbol, chord.Chord)` inside music21 would say
        no once `chord.Chord` is this class instead. It says yes: anything
        the old class would have accepted, the new one accepts.
        """

        def __instancecheck__(cls, instance):
            # The facade counts too: a method of one facade that hands back
            # another builds the plain class, and that is the same object
            # this is, without the half music21 keeps.
            return (type.__instancecheck__(cls, instance)
                    or isinstance(instance, (original, facade)))

        def __subclasscheck__(cls, subclass):
            return (type.__subclasscheck__(cls, subclass)
                    or issubclass(subclass, (original, facade)))

        # Equal to the class it replaces, and hashed as it is, so that a set
        # holding both -- a `classSet`, a filter music21 built before this was
        # installed -- holds one, and either finds the other. Python asks the
        # right-hand side first when its type is the more derived, so
        # `original == installed` answers here too.
        # Only the installed class itself: a subclass shares this metaclass
        # and is a kind of thing of its own.
        # Which class that is is known once it is built; the hash it takes
        # is worked out once, since anything keyed by class asks for it.
        # While it is being built, it is told by what it holds, as before.
        def __eq__(cls, other):
            return other is cls or (other is original and stands_in(cls))

        def __ne__(cls, other):
            return not cls.__eq__(other)

        def __hash__(cls, _hash=hash(original), _identity=type.__hash__):
            return _hash if stands_in(cls) else _identity(cls)

    def stands_in(cls):
        built = standing[0]
        if built is not None:
            return cls is built
        return '_replaces' in cls.__dict__

    if issubclass(original, _base.Music21Object):
        bases = (facade, original)
        fallback = (facade, _base.Music21Object)
    else:
        # Not something a stream holds — an accidental, a duration, a beam.
        # music21's own class is still never a base, but the plumbing it is
        # built on is: that is where `editorial`, `style` and the slots
        # machinery live, and none of it says anything musical.
        bases = machinery_of(original, facade)
        fallback = (facade,)
    # The class this one stands for, filled in once it is built.
    standing = [None]
    try:
        installed = Stands(original.__name__, bases, namespace)
    except TypeError:
        # Some pairs cannot share a layout; those keep the old arrangement,
        # where only the container machinery is inherited.
        try:
            installed = Stands(original.__name__, fallback, namespace)
        except TypeError:
            # A facade nothing can be built on at all stands as it is.
            return facade
    standing[0] = installed
    replaced[original] = installed
    return installed


def wants_installing(facade, original):
    """Whether this pair is one to build an installed class for.

    Everything music21 has a class for is, except a Stream: a stream is a
    container rather than an element, and none of these are one -- and an
    exception, which is installed as the facade's own class. The facade
    raises that class, and music21 catches whatever its names now hold, so
    the two have to be one class: a subclass built over both would be what
    `except meter.MeterException` looked for, and never what was raised.
    """
    if not isinstance(facade, type) or not isinstance(original, type):
        return False
    if issubclass(original, BaseException):
        return False
    return not getattr(original, 'isStream', False)
"#;

/// Builds the class to install for `name`: the facade itself, or a subclass
/// of it that music21 will accept as an element of a stream.
pub fn class_to_install<'py>(
    py: Python<'py>,
    module: &Bound<'py, PyModule>,
    name: &str,
    facade: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    stamp_exception_modules(py)?;
    let helper = install_helper(py)?;
    let built = match module.getattr(name) {
        Ok(original)
            if helper
                .getattr("wants_installing")?
                .call1((facade, &original))?
                .extract::<bool>()? =>
        {
            helper.getattr("make_class")?.call1((facade, &original))?
        }
        _ => facade.clone(),
    };
    // Whatever was built is what music21 now has under that name, and what
    // everything here must build to match it — so it is recorded before it
    // is handed back, for `installed_new` to find.
    helper
        .getattr("installed")?
        .set_item((module.name()?, name), &built)?;
    forget_installed();
    // Each class installed makes every other one a little more itself: what
    // `getElementsByClass` matches on has to name the installed classes, not
    // only the ones they replaced.
    helper.getattr("refresh_class_sets")?.call0()?;
    Ok(built)
}

/// Replaces `original` with `installed` everywhere music21 has bound it.
///
/// Installing a class into its own module is not enough on its own: music21
/// is fully imported before any of this runs, and a module that wrote
/// `from music21.duration import Duration` at the top holds the class it had
/// then. Without this, every object music21 builds carries the old class, and
/// a score cannot be frozen at all — pickle looks the class up by module and
/// name, finds the installed one, and refuses the object it was given.
pub fn rebind(
    py: Python<'_>,
    original: &Bound<'_, PyAny>,
    installed: &Bound<'_, PyAny>,
) -> PyResult<()> {
    install_helper(py)?
        .getattr("rebind")?
        .call1((original, installed))?;
    Ok(())
}

static INSTALL_HELPER_MODULE: pyo3::sync::PyOnceLock<Py<PyModule>> = pyo3::sync::PyOnceLock::new();

/// The helper module, compiled once per interpreter.
fn install_helper<'py>(py: Python<'py>) -> PyResult<Bound<'py, PyModule>> {
    INSTALL_HELPER_MODULE
        .get_or_try_init(py, || {
            if let Ok(existing) = py.import("music21_rs_install") {
                return Ok(existing.unbind());
            }
            let helper = PyModule::from_code(
                py,
                &std::ffi::CString::new(INSTALL_HELPER)?,
                c"music21_rs_install.py",
                c"music21_rs_install",
            )?;
            // What an installed class's `informSites` calls first.
            helper.add_function(wrap_pyfunction!(crate::stream::tell_streams, &helper)?)?;
            // The members the package's own sites answer, which an
            // installed class takes from music21 instead.
            helper.add("site_members", crate::sites::MEMBERS)?;
            py.import("sys")?
                .getattr("modules")?
                .set_item("music21_rs_install", &helper)?;
            Ok::<_, PyErr>(helper.unbind())
        })
        .map(|helper| helper.bind(py).clone())
}

/// The helper module, where installing has already built it.
///
/// Building it imports music21, and only installing needs it built. Every
/// object a facade hands out asks whether its class was installed, so a
/// process that never installed anything must be told no without a search:
/// the wheel on its own went looking for music21 on every note it made, and
/// a note took a thousand times what it does.
fn built_helper(py: Python<'_>) -> Option<Bound<'_, PyModule>> {
    INSTALL_HELPER_MODULE
        .get(py)
        .map(|helper| helper.bind(py).clone())
}

/// Replaces music21's classes with the ones in this package, so existing
/// music21 code runs on the Rust implementation unchanged. Returns how many
/// names were replaced.
///
/// ```python
/// import music21_rs
/// music21_rs.install_into_music21()
///
/// from music21 import chord
/// chord.Chord("C4 E4 G4").commonName   # 'major triad'
/// ```
///
/// Call it before anything runs `from music21.chord import Chord` or similar,
/// since such an import keeps whichever class it found at the time. In a
/// test suite, `conftest.py` is early enough. It changes music21 for the
/// whole process, and requires music21 to be installed.
///
/// The installed classes are subclasses of music21's `Music21Object`, so
/// streams can hold them, and scores containing them can be pickled and
/// exported. Methods that are not implemented here raise `AttributeError`
/// rather than falling back to music21's version.
#[pyfunction]
pub fn install_into_music21(py: Python<'_>) -> PyResult<usize> {
    let ours = PyModule::new(py, "music21_rs")?;
    register_all(&ours)?;
    stamp_exception_modules(py)?;
    let mut replaced = 0;
    for (module_name, names) in MUSIC21_MODULES {
        let module = py.import(module_name)?;
        for name in names {
            if let Ok(value) = ours.getattr(*name) {
                let original = module.getattr(*name).ok();
                let value = class_to_install(py, &module, name, &value)?;
                module.setattr(*name, &value)?;
                let helper = install_helper(py)?;
                if let Some(original) = original {
                    helper.getattr("rebind")?.call1((original, &value))?;
                }
                replaced += 1;
            }
        }
    }
    converters::install(py)?;
    Ok(replaced)
}

/// Every exception these classes raise, the class it is, and the module
/// music21 keeps it in.
///
/// None of them is built when the module is imported. Building one builds
/// its base, which is music21's own `Music21Exception`, and reaching for
/// that imports music21 — half a second, and the whole of music21 in
/// `sys.modules`, for a wheel whose point is that it needs neither. The
/// module hands them out on first asking instead, which is the same thing to
/// a caller: naming one resolves it, and so does installing into music21,
/// which has imported music21 by then anyway.
macro_rules! exceptions {
    ($(($name:literal, $exception:path, $module:expr)),* $(,)?) => {
        /// The names [`module_getattr`] answers to. The package the wheel
        /// installs reads this to know what it may be asked for.
        pub(crate) const EXCEPTION_NAMES: &[&str] = &[$($name),*];

        fn exception_type<'py>(
            py: Python<'py>,
            name: &str,
        ) -> PyResult<Option<Bound<'py, pyo3::types::PyType>>> {
            $(if name == $name {
                let exception = py.get_type::<$exception>();
                let module: Option<&str> = $module;
                if let Some(module) = module {
                    exception.setattr("__module__", module)?;
                }
                return Ok(Some(exception));
            })*
            Ok(None)
        }
    };
}

// Three of these carry no module on purpose. music21 keeps SieveException,
// TempoException and the two figuredBass ones in modules of their own, but no
// docstring of theirs prints the class, so stamping them would change
// nothing: tempo and figuredBass already pass every example they have. The
// harmony pair is stamped since its own class is swapped in and its
// docstrings print both. The meter pair is stamped because music21 prints
// `music21.exceptions21.MeterException` in a docstring, and an unstamped
// class reads as `music21_rs_facade.MeterException` there.
exceptions![
    (
        "AccidentalException",
        pitch::AccidentalException,
        Some("music21.pitch")
    ),
    ("BarException", bar::BarException, Some("music21.bar")),
    (
        "RepeatExpressionException",
        repeat::RepeatExpressionException,
        Some("music21.repeat")
    ),
    (
        "LayoutException",
        layout::LayoutException,
        Some("music21.layout")
    ),
    (
        "StaffGroupException",
        layout::StaffGroupException,
        Some("music21.layout")
    ),
    ("TextException", text::TextException, Some("music21.text")),
    (
        "SearchModuleException",
        alphasearch::SearchModuleException,
        Some("music21.alpha.analysis.search")
    ),
    (
        "TablatureException",
        tablature::TablatureException,
        Some("music21.tablature")
    ),
    (
        "LyricSearcherException",
        searchlyrics::LyricSearcherException,
        Some("music21.search.lyrics")
    ),
    (
        "SearchException",
        searchbase::SearchException,
        Some("music21.search.base")
    ),
    (
        "CorrelateException",
        correlate::CorrelateException,
        Some("music21.analysis.correlate")
    ),
    (
        "BrailleBasicException",
        braillebasic::BrailleBasicException,
        Some("music21.braille.basic")
    ),
    (
        "BrailleTextException",
        brailletext::BrailleTextException,
        Some("music21.braille.text")
    ),
    (
        "BrailleTranslateException",
        brailletranslate::BrailleTranslateException,
        Some("music21.braille.translate")
    ),
    (
        "BrailleSegmentException",
        braillesegment::BrailleSegmentException,
        Some("music21.braille.segment")
    ),
    (
        "AlignerException",
        aligner::AlignerException,
        Some("music21.alpha.analysis.aligner")
    ),
    (
        "AlignmentTracebackException",
        aligner::AlignmentTracebackException,
        Some("music21.alpha.analysis.aligner")
    ),
    (
        "AudioSearchException",
        audiosearch::AudioSearchException,
        Some("music21.audioSearch")
    ),
    (
        "TsvException",
        tsvconverter::TsvException,
        Some("music21.romanText.tsvConverter")
    ),
    (
        "MakeNotationException",
        makenotation::MakeNotationException,
        Some("music21.stream.makeNotation")
    ),
    (
        "CTSongException",
        clercqtemperley::CTSongException,
        Some("music21.romanText.clercqTemperley")
    ),
    (
        "CTRuleException",
        clercqtemperley::CTRuleException,
        Some("music21.romanText.clercqTemperley")
    ),
    (
        "ScoreReductionException",
        reduction::ScoreReductionException,
        Some("music21.analysis.reduction")
    ),
    (
        "ChordReducerException",
        reducechords::ChordReducerException,
        Some("music21.analysis.reduceChords")
    ),
    (
        "VariantException",
        variant::VariantException,
        Some("music21.variant")
    ),
    (
        "FeatureException",
        features::FeatureException,
        Some("music21.features.base")
    ),
    (
        "JSymbolicFeatureException",
        extractors::JSymbolicFeatureException,
        Some("music21.features.jSymbolic")
    ),
    (
        "NativeFeatureException",
        extractors::NativeFeatureException,
        Some("music21.features.native")
    ),
    (
        "DataSetException",
        features::DataSetException,
        Some("music21.features.base")
    ),
    (
        "OmrException",
        omrcorrectors::OmrException,
        Some("music21.omr.correctors")
    ),
    (
        "MIDIPercussionException",
        midipercussion::MIDIPercussionException,
        Some("music21.midi.percussion")
    ),
    (
        "SpannerException",
        spanner::SpannerException,
        Some("music21.spanner")
    ),
    (
        "SpannerBundleException",
        spanner::SpannerBundleException,
        Some("music21.spanner")
    ),
    (
        "BeamException",
        notation::BeamException,
        Some("music21.beam")
    ),
    (
        "ChordException",
        chord::ChordException,
        Some("music21.chord")
    ),
    (
        "ChordTablesException",
        chordtables::ChordTablesException,
        Some("music21.chord.tables")
    ),
    ("ClefException", clef::ClefException, Some("music21.clef")),
    (
        "ExpressionException",
        expressions::ExpressionException,
        Some("music21.expressions")
    ),
    (
        "TremoloException",
        expressions::TremoloException,
        Some("music21.expressions")
    ),
    (
        "DurationException",
        duration::DurationException,
        Some("music21.duration")
    ),
    (
        "TupletException",
        duration::TupletException,
        Some("music21.duration")
    ),
    (
        "HarmonyException",
        harmony::HarmonyException,
        Some("music21.harmony")
    ),
    (
        "TextFormatException",
        notation::TextFormatException,
        Some("music21.style")
    ),
    (
        "ChordStepModificationException",
        harmony::ChordStepModificationException,
        Some("music21.harmony")
    ),
    (
        "IntervalException",
        interval::IntervalException,
        Some("music21.interval")
    ),
    (
        "IntervalNetworkException",
        scale::IntervalNetworkException,
        Some("music21.scale.intervalNetwork")
    ),
    (
        "EdgeException",
        intervalnetwork::EdgeException,
        Some("music21.scale.intervalNetwork")
    ),
    ("KeyException", key::KeyException, Some("music21.key")),
    (
        "KeySignatureException",
        key::KeySignatureException,
        Some("music21.key")
    ),
    (
        "LyricException",
        notation::LyricException,
        Some("music21.note")
    ),
    (
        "MeterException",
        meter::MeterException,
        Some("music21.exceptions21")
    ),
    (
        "TimeSignatureException",
        meter::TimeSignatureException,
        Some("music21.exceptions21")
    ),
    (
        "MetronomeMarkException",
        tempo::MetronomeMarkException,
        None
    ),
    (
        "MicrotoneException",
        pitch::MicrotoneException,
        Some("music21.pitch")
    ),
    ("ModifierException", figuredbass::ModifierException, None),
    (
        "NotRestException",
        note::NotRestException,
        Some("music21.note")
    ),
    ("NotationException", figuredbass::NotationException, None),
    (
        "FiguredBassScaleException",
        realizerscale::FiguredBassScaleException,
        Some("music21.figuredBass.realizerScale")
    ),
    (
        "LRPException",
        neoriemannian::LRPException,
        Some("music21.analysis.neoRiemannian")
    ),
    (
        "ResolutionException",
        resolution::ResolutionException,
        Some("music21.figuredBass.resolution")
    ),
    (
        "SegmentException",
        segment::SegmentException,
        Some("music21.figuredBass.segment")
    ),
    (
        "PossibilityException",
        possibility::PossibilityException,
        Some("music21.figuredBass.possibility")
    ),
    ("NoteException", note::NoteException, Some("music21.note")),
    (
        "PitchException",
        pitch::PitchException,
        Some("music21.pitch")
    ),
    (
        "RomanNumeralException",
        roman::RomanNumeralException,
        Some("music21.roman")
    ),
    (
        "ScaleException",
        scale::ScaleException,
        Some("music21.scale")
    ),
    (
        "SerialException",
        serial::SerialException,
        Some("music21.serial")
    ),
    (
        "DynamicException",
        dynamics::DynamicException,
        Some("music21.dynamics")
    ),
    (
        "MetadataException",
        metadata::MetadataException,
        Some("music21.exceptions21")
    ),
    (
        "DiscreteAnalysisException",
        discrete::DiscreteAnalysisException,
        Some("music21.analysis.discrete")
    ),
    (
        "FloatingKeyException",
        analysis::FloatingKeyException,
        Some("music21.analysis.floatingKey")
    ),
    (
        "FiguredBassLineException",
        realizer::FiguredBassLineException,
        Some("music21.figuredBass.realizer")
    ),
    (
        "WindowedAnalysisException",
        windowed::WindowedAnalysisException,
        Some("music21.analysis.windowed")
    ),
    ("SieveException", sieve::SieveException, None),
    (
        "SitesException",
        sites::SitesException,
        Some("music21.sites")
    ),
    (
        "Music21ObjectException",
        sites::Music21ObjectException,
        Some("music21.base")
    ),
    (
        "ElementException",
        base::ElementException,
        Some("music21.base")
    ),
    (
        "GroupException",
        base::GroupException,
        Some("music21.exceptions21")
    ),
    (
        "StreamException",
        stream::StreamException,
        Some("music21.exceptions21")
    ),
    (
        "StreamIteratorInefficientWarning",
        stream::StreamIteratorInefficientWarning,
        Some("music21.stream.iterator")
    ),
    (
        "ImmutableStreamException",
        exceptions21::ImmutableStreamException,
        Some("music21.exceptions21")
    ),
    (
        "AnalysisException",
        exceptions21::AnalysisException,
        Some("music21.exceptions21")
    ),
    (
        "TreeException",
        exceptions21::TreeException,
        Some("music21.exceptions21")
    ),
    (
        "TimespanException",
        tree::TimespanException,
        Some("music21.tree.spans")
    ),
    (
        "VerticalityException",
        tree::verticality::VerticalityException,
        Some("music21.tree.verticality")
    ),
    (
        "HorizontalityException",
        tree::analysis::HorizontalityException,
        Some("music21.tree.analysis")
    ),
    (
        "SubConverterException",
        exceptions21::SubConverterException,
        Some("music21.exceptions21")
    ),
    ("TempoException", tempo::TempoException, None),
    (
        "InstrumentException",
        instrument::InstrumentException,
        Some("music21.exceptions21")
    ),
    (
        "MetricModulationException",
        tempo::MetricModulationException,
        Some("music21.tempo")
    ),
    ("TieException", notation::TieException, Some("music21.tie")),
    (
        "VoiceLeadingQuartetException",
        voiceleading::VoiceLeadingQuartetException,
        None
    ),
    (
        "VolumeException",
        notation::VolumeException,
        Some("music21.volume")
    ),
];

/// Builds every exception, so that each says where music21 keeps it before
/// anything raises one.
///
/// A raised exception carries the module its class lives in, and music21's
/// own doctests read that: the scale network's `IntervalNetworkException`
/// has to say `music21.scale.intervalNetwork`. Nothing asks for that class
/// by name first, so left to [`module_getattr`] it would be built by the
/// raise itself and say this module instead. Installing is what calls this,
/// and installing has imported music21 already -- which is the whole of what
/// building one costs. A wheel on its own calls neither, and there the name
/// it carries is this module's, which is where it does live.
fn stamp_exception_modules(py: Python<'_>) -> PyResult<()> {
    static STAMPED: pyo3::sync::PyOnceLock<()> = pyo3::sync::PyOnceLock::new();
    STAMPED
        .get_or_try_init(py, || {
            for name in EXCEPTION_NAMES {
                exception_type(py, name)?;
            }
            Ok::<_, PyErr>(())
        })
        .map(|_| ())
}

/// The module's own `__getattr__`, which Python asks for a name the module
/// does not have. It builds the exception that was asked for, writes it into
/// the module so that nothing asks twice, and hands it back.
#[pyfunction]
#[pyo3(name = "__getattr__", pass_module)]
fn module_getattr<'py>(module: &Bound<'py, PyModule>, name: &str) -> PyResult<Bound<'py, PyAny>> {
    let py = module.py();
    match exception_type(py, name)? {
        Some(exception) => {
            module.add(name, &exception)?;
            Ok(exception.into_any())
        }
        None => Err(pyo3::exceptions::PyAttributeError::new_err(format!(
            "module {:?} has no attribute {name:?}",
            module.name()?
        ))),
    }
}

/// Adds every class and function to a module. `python-parity` builds its own
/// module around this one, so the registration is separate from the
/// `#[pymodule]` below.
pub fn register_all(m: &Bound<'_, PyModule>) -> PyResult<()> {
    // First, so every helper registered below is named by it.
    let module_name = m.name()?.to_string();
    let top = module_name.split('.').next().unwrap_or("music21_rs");
    let _ = PACKAGE_NAME.set(top.to_owned());

    prebase::register(m)?;
    base::register(m)?;
    pitch::register(m)?;
    figuredbass::register(m)?;
    possibility::register(m)?;
    realizerscale::register(m)?;
    fbrules::register(m)?;
    resolution::register(m)?;
    neoriemannian::register(m)?;
    enharmonics::register(m)?;
    harmonicfunction::register(m)?;
    transposition::register(m)?;
    segment::register(m)?;
    discrete::register(m)?;
    realizer::register(m)?;
    windowed::register(m)?;
    analysis::register(m)?;
    naturallanguage::register(m)?;
    repeat::register(m)?;
    layout::register(m)?;
    text::register(m)?;
    tablature::register(m)?;
    midipercussion::register(m)?;
    braillebasic::register(m)?;
    brailleobjects::register(m)?;
    braillelookup::register(m)?;
    braillenotegrouping::register(m)?;
    braillesegment::register(m)?;
    brailletext::register(m)?;
    brailletranslate::register(m)?;
    correlate::register(m)?;
    aligner::register(m)?;
    audiosearch::register(m)?;
    makenotation::register(m)?;
    clercqtemperley::register(m)?;
    reducechords::register(m)?;
    reduction::register(m)?;
    variant::register(m)?;
    tsvconverter::register(m)?;
    omrcorrectors::register(m)?;
    features::register(m)?;
    extractors::register(m)?;
    primitives::register(m)?;
    fixer::register(m)?;
    ornamentrecognizer::register(m)?;
    alphasearch::register(m)?;
    harmparser::register(m)?;
    spineparser::register(m)?;
    hasher::register(m)?;
    searchbase::register(m)?;
    searchlyrics::register(m)?;
    searchserial::register(m)?;
    searchsegment::register(m)?;
    percussion::register(m)?;
    bar::register(m)?;
    editorial::register(m)?;
    spanner::register(m)?;
    metadata::register(m)?;
    richmetadata::register(m)?;
    tempo::register(m)?;
    voiceleading::register(m)?;
    serial::register(m)?;
    key::register(m)?;
    meter::register(m)?;
    interval::register(m)?;
    harmony::register(m)?;
    scale::register(m)?;
    abstractscale::register(m)?;
    sieve::register(m)?;
    roman::register(m)?;
    notation::register(m)?;
    style::register(m)?;
    note::register(m)?;
    rest::register(m)?;
    unpitched::register(m)?;
    duration::register(m)?;
    chord::register(m)?;
    chordtables::register(m)?;
    dynamics::register(m)?;
    scala::register(m)?;
    intervalnetwork::register(m)?;
    instrument::register(m)?;
    clef::register(m)?;
    articulations::register(m)?;
    expressions::register(m)?;
    pedals::register(m)?;
    stream::register(m)?;
    tree::register(m)?;
    formats::register(m)?;
    converters::register(m)?;
    derivation::register(m)?;
    // Once every class is made: it gives some a second base.
    base::add_bases(m)?;
    base::add_late_members(m)?;
    // Last: it puts its members on classes the others registered.
    sites::register(m)?;
    // The other end of every pickle these classes write. It belongs here
    // rather than on the wheel's module alone: `python-parity` builds its
    // own module out of this one, and a score frozen under that harness --
    // which is what `corpus.parse` does on the way back out -- names
    // `_thawed` on whichever of the two modules is present.
    // Named by the package, not by the extension inside the wheel, so a
    // pickle the wheel writes reads back where the crate is linked in.
    let thaw = wrap_pyfunction!(thawed, m)?;
    thaw.setattr("__module__", package_name(m.py()))?;
    m.add_function(thaw)?;
    m.add("__exception_names__", EXCEPTION_NAMES)?;
    m.add_function(wrap_pyfunction!(music21_module, m)?)?;
    m.add_function(wrap_pyfunction!(module_getattr, m)?)?;
    Ok(())
}

/// What the extension takes over from the package that imports it.
const PACKAGE_IDENTITY: [&str; 5] = [
    "__spec__",
    "__file__",
    "__path__",
    "__package__",
    "__loader__",
];

/// Every module of music21's built here whole: `common` first, since where
/// two of these have a name, `provide_music21` places `common`'s wherever
/// music21 imports it.
fn built_modules() -> Vec<String> {
    common::names()
        .chain(BUILT_MODULES.iter().map(|name| (*name).to_owned()))
        .collect()
}

/// music21's modules that are built here whole, as modules, rather than
/// put together from the classes on this one, besides `common` and its
/// modules: what they hold (`set`, `get`, `keys`) would shadow Python's
/// own in a flat namespace, and their exceptions must wait for music21's
/// `Music21Exception`. Each is built on first asking, and once.
const BUILT_MODULES: [&str; 65] = [
    "music21.environment",
    "music21.defaults",
    "music21._version",
    "music21.humdrum.instruments",
    "music21.musedata.base40",
    "music21.musedata.base12_26",
    "music21.figuredBass.possibility",
    "music21.omr.correctors",
    "music21.braille.lookup",
    "music21.style",
    "music21.stream.filters",
    "music21.converter.subConverters",
    "music21.midi.base",
    "music21.midi.translate",
    "music21.test.commonTest",
    "music21.romanText.rtObjects",
    "music21.stream.enums",
    "music21.stream.streamStatus",
    "music21.sorting",
    "music21.chord.tools",
    "music21.meter.tools",
    "music21.figuredBass.checker",
    "music21.freezeThaw",
    "music21.noteworthy",
    "music21.noteworthy.binaryTranslate",
    "music21.noteworthy.constants",
    "music21.noteworthy.dictionaries",
    "music21.noteworthy.translate",
    "music21.tree.fromStream",
    "music21.tree.examples",
    "music21.tree.toStream",
    "music21.musicxml",
    "music21.musicxml.xmlObjects",
    "music21.musicxml.helpers",
    "music21.musicxml.partStaffExporter",
    "music21.musicxml.m21ToXml",
    "music21.musicxml.xmlSoundParser",
    "music21.metadata.properties",
    "music21.musicxml.xmlToM21",
    "music21.mei",
    "music21.mei.base",
    "music21.graph",
    "music21.graph.utilities",
    "music21.graph.primitives",
    "music21.graph.axis",
    "music21.graph.plot",
    "music21.graph.findPlot",
    "music21.abcFormat",
    "music21.abcFormat.translate",
    "music21.musedata.translate",
    "music21.musedata",
    "music21.metadata.bundles",
    "music21.metadata.caching",
    "music21.corpus.corpora",
    "music21.corpus.manager",
    "music21.corpus.work",
    "music21.corpus.chorales",
    "music21.lily",
    "music21.lily.lilyObjects",
    "music21.lily.translate",
    "music21.converter.museScore",
    "music21.audioSearch.recording",
    "music21.audioSearch.transcriber",
    "music21.corpus.virtual",
    "music21.scale.scala.scl",
];

/// The module of music21's named, built on first asking: one of
/// [`BUILT_MODULES`], `music21.common` or one of its modules.
#[pyfunction]
#[pyo3(name = "_music21_module")]
fn music21_module<'py>(py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyModule>> {
    match name {
        "music21.environment" => environment::module(py),
        "music21.defaults" => defaults::defaults_module(py),
        "music21._version" => defaults::version_module(py),
        "music21.humdrum.instruments" => humdruminstruments::module(py),
        "music21.musedata.base40" => base40::base40_module(py),
        "music21.musedata.base12_26" => base40::base12_26_module(py),
        "music21.figuredBass.possibility" => possibility::module(py),
        "music21.omr.correctors" => omrcorrectors::module(py),
        "music21.braille.lookup" => braillelookup::module(py),
        "music21.style" => style::module(py),
        "music21.stream.filters" => filters::module(py),
        "music21.converter.subConverters" => subconverters::module(py),
        "music21.midi.base" => midibase::module(py),
        "music21.midi.translate" => miditranslate::module(py),
        "music21.test.commonTest" => commontest::module(py),
        "music21.romanText.rtObjects" => rtobjects::module(py),
        "music21.stream.enums" => streamenums::module(py),
        "music21.stream.streamStatus" => streamstatus::module(py),
        "music21.sorting" => sorting::module(py),
        "music21.chord.tools" => chordtools::module(py),
        "music21.meter.tools" => metertools::module(py),
        "music21.figuredBass.checker" => fbchecker::module(py),
        "music21.freezeThaw" => freezethaw::module(py),
        _ if name.starts_with("music21.noteworthy") => noteworthy::module(py, name),
        "music21.tree.fromStream" => tree::fromstream::module(py),
        "music21.tree.examples" => tree::examples::module(py),
        "music21.tree.toStream" => tree::tostream::module(py),
        "music21.musicxml" => musicxml::package(py),
        "music21.musicxml.xmlObjects" => musicxml::objects_module(py),
        "music21.musicxml.helpers" => musicxml::helpers_module(py),
        "music21.musicxml.partStaffExporter" => musicxml::part_staff_module(py),
        "music21.musicxml.m21ToXml" => m21toxml::module(py),
        "music21.musicxml.xmlSoundParser" => xmlsoundparser::module(py),
        "music21.metadata.properties" => metadataproperties::module(py),
        "music21.musicxml.xmlToM21" => xmltom21::module(py),
        "music21.mei" => meibase::package(py),
        "music21.mei.base" => meibase::module(py),
        "music21.abcFormat" => abcformat::module(py),
        "music21.abcFormat.translate" => abctranslate::module(py),
        "music21.musedata.translate" => musedatatranslate::module(py),
        "music21.musedata" => musedatapkg::package(py),
        "music21.metadata.bundles" => bundles::module(py),
        "music21.metadata.caching" => caching::module(py),
        "music21.corpus.corpora" => corpora::corpora_module(py),
        "music21.corpus.manager" => corpora::manager_module(py),
        "music21.corpus.work" => corpuswork::module(py),
        "music21.corpus.chorales" => chorales::module(py),
        "music21.lily" => lilytranslate::package(py),
        "music21.lily.lilyObjects" => lilyobjects::module(py),
        "music21.lily.translate" => lilytranslate::module(py),
        "music21.converter.museScore" => musescore::module(py),
        "music21.audioSearch.recording" => recording::module(py),
        "music21.audioSearch.transcriber" => transcriber::module(py),
        "music21.corpus.virtual" => virtualcorpus::module(py),
        "music21.scale.scala.scl" => scala::scl_module(py),
        _ if name.starts_with("music21.common") => common::module(py, name),
        _ if name.starts_with("music21.graph") => graph::module(py, name),
        _ => Err(pyo3::exceptions::PyKeyError::new_err(name.to_owned())),
    }
}

/// music21's analysis classes, implemented in Rust.
///
/// The classes here have music21's names, constructor arguments, properties
/// and `repr`, and give music21's answers: `Pitch`, `Interval`, `Chord`,
/// `Note`, `Duration`, `Key`, `KeySignature`, the scales, `RomanNumeral`,
/// `TimeSignature`, `MetronomeMark`, `ToneRow` and more. The package does not
/// need music21 to run.
///
/// ```python
/// import music21_rs as m
///
/// chord = m.Chord("C4 E4 G4 B-4")
/// chord.commonName            # 'dominant seventh chord'
/// chord.root()                # <music21.pitch.Pitch C4>
/// chord.transpose("M3")       # <music21.chord.Chord E4 G#4 B4 D5>
///
/// m.RomanNumeral("V7", m.Key("G")).pitches
/// m.TimeSignature("6/8").getAccentWeight(1.5)   # 0.5
/// ```
///
/// Everything lives in this one namespace. Each class reports the music21
/// module it corresponds to (`m.Chord.__module__ == 'music21.chord'`), so its
/// `repr` matches music21's.
///
/// Streams, file parsing, notation output and the corpus are not included.
/// To use those, install music21 as well and call `install_into_music21()`:
/// music21's own code then runs on these classes.
///
/// Each class documents music21's members that it implements. For the full
/// meaning of a member, music21's own documentation applies.
#[pymodule]
pub fn music21_rs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    register_all(m)?;
    // Not music21's: what the harte-rs package builds its `Harte` on.
    hartelabel::register(m)?;
    m.add_function(wrap_pyfunction!(install_into_music21, m)?)?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;

    // Every name registered but the dunders, private ones included: what
    // `provide_music21` places and the table of homes is worked out for.
    let mut exported: Vec<String> = m
        .dict()
        .keys()
        .iter()
        .filter_map(|key| key.extract::<String>().ok())
        .filter(|name| !name.starts_with("__"))
        .collect();
    exported.sort();

    // The public names: the exceptions are among them, though each is
    // built on first asking (see [`module_getattr`]).
    let mut public: Vec<String> = exported
        .iter()
        .map(String::as_str)
        .chain(EXCEPTION_NAMES.iter().copied())
        .chain(["provide_music21"])
        .filter(|name| !name.starts_with('_'))
        .map(str::to_owned)
        .collect();
    public.sort();

    // The package's one line imports this module, which stands in for the
    // package from here on: `import music21_rs` answers with it, under the
    // package's name, spec and file.
    let modules = m.py().import("sys")?.getattr("modules")?;
    let package = package_name(m.py());
    if let Some(imported) = modules.get_item(package).ok().filter(|found| !found.is(m)) {
        for name in PACKAGE_IDENTITY {
            if let Ok(value) = imported.getattr(name) {
                m.setattr(name, value)?;
            }
        }
    }
    modules.set_item(package, m)?;
    m.setattr("__name__", package)?;

    // music21's `converter` and `corpus`, importable by their dotted names.
    for (name, module) in [
        ("converter", converter::module(m.py())?),
        ("corpus", corpus::module(m.py())?),
    ] {
        modules.set_item(module.name()?, &module)?;
        m.add(name, module)?;
    }
    provide::register(m, exported)?;
    m.add("__all__", public)?;
    provide::provide_if_asked(m)
}

#[cfg(test)]
mod tests {
    /// A module lists what it installs over music21's own, exceptions among
    /// them, and installing reads each name off this module. One the table
    /// does not carry would be missing from both.
    #[test]
    fn every_exception_a_module_installs_is_one_the_module_hands_out() {
        for (module, names) in super::MUSIC21_MODULES {
            for name in names.iter().filter(|name| name.ends_with("Exception")) {
                assert!(
                    super::EXCEPTION_NAMES.contains(name),
                    "{module} installs {name}, which the exception table does not carry"
                );
            }
        }
    }
}
