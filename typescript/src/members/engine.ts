/** How chords and pitches go to the engine and come back. */

import type { Chord } from '../chord.js';
import { Music21Exception } from '../exceptions21.js';
import { Pitch } from '../pitch.js';

/** A pitch as the engine gives one. */
export interface EnginePitch {
    name: string;
    octave?: number;
}

/** A pitch as the engine reads it: `B-:1`, or `B-` without an octave. */
export function written(pitch: Pitch): string {
    return pitch.octaveIsImplicit ? pitch.name : `${pitch.name}:${pitch.octave}`;
}

export function allWritten(pitches: Pitch[]): string {
    return pitches.map(written).join(' ');
}

/** A chord as the engine reads it: its pitches, and any root and bass set. */
export function asked(c: Chord): [string, string|undefined, string|undefined] {
    const { root, bass } = c._overrides;
    return [allWritten(c.pitches), root && written(root), bass && written(bass)];
}

export function pitchFrom({ name, octave }: EnginePitch): Pitch {
    const pitch = new Pitch(name);
    if (octave !== undefined) {
        pitch.octave = octave;
    }
    return pitch;
}

/** What the crate puts before a message, and the quotes it puts in one. */
const ERROR_KIND = /^[A-Z]\w* error: /;
const QUOTES = /'([^']*)'/g;

/** Asks the engine, whose errors then are music21j's, worded as there. */
export function ask<T>(question: () => T): T {
    try {
        return question();
    } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        throw new Music21Exception(message.replace(ERROR_KIND, '').replace(QUOTES, '$1'));
    }
}
