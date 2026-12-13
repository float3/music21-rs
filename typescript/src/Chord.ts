/** A chord, delegated to music21-rs's chord analysis. */

import {
  analyzeChord,
  toPitchInfo,
  type ChordAnalysis,
  type RomanNumeralInfo,
} from "./engine.js";
import { Pitch } from "./Pitch.js";

export class Chord {
  private readonly analysis: ChordAnalysis;

  private constructor(analysis: ChordAnalysis) {
    this.analysis = analysis;
  }

  static analyze(input: string): Chord {
    return new Chord(analyzeChord(input));
  }

  static analyzeInKey(input: string, keyContext: string): Chord {
    return new Chord(analyzeChord(input, keyContext));
  }

  static analyzeWithGuitarTuning(
    input: string,
    keyContext: string,
    guitarTuning: string,
  ): Chord {
    return new Chord(analyzeChord(input, keyContext, guitarTuning));
  }

  /** A chord from pitch names, e.g. `["C4", "E4", "G4"]`. */
  static fromNames(names: string[]): Chord {
    return Chord.analyze(names.join(" "));
  }

  static fromString(names: string): Chord {
    return Chord.analyze(names);
  }

  get input(): string {
    return this.analysis.input;
  }

  get commonName(): string {
    return this.analysis.common_name;
  }

  get commonNames(): string[] {
    return [...this.analysis.common_names];
  }

  get pitchedCommonName(): string {
    return this.analysis.pitched_common_name;
  }

  get chordSymbol(): string | undefined {
    return this.analysis.chord_symbol;
  }

  get chordSymbols(): string[] {
    return [...this.analysis.chord_symbols];
  }

  get pitchClasses(): number[] {
    return [...this.analysis.pitch_classes];
  }

  get root(): Pitch | undefined {
    return this.analysis.root_pitch_name
      ? Pitch.fromName(this.analysis.root_pitch_name)
      : undefined;
  }

  get bass(): Pitch | undefined {
    return this.analysis.bass_pitch_name
      ? Pitch.fromName(this.analysis.bass_pitch_name)
      : undefined;
  }

  get forteClass(): string | undefined {
    return this.analysis.forte_class;
  }

  get normalForm(): number[] | undefined {
    return this.analysis.normal_form;
  }

  get intervalClassVector(): number[] | undefined {
    return this.analysis.interval_class_vector;
  }

  get inversion(): number | undefined {
    return this.analysis.inversion;
  }

  get inversionName(): string | undefined {
    return this.analysis.inversion_name;
  }

  get keyContext(): string | undefined {
    return this.analysis.key_context;
  }

  get keyEstimate(): string | undefined {
    return this.analysis.key_estimate;
  }

  get romanNumeralContext(): RomanNumeralInfo | undefined {
    return this.analysis.roman_numeral_context;
  }

  get romanNumeralEstimate(): RomanNumeralInfo | undefined {
    return this.analysis.roman_numeral_estimate;
  }

  get pitches(): Pitch[] {
    return this.analysis.pitches.map(
      (info) => Pitch.fromInfo(toPitchInfo(info)),
    );
  }

  get abcNotation(): string {
    return this.analysis.abc_notation;
  }

  /** The analysis in the engine's own snake_case, for everything not mapped. */
  get raw(): ChordAnalysis {
    return this.analysis;
  }

  toString(): string {
    return this.commonName;
  }
}
