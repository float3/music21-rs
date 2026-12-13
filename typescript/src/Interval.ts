/** The distance between two pitches, delegated to music21-rs. */

import {
  intervalBetween,
  intervalFromName,
  type IntervalInfo,
} from "./engine.js";
import { Pitch } from "./Pitch.js";

export class Interval {
  private readonly info: IntervalInfo;

  private constructor(info: IntervalInfo) {
    this.info = info;
  }

  static fromName(name: string): Interval {
    return new Interval(intervalFromName(name));
  }

  static between(from: Pitch, to: Pitch): Interval {
    return new Interval(
      intervalBetween(from.nameWithOctave, to.nameWithOctave),
    );
  }

  static betweenNames(from: string, to: string): Interval {
    return new Interval(intervalBetween(from, to));
  }

  /** The short name without direction: `m6`. */
  get name(): string {
    return this.info.name;
  }

  /** The spelled-out name: `Minor Sixth`. */
  get niceName(): string {
    return this.info.niceName;
  }

  /** The short name with its direction, where music21 puts it: `m-6`. */
  get directedName(): string {
    return this.info.directedName;
  }

  get specifier(): string {
    return this.info.specifier;
  }

  get semitones(): number {
    return this.info.semitones;
  }

  get genericNumber(): number {
    return this.info.genericNumber;
  }

  toString(): string {
    return this.name;
  }
}
