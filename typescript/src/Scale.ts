/** Scales, delegated to music21-rs. */

import {
  realizeScale,
  scaleTypes,
  type ScaleInfo,
  type ScaleTypeInfo,
} from "./engine.js";

export class Scale {
  private readonly info: ScaleInfo;

  private constructor(info: ScaleInfo) {
    this.info = info;
  }

  /** The scale types the engine realizes, by music21's class names. */
  static types(): ScaleTypeInfo[] {
    return scaleTypes();
  }

  /** Realizes a scale type from a tonic, over one octave. */
  static realize(scaleType: string, tonic: string): Scale {
    return new Scale(realizeScale(scaleType, tonic));
  }

  /** The type's music21 class name: `MajorScale`. */
  get id(): string {
    return this.info.id;
  }

  /** The type's descriptive name: `major`. */
  get name(): string {
    return this.info.name;
  }

  /** The tonic, with its octave: `C4`. */
  get tonic(): string {
    return this.info.tonic;
  }

  /** The tonic without its octave: `B-`. */
  get tonicName(): string {
    return this.info.tonic_name;
  }

  /** The pitches, with octaves: `C4` up to the tonic's octave. */
  get pitches(): string[] {
    return [...this.info.pitches];
  }

  get frequencies(): number[] {
    return [...this.info.frequencies_hz];
  }

  /** Semitones from the tonic up to each pitch. */
  get semitones(): number[] {
    return [...this.info.semitones];
  }

  /** Each pitch's scale degree, the octave above the tonic as the tonic's. */
  get pitchDegrees(): number[] {
    return [...this.info.pitch_degrees];
  }

  /** The pitch names, without octaves: `C`. */
  get pitchNames(): string[] {
    return [...this.info.pitch_names];
  }

  get degrees(): number[] {
    return [...this.info.degrees];
  }

  /** The interval from each pitch up to the next, music21's names. */
  get steps(): string[] {
    return [...this.info.steps];
  }

  /** The scale as the engine describes it, in its own snake_case. */
  get raw(): ScaleInfo {
    return this.info;
  }

  toString(): string {
    return `${this.tonicName} ${this.name}`;
  }
}
