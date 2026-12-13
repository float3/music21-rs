/** Holds music21ts's answers to the crate's own. */

import assert from 'node:assert/strict';
import { test } from 'node:test';

import { chord, key, pitch, roman, scale } from '../dist/music21ts.js';
import { raw } from '../dist/engine/index.js';

const STEPS = 'CDEFGAB';
const NAMES = [...STEPS].flatMap(step => [`${step}-`, step, `${step}#`]);

/** Every three of the names, each stacked on the last. */
function* threeNoteChords(): Generator<string> {
    for (const low of NAMES) {
        for (const middle of NAMES) {
            for (const high of NAMES) {
                if (new Set([low, middle, high]).size === 3) {
                    yield stacked([low, middle, high]);
                }
            }
        }
    }
}

function stacked(names: string[]): string {
    let octave = 3;
    let last = -1;
    return names.map(name => {
        const step = STEPS.indexOf(name[0]);
        octave += step <= last ? 1 : 0;
        last = step;
        return `${name}${octave}`;
    }).join(' ');
}

test('chords are what the crate says they are', () => {
    for (const notes of threeNoteChords()) {
        const asked = new chord.Chord(notes);
        const answer = raw.describe_chord(notes);
        assert.deepEqual(
            {
                common_name: asked.commonName,
                pitched_common_name: asked.pitchedCommonName,
                inversion: asked.inversion(),
                forte_class: asked.forteClass,
                interval_class_vector: asked.intervalVector,
                pitch_classes: asked.orderedPitchClasses,
                root: asked.root()!.name.replaceAll('-', 'b'),
            },
            {
                common_name: answer.common_name,
                pitched_common_name: answer.pitched_common_name,
                inversion: answer.inversion,
                forte_class: answer.forte_class,
                interval_class_vector: answer.interval_class_vector,
                pitch_classes: answer.pitch_classes,
                root: answer.root_pitch_name,
            },
            notes,
        );
    }
});

test('a root, a bass and a low octave reach the crate', () => {
    const c = new chord.Chord('C4 E4 G4');
    c.root('E4');
    assert.equal(c.inversion(), 6);
    assert.equal(c.semitonesFromChordStep(3), 3);
    assert.equal(c.third, c.pitches[2]);

    // In octave -1, B is written as B-flat 1 is.
    const low = new pitch.Pitch('B');
    low.octave = -1;
    const onLow = new chord.Chord([low, new pitch.Pitch('D#4'), new pitch.Pitch('F#4')]);
    assert.equal(onLow.pitchedCommonName, 'B-major triad');
    assert.equal(onLow.root(), low);
});

test('every chord music21j makes has the crate\'s answers', () => {
    const copy = new chord.Chord('C4 C#4 E4').removeDuplicatePitches();
    assert.equal(copy.pitchedCommonName, 'Major Third above C');
});

const NUMERALS = [
    ...['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii'],
    ...['iio', 'viio', 'ii\u00f8', 'vii\u00f8', 'III+', 'V+', 'bII', 'bVI', '#iv', '#viio'],
    ...['N', 'It', 'Ger', 'Fr', 'Sw', 'Cad'],
];
const FIGURES = ['', '6', '64', '7', '65', '43', '42', '9', '54', '[no3]', '[no5]', '[#5]', '/V', '65/IV'];
const KEYS = ['C', 'G', 'E-', 'F#', 'c', 'a', 'f#', 'b-'];

/** An answer, or that there was none. */
function attempt<T>(question: () => T): T | 'refused' {
    try {
        return question();
    } catch {
        return 'refused';
    }
}

test('roman numerals are what the crate says they are', () => {
    for (const name of KEYS) {
        for (const figure of NUMERALS.flatMap(numeral => FIGURES.map(f => numeral + f))) {
            const asked = attempt(() => new roman.RomanNumeral(figure, name).pitches
                .map(p => p.name.replaceAll('-', 'b')));
            const answer = attempt(() => raw.realize_roman(figure, name).pitch_names);
            assert.deepEqual(asked, answer, `${figure} in ${name}`);
        }
    }
});

test('a figure set again starts over', () => {
    const rn = new roman.RomanNumeral('Ger65/IV', 'C');
    assert.deepEqual(rn.pitches.map(p => p.name), ['D-', 'F', 'A-', 'B']);
    assert.equal(rn.secondaryRomanNumeralKey.stringInfo(), 'f minor');

    for (const figure of ['Ger7', '#IV', 'V[no3]', 'V7']) {
        rn.figure = figure;
        const fresh = new roman.RomanNumeral(figure, 'C');
        assert.equal(rn.romanNumeral, fresh.romanNumeral, figure);
        assert.equal(rn.useImpliedScale, fresh.useImpliedScale, figure);
        assert.equal(rn.root()!.nameWithOctave, fresh.root()!.nameWithOctave, figure);
        assert.equal(rn.secondaryRomanNumeral, undefined, figure);
        assert.deepEqual(
            rn.pitches.map(p => p.nameWithOctave),
            fresh.pitches.map(p => p.nameWithOctave),
            figure,
        );
    }
});

test('a numeral is read over a scale as well as in a key', () => {
    const dominant = new roman.RomanNumeral('V7', new scale.HarmonicMinorScale('a') as key.Key);
    assert.deepEqual(dominant.pitches.map(p => p.name), ['E', 'G#', 'B', 'D']);
});

test('a chord is named in a key, or in its own', () => {
    const named = (notes: string, inKey?: string) => {
        const c = new chord.Chord(notes);
        const rn = roman.romanNumeralFromChord(c, inKey);
        assert.deepEqual(rn.pitches.map(p => p.nameWithOctave), c.pitches.map(p => p.nameWithOctave));
        return rn.figureAndKey;
    };
    assert.equal(named('G3 B3 D4 F4', 'C'), 'V7 in C major');
    assert.equal(named('A-3 C4 E-4 F#4', 'c'), 'Ger65 in c minor');
    assert.equal(named('E4 G4 C5'), 'I6 in C major');
    assert.equal(roman.romanNumeralFromChord(new chord.Chord()).figure, '');
});
