import assert from "node:assert/strict";
import { test } from "node:test";

import { init, Note, Pitch } from "../dist/index.js";

await init();

test("a note carries its pitch", () => {
  const note = Note.fromName("C4");
  assert.equal(note.name, "C");
  assert.equal(note.nameWithOctave, "C4");
  assert.equal(note.fullName, "C in octave 4 Note");
  assert.equal(note.midi, 60);
  assert.equal(note.quarterLength, undefined);
  assert.equal(note.pitch.nameWithOctave, "C4");
  assert.equal(note.pitch.frequency, Pitch.fromName("C4").frequency);
});

test("a quarter length names the duration", () => {
  const note = Note.fromName("C4", 0.5);
  assert.equal(note.quarterLength, 0.5);
  assert.equal(note.fullName, "C in octave 4 Eighth Note");
});

test("a note sounds and prints as its pitch", () => {
  const note = Note.fromName("A4");
  assert.equal(note.frequency, 440);
  assert.equal(note.toString(), "A4");
});
