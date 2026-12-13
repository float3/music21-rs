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
