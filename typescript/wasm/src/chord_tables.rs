//! The crate's chord tables for music21j-rs's `chordTables` module, which
//! keeps music21's names for them. An address goes across as its parts:
//! cardinality, Forte class, inversion.

use music21::chord::tables;
use wasm_bindgen::prelude::*;

/// Which of a pair of inversions a Forte name tells apart.
#[wasm_bindgen]
#[derive(Clone, Copy)]
pub enum ForteNaming {
    /// Transposition only, with the `A` or `B`: music21's `tn`.
    Tn,
    /// Inversion as well, without the letter: music21's `tni`.
    TnI,
}

/// The address of a chord's pitch classes, in order and without repeats:
/// cardinality, Forte class, inversion and original pitch class.
#[wasm_bindgen]
pub fn chord_table_address(pitch_classes: &[u8]) -> Result<Vec<i32>, JsError> {
    let address = tables::address_of_pitch_classes(pitch_classes)?;
    Ok(vec![
        address.cardinality.into(),
        address.forte_class.into(),
        address.inversion.into(),
        address.pitch_class_original.into(),
    ])
}

/// Which inversions a set class has: `0`, or `-1` and `1`.
#[wasm_bindgen]
pub fn forte_inversions(cardinality: u8, forte_class: u8) -> Result<Vec<i8>, JsError> {
    Ok(tables::inversions_available(cardinality, forte_class)?)
}

#[wasm_bindgen]
pub fn forte_normal_form(
    cardinality: u8,
    forte_class: u8,
    inversion: Option<i8>,
) -> Result<Vec<u8>, JsError> {
    Ok(tables::normal_form(cardinality, forte_class, inversion)?)
}

#[wasm_bindgen]
pub fn forte_prime_form(cardinality: u8, forte_class: u8) -> Result<Vec<u8>, JsError> {
    Ok(tables::prime_form(cardinality, forte_class)?)
}

#[wasm_bindgen]
pub fn forte_interval_vector(
    cardinality: u8,
    forte_class: u8,
    inversion: Option<i8>,
) -> Result<Vec<u8>, JsError> {
    Ok(tables::interval_class_vector(
        cardinality,
        forte_class,
        inversion,
    )?)
}

/// The set classes with an interval vector, as cardinality and Forte class
/// after one another.
#[wasm_bindgen]
pub fn forte_classes_with_vector(vector: &[u8]) -> Result<Vec<u8>, JsError> {
    let classes = tables::set_classes_with_interval_vector(vector)?;
    Ok(classes.into_iter().flat_map(<[u8; 2]>::from).collect())
}

/// The address of the Z-related set class; empty where there is none.
#[wasm_bindgen]
pub fn forte_z_relation(
    cardinality: u8,
    forte_class: u8,
    inversion: Option<i8>,
) -> Result<Vec<i32>, JsError> {
    // The answer does not depend on the inversion, but a wrong one is no
    // address.
    tables::read_address(cardinality, forte_class, inversion)?;
    let related = tables::z_related_class(cardinality, forte_class)?;
    Ok(
        related.map_or_else(Vec::new, |(cardinality, forte_class, inversion)| {
            vec![cardinality.into(), forte_class.into(), inversion.into()]
        }),
    )
}

/// What a set class is called; nothing where it has no common name.
#[wasm_bindgen]
pub fn forte_common_names(
    cardinality: u8,
    forte_class: u8,
    inversion: Option<i8>,
) -> Result<Option<Vec<String>>, JsError> {
    let names = tables::common_names(cardinality, forte_class, inversion)?;
    Ok(names.map(|names| names.into_iter().map(str::to_string).collect()))
}

#[wasm_bindgen]
pub fn forte_name(
    cardinality: u8,
    forte_class: u8,
    inversion: Option<i8>,
    naming: ForteNaming,
) -> Result<String, JsError> {
    Ok(tables::forte_name(
        cardinality,
        forte_class,
        inversion,
        matches!(naming, ForteNaming::TnI),
    )?)
}
