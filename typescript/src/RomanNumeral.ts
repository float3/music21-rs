/** Roman numerals, delegated to music21-rs. */

import {
  realizeRomanNumeral,
  romanNumeralFromChord,
} from "./engine.js";

export class RomanNumeral {
  private readonly info: Record<string, unknown>;

  private constructor(info: Record<string, unknown>) {
    this.info = info;
  }

  static realize(figure: string, key: string): RomanNumeral {
    return new RomanNumeral(
      realizeRomanNumeral(figure, key) as Record<string, unknown>,
    );
  }

  /** Names a chord as a roman numeral; with no key, the chord's root is the key. */
  static fromChord(chord: string, key?: string): RomanNumeral {
    return new RomanNumeral(
      romanNumeralFromChord(chord, key) as Record<string, unknown>,
    );
  }

  /** The numeral as the engine describes it, in its own snake_case. */
  get raw(): Record<string, unknown> {
    return this.info;
  }
}
