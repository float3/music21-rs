/**
 * Builds the wasm engine into src/engine/generated: the `music21-wasm` crate
 * (see wasm/), compiled with wasm-pack. Requires wasm-pack and the
 * wasm32-unknown-unknown target.
 */

import { execSync } from "node:child_process";
import { rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");

rmSync(resolve(root, "src/engine/generated"), { recursive: true, force: true });
execSync(
    "wasm-pack build wasm --release --target web --out-dir ../src/engine/generated --out-name music21_wasm",
    { cwd: root, stdio: "inherit" },
);

// Package metadata wasm-pack writes that the library does not ship.
const generated = resolve(root, "src/engine/generated");
for (const name of [
    ".gitignore",
    ".cargo-ok",
    "package.json",
    "README.md",
    "LICENSE",
]) {
    rmSync(resolve(generated, name), { force: true });
}
