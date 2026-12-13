import assert from "node:assert/strict";
import { test } from "node:test";

import { init, TinyNotation } from "../dist/index.js";

await init();

test("a melody is read with each element's offset", () => {
  const elements = TinyNotation.parse("C4 E8 G8 r4 A4");
  assert.deepEqual(
    elements.map((element) => element.offset),
    [0, 1, 1.5, 2, 3],
  );
  assert.deepEqual(
    elements.map((element) => element.kind),
    ["note", "note", "note", "rest", "note"],
  );
  assert.deepEqual(
    elements.map((element) => element.quarterLength),
    [1, 0.5, 0.5, 1, 1],
  );
  assert.deepEqual(
    elements.map((element) => element.nameWithOctave),
    ["C3", "E3", "G3", "", "A3"],
  );
  assert.deepEqual(
    elements.map((element) => element.midi),
    [48, 52, 55, undefined, 57],
  );
});
