/** The members of music21j's `Chord` that the engine answers. */

import * as chord from '../chord.js';
import { raw } from '../engine/index.js';
import { Music21Exception } from '../exceptions21.js';
import type { Pitch } from '../pitch.js';
import { allWritten, asked, written } from './engine.js';
import { replaceMembers } from './replace.js';

const { ChordKind } = raw;

export class Chord extends chord.Chord {
    override get commonName(): string {
        return raw.chord_common_name(...asked(this));
    }

    /** `commonName` with the root, or what else names the chord: `C-major triad`. */
    override get pitchedCommonName(): string {
        return raw.chord_pitched_common_name(...asked(this));
    }

    protected override _findRoot(): Pitch {
        const place = raw.chord_root(allWritten(this.pitches));
        if (place === undefined) {
            throw new Music21Exception(`no pitches in chord ${this.stringInfo()}`);
        }
        return this.pitches[place];
    }

    protected override _findBass(): Pitch|undefined {
        const place = raw.chord_bass(allWritten(this.pitches));
        return place === undefined ? undefined : this.pitches[place];
    }

    protected override _findInversion(root: Pitch, bass: Pitch): number {
        return raw.chord_inversion(allWritten(this.pitches), written(root), written(bass)) ?? -1;
    }

    override getChordStep(chordStep: number, testRoot: Pitch = this.root()): Pitch|undefined {
        const place = raw.chord_step(allWritten(this.pitches), written(testRoot), chordStep);
        return place === undefined ? undefined : this.pitches[place];
    }

    override semitonesFromChordStep(
        chordStep: number,
        testRoot: Pitch = this.root(),
    ): number|undefined {
        return raw.chord_step_semitones(allWritten(this.pitches), written(testRoot), chordStep);
    }

    override isMajorTriad(): boolean {
        return raw.chord_is(...asked(this), ChordKind.MajorTriad);
    }

    override isMinorTriad(): boolean {
        return raw.chord_is(...asked(this), ChordKind.MinorTriad);
    }

    override isDiminishedTriad(): boolean {
        return raw.chord_is(...asked(this), ChordKind.DiminishedTriad);
    }

    override isAugmentedTriad(): boolean {
        return raw.chord_is(...asked(this), ChordKind.AugmentedTriad);
    }

    override isTriad(): boolean {
        return raw.chord_is(...asked(this), ChordKind.Triad);
    }

    override isSeventh(): boolean {
        return raw.chord_is(...asked(this), ChordKind.Seventh);
    }

    override isDominantSeventh(): boolean {
        return raw.chord_is(...asked(this), ChordKind.DominantSeventh);
    }

    override isDiminishedSeventh(): boolean {
        return raw.chord_is(...asked(this), ChordKind.DiminishedSeventh);
    }

    override isSeventhOfType(intervalArray: number[]): boolean {
        return raw.chord_is_seventh_of_type(...asked(this), Uint8Array.from(intervalArray));
    }

    override canBeDominantV(): boolean {
        return raw.chord_is(...asked(this), ChordKind.DominantV);
    }

    override canBeTonic(): boolean {
        return raw.chord_is(...asked(this), ChordKind.Tonic);
    }
}

declare module '../chord.js' {
    interface Chord {
        readonly pitchedCommonName: string;
    }
}

replaceMembers(chord.Chord, Chord);
