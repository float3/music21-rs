import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { chromium } from 'playwright-core';

const read = (path: string): string => readFileSync(new URL(path, import.meta.url), 'utf8');

test('the package version matches the crate\'s', () => {
    const version = /^version = "(.+)"$/m.exec(read('../../Cargo.toml'))?.[1];
    assert.equal(JSON.parse(read('../package.json')).version, version);
});

test('importing the library in Node sets no globals', () => {
    const program = `
        const before = new Set(Object.getOwnPropertyNames(globalThis));
        await import('./dist/music21j-rs.js');
        const added = Object.getOwnPropertyNames(globalThis).filter(name => !before.has(name));
        console.log(JSON.stringify(added));
    `;
    const added = execFileSync(process.execPath, ['--input-type=module', '--eval', program], {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        encoding: 'utf8',
    });
    assert.deepEqual(JSON.parse(added), []);
});

test('the engine alone is loaded by init, once', async () => {
    const { init, raw } = await import('../dist/engine/index.js');
    assert.equal(init(), init());
    await init();
    assert.equal(raw.forte_name(3, 11, -1, raw.ForteNaming.Tn), '3-11B');
});

test('a script tag makes the global music21', async t => {
    const browser = await chromium.launch({ channel: 'chrome' });
    t.after(() => browser.close());
    const page = await browser.newPage();
    const errors: Error[] = [];
    page.on('pageerror', error => errors.push(error));

    await page.addScriptTag({
        path: fileURLToPath(new URL('../dist/music21j-rs.script.js', import.meta.url)),
    });
    const name = await page.evaluate('new music21.chord.Chord("C4 E4 G4").commonName');
    assert.equal(name, 'major triad');
    assert.deepEqual(errors, []);
});
