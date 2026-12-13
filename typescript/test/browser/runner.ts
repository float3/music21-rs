/**
 * Runs music21j's own tests, unmodified from its submodule, in a page. The
 * server `music21j.test.ts` starts answers their imports of music21j with
 * music21ts. The outcome is left on `window.suite`, for that file to read.
 */

import './manualStart.js';

import QUnit from 'qunit';

// `loadAll` makes the global `music21` and `QUnit` some tests use.
import suites from '../../../music21j/tests/loadAll';
import * as music21 from '../../src/main.js';

export interface TestOutcome {
    name: string;
    /** What each failed assertion said; none, and the test passed. */
    failures: string[];
}

declare global {
    interface Window {
        suite?: Promise<TestOutcome[]>;
    }
}

music21.defaults.appendLocation = '#streamAppend';

window.suite = new Promise(resolve => {
    const outcomes: TestOutcome[] = [];
    let failures: string[] = [];

    QUnit.log(assertion => {
        if (!assertion.result) {
            const { message, expected, actual, source } = assertion;
            failures.push(
                `${message ?? ''}: expected ${QUnit.dump.parse(expected)}, `
                + `got ${QUnit.dump.parse(actual)}\n${source ?? ''}`
            );
        }
    });
    QUnit.testDone(({ module, name }) => {
        outcomes.push({ name: `${module}: ${name}`, failures });
        failures = [];
    });
    QUnit.done(() => resolve(outcomes));

    for (const [name, suite] of Object.entries(suites)) {
        QUnit.module(name, suite as () => void);
    }
    QUnit.start();
});
