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

test("a pitch is found from its MIDI number and its frequency", () => {
  assert.equal(Pitch.fromMidi(61).nameWithOctave, "C#4");
  const a4 = Pitch.fromFrequency(440);
  assert.equal(a4.nameWithOctave, "A4");
  assert.equal(a4.pitchSpace, 69);
  assert.equal(Pitch.fromName("C#4").alter, 1);
});

test("a pitch between two keys is tuned from where it sounds", () => {
  const tuning = Pitch.fromFrequency(450).tuningFrequencies.find(
    (system) => system.id === "WholeTone",
  );
  assert.ok(Math.abs((tuning?.frequency_hz ?? 0) - 466.1637615) < 1e-6);
});

test("a pitch has a frequency in every tuning system", () => {
  const equal = Pitch.fromName("A4").tuningFrequencies.find(
    (tuning) => tuning.cents_from_equal_temperament === 0,
  );
  assert.equal(equal?.frequency_hz, 440);
});
