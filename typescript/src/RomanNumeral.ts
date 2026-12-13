/** Roman numerals, delegated to music21-rs. */

import {
  realizeRomanNumeral,
  romanNumeralFromChord,
  type RomanInfo,
} from "./engine.js";

export class RomanNumeral {
  private readonly info: RomanInfo;

  private constructor(info: RomanInfo) {
    this.info = info;
  }

  static realize(figure: string, key: string): RomanNumeral {
    return new RomanNumeral(realizeRomanNumeral(figure, key));
  }

  /** Names a chord as a roman numeral; with no key, the chord's root is the key. */
  static fromChord(chord: string, key?: string): RomanNumeral {
    return new RomanNumeral(romanNumeralFromChord(chord, key));
  }

  /** The figure as written: `V65/V`. */
  get figure(): string {
    return this.info.figure;
  }

  /** The numeral itself, unfigured: `V`. */
  get romanNumeral(): string {
    return this.info.roman_numeral;
  }

  /** The scale degree the numeral sits on. */
  get degree(): number {
    return this.info.degree;
  }

  get alteration(): number {
    return this.info.alteration;
  }

  get inversion(): number {
    return this.info.inversion;
  }

  get quality(): string {
    return this.info.quality;
  }

  /** The key the numeral was realized in: `g minor`. */
  get key(): string {
    return this.info.key;
  }

  /** The key's tonic as a key context for the chord inspector: `g`. */
  get keyTonic(): string {
    return this.info.key_tonic;
  }

  /** The realized pitches, with octaves: `C#5`. */
  get pitches(): string[] {
    return [...this.info.pitches];
  }

  get frequencies(): number[] {
    return [...this.info.frequencies_hz];
  }

  /** The realized pitch names, without octaves: `C#`. */
  get pitchNames(): string[] {
    return [...this.info.pitch_names];
  }

  get commonName(): string {
    return this.info.common_name;
  }

  get pitchedCommonName(): string {
    return this.info.pitched_common_name;
  }

  get functionalityScore(): number {
    return this.info.functionality_score;
  }

  get isNeapolitan(): boolean {
    return this.info.is_neapolitan;
  }

  get isMixture(): boolean {
    return this.info.is_mixture;
  }

  /** The numeral as the engine describes it, in its own snake_case. */
  get raw(): RomanInfo {
    return this.info;
  }

  toString(): string {
    return this.figure;
  }
}
