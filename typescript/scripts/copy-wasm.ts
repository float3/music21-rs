/** Copies the built .wasm next to the compiled library in dist/generated. */

import { cpSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = resolve(here, "../src/generated/music21_wasm_bg.wasm");
const dest = resolve(here, "../dist/generated");

mkdirSync(dest, { recursive: true });
cpSync(src, `${dest}/music21_wasm_bg.wasm`);
