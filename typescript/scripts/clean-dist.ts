/** Removes the previous build output before tsc runs. */

import { rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));

rmSync(resolve(here, "../dist"), { recursive: true, force: true });
