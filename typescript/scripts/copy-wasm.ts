/**
 * Copies what wasm-pack built beside the compiled engine module. The .wasm
 * and its glue are used as they are; tsc reads their types but copies none.
 */

import { cpSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

cpSync(
    resolve(root, "src/engine/generated"),
    resolve(root, "dist/engine/generated"),
    { recursive: true },
);
