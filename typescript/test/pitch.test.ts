import assert from 'node:assert/strict';
import { test } from 'node:test';

import { interval, pitch } from '../dist/music21ts.js';

// What Python's music21 answers.
const TRANSPOSED: [string, string|number, string][] = [
    ['C#4', 'M3', 'E#4'],
    ['C#4', 1, 'D4'],
    ['B4', 2, 'C#5'],
    ['E-4', '-P5', 'A-3'],
    ['C', 'M2', 'D'],
    ['G4', -3, 'E4'],
    ['B3', 'd5', 'F4'],
];

for (const [from, by, to] of TRANSPOSED) {
    test(`${from} transposed by ${by} is ${to}`, () => {
        const start = new pitch.Pitch(from);
        assert.equal(start.transpose(by).nameWithOctave, to);
        assert.equal(start.nameWithOctave, from);
    });
}

test('a pitch is transposed by an interval, and in place', () => {
    const moved = new pitch.Pitch('C4');
    assert.equal(moved.transpose(new interval.Interval('M3'), { inPlace: true }), moved);
    assert.equal(moved.nameWithOctave, 'E4');
});
