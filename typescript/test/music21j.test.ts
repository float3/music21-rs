/**
 * Holds music21j-rs to being a drop-in for music21j: music21j's own tests run
 * on it, unmodified, in Chrome, and each is a test here.
 *
 * Set COVERAGE to a directory to have what they reach written there as lcov.
 */

import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

import { CoverageReport } from 'monocart-coverage-reports';
import { chromium, type Page } from 'playwright-core';
import { createServer, type Plugin, type ViteDevServer } from 'vite';

import type { TestOutcome } from './browser/runner.ts';

const LIBRARY = fileURLToPath(new URL('..', import.meta.url));
const REPOSITORY = fileURLToPath(new URL('../..', import.meta.url));
const TIMEOUT_MS = 180_000;

/** How few tests would mean that the page, not the library, is broken. */
const FEWEST_TESTS = 200;

/** Answers the tests' imports of music21j with music21j-rs. */
function music21jIsMusic21jRs(): Plugin {
    return {
        name: 'music21j-is-music21j-rs',
        enforce: 'pre',
        resolveId(id, importer) {
            if (id === 'music21j-tests') {
                return `${REPOSITORY}music21j/tests/loadAll.ts`.replaceAll('\\', '/');
            }
            if (importer === undefined || !importer.includes('/music21j/tests/')) {
                return null;
            }
            const source = /^(?:\.\.\/)+src\/(.*)$/.exec(id);
            if (source !== null) {
                const module = source[1] === 'main' ? 'index' : source[1];
                return this.resolve(`./assembled/${module}`, `${LIBRARY}package.json`);
            }
            // The submodule's own dependencies are not installed.
            return id.startsWith('.')
                ? null
                : this.resolve(id, `${LIBRARY}test/browser/runner.ts`);
        },
    };
}

async function serve(): Promise<ViteDevServer> {
    const server = await createServer({
        root: REPOSITORY,
        configFile: `${LIBRARY}vite.config.ts`,
        mode: 'test',
        cacheDir: `${LIBRARY}node_modules/.vite`,
        logLevel: 'error',
        plugins: [music21jIsMusic21jRs()],
        server: { port: 0, hmr: false, watch: null },
    });
    return server.listen();
}

async function outcomesIn(page: Page, address: string): Promise<TestOutcome[]> {
    // A script that fails to load or run would otherwise only time out.
    const broken = new Promise<never>((_, reject) => {
        page.on('pageerror', reject);
        page.on('response', response => {
            if (response.status() >= 400 && response.request().resourceType() === 'script') {
                reject(new Error(`${response.status()} for ${response.url()}`));
            }
        });
    });
    const finished = async () => {
        await page.goto(address);
        await page.waitForFunction(() => window.suite !== undefined);
        return page.evaluate(() => window.suite!);
    };
    return Promise.race([finished(), broken]);
}

async function writeCoverage(page: Page, directory: string): Promise<void> {
    const entries = await page.coverage.stopJSCoverage();
    const report = new CoverageReport({
        outputDir: directory,
        reports: ['lcovonly'],
        logging: 'error',
        entryFilter: entry => entry.url.includes('/typescript/assembled/'),
        sourceFilter: source => !source.includes('/generated/'),
    });
    await report.add(entries);
    await report.generate();
}

test('music21j\'s own tests', { timeout: TIMEOUT_MS }, async t => {
    const server = await serve();
    const browser = await chromium.launch({ channel: 'chrome' });
    t.after(async () => {
        await browser.close();
        await server.close();
    });
    const page = await browser.newPage();
    const coverage = process.env.COVERAGE;
    if (coverage !== undefined) {
        await page.coverage.startJSCoverage();
    }

    const origin = server.resolvedUrls!.local[0];
    const outcomes = await outcomesIn(page, `${origin}typescript/test/browser/index.html`);
    if (coverage !== undefined) {
        await writeCoverage(page, coverage);
    }

    assert.ok(outcomes.length >= FEWEST_TESTS, `only ${outcomes.length} tests ran`);
    for (const { name, failures } of outcomes) {
        await t.test(name, () => {
            assert.deepEqual(failures, []);
        });
    }
});
