# music21j-rs

[![npm](https://img.shields.io/npm/v/music21j-rs.svg)](https://www.npmjs.com/package/music21j-rs)
[![music21j-rs coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fhilll.dev%2Fmusic21-rs%2Freports%2Fbadge-typescript.json)](https://hilll.dev/music21-rs/reports/typescript/#coverage)

Music theory, notation and playback for TypeScript: a drop-in replacement for [music21j](https://github.com/cuthbertLab/music21j), the JavaScript version of [music21](https://github.com/cuthbertLab/music21). It is music21j's source, with its theory code being replaced by [music21-rs](https://github.com/float3/music21-rs), a Rust port of music21, compiled to WebAssembly. Replaced so far: `Chord`'s names, root, bass, inversion, quality and set class, and how `RomanNumeral` reads its figure. music21j's own tests run on it unmodified, and all pass.

```sh
npm install music21j-rs
```

## Usage

```ts
import { chord, interval, key, pitch, roman, tinyNotation } from 'music21j-rs';

const c = new chord.Chord('C4 E4 G4');
c.commonName; // 'major triad'
c.forteClass; // '3-11B'
c.pitches.map(p => p.midi); // [60, 64, 67]

const p = new pitch.Pitch('C4');
p.frequency; // 261.6255653005986
p.transpose('P5').nameWithOctave; // 'G4'

new interval.Interval(new pitch.Pitch('C4'), new pitch.Pitch('E-4')).name; // 'm3'
new key.Key('b-').mode; // 'minor'
new roman.RomanNumeral('V7', 'g').pitches.map(p => p.name); // ['D', 'F#', 'A', 'C']

const s = tinyNotation.TinyNotation('3/4 c4 e4 g4');
s.flatten().notes.length; // 3
```

In a page, `s.appendNewDOM(element)` draws the stream and `s.playStream()` plays it. The styles are in `music21j-rs/music21j-rs.css`.

With a script tag, everything is under the global `music21`:

```html
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/music21j-rs/dist/music21j-rs.css" />
<script src="https://cdn.jsdelivr.net/npm/music21j-rs"></script>
```

## Coming from music21j

Import `music21j-rs` where you imported `music21j`. The modules, classes and members have the same names. What differs:

- The module build loads its WebAssembly file while it is imported, with a top-level `await`, so a bundler must target ES2022 or later. The script build has the file inside.
- It is imported in Node 20 or later too. There, whatever needs a page does not work: drawing, playback and writing MusicXML.
- Installing it does not download music21j's soundfonts, about 90 MB. Playback looks for them where music21j does.
- `Chord` takes numbers and has `pitchedCommonName`, and `Pitch` has `transpose`, as in music21.
- Where music21j's `Chord` answers differently from Python's music21, music21j-rs answers as Python does: `C4 C#4` is an `Augmented Unison`, not `interval class 1`. The same goes for `RomanNumeral`.
- `roman.romanNumeralFromChord` is there, as in music21.
- `Stream.placed()` says where every element in a stream stands: its offset, measure and beat there. `.offset` and `.beat` answer for one stream only.
- `.eq()` compares values: two notes of one pitch and length are equal. Use `===` to ask for the same object.
- `new Key('Bb')` is read as `new Key('B-')` is.
- A negative `Duration` is refused, and MusicXML export gives the same file each time.
- The licence is AGPL-3.0, not BSD.

## The engine alone

`music21j-rs/engine` has every function of the Rust engine under its own snake_case name, with no DOM and none of music21j: tuning systems, Harte chords, tone rows, adaptive scores. The [browser demos](https://hilll.dev/music21-rs/) use it. It may change in any release.

```js
import { init, raw } from 'music21j-rs/engine';

await init();
raw.forte_prime_form(3, 11);
```

`init()` loads the WebAssembly file beside the module, once. If a bundler moves that file, pass its URL: `init(url)`.

The [reports page](https://hilll.dev/music21-rs/reports/typescript/) has the tests and their coverage, the music21 members it has, its speed beside music21's and its size.

## Building

The source is the `music21j` submodule (`git submodule update --init music21j`), with the modules in `src/` in place of music21j's own. The build puts the two together in `assembled/`. It needs Rust with the `wasm32-unknown-unknown` target, [wasm-pack](https://rustwasm.github.io/wasm-pack/) and Node 22.18 or later. The tests need Chrome.

```sh
npm ci
npm run build   # the engine in wasm/, then the library, into dist/
npm test
```

## License

AGPL-3.0-only. The parts from music21j are copyright Michael Scott Asato Cuthbert, under the BSD 3-clause license in [LICENSE-music21j](LICENSE-music21j).
