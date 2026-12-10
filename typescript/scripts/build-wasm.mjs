#!/usr/bin/env node
/**
 * Rebuilds the WebAssembly engine from music21-rs into
 * src/generated/music21_wasm, so the committed package can be refreshed.
 *
 * The engine is the `music21-rs-web` crate (examples/web), which carries the
 * bindings Music21TS consumes.
 *
 * Usage: node scripts/build-wasm.mjs [path-to-music21-rs]
 * Requires wasm-pack and a wasm32-unknown-unknown Rust target.
 */

import { execSync } from "node:child_process";
import { rmSync } from "node:fs";
import { resolve } from "node:path";

const crate = resolve(process.argv[2] ?? "../examples/web");
const outDir = resolve("src/generated/music21_wasm");

rmSync(outDir, { recursive: true, force: true });
execSync(
  `wasm-pack build ${crate} --target web --out-dir ${outDir} --out-name music21_wasm`,
  { stdio: "inherit" },
);
rmSync(resolve(outDir, ".gitignore"), { force: true });
rmSync(resolve(outDir, ".cargo-ok"), { force: true });
