/* tslint:disable */
/* eslint-disable */

/**
 * Names the chord a stream of audio frames holds, for the chord listener page.
 */
export class ChordListener {
    free(): void;
    [Symbol.dispose](): void;
    /**
     * Forgets every held note.
     */
    clear(): void;
    /**
     * Hears one frame of samples taken at `time_ms` and returns its level,
     * the notes held, and the chord they make.
     */
    listen(samples: Float32Array, time_ms: number): any;
    /**
     * Starts listening to audio at `sample_rate` hertz.
     */
    constructor(sample_rate: number);
    /**
     * Sets the level in decibels below which a frame is taken as silence.
     */
    set_gate_db(gate_db: number): void;
    /**
     * Sets how long a note that stopped sounding still counts toward the chord.
     */
    set_hold_ms(hold_ms: number): void;
    /**
     * Sets how readily quieter notes are heard beside the loudest, from zero
     * to one.
     */
    set_sensitivity(sensitivity: number): void;
}

/**
 * A score read from one file or more, written out as ABC. A Songsterr track
 * is one part to a file, so the files of one song are added together.
 */
export class ScoreImport {
    free(): void;
    [Symbol.dispose](): void;
    /**
     * Reads a Guitar Pro (`.gp3`, `.gp4`, `.gp5`, `.gpx`, `.gp`), MusicXML
     * (`.musicxml`, `.xml`, `.mxl`), MIDI (`.mid`, `.midi`), Humdrum
     * (`.krn`), MEI (`.mei`), RomanText (`.rntxt`), TinyNotation (`.tntxt`)
     * or Songsterr JSON file into the score, adding its parts after those
     * already read.
     */
    add(name: string, bytes: Uint8Array): void;
    /**
     * The score read so far, as ABC.
     */
    finish(): any;
    /**
     * An import with nothing read yet.
     */
    constructor();
}

/**
 * The ABC accidental that makes a staff position sound `midi`, whole
 * octaves aside, or `undefined` when more than a double one would be needed.
 */
export function abc_accidental(staff: number, midi: number): string | undefined;

/**
 * Spells `midi` in the written key (`{ tonic, mode, sharps }`, or null for
 * C major) as ABC, with an accidental only where the signature differs.
 */
export function abc_in_key(midi: number, key: any): string;

/**
 * A key signature as abcjs reads it (`root` `B`, `acc` `b`, `mode` `Dor`)
 * as the crate names it, `{ tonic: "B-", mode: "dorian" }`, or null when
 * it has no tonic (`K:none`).
 */
export function abc_key(root: string, acc: string, mode: string): any;

/**
 * The MIDI number an ABC pitch token sounds by its own accidental alone.
 */
export function abc_midi(token: string): number;

/**
 * Moves an ABC pitch token `steps` staff positions. A step drops the
 * accidental so the note follows the key; an octave keeps it.
 */
export function abc_shift(token: string, steps: number): string;

/**
 * The staff position of an ABC pitch token, its accidental aside: `c` is 7.
 */
export function abc_staff(token: string): number;

/**
 * Recursive just intonation over C, an octave of it from `root_frequency_hz`
 * (C4's frequency): each key's name, ratio, cents and cents from equal
 * temperament.
 */
export function adaptive_degrees(root_frequency_hz: number): any;

/**
 * The frequency recursive just intonation sounds for a key, given the key
 * its context stands on: both are degrees of the twelve-tone keyboard above
 * C4, and the root frequency is C4's.
 */
export function adaptive_frequency(context_degree: number, degree: number, root_frequency_hz: number): number;

/**
 * Analyzes a chord input string or MIDI-number list for the chord analyzer page.
 */
export function analyze_chord(input: string): any;

/**
 * Analyzes a chord input string with an optional key context for resolution suggestions.
 */
export function analyze_chord_with_key(input: string, key_context: string): any;

/**
 * Analyzes a chord input string with key context and guitar tuning options.
 */
export function analyze_chord_with_options(input: string, key_context: string, guitar_tuning: string): any;

/**
 * Analyzes a polyrhythm and maps its ratio tones onto pitches.
 */
export function analyze_polyrhythm(components: any, base: number, tempo: number, root: string): any;

/**
 * Analyses a score: key, the harmony at every onset, and voice-leading and
 * melodic faults, each tied back to the text ranges of its notes.
 */
export function analyze_score(input: any): any;

/**
 * The score's chord symbols (`[{ start, name }]`, in quarters) realized as
 * a part for a fretted instrument whose open strings are `strings` (ABC,
 * lowest first) on a staff with `clef`: `[{ start, abc }]`, one per bar.
 * `comping` names a figure to play the chords in (`bossa`), or is empty
 * to hold them.
 */
export function chord_part(input: any, symbols: any, strings: string[], clef: string, comping: string): any;

/**
 * Returns a two-bar ABC excerpt showing one chord followed by another.
 */
export function chord_resolution_abc(source: string, target: string): string;

/**
 * The scales a set of pitches fits best, every type tried from every tonic
 * and ranked by how many of the pitches each holds.
 */
export function derive_scales(pitches: string, limit: number): any;

/**
 * The twelve pitch classes as `pitch_class_names` has them, flats written
 * `b`: `Db`, `Eb`.
 */
export function display_pitch_class_names(): string[];

/**
 * The equal divisions worth a shelf of their own: the common EDOs, and the
 * divisions of other intervals the literature names.
 */
export function equal_division_presets(): any;

/**
 * Realizes an equal division of any interval, `divisions` equal steps of
 * `numerator/denominator`, from a root frequency.
 */
export function equal_division_scale(divisions: number, numerator: number, denominator: number, root_frequency_hz: number): any;

/**
 * Reads a chord label in Harte notation and describes the chord it sounds.
 */
export function harte_chord(label: string): any;

/**
 * The shorthands Harte notation knows, each with the degrees it stands for.
 */
export function harte_shorthands(): any;

/**
 * The seventy-one historical twelve-tone rows music21 carries.
 */
export function historical_rows(): any;

/**
 * The interval from one pitch to another.
 */
export function interval_between(from: string, to: string): any;

/**
 * The interval a name stands for, `P5`, `d5`, `-m6`.
 */
export function interval_from_name(name: string): any;

/**
 * The key a name stands for: `C`, `a`, `B-` -- music21's own spelling.
 */
export function key_from_name(name: string): any;

/**
 * The keys of a keyboard from MIDI `low` to `high`, each named as the
 * crate names its pitch class, with its octave, colour and frequency.
 */
export function keyboard(low: number, high: number): any;

/**
 * Returns the known-chord browser data with every chord built on `root`,
 * a pitch class: smallest first, and dyads by the span of their interval.
 */
export function known_chords(root: number): any;

/**
 * The frequency of middle C in equal temperament at A440.
 */
export function middle_c_hz(): number;

/**
 * Moves the frets shown under a note across `moved` strings, each keeping
 * its fret: a 3 dropped from the A string onto the D string sounds the D
 * string's third fret. `midis` are the note's pitches and `clef` its
 * staff's. Gives `[pitch index, MIDI]` pairs to change, or null.
 */
export function move_frets(strings: string[], clef: string, midis: Int32Array, frets: Int32Array, moved: number): any;

/**
 * The note a name stands for, with an optional quarter length.
 */
export function note_from_name(name: string, quarter_length?: number | null): any;

/**
 * A key's label with its octave, flats written `b`: `Db4` for 61.
 */
export function note_label(midi: number): string;

/**
 * Realizes a Scala scale from `.scl` text the user supplied.
 *
 * Takes the file's text rather than a path: the browser has no filesystem, and
 * the crate does no IO of its own either.
 */
export function parse_scala_scale(file_name: string, contents: string, root_frequency_hz: number): any;

/**
 * Chord input naming the pitch classes `intervals` semitones above
 * `root`, lowest interval first: `D- F A-` for root 1 and 0, 4, 7.
 */
export function pitch_class_chord(root: number, intervals: Uint8Array): string;

/**
 * The twelve pitch classes as the crate names them, `C` up to `B`, with
 * flats written `-`: `D-`, `E-`.
 */
export function pitch_class_names(): string[];

/**
 * The pitch class of a pitch name, flats written `-` or `b` and in either
 * case (`Db`, `d-`, `C#`), or `undefined` for anything else.
 */
export function pitch_class_of(name: string): number | undefined;

/**
 * The pitch nearest a frequency in equal temperament.
 */
export function pitch_from_frequency(hertz: number): any;

/**
 * The pitch a MIDI number stands for.
 */
export function pitch_from_midi(midi: number): any;

/**
 * The pitch a name or number token stands for, with its frequency in every tuning system.
 */
export function pitch_from_name(name: string): any;

/**
 * Returns the MIDI number represented by a pitch name or integer token.
 */
export function pitch_midi_number(input: string): number;

/**
 * Returns every built-in tuning system a chord can be sounded in: the
 * twelve-tone ones by degree, the rest by the nearest degree in cents.
 */
export function playable_tuning_systems(): any;

/**
 * Realizes a roman numeral figure in a key: `V65/V` in `g`, say.
 */
export function realize_roman(figure: string, key: string): any;

/**
 * Realizes a scale type from a tonic, over one octave.
 */
export function realize_scale(scale_type: string, tonic: string): any;

/**
 * Lists the regular temperaments the crate carries from the Xenharmonic
 * Wiki, with the scale sizes each one makes.
 */
export function regular_temperaments(): any;

/**
 * Names a chord as a roman numeral in a key, the way music21's
 * `romanNumeralFromChord` names it; with no key the chord's root is the key.
 */
export function roman_from_chord(chord: string, key: string): any;

/**
 * Lists bundled Scala scales, optionally filtered by a search string.
 *
 * An empty `query` lists everything. Matching follows music21's
 * `scale.scala.search`: spaces are ignored, an exact file name wins, and the
 * rest are substring hits against the name with and without separators.
 */
export function scala_archive_index(query: string, limit: number): any;

/**
 * Returns how many Scala scales are bundled with the crate.
 */
export function scala_archive_len(): number;

/**
 * Realizes one bundled Scala scale from a root frequency.
 */
export function scala_scale(file: string, root_frequency_hz: number): any;

/**
 * The frequency of `degree` steps above the root of a scale whose degrees
 * stand at `ratios` from the root, repeating every `period_ratio`: degree
 * 12 of a twelve-note octave scale is the root's octave.
 */
export function scale_frequency(ratios: Float64Array, period_ratio: number, root_frequency_hz: number, degree: number): number;

/**
 * The scale types the crate realizes, by music21's class names.
 */
export function scale_types(): any;

/**
 * Writes a score as a Standard MIDI File, one channel per voice.
 */
export function score_to_midi(input: any): Uint8Array;

/**
 * Writes a score as MusicXML 4.0, one part per voice.
 */
export function score_to_musicxml(input: any): string;

/**
 * How far each note of a score sounds from equal temperament, in cents, in
 * a tuning system rooted on `tonic`. `RecursiveJustIntonation` tunes each
 * note against the root of the harmony sounding when it starts; every other
 * id is one of the fixed tuning systems.
 */
export function score_tuning_cents(input: any, tuning: string, tonic: string): any;

/**
 * The MIDI number of the natural at a staff position: `0` is 60.
 */
export function staff_midi(staff: number): number;

/**
 * The open strings (ABC, lowest first) as MIDI numbers for a staff with
 * `clef`: an octave down where the clef sounds an octave down.
 */
export function tab_strings(strings: string[], clef: string): Int32Array;

/**
 * The tuning abcjs should tab a staff against, given the staff positions
 * written on it, or null when the instrument cannot reach them.
 */
export function tab_tuning(strings: string[], clef: string, positions: Int32Array): any;

/**
 * Realizes a regular temperament as a moment-of-symmetry scale of `notes`
 * notes to the equave, from a root frequency.
 */
export function temperament_scale(name: string, notes: number, root_frequency_hz: number): any;

/**
 * Reads a music21 tiny-notation melody into its notes and rests, with each
 * one's offset from the start, its pitch and its quarter length.
 */
export function tiny_notation(source: string): any;

/**
 * Describes a tone row: its matrix, its forty-eight forms, whether it is
 * all-interval or a Link chord, and which historical row it is.
 */
export function tone_row(input: string): any;

/**
 * Transposes a pitch by an interval named the way music21 names intervals, `P5`, `-m6`.
 */
export function transpose_pitch(name: string, interval_name: string): any;

/**
 * Returns pitch-frequency tables for the supported tuning systems.
 */
export function tuning_systems(root_frequency_hz: number): any;

/**
 * Whole octaves `midi` sounds from the natural at a staff position: `-1`
 * on a staff that sounds an octave below where it is written.
 */
export function written_octaves(staff: number, midi: number): number;

export type InitInput = RequestInfo | URL | Response | BufferSource | WebAssembly.Module;

export interface InitOutput {
    readonly memory: WebAssembly.Memory;
    readonly __wbg_chordlistener_free: (a: number, b: number) => void;
    readonly __wbg_scoreimport_free: (a: number, b: number) => void;
    readonly abc_accidental: (a: number, b: number) => [number, number, number, number];
    readonly abc_in_key: (a: number, b: any) => [number, number, number, number];
    readonly abc_key: (a: number, b: number, c: number, d: number, e: number, f: number) => [number, number, number];
    readonly abc_midi: (a: number, b: number) => [number, number, number];
    readonly abc_shift: (a: number, b: number, c: number) => [number, number, number, number];
    readonly abc_staff: (a: number, b: number) => [number, number, number];
    readonly adaptive_degrees: (a: number) => [number, number, number];
    readonly adaptive_frequency: (a: number, b: number, c: number) => [number, number, number];
    readonly analyze_chord: (a: number, b: number) => [number, number, number];
    readonly analyze_chord_with_key: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly analyze_chord_with_options: (a: number, b: number, c: number, d: number, e: number, f: number) => [number, number, number];
    readonly analyze_polyrhythm: (a: any, b: number, c: number, d: number, e: number) => [number, number, number];
    readonly analyze_score: (a: any) => [number, number, number];
    readonly chord_part: (a: any, b: any, c: number, d: number, e: number, f: number, g: number, h: number) => [number, number, number];
    readonly chord_resolution_abc: (a: number, b: number, c: number, d: number) => [number, number, number, number];
    readonly chordlistener_clear: (a: number) => void;
    readonly chordlistener_listen: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly chordlistener_new: (a: number) => [number, number, number];
    readonly chordlistener_set_gate_db: (a: number, b: number) => void;
    readonly chordlistener_set_hold_ms: (a: number, b: number) => void;
    readonly chordlistener_set_sensitivity: (a: number, b: number) => void;
    readonly derive_scales: (a: number, b: number, c: number) => [number, number, number];
    readonly display_pitch_class_names: () => [number, number];
    readonly equal_division_presets: () => [number, number, number];
    readonly equal_division_scale: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly harte_chord: (a: number, b: number) => [number, number, number];
    readonly harte_shorthands: () => [number, number, number];
    readonly historical_rows: () => [number, number, number];
    readonly interval_between: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly interval_from_name: (a: number, b: number) => [number, number, number];
    readonly key_from_name: (a: number, b: number) => [number, number, number];
    readonly keyboard: (a: number, b: number) => [number, number, number];
    readonly known_chords: (a: number) => [number, number, number];
    readonly middle_c_hz: () => number;
    readonly move_frets: (a: number, b: number, c: number, d: number, e: number, f: number, g: number, h: number, i: number) => [number, number, number];
    readonly note_from_name: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly note_label: (a: number) => [number, number, number, number];
    readonly parse_scala_scale: (a: number, b: number, c: number, d: number, e: number) => [number, number, number];
    readonly pitch_class_chord: (a: number, b: number, c: number) => [number, number];
    readonly pitch_class_names: () => [number, number];
    readonly pitch_class_of: (a: number, b: number) => number;
    readonly pitch_from_frequency: (a: number) => [number, number, number];
    readonly pitch_from_midi: (a: number) => [number, number, number];
    readonly pitch_from_name: (a: number, b: number) => [number, number, number];
    readonly pitch_midi_number: (a: number, b: number) => [number, number, number];
    readonly playable_tuning_systems: () => [number, number, number];
    readonly realize_roman: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly realize_scale: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly regular_temperaments: () => [number, number, number];
    readonly roman_from_chord: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly scala_archive_index: (a: number, b: number, c: number) => [number, number, number];
    readonly scala_archive_len: () => number;
    readonly scala_scale: (a: number, b: number, c: number) => [number, number, number];
    readonly scale_frequency: (a: number, b: number, c: number, d: number, e: number) => number;
    readonly scale_types: () => [number, number, number];
    readonly score_to_midi: (a: any) => [number, number, number, number];
    readonly score_to_musicxml: (a: any) => [number, number, number, number];
    readonly score_tuning_cents: (a: any, b: number, c: number, d: number, e: number) => [number, number, number];
    readonly scoreimport_add: (a: number, b: number, c: number, d: number, e: number) => [number, number];
    readonly scoreimport_finish: (a: number) => [number, number, number];
    readonly scoreimport_new: () => number;
    readonly staff_midi: (a: number) => [number, number, number];
    readonly tab_strings: (a: number, b: number, c: number, d: number) => [number, number, number, number];
    readonly tab_tuning: (a: number, b: number, c: number, d: number, e: number, f: number) => [number, number, number];
    readonly temperament_scale: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly tiny_notation: (a: number, b: number) => [number, number, number];
    readonly tone_row: (a: number, b: number) => [number, number, number];
    readonly transpose_pitch: (a: number, b: number, c: number, d: number) => [number, number, number];
    readonly tuning_systems: (a: number) => [number, number, number];
    readonly written_octaves: (a: number, b: number) => [number, number, number];
    readonly __wbindgen_malloc: (a: number, b: number) => number;
    readonly __wbindgen_realloc: (a: number, b: number, c: number, d: number) => number;
    readonly __wbindgen_exn_store: (a: number) => void;
    readonly __externref_table_alloc: () => number;
    readonly __wbindgen_externrefs: WebAssembly.Table;
    readonly __externref_table_dealloc: (a: number) => void;
    readonly __wbindgen_free: (a: number, b: number, c: number) => void;
    readonly __externref_drop_slice: (a: number, b: number) => void;
    readonly __wbindgen_start: () => void;
}

export type SyncInitInput = BufferSource | WebAssembly.Module;

/**
 * Instantiates the given `module`, which can either be bytes or
 * a precompiled `WebAssembly.Module`.
 *
 * @param {{ module: SyncInitInput }} module - Passing `SyncInitInput` directly is deprecated.
 *
 * @returns {InitOutput}
 */
export function initSync(module: { module: SyncInitInput } | SyncInitInput): InitOutput;

/**
 * If `module_or_path` is {RequestInfo} or {URL}, makes a request and
 * for everything else, calls `WebAssembly.instantiate` directly.
 *
 * @param {{ module_or_path: InitInput | Promise<InitInput> }} module_or_path - Passing `InitInput` directly is deprecated.
 *
 * @returns {Promise<InitOutput>}
 */
export default function __wbg_init (module_or_path?: { module_or_path: InitInput | Promise<InitInput> } | InitInput | Promise<InitInput>): Promise<InitOutput>;
