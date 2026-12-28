/**
 * The builds of the library, and the server its browser tests run on.
 *
 * `vite build` writes the module `import` finds, which shares the engine
 * module beside it with `music21j-rs/engine`. `vite build --mode script` writes
 * the file a script tag loads: one global, `music21`, with the engine inside.
 */

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { defineConfig, type Plugin } from 'vite';

const WASM = fileURLToPath(
    new URL('./assembled/engine/generated/music21_wasm_bg.wasm', import.meta.url),
);

const SCRIPT_MODE = 'script';

/** Leaves the engine as the modules tsc writes to `dist/engine`. */
function engineBeside(): Plugin {
    return {
        name: 'engine-beside',
        enforce: 'pre',
        apply: 'build',
        resolveId(id) {
            const module = /\/(engine\/(?:index|ready)\.js)$/.exec(id);
            return module ? { id: `./${module[1]}`, external: true } : null;
        },
    };
}

/** Puts the engine's bytes in the file, where nothing can be waited for. */
function engineInside(): Plugin {
    const BYTES = 'virtual:engine-bytes';
    return {
        name: 'engine-inside',
        enforce: 'pre',
        apply: 'build',
        resolveId(id, importer) {
            if (id === BYTES) {
                return `\0${BYTES}`;
            }
            return id.endsWith('/engine/ready.js')
                ? this.resolve('./engine/readyEmbedded.js', importer)
                : null;
        },
        load(id) {
            return id === `\0${BYTES}`
                ? `export default ${JSON.stringify(readFileSync(WASM, 'base64'))};`
                : null;
        },
    };
}

/** The root object jsonpickle's bundle expects, by the name Node has it. */
function jsonpickleInNode(): Plugin {
    return {
        name: 'jsonpickle-in-node',
        transform(code, id) {
            return id.includes('/jsonpickle/')
                ? { code: code.replace(/\(self,/, '(globalThis,'), map: null }
                : null;
        },
    };
}

/**
 * midicube looks its browser over and makes audio elements as it loads.
 * Outside a page it gets a window and an `Audio` of its own, so that it loads
 * in Node; no global is set.
 */
function midicubeInNode(): Plugin {
    const PAGE = `const window = globalThis.window ?? {
        navigator: { userAgent: '' },
        ShadowRoot: { prototype: {} },
        InputEvent: { prototype: {} },
    };
    const Audio = globalThis.Audio ?? class {};`;
    return {
        name: 'midicube-in-node',
        transform(code, id) {
            return id.includes('/midicube/')
                ? { code: PAGE + code.replace('}(self,', '}(globalThis,'), map: null }
                : null;
        },
    };
}

export default defineConfig(({ mode }) => {
    const script = mode === SCRIPT_MODE;
    return {
        build: {
            outDir: 'dist',
            emptyOutDir: false,
            lib: {
                entry: 'assembled/index.ts',
                name: 'music21',
                formats: [script ? 'umd' : 'es'],
                fileName: () => (script ? 'music21j-rs.script.js' : 'music21j-rs.js'),
            },
        },
        plugins: [script ? engineInside() : engineBeside(), midicubeInNode(), jsonpickleInNode()],
    };
});
