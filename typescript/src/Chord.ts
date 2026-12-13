/** A chord, delegated to music21-rs's chord analysis. */

import {
  analyzeChord,
  describeChord,
  toPitchInfo,
  type ChordAnalysis,
  type ChordInfo,
  type RomanNumeralInfo,
} from "./engine.js";
import { Pitch } from "./Pitch.js";

export class Chord {
  private readonly info: ChordInfo;
  /** The full analysis, about a hundred times the work: made when first asked for. */
  private fullAnalysis: ChordAnalysis | undefined;

  private constructor(info: ChordInfo, analysis?: ChordAnalysis) {
    this.info = info;
    this.fullAnalysis = analysis;
  }

  private static analyzed(analysis: ChordAnalysis): Chord {
    return new Chord(analysis, analysis);
  }

  static analyze(input: string): Chord {
    return new Chord(describeChord(input));
  }

  static analyzeInKey(input: string, keyContext: string): Chord {
    return Chord.analyzed(analyzeChord(input, keyContext));
  }

  static analyzeWithGuitarTuning(
    input: string,
    keyContext: string,
    guitarTuning: string,
  ): Chord {
    return Chord.analyzed(analyzeChord(input, keyContext, guitarTuning));
  }

  /** A chord from pitch names, e.g. `["C4", "E4", "G4"]`. */
  static fromNames(names: string[]): Chord {
    return Chord.analyze(names.join(" "));
  }

  static fromString(names: string): Chord {
    return Chord.analyze(names);
  }

  get input(): string {
    return this.info.input;
  }

  get commonName(): string {
    return this.info.common_name;
  }

  get commonNames(): string[] {
    return [...this.info.common_names];
  }

  get pitchedCommonName(): string {
    return this.info.pitched_common_name;
  }

  get chordSymbol(): string | undefined {
    return this.info.chord_symbols[0];
  }

  get chordSymbols(): string[] {
    return [...this.info.chord_symbols];
  }

  /** Each pitch's class, in the chord's own order. */
  get pitchClasses(): number[] {
    return this.info.pitches.map((info) => info.pitch_class);
  }

  /** The pitch classes sorted, each once. */
  get orderedPitchClasses(): number[] {
    return [...this.info.pitch_classes];
  }

  get root(): Pitch | undefined {
    return this.lowestNamed(this.info.root_pitch_name);
  }

  get bass(): Pitch | undefined {
    return this.lowestNamed(this.info.bass_pitch_name);
  }

  get forteClass(): string | undefined {
    return this.info.forte_class;
  }

  get normalForm(): number[] | undefined {
    return this.info.normal_form;
  }

  get intervalVector(): number[] | undefined {
    return this.info.interval_class_vector;
  }

  get inversion(): number | undefined {
    return this.info.inversion;
  }

  /** The inversion in words: `First Inversion`. */
  get inversionText(): string | undefined {
    return this.info.inversion_text;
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
    return this.info.pitches.map(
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

  private get analysis(): ChordAnalysis {
    this.fullAnalysis ??= analyzeChord(this.info.input);
    return this.fullAnalysis;
  }

  /** The chord's lowest pitch of a name: the engine names root and bass only. */
  private lowestNamed(name: string | undefined): Pitch | undefined {
    const [lowest] = this.pitches
      .filter((pitch) => pitch.name === name)
      .sort((a, b) => a.pitchSpace - b.pitchSpace);
    return lowest;
  }
}
