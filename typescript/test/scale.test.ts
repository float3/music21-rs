import assert from "node:assert/strict";
import { test } from "node:test";

import { init, Scale } from "../dist/index.js";

await init();

test("the engine realizes twenty scale types", () => {
  const types = Scale.types();
  assert.equal(types.length, 20);
  assert.deepEqual(types[0], { id: "MajorScale", name: "major", steps: 7 });
  for (const type of types) {
    assert.equal(typeof type.id, "string");
    assert.equal(typeof type.name, "string");
    assert.ok(type.steps > 0);
  }
});

test("C major runs an octave", () => {
  const scale = Scale.realize("MajorScale", "C4");
  assert.equal(scale.id, "MajorScale");
  assert.equal(scale.name, "major");
  assert.equal(scale.tonic, "C4");
  assert.equal(scale.tonicName, "C");
  assert.deepEqual(scale.pitchNames, [
    "C", "D", "E", "F", "G", "A", "B", "C",
  ]);
  assert.deepEqual(scale.semitones, [0, 2, 4, 5, 7, 9, 11, 12]);
  assert.deepEqual(scale.pitchDegrees, [1, 2, 3, 4, 5, 6, 7, 1]);
  assert.deepEqual(scale.steps, ["M2", "M2", "m2", "M2", "M2", "M2", "m2"]);
  assert.equal(scale.frequencies.length, 8);
});

test("a scale describes itself", () => {
  const scale = Scale.realize("MajorScale", "C4");
  assert.equal(scale.pitches[0], "C4");
  assert.equal(scale.pitches.at(-1), "C5");
  assert.deepEqual(Scale.realize("OctatonicScale", "C4").degrees, []);
  assert.equal(scale.raw.tonic_name, scale.tonicName);
  assert.equal(scale.toString(), "C major");
});
