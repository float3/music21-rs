import assert from "node:assert/strict";
import { test } from "node:test";

import { init, Pitch } from "../dist/index.js";

await init();

test("C4 is middle C", () => {
  const c4 = Pitch.fromName("C4");
  assert.equal(c4.midi, 60);
  assert.equal(c4.name, "C");
  assert.equal(c4.nameWithOctave, "C4");
  assert.equal(c4.octave, 4);
  assert.equal(c4.pitchClass, 0);
  assert.ok(
    Math.abs(c4.frequency - 261.6255653005986) < 1e-9,
    `frequency ${c4.frequency}`,
  );
  assert.equal(c4.toString(), "C4");
});

test("a perfect fifth up from C4 is G4", () => {
  const g4 = Pitch.fromName("C4").transpose("P5");
  assert.equal(g4.nameWithOctave, "G4");
  assert.equal(g4.midi, 67);
  assert.equal(g4.pitchClass, 7);
});

test("flats are written b in the display name", () => {
  assert.equal(Pitch.fromName("B-4").displayName, "Bb4");
});

test("a pitch without an octave has none", () => {
  assert.equal(Pitch.fromName("C").octave, undefined);
});

test("a bad pitch name throws", () => {
  assert.throws(
    () => Pitch.fromName("H9"),
    (error: unknown) =>
      typeof error === "string" &&
      error.includes("cannot make StepName out of H"),
  );
});
