/** music21 tiny notation, parsed by music21-rs. */

import {
  tinyNotation,
  type TinyNotationElementInfo,
} from "./engine.js";

export class TinyNotation {
  private constructor() {}

  /** Reads a melody into its notes, chords and rests, each with its offset. */
  static parse(source: string): TinyNotationElementInfo[] {
    return tinyNotation(source);
  }
}

export type { TinyNotationElementInfo };
