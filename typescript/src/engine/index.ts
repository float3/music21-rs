/**
 * The engine: the `music21-wasm` crate (see `wasm/`), which is music21-rs
 * compiled to WebAssembly.
 *
 * music21j-rs loads it while it is imported. On its own, as `music21j-rs/engine`,
 * it needs no DOM and is loaded by {@link init}.
 */

import wasmInit, { initSync } from './generated/music21_wasm.js';

/**
 * Every function of the engine, under its own snake_case name. An `Option`
 * the engine leaves empty arrives as `undefined`.
 */
export * as raw from './generated/music21_wasm.js';

type EngineSource = Parameters<typeof wasmInit>[0];

/** The load under way or done; a failed one is forgotten, to be retried. */
let loading: Promise<void> | undefined;

/**
 * Loads the engine, once however often it is called. `source` is where the
 * .wasm file is, if it is not beside this module.
 */
export function init(source?: EngineSource): Promise<void> {
    loading ??= load(source).catch(error => {
        loading = undefined;
        throw error;
    });
    return loading;
}

/** Starts the engine from bytes at hand, without waiting. */
export function initFromBytes(bytes: Uint8Array<ArrayBuffer>): void {
    initSync({ module: bytes });
    loading = Promise.resolve();
}

async function load(source?: EngineSource): Promise<void> {
    await wasmInit({ module_or_path: source ?? await besideThisModule() });
}

/**
 * The .wasm file beside this module. Node's `fetch` reads no file URL, so
 * there the file is read; elsewhere the engine fetches it itself.
 */
async function besideThisModule(): Promise<EngineSource> {
    if (typeof process === 'undefined' || process.versions?.node === undefined) {
        return undefined;
    }
    const { readFile } = await import('node:fs/promises');
    return readFile(new URL('./generated/music21_wasm_bg.wasm', import.meta.url));
}
