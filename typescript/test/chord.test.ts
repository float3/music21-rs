import assert from "node:assert/strict";
import { test } from "node:test";

import { init, Chord } from "../dist/index.js";

await init();

test("C4 E4 G4 is a major triad", () => {
  const chord = Chord.fromNames(["C4", "E4", "G4"]);
  assert.equal(chord.commonName, "major triad");
  assert.equal(chord.pitchedCommonName, "C-major triad");
  assert.match(chord.forteClass ?? "", /^3-11/);
  assert.equal(chord.chordSymbol, "C");
  assert.equal(chord.inversion, 0);
  assert.deepEqual(chord.pitchClasses, [0, 4, 7]);
  assert.deepEqual(chord.normalForm, [0, 4, 7]);
  assert.equal(chord.toString(), "major triad");
});

test("the chord's pitches are Pitch objects", () => {
  const pitches = Chord.fromNames(["C4", "E4", "G4"]).pitches;
  assert.deepEqual(
    pitches.map((pitch) => pitch.nameWithOctave),
    ["C4", "E4", "G4"],
  );
  assert.deepEqual(
    pitches.map((pitch) => pitch.midi),
    [60, 64, 67],
  );
});

test("a key context names the chord a roman numeral", () => {
  const chord = Chord.analyzeInKey("C4 E4 G4", "C");
  assert.equal(chord.keyContext, "C major");
  assert.equal(chord.romanNumeralContext?.figure, "I");
});

// Every expectation below is music21's own answer for the same chord, with
// flats written `b`.
test("an inverted chord answers as music21 does", () => {
  const chord = Chord.fromString("E3 G3 C4");
  assert.equal(chord.input, "E3 G3 C4");
  assert.equal(chord.root?.nameWithOctave, "C4");
  assert.equal(chord.bass?.nameWithOctave, "E3");
  assert.equal(chord.inversion, 1);
  assert.equal(chord.inversionText, "First Inversion");
  assert.deepEqual(chord.pitchClasses, [4, 7, 0]);
  assert.deepEqual(chord.orderedPitchClasses, [0, 4, 7]);
  assert.deepEqual(chord.intervalVector, [0, 0, 1, 1, 1, 0]);
});

test("a doubled pitch class is kept, and its lowest pitch is the root", () => {
  const chord = Chord.fromString("C4 C5 E4 G4");
  assert.deepEqual(chord.pitchClasses, [0, 0, 4, 7]);
  assert.deepEqual(chord.orderedPitchClasses, [0, 4, 7]);
  assert.equal(chord.root?.nameWithOctave, "C4");
});

test("a chord is named in more ways than one", () => {
  const chord = Chord.fromString("B-2 D3 F3 A-3");
  assert.equal(chord.root?.nameWithOctave, "Bb2");
  assert.ok(chord.commonNames.includes(chord.commonName));
  assert.ok(chord.chordSymbols.includes(chord.chordSymbol ?? ""));
  assert.ok(chord.abcNotation.includes("K:"));
  assert.equal(chord.raw.pitched_common_name, chord.pitchedCommonName);
});

test("a chord with no key context is given the likeliest key", () => {
  const chord = Chord.analyzeWithGuitarTuning("G3 B3 D4 F4", "C", "D2 A2 D3 G3 A3 D4");
  assert.equal(chord.romanNumeralContext?.figure, "V7");
  assert.equal(typeof Chord.fromString("G3 B3 D4 F4").keyEstimate, "string");
  assert.equal(
    typeof Chord.fromString("G3 B3 D4 F4").romanNumeralEstimate?.figure,
    "string",
  );
});
