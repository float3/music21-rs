/** A musical pitch, delegated to music21-rs through WebAssembly. */

import {
  pitchFromFrequency,
  pitchFromMidi,
  pitchFromName,
  pitchTunings,
  transposePitch,
  type PitchInfo,
  type TuningFrequencyInfo,
} from "./engine.js";

export class Pitch {
  private readonly info: PitchInfo;

  private constructor(info: PitchInfo) {
    this.info = info;
  }

  /** Wraps an engine answer the library already holds. */
  static fromInfo(info: PitchInfo): Pitch {
    return new Pitch(info);
  }

  static fromName(name: string): Pitch {
    return new Pitch(pitchFromName(name));
  }

  static fromMidi(midi: number): Pitch {
    return new Pitch(pitchFromMidi(midi));
  }

  static fromFrequency(hertz: number): Pitch {
    return new Pitch(pitchFromFrequency(hertz));
  }

  get name(): string {
    return this.info.name;
  }

  get nameWithOctave(): string {
    return this.info.nameWithOctave;
  }

  /** `nameWithOctave` with flats written `b`: `Bb4`. */
  get displayName(): string {
    return this.info.displayName;
  }

  get octave(): number | undefined {
    return this.info.octave;
  }

  get pitchClass(): number {
    return this.info.pitchClass;
  }

  get alter(): number {
    return this.info.alter;
  }

  get midi(): number {
    return this.info.midi;
  }

  get pitchSpace(): number {
    return this.info.pitchSpace;
  }

  get frequency(): number {
    return this.info.frequencyHz;
  }

  /** The pitch's frequency in every tuning system the crate knows. */
  get tuningFrequencies(): TuningFrequencyInfo[] {
    return pitchTunings(this.pitchSpace);
  }

  transpose(intervalName: string): Pitch {
    return new Pitch(
      transposePitch(this.nameWithOctave, intervalName),
    );
  }

  toString(): string {
    return this.nameWithOctave;
  }
}
