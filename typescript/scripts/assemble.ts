/**
 * Puts the library's source together in `assembled/`: music21j's, from its
 * submodule, with the modules in `src/` in place of its own and the functions
 * in `src/functions/` added to the modules they are named after. Also copies
 * the other files of music21j's that the package ships.
 */

import { appendFileSync, cpSync, existsSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const music21j = resolve(root, "../music21j");
const assembled = resolve(root, "assembled");

/** A relative import without an ending, as music21j writes them. */
const BARE_IMPORT = /((?:\bfrom |\bimport |\bimport\()')(\.[^']*?)(?<!\.js|\.css)'/g;

/** What else of music21j's goes in the package, and where to. */
const SHIPPED = { css: "css", webResources: "webResources", LICENSE: "LICENSE-music21j" };

if (!existsSync(resolve(music21j, "src"))) {
    throw new Error("music21j is missing; run `git submodule update --init music21j`");
}

rmSync(assembled, { recursive: true, force: true });
cpSync(resolve(music21j, "src"), assembled, { recursive: true });
cpSync(resolve(root, "src"), assembled, { recursive: true });

// Node and bundlers that follow it resolve the declarations' imports only
// with the ending.
for (const name of readdirSync(assembled, { recursive: true, encoding: "utf8" })) {
    if (name.endsWith(".ts") && !name.startsWith("engine")) {
        const path = resolve(assembled, name);
        writeFileSync(path, readFileSync(path, "utf8").replace(BARE_IMPORT, "$1$2.js'"));
    }
}

for (const name of readdirSync(resolve(root, "src/functions"))) {
    const module = name.replace(/\.ts$/, "");
    appendFileSync(resolve(assembled, name), `\nexport * from './functions/${module}.js';\n`);
}

for (const [from, to] of Object.entries(SHIPPED)) {
    rmSync(resolve(root, to), { recursive: true, force: true });
    cpSync(resolve(music21j, from), resolve(root, to), { recursive: true });
}
