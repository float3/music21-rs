/** The members of music21j's `Chord` that the engine answers. */

import * as chord from '../chord.js';
import { raw } from '../engine/index.js';
import { Music21Exception } from '../exceptions21.js';
import type { Pitch } from '../pitch.js';
import { replaceMembers } from './replace.js';

const { ChordKind } = raw;

/** A pitch as the engine reads it: `B-:1`, or `B-` without an octave. */
function written(pitch: Pitch): string {
    return pitch.octaveIsImplicit ? pitch.name : `${pitch.name}:${pitch.octave}`;
}

function pitchesOf(c: chord.Chord): string {
    return c.pitches.map(written).join(' ');
}

/** A chord as the engine reads it: its pitches, and any root and bass set. */
function asked(c: chord.Chord): [string, string|undefined, string|undefined] {
    const { root, bass } = c._overrides;
    return [pitchesOf(c), root && written(root), bass && written(bass)];
}

export class Chord extends chord.Chord {
    override get commonName(): string {
        return raw.chord_common_name(...asked(this));
    }

    /** `commonName` with the root, or what else names the chord: `C-major triad`. */
    override get pitchedCommonName(): string {
        return raw.chord_pitched_common_name(...asked(this));
    }

    protected override _findRoot(): Pitch {
        const place = raw.chord_root(pitchesOf(this));
        if (place === undefined) {
            throw new Music21Exception(`no pitches in chord ${this.stringInfo()}`);
        }
        return this.pitches[place];
    }

    protected override _findBass(): Pitch|undefined {
        const place = raw.chord_bass(pitchesOf(this));
        return place === undefined ? undefined : this.pitches[place];
    }

    protected override _findInversion(root: Pitch, bass: Pitch): number {
        return raw.chord_inversion(pitchesOf(this), written(root), written(bass)) ?? -1;
    }

    override getChordStep(chordStep: number, testRoot: Pitch = this.root()): Pitch|undefined {
        const place = raw.chord_step(pitchesOf(this), written(testRoot), chordStep);
        return place === undefined ? undefined : this.pitches[place];
    }

    override semitonesFromChordStep(
        chordStep: number,
        testRoot: Pitch = this.root(),
    ): number|undefined {
        return raw.chord_step_semitones(pitchesOf(this), written(testRoot), chordStep);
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
