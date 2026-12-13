/**
 * Keeps QUnit from starting by itself when the page has loaded, which it has
 * before music21ts has its engine. `runner.ts` imports this first.
 */

import QUnit from 'qunit';

QUnit.config.autostart = false;
