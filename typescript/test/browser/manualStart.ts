/**
 * Keeps QUnit from starting by itself when the page has loaded, which it has
 * before music21j-rs has its engine. `runner.ts` imports this first.
 */

import QUnit from 'qunit';

QUnit.config.autostart = false;
