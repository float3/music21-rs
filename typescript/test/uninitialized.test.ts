import assert from "node:assert/strict";
import { test } from "node:test";

import { Pitch } from "../dist/index.js";

test("using a class before init throws the clear error", () => {
  assert.throws(
    () => Pitch.fromName("C4"),
    /Music21TS is not initialized; await init\(\) before using the library/,
  );
});
