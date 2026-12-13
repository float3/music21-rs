import assert from 'node:assert/strict';
import { test } from 'node:test';

import { chord, pitch } from '../dist/music21ts.js';

test('a chord finds the chord it is Z-related to', () => {
    const allInterval = new chord.Chord('C4 C#4 E4 F#4');
    assert.equal(allInterval.forteClass, '4-15A');
    const related = allInterval.getZRelation();
    assert.equal(related.forteClass, '4-29A');
    assert.deepEqual(related.intervalVector, allInterval.intervalVector);
});

test('a chord is made from numbers, as music21 makes one', () => {
    assert.equal(new chord.Chord([0, 4, 7]).commonName, 'major triad');
    const high = new chord.Chord([60, 64, 67]);
    assert.deepEqual(high.pitches.map((p: pitch.Pitch) => p.nameWithOctave), ['C4', 'E4', 'G4']);
});
