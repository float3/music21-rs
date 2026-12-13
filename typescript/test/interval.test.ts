import assert from "node:assert/strict";
import { test } from "node:test";

import { init, Interval } from "../dist/index.js";

await init();

test("C4 up to E-4 is a minor third", () => {
  const interval = Interval.betweenNames("C4", "E-4");
  assert.equal(interval.name, "Minor Third");
  assert.equal(interval.specifier, "m");
  assert.equal(interval.semitones, 3);
  assert.equal(interval.genericNumber, 3);
  assert.equal(interval.toString(), "Minor Third");
});

test("an interval is named the way music21 names it", () => {
  assert.equal(Interval.fromName("P5").semitones, 7);
  assert.equal(Interval.fromName("-m6").semitones, -8);
});
