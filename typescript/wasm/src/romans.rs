//! The crate's answers about roman numerals, for music21j-rs's `roman` module.

use music21::roman::Minor67Default;
use music21::{Error, Key, Pitch, RomanNumeral, Scale};
use serde::Serialize;
use wasm_bindgen::prelude::*;

use crate::chords::{read_chord, read_pitch};

/// How the sixth and seventh degrees of a minor key are read, by the numbers
/// of music21j's `Minor67Default`.
#[wasm_bindgen]
#[derive(Clone, Copy)]
pub enum MinorReading {
    Quality = 1,
    Cautionary = 2,
    Sharp = 3,
    Flat = 4,
}

impl From<MinorReading> for Minor67Default {
    fn from(reading: MinorReading) -> Self {
        match reading {
            MinorReading::Quality => Self::Quality,
            MinorReading::Cautionary => Self::Cautionary,
            MinorReading::Sharp => Self::Sharp,
            MinorReading::Flat => Self::Flat,
        }
    }
}

/// Whether a numeral's case says if its chord is major or minor.
#[wasm_bindgen]
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum NumeralCase {
    Quality,
    Ignored,
}

/// A pitch as music21j-rs writes one.
#[derive(Serialize)]
struct WrittenPitch {
    name: String,
    octave: Option<i32>,
}

impl From<&Pitch> for WrittenPitch {
    fn from(pitch: &Pitch) -> Self {
        Self {
            name: written_name(pitch),
            octave: pitch.octave(),
        }
    }
}

/// What a figure says in a key, and the chord it makes there.
#[derive(Serialize)]
struct NumeralReading {
    primary_figure: String,
    numeral_alone: String,
    degree: u8,
    front_alteration: String,
    alteration: i8,
    implied_quality: &'static str,
    figures_written: String,
    bracketed: Vec<(i8, u8)>,
    omitted: Vec<u8>,
    secondary: Option<String>,
    key_tonic: String,
    key_mode: String,
    pitches: Vec<WrittenPitch>,
    /// The root, where the notes alone would not give it.
    root: Option<WrittenPitch>,
}

/// A pitch's name with music21's `-` for a flat, which the crate writes `b`.
fn written_name(pitch: &Pitch) -> String {
    pitch.name().replace('b', "-")
}

/// Reads a figure in a key, or over the pitches of a scale where it is given
/// one.
#[wasm_bindgen]
#[allow(clippy::too_many_arguments)]
pub fn read_numeral(
    figure: &str,
    tonic: &str,
    mode: &str,
    scale: Option<String>,
    sixth: MinorReading,
    seventh: MinorReading,
    case: NumeralCase,
) -> Result<JsValue, JsError> {
    let scale = scale.as_deref().map(read_scale).transpose()?;
    let numeral = RomanNumeral::over_scale(
        figure,
        Key::from_tonic_mode(tonic, mode)?,
        scale,
        sixth.into(),
        seventh.into(),
        case == NumeralCase::Quality,
    )?;
    Ok(serde_wasm_bindgen::to_value(&describe(&numeral)?)?)
}

fn read_scale(pitches: &str) -> Result<Scale, Error> {
    let pitches = pitches
        .split_whitespace()
        .map(read_pitch)
        .collect::<Result<Vec<_>, _>>()?;
    Scale::from_pitches(&pitches)
}

fn describe(numeral: &RomanNumeral) -> Result<NumeralReading, Error> {
    let chord = numeral.to_chord()?;
    let key = numeral.effective_key_of()?;
    let (primary, _) = music21::roman::split_secondary(numeral.figure());
    Ok(NumeralReading {
        primary_figure: primary.to_string(),
        numeral_alone: numeral.roman_numeral_alone(),
        degree: numeral.degree(),
        front_alteration: numeral.front_alteration_string(),
        alteration: numeral.accidental(),
        implied_quality: numeral.implied_quality().name(),
        figures_written: numeral.figures_written().to_string(),
        bracketed: numeral.bracketed_alterations().to_vec(),
        omitted: numeral.omitted_steps().to_vec(),
        secondary: numeral.secondary().map(str::to_string),
        key_tonic: written_name(&key.tonic()),
        key_mode: key.mode().to_string(),
        pitches: chord.iter_pitches().map(WrittenPitch::from).collect(),
        root: chord.overridden_root().map(WrittenPitch::from),
    })
}

/// The figure a chord has in a key, and the key: its own where none is given.
/// Nothing for a chord without notes.
#[derive(Serialize)]
struct NamedNumeral {
    figure: String,
    key_tonic: String,
    key_mode: String,
}

#[wasm_bindgen]
pub fn numeral_of_chord(
    pitches: &str,
    root: Option<String>,
    bass: Option<String>,
    tonic: Option<String>,
    mode: Option<String>,
) -> Result<JsValue, JsError> {
    let chord = read_chord(pitches, root, bass)?;
    let key = tonic
        .map(|tonic| Key::from_tonic_mode(&tonic, mode.as_deref()))
        .transpose()?;
    let named =
        music21::roman_numeral_from_chord(&chord, key.as_ref())?.map(|numeral| NamedNumeral {
            figure: numeral.figure().to_string(),
            key_tonic: written_name(&numeral.key().tonic()),
            key_mode: numeral.key().mode().to_string(),
        });
    Ok(serde_wasm_bindgen::to_value(&named)?)
}
