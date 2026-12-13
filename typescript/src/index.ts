/**
 * music21ts: music21j, on the engine.
 *
 * The modules in this folder take the place of music21j's of the same name,
 * and the classes in `members/` add their members to music21j's classes. The
 * rest comes from the `music21j` submodule; `scripts/assemble.ts` puts it all
 * together.
 */

import './engine/ready.js';

export * from './main.js';

import './members/chord.js';
