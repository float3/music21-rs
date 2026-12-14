/**
 * Importing this module loads the engine: whatever imports it runs only once
 * the engine answers. The script-tag build, which cannot wait, has
 * `readyEmbedded.ts` in its place.
 */

import { init } from './index.js';

await init();
