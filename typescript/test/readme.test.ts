import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import * as library from "../dist/index.js";

/** A line of the README's example that shows its value: `pitch.midi; // 60`. */
const SHOWN = /^(.+); \/\/ (.+)$/;

test("the README's example answers what it says", async () => {
  const readme = readFileSync(new URL("../README.md", import.meta.url), "utf8");
  const example = /## Usage\s+```ts\n([\s\S]+?)```/.exec(readme)?.[1];
  assert.ok(example, "the README has no example");

  // The example as a function body: its import is the parameters, and each
  // line that shows a value is checked against it.
  const names = /^import \{ (.+) \} from "music21ts";$/m.exec(example)?.[1];
  assert.ok(names, "the example does not import the library");
  let shown = 0;
  const body = example
    .split("\n")
    .filter((line) => !line.startsWith("import "))
    .map((line) => {
      const match = SHOWN.exec(line);
      if (!match) {
        return line;
      }
      shown += 1;
      return `check(${match[1]}, ${match[2]}, ${JSON.stringify(line)});`;
    })
    .join("\n");
  assert.ok(shown > 0, "the example shows no value");

  const imported = names.split(", ");
  const values = imported.map((name) => library[name as keyof typeof library]);
  const AsyncFunction = (async () => {}).constructor as FunctionConstructor;
  await new AsyncFunction("check", ...imported, body)(
    assert.deepEqual,
    ...values,
  );
});
