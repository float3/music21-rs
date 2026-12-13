/** Music21TS: music theory in TypeScript, powered by music21-rs in WebAssembly. */

export { init } from "./engine.js";

// The engine's whole raw surface, under `raw`, so its snake_case names do
// not crowd the library's; see the wasm crate for what it carries.
export * as raw from "./generated/music21_wasm.js";
export { Pitch } from "./Pitch.js";
export type { PitchInfo, TuningFrequencyInfo } from "./engine.js";
export { Note } from "./Note.js";
export { Interval } from "./Interval.js";
export { Key } from "./Key.js";
export { Chord } from "./Chord.js";
export type {
  ChordAnalysis,
  GuitarFingeringInfo,
  GuitarStringFingeringInfo,
  KeyInfo,
  ResolutionChordInfo,
  RomanInfo,
  RomanNumeralInfo,
  ScaleInfo,
  ScaleTypeInfo,
} from "./engine.js";
export { RomanNumeral } from "./RomanNumeral.js";
export { Scale } from "./Scale.js";
export { TinyNotation } from "./TinyNotation.js";
export type { TinyNotationElementInfo } from "./TinyNotation.js";
