import assert from "node:assert/strict";
import { test } from "node:test";

import { init, Key } from "../dist/index.js";

await init();

test("b- is B-flat minor", () => {
  const key = Key.fromName("b-");
  assert.equal(key.tonic, "bb");
  assert.equal(key.mode, "minor");
  assert.equal(key.sharps, -5);
  assert.equal(key.toString(), "b- minor");
});

test("music21's own form in toString", () => {
  assert.equal(Key.fromName("C").toString(), "C major");
  assert.equal(Key.fromName("E-").toString(), "E- major");
  assert.equal(Key.fromName("f#").toString(), "f# minor");
});
