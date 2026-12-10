/** A key: tonic and mode, delegated to music21-rs. */

import { keyFromName, type KeyInfo } from "./engine.js";

export class Key {
  private readonly info: KeyInfo;

  private constructor(info: KeyInfo) {
    this.info = info;
  }

  static fromName(name: string): Key {
    return new Key(keyFromName(name));
  }

  get tonic(): string {
    return this.info.tonic;
  }

  get mode(): string {
    return this.info.mode;
  }

  get sharps(): number {
    return this.info.sharps;
  }

  toString(): string {
    return this.tonic;
  }
}
