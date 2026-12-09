/** Scales, delegated to music21-rs. */

import { realizeScale, scaleTypes } from "./engine.js";

export class Scale {
  private constructor() {}

  /** The scale types the engine realizes, by music21's class names. */
  static types(): unknown {
    return scaleTypes();
  }

  /** Realizes a scale type from a tonic, over one octave. */
  static realize(scaleType: string, tonic: string): unknown {
    return realizeScale(scaleType, tonic);
  }
}
