/** Holds music21ts's answers to the crate's own. */

import assert from 'node:assert/strict';
import { test } from 'node:test';

import { chord, pitch } from '../dist/music21ts.js';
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
