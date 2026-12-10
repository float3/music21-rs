# Music21TS

Music theory for TypeScript, powered by [float3/music21-rs](https://github.com/float3/music21-rs) compiled to WebAssembly.

The engine is the Rust port — its `music21-rs-web` crate, built with `wasm-pack`; this library wraps it with idiomatic TypeScript: `Pitch`, `Note`, `Interval`, `Key`, `Chord`, `RomanNumeral`, `Scale` and `TinyNotation`. The browser demos under `examples/web/` import this library instead of the raw bindings.

## Usage

```ts
import { init, Pitch, Note, Interval, Key, Chord, TinyNotation } from "@music21ts/music";

await init();

const pitch = Pitch.fromName("C4");
pitch.midi; // 60
pitch.frequency; // 261.6255653005986
pitch.transpose("P5").nameWithOctave; // "G4"

const note = Note.fromName("E-4", 1.5);
note.quarterLength; // 1.5

const interval = Interval.betweenNames("C4", "E-4");
interval.name; // "Minor Third"

const key = Key.fromName("b-");
key.mode; // "minor"

const chord = Chord.fromString("C4 E4 G4");
chord.commonName; // "major triad"
chord.forteClass; // "3-11"
chord.abcNotation; // a little ABC document of the chord

const melody = TinyNotation.parse("c4 e4 g4");
melody.map((el) => el.nameWithOctave); // ["C4", "E4", "G4"]
```

`init()` loads the WebAssembly module once; every class method then calls into it.

Beyond the classes, the engine exposes the same bindings as music21-rs's web examples — Harte chords, roman numerals from chords, scale realization and the tuning systems — through `Scale`, `RomanNumeral` and the `raw` accessor on `Chord` results.

## Building the engine

The compiled engine is committed under `src/generated/music21_wasm`. To refresh it after changing music21-rs, run:

```sh
npm run build:wasm        # the crate at ../examples/web by default
```

This requires [`wasm-pack`](https://rustwasm.github.io/wasm-pack/) and the `wasm32-unknown-unknown` Rust target.
