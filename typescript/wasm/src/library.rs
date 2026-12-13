//! The library surface for Music21TS: bindings over the crate's core types,
//! next to the page-specific bindings in the root module. Everything a
//! JavaScript consumer creates or reads is a plain object; failures surface
//! as the crate's own error messages through `JsValue`.

use music21::{Duration, Interval, Key, Note, Pitch};
use serde::Serialize;
use wasm_bindgen::prelude::*;

use crate::{PitchInfo, Tunings};

/// A note: its pitch plus what music21 says about its duration.
#[derive(Serialize)]
struct NoteInfo {
    pitch: PitchInfo,
    full_name: String,
    quarter_length: Option<f64>,
}

/// The distance between two pitches, named the way music21 names it.
#[derive(Serialize)]
struct IntervalInfo {
    name: String,
    nice_name: String,
    directed_name: String,
    specifier: String,
    semitones: f64,
    generic_number: i32,
}

/// A key: the tonic in music21's spelling, its mode, and its signature.
#[derive(Serialize)]
struct KeyInfo {
    tonic: String,
    mode: String,
    sharps: i32,
}

/// One note or rest of a tiny-notation melody, with its place in the bar.
#[derive(Serialize)]
struct TinyNotationElement {
    offset: f64,
    kind: &'static str,
    name_with_octave: String,
    midi: Option<i32>,
    quarter_length: Option<f64>,
}

#[wasm_bindgen]
/// The pitch a name or number token stands for.
pub fn pitch_from_name(name: &str) -> Result<JsValue, JsValue> {
    let pitch: Pitch = name
        .parse()
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    pitch_value(&pitch)
}

#[wasm_bindgen]
/// The frequency of a place in pitch space in every tuning system. It is not
/// asked by name, since a name does not carry every microtone.
pub fn pitch_tunings(pitch_space: f64) -> Result<JsValue, JsValue> {
    let pitch = Pitch::from_pitch_space(pitch_space)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    serde_wasm_bindgen::to_value(&crate::tuning_frequencies(&pitch))
        .map_err(|err: serde_wasm_bindgen::Error| JsValue::from_str(&err.to_string()))
}

#[wasm_bindgen]
/// The pitch a MIDI number stands for.
pub fn pitch_from_midi(midi: i32) -> Result<JsValue, JsValue> {
    let pitch = Pitch::from_midi(midi)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    pitch_value(&pitch)
}

#[wasm_bindgen]
/// The pitch nearest a frequency in equal temperament.
pub fn pitch_from_frequency(hertz: f64) -> Result<JsValue, JsValue> {
    let pitch = Pitch::from_frequency(hertz)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    pitch_value(&pitch)
}

#[wasm_bindgen]
/// Transposes a pitch by an interval named the way music21 names intervals, `P5`, `-m6`.
pub fn transpose_pitch(name: &str, interval_name: &str) -> Result<JsValue, JsValue> {
    let pitch: Pitch = name
        .parse()
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    let interval = Interval::from_name(interval_name)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    let transposed = pitch
        .transpose(&interval)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    pitch_value(&transposed)
}

#[wasm_bindgen]
/// The note a name stands for, with an optional quarter length.
pub fn note_from_name(name: &str, quarter_length: Option<f64>) -> Result<JsValue, JsValue> {
    let mut note =
        Note::from_name(name).map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    if let Some(quarter_length) = quarter_length {
        note.set_duration(
            Duration::new(quarter_length)
                .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?,
        );
    }
    let pitch = pitch_info(note.pitch());
    serde_wasm_bindgen::to_value(&NoteInfo {
        pitch,
        full_name: note.full_name(),
        quarter_length: note.duration().map(|duration| duration.quarter_length()),
    })
    .map_err(|err: serde_wasm_bindgen::Error| JsValue::from_str(&err.to_string()))
}

#[wasm_bindgen]
/// The interval a name stands for, `P5`, `d5`, `-m6`.
pub fn interval_from_name(name: &str) -> Result<JsValue, JsValue> {
    let interval = Interval::from_name(name)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    interval_value(&interval)
}

#[wasm_bindgen]
/// The interval from one pitch to another.
pub fn interval_between(from: &str, to: &str) -> Result<JsValue, JsValue> {
    let start: Pitch = from
        .parse()
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    let end: Pitch = to
        .parse()
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    let interval = Interval::between_pitches(&start, &end)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    interval_value(&interval)
}

#[wasm_bindgen]
/// The key a name stands for: `C`, `a`, `B-` -- music21's own spelling.
pub fn key_from_name(name: &str) -> Result<JsValue, JsValue> {
    let key: Key = name
        .parse()
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    serde_wasm_bindgen::to_value(&KeyInfo {
        tonic: key.tonic_pitch_name_with_case(),
        mode: key.mode().to_string(),
        sharps: key.sharps(),
    })
    .map_err(|err: serde_wasm_bindgen::Error| JsValue::from_str(&err.to_string()))
}

#[wasm_bindgen]
/// Reads a music21 tiny-notation melody into its notes and rests, with each
/// one's offset from the start, its pitch and its quarter length.
pub fn tiny_notation(source: &str) -> Result<JsValue, JsValue> {
    let stream = music21::tinynotation::from_tiny_notation(source)
        .map_err(|err: music21::Error| JsValue::from_str(&err.to_string()))?;
    let elements = stream
        .notes_and_rests()
        .into_iter()
        .map(|(offset, element)| match element {
            music21::StreamElement::Note(note) => TinyNotationElement {
                offset,
                kind: "note",
                name_with_octave: note.pitch_name_with_octave(),
                midi: Some(note.pitch().midi()),
                quarter_length: note.duration().map(|duration| duration.quarter_length()),
            },
            music21::StreamElement::Chord(chord) => TinyNotationElement {
                offset,
                kind: "chord",
                name_with_octave: chord
                    .pitches()
                    .iter()
                    .map(Pitch::name_with_octave)
                    .collect::<Vec<_>>()
                    .join(" "),
                midi: chord.pitches().first().map(|pitch| pitch.midi()),
                quarter_length: chord.duration().map(|duration| duration.quarter_length()),
            },
            music21::StreamElement::Rest(rest) => TinyNotationElement {
                offset,
                kind: "rest",
                name_with_octave: String::new(),
                midi: None,
                quarter_length: Some(rest.duration().quarter_length()),
            },
            _ => TinyNotationElement {
                offset,
                kind: "other",
                name_with_octave: String::new(),
                midi: None,
                quarter_length: None,
            },
        })
        .collect::<Vec<_>>();
    serde_wasm_bindgen::to_value(&elements)
        .map_err(|err: serde_wasm_bindgen::Error| JsValue::from_str(&err.to_string()))
}

fn pitch_info(pitch: &Pitch) -> PitchInfo {
    crate::pitch_infos(std::slice::from_ref(pitch), Tunings::Omitted)
        .pop()
        .expect("one pitch in, one pitch info out")
}

fn pitch_value(pitch: &Pitch) -> Result<JsValue, JsValue> {
    serde_wasm_bindgen::to_value(&pitch_info(pitch))
        .map_err(|err: serde_wasm_bindgen::Error| JsValue::from_str(&err.to_string()))
}

fn interval_value(interval: &Interval) -> Result<JsValue, JsValue> {
    serde_wasm_bindgen::to_value(&IntervalInfo {
        // `Interval::name` is the crate's spelled-out name; music21's `name`
        // is the diatonic interval's.
        name: interval.diatonic().name(),
        nice_name: interval.name(),
        directed_name: interval.directed_name(),
        specifier: interval.specifier().to_string(),
        semitones: interval.semitones(),
        generic_number: interval.generic().value(),
    })
    .map_err(|err: serde_wasm_bindgen::Error| JsValue::from_str(&err.to_string()))
}
