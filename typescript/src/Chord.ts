/** A chord, delegated to music21-rs's chord analysis. */

import {
  analyzeChord,
  type ChordAnalysis,
  type PitchInfo,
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

  get chordSymbol(): string | null {
    return this.analysis.chord_symbol;
  }

  get chordSymbols(): string[] {
    return [...this.analysis.chord_symbols];
  }

  get pitchClasses(): number[] {
    return [...this.analysis.pitch_classes];
  }

  get root(): Pitch | null {
    return this.analysis.root_pitch_name
      ? Pitch.fromName(this.analysis.root_pitch_name)
      : null;
  }

  get bass(): Pitch | null {
    return this.analysis.bass_pitch_name
      ? Pitch.fromName(this.analysis.bass_pitch_name)
      : null;
  }

  get forteClass(): string | null {
    return this.analysis.forte_class;
  }

  get normalForm(): number[] | null {
    return this.analysis.normal_form;
  }

  get intervalClassVector(): number[] | null {
    return this.analysis.interval_class_vector;
  }

  get inversion(): number | null {
    return this.analysis.inversion;
  }

  get inversionName(): string | null {
    return this.analysis.inversion_name;
  }

  get keyEstimate(): string | null {
    return this.analysis.key_estimate;
  }

  get romanNumeralEstimate(): unknown {
    return this.analysis.roman_numeral_estimate;
  }

  get pitches(): PitchInfo[] {
    return this.analysis.pitches;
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
