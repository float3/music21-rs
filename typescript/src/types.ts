import type {Music21Object} from './base.js';

// note: mixing both string and types in a list is not supported.
export type ClassFilterType = string|string[]|(new() => Music21Object)|(new() => Music21Object)[]

/** A jQuery object, as far as music21ts looks into one. */
export interface JQueryLike {
    jquery: string;
    [index: number]: HTMLElement;
}

export enum StaveConnector {
    SINGLE = 'single',
    DOUBLE = 'double',
    BRACE = 'brace',
    BRACKET = 'bracket',
}
