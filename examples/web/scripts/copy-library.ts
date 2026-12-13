/** Copies the built library next to the pages, where their imports point. */

import { cpSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const dest = resolve(here, "../music21ts");

rmSync(dest, { recursive: true, force: true });
cpSync(resolve(here, "../../../typescript/dist"), dest, { recursive: true });
