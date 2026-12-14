/** Loads the engine from the copy the script-tag build carries in itself. */

import { initFromBytes } from './index.js';
import wasm from 'virtual:engine-bytes';

initFromBytes(Uint8Array.from(atob(wasm), character => character.charCodeAt(0)));
