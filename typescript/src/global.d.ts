import * as music21 from './main.js';

declare global {
    interface Window {
        music21: typeof music21;
    }
}
