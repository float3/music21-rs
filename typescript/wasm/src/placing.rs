//! Where a stream's elements stand, for music21j-rs's `Stream.placed`.

use music21::{
    Duration, Error, Rest, Stream, StreamElement, StreamEvent, StreamKind, TimeSignature,
};
use serde::{Deserialize, Serialize};
use wasm_bindgen::prelude::*;

/// What a stream of music21j-rs's is to the crate.
#[derive(Clone, Copy, Deserialize)]
enum GivenKind {
    Stream,
    Voice,
    Measure,
    Part,
    Score,
}

impl From<GivenKind> for StreamKind {
    fn from(kind: GivenKind) -> Self {
        match kind {
            GivenKind::Stream => Self::Stream,
            GivenKind::Voice => Self::Voice,
            GivenKind::Measure => Self::Measure,
            GivenKind::Part => Self::Part,
            GivenKind::Score => Self::Score,
        }
    }
}

#[derive(Deserialize)]
struct GivenStream {
    kind: GivenKind,
    number: i32,
    padding_left: f64,
    held: Vec<(f64, Given)>,
}

/// An element, as much of it as its place depends on.
#[derive(Deserialize)]
enum Given {
    Stream(GivenStream),
    Meter(String),
    Other,
}

/// What the crate says of one element, in the order the elements were given.
#[derive(Serialize)]
struct PlaceReading {
    offset: f64,
    measure_number: Option<i32>,
    beat: Option<f64>,
    beat_string: Option<String>,
    beat_length: Option<f64>,
    beat_strength: Option<f64>,
}

impl GivenStream {
    fn read(self) -> Result<Stream, Error> {
        let events = self
            .held
            .into_iter()
            .map(|(offset, given)| Ok(StreamEvent::new(offset, given.read()?)))
            .collect::<Result<Vec<_>, Error>>()?;
        let mut stream = Stream::from_events(events);
        stream.set_kind(self.kind.into());
        stream.set_number(self.number);
        stream.set_padding_left(self.padding_left);
        Ok(stream)
    }
}

impl Given {
    fn read(self) -> Result<StreamElement, Error> {
        Ok(match self {
            Self::Stream(stream) => StreamElement::Stream(Box::new(stream.read()?)),
            Self::Meter(ratio) => {
                StreamElement::TimeSignature(TimeSignature::from_ratio_string(&ratio)?)
            }
            Self::Other => StreamElement::Rest(Rest::new(Duration::new(0.0)?)),
        })
    }
}

/// The place of everything in a stream that is not itself a stream. The
/// elements of each stream are to be given in the order of their offsets.
#[wasm_bindgen]
pub fn place_elements(stream: JsValue) -> Result<JsValue, JsError> {
    let stream = serde_wasm_bindgen::from_value::<GivenStream>(stream)?.read()?;
    let places = stream
        .placed()
        .iter()
        .map(|place| {
            Ok(PlaceReading {
                offset: place.offset(),
                measure_number: place.measure_number(),
                beat: place.beat()?,
                beat_string: place.beat_string()?,
                beat_length: place.beat_duration()?.map(|beat| beat.quarter_length()),
                beat_strength: place.beat_strength()?,
            })
        })
        .collect::<Result<Vec<_>, Error>>()?;
    Ok(serde_wasm_bindgen::to_value(&places)?)
}
