/** A note: a pitch with an optional duration, delegated to music21-rs. */

import { noteFromName, type NoteInfo } from "./engine.js";
import { Pitch } from "./Pitch.js";

export class Note {
  private readonly info: NoteInfo;

  private constructor(info: NoteInfo) {
    this.info = info;
  }

  static fromName(name: string, quarterLength?: number): Note {
    return new Note(noteFromName(name, quarterLength));
  }

  get name(): string {
    return this.info.pitch.name;
  }

  get nameWithOctave(): string {
    return this.info.pitch.nameWithOctave;
  }

  get fullName(): string {
    return this.info.fullName;
  }

  get quarterLength(): number | undefined {
    return this.info.quarterLength;
  }

  get pitch(): Pitch {
    return Pitch.fromInfo(this.info.pitch);
  }

  get midi(): number {
    return this.info.pitch.midi;
  }

  get frequency(): number {
    return this.info.pitch.frequencyHz;
  }

  toString(): string {
    return this.nameWithOctave;
  }
}
