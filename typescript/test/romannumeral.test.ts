import assert from "node:assert/strict";
import { test } from "node:test";

import { init, RomanNumeral } from "../dist/index.js";

await init();

test("V65/V in g is the dominant of the dominant", () => {
  const numeral = RomanNumeral.realize("V65/V", "g");
  assert.equal(numeral.figure, "V65/V");
  assert.equal(numeral.romanNumeral, "V");
  assert.equal(numeral.degree, 5);
  assert.equal(numeral.alteration, 0);
  assert.equal(numeral.inversion, 1);
  assert.equal(numeral.quality, "major");
  assert.equal(numeral.key, "g minor");
  assert.equal(numeral.keyTonic, "g");
  assert.deepEqual(numeral.pitches, ["C#5", "E5", "G5", "A5"]);
  assert.deepEqual(numeral.pitchNames, ["C#", "E", "G", "A"]);
  assert.equal(numeral.commonName, "dominant seventh chord");
  assert.equal(numeral.pitchedCommonName, "A-dominant seventh chord");
  assert.equal(numeral.functionalityScore, 47);
  assert.equal(numeral.frequencies.length, 4);
  assert.equal(numeral.raw.figure, numeral.figure);
  assert.equal(numeral.isNeapolitan, false);
  assert.equal(numeral.isMixture, false);
  assert.equal(numeral.toString(), "V65/V");
});

test("a chord is named a roman numeral in a key", () => {
  const numeral = RomanNumeral.fromChord("C4 E4 G4", "C");
  assert.equal(numeral.figure, "I");
  assert.equal(numeral.key, "C major");
});
