/** The members of music21j's `Stream` that the engine answers. */

import type { Music21Object } from '../base.js';
import { Duration } from '../duration.js';
import { raw } from '../engine/index.js';
import { TimeSignature } from '../meter.js';
import * as stream from '../stream.js';
import { ask } from './engine.js';
import { replaceMembers } from './replace.js';

/** An element and where it stands in the stream that was asked. */
export interface Placed {
    element: Music21Object;
    /** Its offset in the stream asked, through every stream between. */
    offset: number;
    /** The number of the measure holding it, if one does. */
    measureNumber: number|undefined;
    /** The beat it falls on, counted from 1: `NaN` without a meter. */
    beat: number;
    /** The beat in words, `2 1/2`: `'nan'` without a meter. */
    beatStr: string;
    /** How long that beat is: nothing without a meter. */
    beatDuration: Duration;
    /** The accent of its place: `NaN` without a meter. */
    beatStrength: number;
}

declare module '../stream.js' {
    interface Stream<ElementType extends Music21Object = Music21Object> {
        /**
         * Every element in this stream and the streams in it, with its place
         * there. An element in two streams has a place in each, which
         * `.offset` and `.beat` cannot say.
         */
        placed(): Placed[];
    }
}

type GivenKind = 'Stream'|'Voice'|'Measure'|'Part'|'Score';

interface GivenStream {
    kind: GivenKind;
    number: number;
    padding_left: number;
    held: [offset: number, element: Given][];
}

type Given = { Stream: GivenStream }|{ Meter: string }|'Other';

interface PlaceReading {
    offset: number;
    measure_number?: number;
    beat?: number;
    beat_string?: string;
    beat_length?: number;
    beat_strength?: number;
}

function kindOf(s: stream.Stream): GivenKind {
    const kinds: GivenKind[] = ['Measure', 'Voice', 'Part', 'Score'];
    return kinds.find(kind => s.isClassOrSubclass(kind)) ?? 'Stream';
}

/** A stream as the engine reads it; what it holds is added to `leaves`. */
function given(s: stream.Stream, leaves: Music21Object[]): GivenStream {
    const held = s.elements
        .map((element): [number, Music21Object] => [s.elementOffset(element), element])
        .sort(([a], [b]) => a - b)
        .map(([offset, element]): [number, Given] => {
            if (element instanceof stream.Stream) {
                return [offset, { Stream: given(element, leaves) }];
            }
            leaves.push(element);
            return [offset, element instanceof TimeSignature ? { Meter: element.ratioString } : 'Other'];
        });
    const measure = s instanceof stream.Measure ? s : undefined;
    return {
        kind: kindOf(s),
        number: measure?.number ?? 0,
        padding_left: measure?.paddingLeft ?? 0,
        held,
    };
}

export class Stream extends stream.Stream {
    override placed(): Placed[] {
        const leaves: Music21Object[] = [];
        const asked = given(this, leaves);
        const places: PlaceReading[] = ask(() => raw.place_elements(asked));
        return places.map((place, i) => ({
            element: leaves[i],
            offset: place.offset,
            measureNumber: place.measure_number,
            beat: place.beat ?? NaN,
            beatStr: place.beat_string ?? 'nan',
            beatDuration: new Duration(place.beat_length ?? 0),
            beatStrength: place.beat_strength ?? NaN,
        }));
    }
}

replaceMembers(stream.Stream, Stream);
