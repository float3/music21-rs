import assert from "node:assert/strict";
import { test } from "node:test";

import { init, Interval, Pitch } from "../dist/index.js";

await init();

test("C4 up to E-4 is a minor third", () => {
  const interval = Interval.betweenNames("C4", "E-4");
  assert.equal(interval.name, "m3");
  assert.equal(interval.niceName, "Minor Third");
  assert.equal(interval.specifier, "m");
  assert.equal(interval.semitones, 3);
  assert.equal(interval.genericNumber, 3);
  assert.equal(interval.toString(), "m3");
});

test("an interval is named the way music21 names it", () => {
  const down = Interval.fromName("-m6");
  assert.equal(down.name, "m6");
  assert.equal(down.directedName, "m-6");
  assert.equal(down.niceName, "Minor Sixth");
  assert.equal(Interval.fromName("P5").semitones, 7);
  assert.equal(Interval.fromName("-m6").semitones, -8);
});

test("an interval between two pitches is the one between their names", () => {
  const interval = Interval.between(Pitch.fromName("C4"), Pitch.fromName("A-5"));
  assert.equal(interval.directedName, "m13");
});
