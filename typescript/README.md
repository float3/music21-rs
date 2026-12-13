# Music21TS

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
pitch.frequency; // 261.6255653005986
pitch.transpose("P5").nameWithOctave; // "G4"

Note.fromName("E-4", 1.5).quarterLength; // 1.5
Interval.betweenNames("C4", "E-4").name; // "Minor Third"
Key.fromName("b-").mode; // "minor"

const chord = Chord.fromString("C4 E4 G4");
chord.commonName; // "major triad"
chord.pitches.map((p) => p.midi); // [60, 64, 67]

RomanNumeral.realize("V65/V", "g").pitches; // ["C#5", "E5", "G5", "A5"]
Scale.realize("MajorScale", "C4").pitchNames; // ["C", "D", "E", ...]
TinyNotation.parse("c4 e4 g4").map((el) => el.nameWithOctave); // ["C4", "E4", "G4"]
```

`init()` loads the WebAssembly file beside the module, once. If a bundler moves that file, pass its URL: `init(url)`. Names are music21's, with `-` for a flat.

`raw` holds every function of the engine under its own snake_case name, including those no class wraps: scores, MusicXML, tuning systems, Harte chords, tone rows. The [browser demos](https://hilll.dev/music21-rs/) use it. It may change in any release.

## Building

Needs Rust with the `wasm32-unknown-unknown` target, [wasm-pack](https://rustwasm.github.io/wasm-pack/) and Node 22.18 or later.

```sh
npm ci
npm run build   # the engine in wasm/, then the library, into dist/
npm test
```

## License

AGPL-3.0-only.
