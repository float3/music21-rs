# music21-rs

[![CI](https://github.com/float3/music21-rs/actions/workflows/ci.yml/badge.svg)](https://github.com/float3/music21-rs/actions/workflows/ci.yml)
[![crates.io](https://img.shields.io/crates/v/music21.svg)](https://crates.io/crates/music21)
[![docs.rs](https://docs.rs/music21/badge.svg)](https://docs.rs/music21)
[![npm](https://img.shields.io/npm/v/music21j-rs.svg)](https://www.npmjs.com/package/music21j-rs)
[![music21 members in the crate](https://img.shields.io/endpoint?url=https%3A%2F%2Fhilll.dev%2Fmusic21-rs%2Freports%2Fbadge-crate.json)](https://hilll.dev/music21-rs/reports/#ported)
[![music21 doctests passing](https://img.shields.io/endpoint?url=https%3A%2F%2Fhilll.dev%2Fmusic21-rs%2Freports%2Fbadge-doctests.json)](https://hilll.dev/music21-rs/reports/#doctests)
[![music21j-rs coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fhilll.dev%2Fmusic21-rs%2Freports%2Fbadge-typescript.json)](https://hilll.dev/music21-rs/reports/typescript/#coverage)

a rust port of the analysis half of
[music21](https://github.com/cuthbertLab/music21): pitches, intervals, chords,
keys, scales, roman numerals, chord symbols, figured bass and its realization,
durations, meters, clefs, articulations, ornaments, tone rows, sieves, tempo
marks and voice leading. it keeps music21's data
model and answers, so a chord is named, a numeral realized and a scale spelled
as music21 does it. the same code is also packaged for Python, in
[python/](./python/README.md), and for TypeScript, as music21j-rs in
[typescript/](./typescript/README.md).

the [reports page](https://hilll.dev/music21-rs/reports/) has the full
numbers: every music21 method and whether it is ported, the doctest and test
suite results, coverage, benchmarks and sizes, refreshed on every push. the
crate, the wheel and music21j-rs each have a page there.

## coverage of music21

- 92% of the public methods of the ported music21 classes are in the crate.
- the crate's own tests cover 95% of its lines and of its functions.
- all 40 music21 modules whose doctests run against the port pass every
  example, 9,185 of them: `pitch`, `interval`, `chord`, `chord.tables`,
  `note`, `duration`, `key`, `scale`, `scale.scala`, `roman`, `harmony`,
  `serial`, `sieve`, `meter.base`, `meter.core`, `beam`, `tie`, `volume`,
  `dynamics`, `instrument`, `clef`, `articulations`, `expressions`, `tempo`,
  `voiceLeading`, `analysis.discrete`, `analysis.enharmonics`,
  `analysis.harmonicFunction`, `analysis.neoRiemannian`,
  `analysis.transposition`, and ten of `figuredBass`: `notation`,
  `possibility`, `realizerScale`, `rules`, `resolution`, `segment`,
  `harmony`, `checker`, and the `realizer` and `examples` that realize whole
  lines over them.
- music21's own test suite gives the same results with the crate's classes
  standing in for music21's as with music21 alone.

- MusicXML export writes what music21's exporter writes for a notated
  score, and 41 scores from music21's corpus — chorales, lead sheets,
  piano music, whole string quartets — come out byte for byte the same.
- MusicXML import reads a file as music21's reader reads it: those same
  scores, read by the crate and written back, give the text music21 gives
  after reading them itself.
- with `ExportOptions::make_notation` the export works out the notation a
  score leaves unsaid first, as music21's does by default: measures, rests,
  ties, accidentals, beams, tuplet brackets. 244 subjects — MIDI files,
  ABC tunes with no barlines, loose notes, notated corpus scores — come out
  byte for byte as music21 writes them.

not ported: music21's sites and context search (a crate stream knows
nothing outside itself, so what music21 finds in context is passed in),
its plotting, recording from a microphone and following a score live, and
the corpus.

## speed and size

times per call, from the
[benchmark](https://hilll.dev/music21-rs/reports/#speedups) against music21
11 on Python 3.13.

| | music21 | music21-rs | speedup |
| --- | ---: | ---: | ---: |
| `Pitch::from_name("C#4")` | 1.55 us | 0.22 us | 7x |
| `Interval::from_name("P5")` | 7.5 us | 0.21 us | 35x |
| `Chord::new("C4 E4 G4")` | 16.2 us | 0.79 us | 21x |
| `Chord::common_name` | 526 us | 14.8 us | 36x |
| `Chord::forte_class` | 244 us | 7.4 us | 33x |
| `Chord::root` | 115 us | 6.4 us | 18x |
| `Pitch::transpose` by a third | 28 us | 0.58 us | 49x |
| `Pitch::get_enharmonic` | 22.7 us | 0.37 us | 62x |
| `Interval::new(p1, p2)` | 9.7 us | 0.47 us | 21x |

the published crate is 8.9 MB of source, 2.4 MB compressed, with the chord
tables and scale definitions compiled in and six small dependencies. a
release binary that names chords and transposes pitches, the benchmark
example, is 441 KB. music21 installs 105 MB.

## using the crate

```bash
cargo add music21
```

default features are empty. `serde` adds `Serialize` and `Deserialize` to the
public types; `scala-archive` bundles the Scala scale archive described below;
`language-detection` bundles music21's excerpts in seven languages, about
1.9 MB, for its language feature `TX1` and `features::language`;
`musicxml` reads and writes MusicXML; `musescore` converts through an installed
MuseScore, and turns `musicxml` on. ABC, MIDI, TinyNotation, Humdrum, MEI
and RomanText are read with no feature at all: `abc::from_abc`,
`midi::from_midi`, `tinynotation::from_tiny_notation`,
`humdrum::from_humdrum`, `mei::from_mei`, `romantext::from_roman_text` and
`noteworthy::from_noteworthy` and `noteworthy::from_nwc` (NoteWorthy
Composer's `.nwctxt` and, uncompressed, `.nwc`), `musedata::from_musedata`
and `capella::from_capella` (a `.capx`'s `score.xml`) each read
what music21 reads into the score music21 makes of it. ABC is
written as well: `abc::to_abc` writes a score as a tune music21's reader and
the crate's both read back as the same score. so is MIDI: `midi::to_midi`
writes the file music21's `streamToMidiFile` writes, byte for byte, its
repeats played out first as `Stream::expand_repeats` plays them. chant
written in Volpiano is read and written by `volpiano::from_volpiano` and
`volpiano::to_volpiano`, as music21's `volpiano` module reads and writes it.
A RomanText analysis is written back by `romantext::to_roman_text`, as
music21's `RnWriter` writes one: every analysis of music21's corpus comes
out the same text on both sides. The two tabular analysis formats beside it
are read as well: `romantext::tsv::from_tsv` reads one of the Digital and
Cognitive Musicology Lab's tables in either of its standards and
`tsv::to_tsv` writes one back, column for column; and
`romantext::clercq_temperley::from_clercq_temperley` reads a de
Clercq-Temperley analysis of the rock corpus -- rules of chords a measure
at a time, played through by a song rule -- as music21's `CTSong.toPart`
reads it. `lily::to_lilypond` writes a score as
LilyPond, as music21's `LilypondConverter` writes it: every MusicXML score
of music21's corpus that music21 can write comes out the same text, space
for space.

music21's analyses of whole pieces are ported beside its chord and pitch
analysis, each held to music21 on its corpus: `Stream::chordify`, the
melodic intervals between consecutive notes, Patel's rhythmic and melodic
variability, metrical depth and melodic accent, windowed and floating key
analysis (`analysis::windowed`, `analysis::floating_key`), and the features
music21 extracts for machine learning, jSymbolic's and its own
(`features::jsymbolic`, `features::native`), and the correction of
scores read by optical music recognition (`omr`), which finds the measures
whose rhythm was misread and puts the likeliest rhythm in their place.
Other readings of a passage are kept beside it as music21's variants
(`variant`): merged in from another version of a score, and made the
score's reading by `Stream::activate_variants`.
A recording of one line is transcribed as music21's `audioSearch` does
it (`audiosearch::monophonic_stream_from_wav`): a WAV file's frequencies
found by autocorrelation, snapped to a scale, smoothed and joined into
notes and rests whose lengths are quantized, the same notes music21 finds.

MuseScore's own files are read with no feature and no MuseScore installed:
`musescore::from_mscx` takes the text of a `.mscx`, as MuseScore 3 and 4 save
it, and hands back the score, held to what MuseScore itself exports from the
same file. it opens and unpacks nothing, so a `.mscz`, which is a zip archive
holding a `.mscx`, is the caller's to unzip. percussion and tablature staves
and a few kinds of line are refused with an error rather than guessed at; the
function's documentation lists them.

name a chord and read its set class:

```rust
use music21::Chord;

let chord: Chord = "C Eb G Bb".parse()?;
assert_eq!(chord.pitched_common_name(), "C-minor seventh chord");
assert_eq!(chord.forte_class().as_deref(), Some("4-26"));
assert_eq!(chord.chord_symbol().as_deref(), Some("Cm7"));
# Ok::<(), music21::Error>(())
```

spell and transpose pitches:

```rust
use music21::{Interval, Pitch};

let mut pitch = Pitch::from_name("C#4")?;
pitch.get_higher_enharmonic_in_place()?;
assert_eq!(pitch.name_with_octave(), "Db4");

let fifth = Interval::from_name("P5")?;
assert_eq!(fifth.transpose_pitch(&pitch)?.name_with_octave(), "Ab4");
assert_eq!(fifth.pythagorean_ratio()?.to_string(), "3/2");
# Ok::<(), music21::Error>(())
```

realize a roman numeral in a key, and analyse a chord as one:

```rust
use music21::{Chord, Key, RomanNumeral};

let key = Key::from_tonic("c")?;
let numeral = RomanNumeral::new("viio7", key.clone())?;
assert_eq!(numeral.to_chord()?.pitch_names(), ["B", "D", "F", "Ab"]);

let analysed = RomanNumeral::analyze(&Chord::new("F Ab C")?, key)?;
assert_eq!(analysed.map(|n| n.figure().to_string()), Some("iv".to_string()));
# Ok::<(), music21::Error>(())
```

beats and accent weights of a time signature:

```rust
use music21::TimeSignature;

let six_eight = TimeSignature::new(6, 8)?;
assert_eq!(six_eight.beat_count(), 2);
assert_eq!(six_eight.accent_weight(1.5)?, 0.5);
# Ok::<(), music21::Error>(())
```

write a score as MusicXML, with the `musicxml` feature:

```rust
# #[cfg(feature = "musicxml")] {
use music21::musicxml::{ExportOptions, to_musicxml};
use music21::{Clef, Note, Stream, StreamKind, TimeSignature};

let mut measure = Stream::with_kind(StreamKind::Measure);
measure.set_number(1);
measure.insert(0.0, Clef::treble());
measure.insert(0.0, TimeSignature::new(3, 4)?);
for name in ["C4", "E4", "G4"] {
    measure.push(Note::from_name(name)?);
}
let mut part = Stream::with_kind(StreamKind::Part);
part.push(measure);
let mut score = Stream::with_kind(StreamKind::Score);
score.push(part);

let xml = to_musicxml(&score, &ExportOptions::default())?;
assert!(xml.contains("<beats>3</beats>"));

// And read it back.
let read = music21::musicxml::from_musicxml(&xml)?;
assert_eq!(read.parts()[0].measures()[0].pitches().len(), 3);
# }
# Ok::<(), music21::Error>(())
```

full API documentation is on [docs.rs](https://docs.rs/music21).

## beyond music21

the tuning code has no counterpart in music21:

- 28 tuning systems as exact ratio tables: just intonation, meantone,
  Pythagorean, Bohlen-Pierce, the Carlos scales and 14 historical keyboard
  temperaments.
- the complete Scala scale archive, 3,994 scales, bundled and searchable with
  the `scala-archive` feature.
- regular temperament theory from the Xenharmonic Wiki: monzos, vals, 95
  temperaments with their commas and mappings, moments of symmetry, and equal
  divisions of any interval.
- adaptive tuning, where a pitch's frequency depends on the chord around it.
- polyrhythms, including the chord a rhythm's ratios give as pitches.
- a check for the same scale filed under two names. scales are compared by
  their cents, so one written as ratios and one written as cents still match.
  The Scala archive has 44 such groups.
- Harte chord notation, `C:maj7/3` or `Bb:(b3,5,b7,9)`, as the
  [`harte`](harte/) crate beside this one: a port of
  [harte-library](https://github.com/andreamust/harte-library) that builds
  music21-rs chords, checked against every label in that library's
  8,064-chord coverage set. it is not music21's, so it is not in this crate.
  for Python, [harte-rs](harte/python/) replaces harte-library with it.

## typescript

[typescript/](./typescript/) is music21j-rs, the `music21j-rs` npm package: a
drop-in replacement for [music21j](https://github.com/cuthbertLab/music21j),
with notation and playback. it is built from
[our fork](https://github.com/float3/music21j) of music21j, whose theory code is
being replaced by the crate, compiled to wasm; `Chord` and `RomanNumeral` are so far.
music21j's own tests run on it. the browser demos use its engine, `music21j-rs/engine`. its
[report](https://hilll.dev/music21-rs/reports/typescript/) has its tests,
their coverage, and its speed beside music21's.

## browser demos

[hilll.dev/music21-rs](https://hilll.dev/music21-rs/) runs the crate in the
browser via wasm, from [examples/web/](./examples/web/): a score editor that
engraves ABC notation with abcjs, analyses its harmony and voice leading, shows
guitar, bass, mandolin or fiddle tablature and plays it in any tuning system,
and exports MIDI and MusicXML; a chord inspector, a
chord browser, a polyrhythm lab, a Harte chord reader, a roman numeral
realizer, a scale finder, a tone row matrix, a chord listener that names what
a microphone hears, whether its notes sound together or one after another, and
a tuning explorer that plays every tuning system, regular temperament, equal
division and Scala scale from the computer keyboard or a MIDI device.
[examples/audio/](./examples/audio/) plays a polyrhythm through the default
audio device.

## development

use the toolchain pinned in [rust-toolchain.toml](./rust-toolchain.toml).
`cargo test` runs the crate's tests and needs nothing else. the full check
is several commands, because the parity suite lives in a crate outside the
workspace:

```bash
# the reference submodule, needed by the parity suite and the Scala archive
git submodule update --init --recursive

# formatting, for each manifest; `--all` does not leave the workspace
cargo fmt --all -- --check
cargo fmt --manifest-path python/Cargo.toml --all -- --check
cargo fmt --manifest-path python-parity/Cargo.toml --all -- --check

# lints, and the generated files that must match their source data
cargo clippy --workspace --all-targets -- -D warnings
cargo run --release -p xtask -- verify-tables
cargo run --release -p xtask -- verify-tuning-tables
cargo run --release -p xtask -- verify-scala-archive
cargo run --release -p xtask -- verify-temperaments
cargo run --release -p xtask -- verify-report-script
cargo check --workspace --locked

# the library, the examples and xtask, under each feature set
cargo test --workspace --all-targets
for flags in "--no-default-features" "--no-default-features --features serde" "--all-features"; do
  cargo clippy --workspace --all-targets $flags -- -D warnings
  cargo test --workspace --all-targets $flags
done

# the parity suite: fixtures, the Scala archive, and music21's doctests,
# each test in a process of its own, as many at once as there are cores;
# it needs nextest, since its suites cannot share one interpreter
cargo nextest run --manifest-path python-parity/Cargo.toml --no-fail-fast
# or one suite, without nextest
cargo test --manifest-path python-parity/Cargo.toml --test parity doctest_key::
# the slowest tests keep music21's answers in python-parity/target/music21-answers,
# by music21 commit; MUSIC21_PARITY_ANSWERS=off asks music21 every time

# music21's own test suite, on music21 and on the crate
cargo run --release -p xtask --features python -- music21-suite
# the wheel's table of where music21 keeps each name (`homes` rewrites it)
cargo run --release -p xtask --features python -- homes --check

# music21j-rs, which needs wasm-pack, Node 22.18 or later, Chrome and the
# music21j submodule
npm --prefix typescript ci
npm --prefix typescript run build
npm --prefix typescript run typecheck
npm --prefix typescript test

# CI's site job; `report` fails when the feature map is stale
cargo doc --workspace --no-deps
cargo run --release -p xtask --features python -- report --features-only
```

the parity suite runs music21's doctests against the crate through an
embedded interpreter, so it needs music21's dependencies, in a virtualenv
made for the same Python as that interpreter (`3.13` below stands for it):

```bash
uv venv .m21venv --python 3.13
uv pip install --python .m21venv chardet joblib jsonpickle lark more_itertools numpy requests webcolors
```

on Windows, pyo3 links against the first `python` on `PATH`. the Microsoft
Store build does not work; set `PYO3_PYTHON` to another interpreter and put
its directory first on `PATH`. `.m21venv`, `venv` and `.venv` are all looked
in; one made for another Python is passed over, since its compiled packages
do not import, and the harness stops with an error naming both versions when
no other is left.

generated files are committed, so normal builds need only Rust. each has
`regenerate-*`, `emit-*` and `verify-*` commands in `xtask`;
`regenerate-all` rebuilds all of them after a submodule bump. `nix develop`
opens a shell with everything CI uses.

## credits and third-party data

`music21-rs` is released under the [AGPL-3.0](./LICENSE). it ports behaviour
from, and bundles data from, the projects below, each under its own licence.

### music21

the chord tables, scale definitions, time-signature behaviour, chord-symbol
kinds and every expectation fixture are derived from
[music21](https://github.com/cuthbertLab/music21), the Python library for
computational musicology by Michael Scott Asato Cuthbert and contributors,
licensed [BSD-3-Clause](https://github.com/cuthbertLab/music21/blob/master/LICENSE).
It is pinned as a git submodule, currently at 11.0.0b9, and is the source of
truth for `data/chord_tables.toml`, `data/*_expectations.toml` and the Rust
emitted from them. thanks to Michael Scott Asato Cuthbert and all music21
contributors for the original library.

### harte-library

the [`harte`](harte/) crate in this repository is a port of
[harte-library](https://github.com/andreamust/harte-library) by Andrea
Poltronieri, licensed
[MIT](https://github.com/andreamust/harte-library/blob/main/LICENSE), and
`harte/data/harte_expectations.toml` is generated from its test data.

### the Scala scale archive

`data/scala_archive.toml` bundles 3,994 scales. 3,932 of them come from the
[Scala](https://www.huygens-fokker.org/scala/) scale archive as distributed
with music21, which includes it by kind permission of Manuel Op de Coul.
music21 states that it "assumes no copyright or change in original licensing"
for those files, and that some may carry restrictions; the complete archive is
published by the
[Huygens-Fokker Foundation](https://www.huygens-fokker.org/docs/scales.zip).
Entries carry `source = "music21"`.

### Plainsound Hexatone

the remaining 63 scales come from
[Plainsound Hexatone](https://github.com/PLAINSOUND/hexatone), a microtonal
MIDI isomorphic keyboard designed and programmed by
[Marc Sabat](https://www.plainsound.org), licensed
[GPL-3.0](https://www.gnu.org/licenses/gpl-3.0.en.html). they are curated
just intonation, harmonic-series, meantone and equal-division scales, several
credited in their own descriptions to Wilson, Fokker, Vicentino, Farabi and
others. entries carry `source = "vendored"`. those files remain under GPL-3.0
within this work, as AGPL-3.0 section 13 provides for.

### MuseScore

`src/musescore/beams.rs`, which works out how MuseScore beams the notes of a
`.mscx` that leaves beaming to it, is a port of
[MuseScore](https://github.com/musescore/MuseScore)'s own beaming code,
copyright MuseScore BVBA and others, licensed
[GPL-3.0](https://www.gnu.org/licenses/gpl-3.0.en.html). that file remains
under GPL-3.0 within this work, as AGPL-3.0 section 13 provides for.

### the Xenharmonic Wiki

`data/temperaments.toml` records the mapping, generators, commas and scales
of 95 regular temperaments from the [Xenharmonic Wiki](https://en.xen.wiki),
which is CC BY-SA. only the numbers are used.

### language excerpts

`src/features/language/` holds the seven excerpts music21's language
detector compares lyrics with (`music21/languageExcerpts/trainingData`),
public-domain texts from [Project Gutenberg](https://www.gutenberg.org) as
music21 ships them. they are compiled in only with the `language-detection`
feature, which the Python wheel always turns on.

### contributed back

contributed upstream, mostly fixes found while porting:

- [cuthbertLab/music21#1746](https://github.com/cuthbertLab/music21/pull/1746):
  the `Pitch` constructor's undocumented copy of a `Pitch` argument,
  removed, and `ChordReducer`'s interval-class helper typed.
- [cuthbertLab/music21#2003](https://github.com/cuthbertLab/music21/pull/2003):
  a malformed ratio in the Scala archive's `sparschuh-stanhope.scl`.
- [cuthbertLab/music21#2004](https://github.com/cuthbertLab/music21/pull/2004):
  a `type: ignore` left over from a closed mypy issue.
- [cuthbertLab/music21#2026](https://github.com/cuthbertLab/music21/pull/2026):
  Scala files with text after a pitch value, which 23 archive files have.
- [cuthbertLab/music21#2027](https://github.com/cuthbertLab/music21/pull/2027):
  `removeRedundantPitches` confusing a flat with a negative octave.
- [cuthbertLab/music21#2028](https://github.com/cuthbertLab/music21/pull/2028):
  `getPitchFromNodeDegree` handing back a pitch owned by the scale's cache.
- [cuthbertLab/music21#2038](https://github.com/cuthbertLab/music21/pull/2038):
  `OctaveRepeatingScale` appending to the list of steps it was given.
- [cuthbertLab/music21#2043](https://github.com/cuthbertLab/music21/pull/2043):
  a descending realization checking its range against the unaltered pitch.
- [cuthbertLab/music21#2044](https://github.com/cuthbertLab/music21/pull/2044):
  `derive` leaving out a scale's altered degrees, so a harmonic minor derived
  as a natural minor.
- [cuthbertLab/music21#2045](https://github.com/cuthbertLab/music21/pull/2045):
  an octave-repeating scale wider than an octave starting an octave off its
  tonic.
- [cuthbertLab/music21#2046](https://github.com/cuthbertLab/music21/pull/2046):
  timespan offsets added as floats, which gave a voice-leading quartet that is
  not in the music.
- [cuthbertLab/music21#2048](https://github.com/cuthbertLab/music21/pull/2048):
  two deepcopies in `AbstractScale` of values that are already copies.
- [cuthbertLab/music21#2049](https://github.com/cuthbertLab/music21/pull/2049):
  a test-first approach in music21's `AGENTS.md`.
- [cuthbertLab/music21#2054](https://github.com/cuthbertLab/music21/pull/2054):
  a realization cached without its altered degrees, so a harmonic minor lost
  its raised seventh after `nextPitch`.
- [cuthbertLab/music21#2056](https://github.com/cuthbertLab/music21/pull/2056):
  `getAllNamesForInstrument` finding names only for an instrument whose name
  is spelled like its class.
- [cuthbertLab/music21#2057](https://github.com/cuthbertLab/music21/pull/2057):
  `nextPitch` on a cyclical scale answering below the pitch it was given:
  F#3 after C4 on a scale of major thirds from D3.
- [cuthbertLab/music21#2110](https://github.com/cuthbertLab/music21/pull/2110):
  a missing comma that merged the NoteWorthy tenor and percussion clef
  names.
- [cuthbertLab/music21#2111](https://github.com/cuthbertLab/music21/pull/2111):
  MusicXML export failing on an arpeggio mark over a single note.
- [cuthbertLab/music21#2112](https://github.com/cuthbertLab/music21/pull/2112):
  an empty `TimespanTree` yielding a verticality at `-inf`.
- [cuthbertLab/music21#2113](https://github.com/cuthbertLab/music21/pull/2113):
  `extractorsById(library='all')` leaving out the native extractors.
- [cuthbertLab/music21#2114](https://github.com/cuthbertLab/music21/pull/2114):
  `getElementsByOffset` missing a float offset slightly off an element's
  fractional offset, so `extendTies` missed ties after triplets.
- [cuthbertLab/music21#2115](https://github.com/cuthbertLab/music21/pull/2115):
  pitch detection without scipy overflowing on sixteen-bit samples.
- [cuthbertLab/music21#2116](https://github.com/cuthbertLab/music21/pull/2116):
  a metadata search failing on a query that will not compile as a regular
  expression.
- [cuthbertLab/music21#2117](https://github.com/cuthbertLab/music21/pull/2117):
  the complement of an empty residual class in sieve.
- [cuthbertLab/music21#2118](https://github.com/cuthbertLab/music21/pull/2118):
  a stage-1 MuseData part getting a name it does not have.
- [cuthbertLab/music21#2119](https://github.com/cuthbertLab/music21/pull/2119):
  MuseData files with Windows line endings read with a carriage return
  ending every line.
- [cuthbertLab/music21#2120](https://github.com/cuthbertLab/music21/pull/2120):
  path doctests failing on Windows.
- [cuthbertLab/music21#2121](https://github.com/cuthbertLab/music21/pull/2121):
  `ScoreReduction` failing on a lone part, from a method tested without
  being called.
- [cuthbertLab/music21#2122](https://github.com/cuthbertLab/music21/pull/2122):
  Humdrum spines split a second time losing their notes.
- [cuthbertLab/music21#2123](https://github.com/cuthbertLab/music21/pull/2123):
  Capella single barlines failing to import, and prolonged tuplets read
  as 3:2.
- [cuthbertLab/music21#2124](https://github.com/cuthbertLab/music21/pull/2124):
  `ChordBassMotionFeature` failing on a `NoChord`.
- [cuthbertLab/music21#2125](https://github.com/cuthbertLab/music21/pull/2125):
  ABC import losing the overflow of a measure no time signature fits.
- [cuthbertLab/music21#2126](https://github.com/cuthbertLab/music21/pull/2126):
  MusicXML export writing a chord in the order it holds its notes, with
  `non-arpeggiate` on the wrong ends.
- [cuthbertLab/music21#2127](https://github.com/cuthbertLab/music21/pull/2127):
  a `ReductiveNote` on a chord looking for a C when it names no pitch.
- [cuthbertLab/music21#2128](https://github.com/cuthbertLab/music21/pull/2128):
  tuplets set on a duration before it worked out its own being overwritten,
  so `augmentOrDiminish` kept the old length.
- [cuthbertLab/music21#2129](https://github.com/cuthbertLab/music21/pull/2129):
  `PartReduction` lengthening the score's own dynamics.
- [cuthbertLab/music21#2130](https://github.com/cuthbertLab/music21/pull/2130):
  TinyNotation's `}` closing a tie instead of its bracket, and ties and
  tuplets counting a time signature as a note.
- [cuthbertLab/music21#2132](https://github.com/cuthbertLab/music21/pull/2132):
  Decide a trill's undecided ornamental accidental.
- [cuthbertLab/music21#2133](https://github.com/cuthbertLab/music21/pull/2133):
  Count a split measure's second half in the meter its first half opens
  with.
- [cuthbertLab/music21#2134](https://github.com/cuthbertLab/music21/pull/2134):
  Keep a split measure's right barline at the end of its second half.
- [cuthbertLab/music21#2136](https://github.com/cuthbertLab/music21/pull/2136):
  Allow chords and unpitched notes in mostCommonMeasureRhythms.
- [cuthbertLab/music21#2137](https://github.com/cuthbertLab/music21/pull/2137):
  Close an octave-repeating scale without a zero-width step.
- [cuthbertLab/music21#2138](https://github.com/cuthbertLab/music21/pull/2138):
  Give figured-bass realizations their own pitches.
- [cuthbertLab/music21#2139](https://github.com/cuthbertLab/music21/pull/2139):
  Read NWC Dur2/Pos2 chord notes and rest chords at the same offset.
- [cuthbertLab/music21#2140](https://github.com/cuthbertLab/music21/pull/2140):
  Build harmonic minor from its own intervals.
- [cuthbertLab/music21#2141](https://github.com/cuthbertLab/music21/pull/2141):
  Put volpiano breaks and neumes in the measure being read.
- [cuthbertLab/music21#2142](https://github.com/cuthbertLab/music21/pull/2142):
  makeTies: add the measure it makes once.
- [cuthbertLab/music21#2144](https://github.com/cuthbertLab/music21/pull/2144):
  makeTies: keep voices tied into a measure without voices.
- [cuthbertLab/music21#2145](https://github.com/cuthbertLab/music21/pull/2145):
  Check the platform with sys.platform where os.getuid is called.
- [cuthbertLab/music21#2147](https://github.com/cuthbertLab/music21/pull/2147):
  Fix the binary_dots entry for braille dots 1-2-3-5-6.
- [cuthbertLab/music21#2148](https://github.com/cuthbertLab/music21/pull/2148):
  Make BrailleText.showHand store the hand and set only its symbol.
- [cuthbertLab/music21#2149](https://github.com/cuthbertLab/music21/pull/2149):
  Detect hidden tuplet numbers in braille noteToBraille.
- [cuthbertLab/music21#2150](https://github.com/cuthbertLab/music21/pull/2150):
  Transcribe a note after an empty TextExpression in braille.
- [cuthbertLab/music21#2151](https://github.com/cuthbertLab/music21/pull/2151):
  Read the left-hand key in a keyboard segment heading.
- [cuthbertLab/music21#2152](https://github.com/cuthbertLab/music21/pull/2152):
  Convert forbiddenChords in ChordReducer.run.
- [cuthbertLab/music21#2153](https://github.com/cuthbertLab/music21/pull/2153):
  lily: quote note colours with quoteString.
- [cuthbertLab/music21#2154](https://github.com/cuthbertLab/music21/pull/2154):
  Allow adjacentAverage windowed analysis with windows above size one.
- [cuthbertLab/music21#2155](https://github.com/cuthbertLab/music21/pull/2155):
  Find nextPitch neighbors on cycles wider than an octave.
- [cuthbertLab/music21#2156](https://github.com/cuthbertLab/music21/pull/2156):
  Join PartStaffs after a measure missing from the first staff.
- [cuthbertLab/music21#2158](https://github.com/cuthbertLab/music21/pull/2158):
  Deduplicate instruments offset by offset.
- [cuthbertLab/music21#2159](https://github.com/cuthbertLab/music21/pull/2159):
  Analyze modal keys in QualityFeature.
- [cuthbertLab/music21#2160](https://github.com/cuthbertLab/music21/pull/2160):
  Fix findConsecutiveNotes(skipUnisons=True) on repeated notes and chords.
- [cuthbertLab/music21#2161](https://github.com/cuthbertLab/music21/pull/2161):
  Keep an explicit zero quarterLength in GeneralNote.
- [cuthbertLab/music21#2162](https://github.com/cuthbertLab/music21/pull/2162):
  Realize figured-bass lines holding tuplets.
- [cuthbertLab/music21#2163](https://github.com/cuthbertLab/music21/pull/2163):
  Keep the stretch before a span's first dynamic in PartReduction.
- [cuthbertLab/music21#2165](https://github.com/cuthbertLab/music21/pull/2165):
  Count ChordBassMotionFeature motion upward.
- [cuthbertLab/music21#2166](https://github.com/cuthbertLab/music21/pull/2166):
  Place melodicIntervals at offsets in the stream analysed.
- [cuthbertLab/music21#2168](https://github.com/cuthbertLab/music21/pull/2168):
  Smooth floating key analysis with each neighbour's own interpretations.
- [cuthbertLab/music21#2169](https://github.com/cuthbertLab/music21/pull/2169):
  Make ElementTimespan hashable.
- [cuthbertLab/music21#2170](https://github.com/cuthbertLab/music21/pull/2170):
  Yield every key of one hand in
  BrailleGrandSegment.yieldCombinedGroupingKeys.
- [cuthbertLab/music21#2171](https://github.com/cuthbertLab/music21/pull/2171):
  Start each PartReduction span at the last dynamic before it.
- [cuthbertLab/music21#2172](https://github.com/cuthbertLab/music21/pull/2172):
  Change a collected object's priority in Stream.measures only when needed.
- [cuthbertLab/music21#2173](https://github.com/cuthbertLab/music21/pull/2173):
  Insert each part's timespans at once in toPartwiseTimespanTrees.
- [cuthbertLab/music21#2174](https://github.com/cuthbertLab/music21/pull/2174):
  Key ChordReducer weights by sorted pitch classes.
- [cuthbertLab/music21#2177](https://github.com/cuthbertLab/music21/pull/2177):
  Keep each measure's length in reduceChordsOld.
- [cuthbertLab/music21#2178](https://github.com/cuthbertLab/music21/pull/2178):
  Reject roman numerals past VII.
- [cuthbertLab/music21#2179](https://github.com/cuthbertLab/music21/pull/2179):
  Give a split measure's second half the clef, key and meter in force where
  it is split.
- [cuthbertLab/music21#2180](https://github.com/cuthbertLab/music21/pull/2180):
  Make volpiano breaks at the end of the text follow breaksToLayout.
- [cuthbertLab/music21#2181](https://github.com/cuthbertLab/music21/pull/2181):
  Slice by the greatest divisor past grace notes and empty measures.
- [cuthbertLab/music21#2182](https://github.com/cuthbertLab/music21/pull/2182):
  Limit the uncompressed size of compressed input.
- [cuthbertLab/music21#2183](https://github.com/cuthbertLab/music21/pull/2183):
  Stop making more than 100,000 measures from malformed input.
- [cuthbertLab/music21#2184](https://github.com/cuthbertLab/music21/pull/2184):
  Make TimeSignature construction linear in the numerator.
- [cuthbertLab/music21#2198](https://github.com/cuthbertLab/music21/pull/2198):
  Remove alteredDegrees from IntervalNetwork and AbstractScale.
- [cuthbertLab/music21#2200](https://github.com/cuthbertLab/music21/pull/2200):
  meter: remove O(n^2) setIndex loops and inspect.stack from first
  TimeSignature build.
- [cuthbertLab/music21#2201](https://github.com/cuthbertLab/music21/pull/2201):
  meter: name the replacement when item assignment or load() is used.
- [cuthbertLab/music21#2202](https://github.com/cuthbertLab/music21/pull/2202):
  meter: bound the meter caches and keep frozen hashes.
- [cuthbertLab/music21#2204](https://github.com/cuthbertLab/music21/pull/2204):
  meter: rename in-place methods so old calls raise.
- [cuthbertLab/music21#2213](https://github.com/cuthbertLab/music21/pull/2213):
  Make no hidden rest for a Finale <forward> of no duration.
- [cuthbertLab/music21#2214](https://github.com/cuthbertLab/music21/pull/2214):
  Use opFrac for the chord end in reduceChordsOld.
- [cuthbertLab/music21#2215](https://github.com/cuthbertLab/music21/pull/2215):
  Keep fillBassGaps from overlapping a part's next timespan.
- [cuthbertLab/music21#2216](https://github.com/cuthbertLab/music21/pull/2216):
  Ignore Nix files in .gitignore.
- [cuthbertLab/music21#2217](https://github.com/cuthbertLab/music21/pull/2217):
  List quarterLength and type as keywords of GeneralNote.__init__.
- [cuthbertLab/music21#2218](https://github.com/cuthbertLab/music21/pull/2218):
  Check for a previous element before reading it in prepareBeamedNotes.
- [cuthbertLab/music21#2252](https://github.com/cuthbertLab/music21/pull/2252):
  Slur each NWC chord group to the same group of the next chord (AI).
- [cuthbertLab/music21#2253](https://github.com/cuthbertLab/music21/pull/2253):
  End ABC slurs and hairpins at their own closing marks (AI).
- [cuthbertLab/music21#2257](https://github.com/cuthbertLab/music21/pull/2257):
  Fix Duration bug retaining old tuplets after changing quarterLength (AI).
- [cuthbertLab/music21#2258](https://github.com/cuthbertLab/music21/pull/2258):
  Fix getBeams crash when an overlapping note ends the bar (AI).
- [cuthbertLab/music21#2260](https://github.com/cuthbertLab/music21/pull/2260):
  Clear a RomanNumeral's secondary key when its figure changes (AI).
- [cuthbertLab/music21#2261](https://github.com/cuthbertLab/music21/pull/2261):
  Keep a MusicXML multi-measure rest that ends early in the part (AI).
- [cuthbertLab/music21#2262](https://github.com/cuthbertLab/music21/pull/2262):
  Keep the pieces of a note sliced in a voice in that voice (AI).
- [cuthbertLab/music21#2287](https://github.com/cuthbertLab/music21/pull/2287):
  Rebuild a Key's scale when its mode is set (AI).
- [cuthbertLab/music21#2288](https://github.com/cuthbertLab/music21/pull/2288):
  Number a full first ABC measure 1, not 0 (AI).
- [cuthbertLab/music21#2290](https://github.com/cuthbertLab/music21/pull/2290):
  Show the octave after a note or chord written as the exception sign (AI).
- [cuthbertLab/music21#2291](https://github.com/cuthbertLab/music21/pull/2291):
  Document that sortAscending leaves a chord's fingerings in place (AI).
- [cuthbertLab/music21#2300](https://github.com/cuthbertLab/music21/pull/2300):
  Give notes from chords their part id in chordify(addPartIdAsGroup=True)
  (AI).
- [cuthbertLab/music21#2301](https://github.com/cuthbertLab/music21/pull/2301):
  Keep a Humdrum tuplet whole around a grace note (AI).
- [cuthbertLab/music21#2302](https://github.com/cuthbertLab/music21/pull/2302):
  Realize the network once in nextPitch (AI) (open).
- [cuthbertLab/music21#2303](https://github.com/cuthbertLab/music21/pull/2303):
  Keep a clef's chord direction in later braille segments (AI).
- issue [cuthbertLab/music21#2055](https://github.com/cuthbertLab/music21/issues/2055):
  `chordToXml` sorting a copy of the chord and discarding it.
- [PLAINSOUND/hexatone#3](https://github.com/PLAINSOUND/hexatone/pull/3):
  Scala headers in five Hexatone scale files.
- corrections to the Xenharmonic Wiki's temperament pages, found while
  checking its infoboxes: [special:contributions/hill](https://en.xen.wiki/w/Special:Contributions/hill).
