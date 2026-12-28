//! The crate's answers about a chord, for music21j-rs's `Chord`.
//!
//! The chord stays a TypeScript object. It goes across as its pitches, with
//! the root and the bass set by hand where there are any, and a pitch comes
//! back as its place among them. A pitch is written `B-:1`, or `B-` where its
//! octave is only implied: without the colon, `B-1` is also B in octave -1.

use music21::{Chord, Error, Pitch};
use wasm_bindgen::prelude::*;

/// What stands between a pitch's name and its octave.
const OCTAVE_MARK: char = ':';

/// What a chord can be asked to be.
#[wasm_bindgen]
#[derive(Clone, Copy)]
pub enum ChordKind {
    MajorTriad,
    MinorTriad,
    DiminishedTriad,
    AugmentedTriad,
    Triad,
    Seventh,
    DominantSeventh,
    DiminishedSeventh,
    DominantV,
    Tonic,
}

pub(crate) fn read_pitch(text: &str) -> Result<Pitch, Error> {
    let Some((name, octave)) = text.split_once(OCTAVE_MARK) else {
        return Pitch::from_name(text);
    };
    let octave = octave
        .parse()
        .map_err(|_| Error::Chord(format!("no octave in {text:?}")))?;
    Pitch::from_name_and_octave(name, octave)
}

pub(crate) fn read_chord(
    pitches: &str,
    root: Option<String>,
    bass: Option<String>,
) -> Result<Chord, Error> {
    let pitches = pitches
        .split_whitespace()
        .map(read_pitch)
        .collect::<Result<Vec<_>, _>>()?;
    let mut chord = Chord::new(pitches.as_slice())?;
    chord.set_root(root.as_deref().map(read_pitch).transpose()?);
    chord.set_bass(bass.as_deref().map(read_pitch).transpose()?);
    Ok(chord)
}

/// Where in the chord a pitch borrowed from it is.
fn place_of(chord: &Chord, found: Option<&Pitch>) -> Option<usize> {
    let found = found?;
    chord
        .iter_pitches()
        .position(|pitch| std::ptr::eq(pitch, found))
}

/// The pitch the chord's notes make its root.
#[wasm_bindgen]
pub fn chord_root(pitches: &str) -> Result<Option<usize>, JsError> {
    let chord = read_chord(pitches, None, None)?;
    Ok(place_of(&chord, chord.found_root()))
}

/// The pitch the chord's notes make its bass.
#[wasm_bindgen]
pub fn chord_bass(pitches: &str) -> Result<Option<usize>, JsError> {
    let chord = read_chord(pitches, None, None)?;
    Ok(place_of(&chord, chord.found_bass()))
}

/// The inversion a root and a bass make: none without a pitch.
#[wasm_bindgen]
pub fn chord_inversion(pitches: &str, root: String, bass: String) -> Result<Option<u8>, JsError> {
    Ok(read_chord(pitches, Some(root), Some(bass))?.found_inversion())
}

#[wasm_bindgen]
pub fn chord_common_name(
    pitches: &str,
    root: Option<String>,
    bass: Option<String>,
) -> Result<String, JsError> {
    Ok(read_chord(pitches, root, bass)?.common_name())
}

#[wasm_bindgen]
pub fn chord_pitched_common_name(
    pitches: &str,
    root: Option<String>,
    bass: Option<String>,
) -> Result<String, JsError> {
    Ok(read_chord(pitches, root, bass)?.pitched_common_name())
}

#[wasm_bindgen]
pub fn chord_is(
    pitches: &str,
    root: Option<String>,
    bass: Option<String>,
    kind: ChordKind,
) -> Result<bool, JsError> {
    let chord = read_chord(pitches, root, bass)?;
    Ok(match kind {
        ChordKind::MajorTriad => chord.is_major_triad(),
        ChordKind::MinorTriad => chord.is_minor_triad(),
        ChordKind::DiminishedTriad => chord.is_diminished_triad(),
        ChordKind::AugmentedTriad => chord.is_augmented_triad(),
        ChordKind::Triad => chord.is_triad(),
        ChordKind::Seventh => chord.is_seventh(),
        ChordKind::DominantSeventh => chord.is_dominant_seventh(),
        ChordKind::DiminishedSeventh => chord.is_diminished_seventh(),
        ChordKind::DominantV => chord.can_be_dominant_v(),
        ChordKind::Tonic => chord.can_be_tonic(),
    })
}

/// Whether the chord is a seventh chord with these semitones above its root.
#[wasm_bindgen]
pub fn chord_is_seventh_of_type(
    pitches: &str,
    root: Option<String>,
    bass: Option<String>,
    semitones: &[u8],
) -> Result<bool, JsError> {
    Ok(read_chord(pitches, root, bass)?.is_seventh_of_type(semitones))
}

/// The first pitch a generic interval above a root: the third, for step 3.
#[wasm_bindgen]
pub fn chord_step(pitches: &str, root: String, step: u8) -> Result<Option<usize>, JsError> {
    let chord = read_chord(pitches, None, None)?;
    let root = read_pitch(&root)?;
    Ok(place_of(&chord, chord.chord_step_with_root(step, &root)))
}

/// How many semitones above a root that pitch is.
#[wasm_bindgen]
pub fn chord_step_semitones(pitches: &str, root: String, step: u8) -> Result<Option<u8>, JsError> {
    let chord = read_chord(pitches, None, None)?;
    let root = read_pitch(&root)?;
    Ok(chord.semitones_from_chord_step_with_root(step, &root))
}
