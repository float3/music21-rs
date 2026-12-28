/**
 * music21j-rs: music21j, on the engine.
 *
 * The modules in this folder take the place of music21j's of the same name,
 * the classes in `members/` add their members to music21j's classes, and the
 * functions in `functions/` join music21j's modules. The rest comes from the
 * `music21j` submodule; `scripts/assemble.ts` puts it all together.
 */

import './engine/ready.js';

export * from './main.js';

import './members/chord.js';
import './members/roman.js';
import './members/stream.js';
