/** Music21TS: music theory in TypeScript, powered by music21-rs in WebAssembly. */

export { init } from "./engine.js";

// The engine's whole raw surface, so the browser examples and any consumer
// that wants a function the classes do not wrap import it from here too.
export * from "./generated/music21_wasm/music21_wasm.js";
export { Pitch } from "./Pitch.js";
export type { PitchInfo, TuningFrequencyInfo } from "./engine.js";
export { Note } from "./Note.js";
export { Interval } from "./Interval.js";
export { Key } from "./Key.js";
export { Chord } from "./Chord.js";
export type { ChordAnalysis } from "./engine.js";
export { RomanNumeral } from "./RomanNumeral.js";
export { Scale } from "./Scale.js";
export { TinyNotation } from "./TinyNotation.js";
export type { TinyNotationElementInfo } from "./TinyNotation.js";
