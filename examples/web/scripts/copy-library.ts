/** Copies the library's engine next to the pages, where their imports point. */

import { cpSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const dest = resolve(here, "../music21j-rs");

rmSync(dest, { recursive: true, force: true });
cpSync(
  resolve(here, "../../../typescript/dist/engine"),
  resolve(dest, "engine"),
  { recursive: true },
);
