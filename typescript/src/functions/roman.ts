/** Functions music21's `roman` has and music21j's does not. */

import type { Chord } from '../chord.js';
import { raw } from '../engine/index.js';
import { Key } from '../key.js';
import { asked, ask } from '../members/engine.js';
import { Minor67Default, RomanNumeral } from '../roman.js';

/**
 * The roman numeral a chord is in a key, with the chord's own pitches. Without
 * a key, the chord's root is the key.
 */
export function romanNumeralFromChord(chordObj: Chord, keyObj?: Key|string): RomanNumeral {
    const inKey = typeof keyObj === 'string' ? new Key(keyObj) : keyObj;
    const named: { figure: string, key_tonic: string, key_mode: string }|undefined = ask(
        () => raw.numeral_of_chord(...asked(chordObj), inKey?.tonic.name, inKey?.mode),
    );
    if (named === undefined) {
        return new RomanNumeral();
    }
    const rn = new RomanNumeral(
        named.figure,
        inKey ?? new Key(named.key_tonic, named.key_mode),
        { sixthMinor: Minor67Default.CAUTIONARY, seventhMinor: Minor67Default.CAUTIONARY },
    );
    rn.pitches = chordObj.pitches;
    return rn;
}
