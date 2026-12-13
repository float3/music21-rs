# Music21TS

[![npm](https://img.shields.io/npm/v/music21ts.svg)](https://www.npmjs.com/package/music21ts)
[![Music21TS coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fhilll.dev%2Fmusic21-rs%2Freports%2Fbadge-typescript.json)](https://hilll.dev/music21-rs/reports/typescript/#coverage)

Music theory for TypeScript: [music21-rs](https://github.com/float3/music21-rs), a Rust port of [music21](https://github.com/cuthbertLab/music21), compiled to WebAssembly. Works in browsers and in Node 20 or later.

```sh
npm install music21ts
```

## Usage

```ts
import { init, Chord, Interval, Key, Note, Pitch, RomanNumeral, Scale, TinyNotation } from "music21ts";

await init();

const pitch = Pitch.fromName("C4");
pitch.midi; // 60
pitch.frequency; // 261.6255653005985
pitch.transpose("P5").nameWithOctave; // "G4"

Note.fromName("E-4", 1.5).quarterLength; // 1.5
Interval.betweenNames("C4", "E-4").name; // "m3"
Key.fromName("b-").mode; // "minor"

const chord = Chord.fromString("C4 E4 G4");
chord.commonName; // "major triad"
chord.pitches.map((p) => p.midi); // [60, 64, 67]

RomanNumeral.realize("V65/V", "g").pitches; // ["C#5", "E5", "G5", "A5"]
Scale.realize("MajorScale", "C4").pitchNames; // ["C", "D", "E", "F", "G", "A", "B", "C"]
TinyNotation.parse("c4 e4 g4").map((el) => el.nameWithOctave); // ["C4", "E4", "G4"]
```

`init()` loads the WebAssembly file beside the module, once. If a bundler moves that file, pass its URL: `init(url)`. Classes and members have music21's names and give its answers. Flats are read as `-` or `b` and written `b`: `Bb4`.

`raw` holds every function of the engine under its own snake_case name, including those no class wraps: scores, MusicXML, tuning systems, Harte chords, tone rows. The [browser demos](https://hilll.dev/music21-rs/) use it. It may change in any release.

The [reports page](https://hilll.dev/music21-rs/reports/typescript/) has its tests and their coverage, the music21 members it has, its speed beside music21's and its size.

## Building

Needs Rust with the `wasm32-unknown-unknown` target, [wasm-pack](https://rustwasm.github.io/wasm-pack/) and Node 22.18 or later.

```sh
npm ci
npm run build   # the engine in wasm/, then the library, into dist/
npm test
```

## License

AGPL-3.0-only.
