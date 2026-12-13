/**
 * The wasm engine and the plain answers it returns.
 *
 * The package in `src/generated` is the `music21-wasm` crate (see `wasm/`)
 * built with `wasm-pack build --target web` (see `scripts/build-wasm.ts`).
 * Call {@link init} once before using any other export. The engine's raw
 * objects use the crate's own snake_case key names; the library's classes
 * present them as camelCase properties. `Option` fields the engine leaves
 * empty arrive as `undefined`, never `null`.
 */

import wasmInit, {
  analyze_chord,
  analyze_chord_with_key,
  analyze_chord_with_options,
  describe_chord,
  interval_between,
  interval_from_name,
  key_from_name,
  note_from_name,
  pitch_from_frequency,
  pitch_from_midi,
  pitch_from_name,
  pitch_tunings,
  realize_roman,
  realize_scale,
  roman_from_chord,
  scale_types,
  tiny_notation,
  transpose_pitch,
} from "./generated/music21_wasm.js";

/** A pitch's frequency in one tuning system. */
export interface TuningFrequencyInfo {
  id: string;
  name: string;
  frequency_hz: number;
  cents_from_equal_temperament: number;
}

/** A pitch as the library presents it, camelCase. */
export interface PitchInfo {
  name: string;
  nameWithOctave: string;
  /** `nameWithOctave` with flats written `b`: `Bb4`. */
  displayName: string;
  midi: number;
  octave: number | undefined;
  pitchSpace: number;
  pitchClass: number;
  alter: number;
  frequencyHz: number;
}

/** A note as the library presents it. */
export interface NoteInfo {
  pitch: PitchInfo;
  fullName: string;
  quarterLength: number | undefined;
}

/** An interval as the library presents it. */
export interface IntervalInfo {
  name: string;
  niceName: string;
  directedName: string;
  specifier: string;
  semitones: number;
  genericNumber: number;
}

/** A key as the library presents it. */
export interface KeyInfo {
  tonic: string;
  mode: string;
  sharps: number;
}

/** One note, chord or rest of a tiny-notation melody. */
export interface TinyNotationElementInfo {
  offset: number;
  kind: "note" | "chord" | "rest" | "other";
  nameWithOctave: string;
  midi: number | undefined;
  quarterLength: number | undefined;
}

/** A roman numeral as the crate describes it, keys as it names them. */
export interface RomanNumeralInfo {
  figure: string;
  key_context: string;
}

/** A realized roman numeral, in the crate's own snake_case. */
export interface RomanInfo {
  figure: string;
  roman_numeral: string;
  degree: number;
  alteration: number;
  inversion: number;
  quality: string;
  key: string;
  /** The key's tonic as a key context for the chord inspector: `g`. */
  key_tonic: string;
  pitches: string[];
  frequencies_hz: number[];
  pitch_names: string[];
  common_name: string;
  pitched_common_name: string;
  functionality_score: number;
  is_neapolitan: boolean;
  is_mixture: boolean;
}

/** A chord the crate suggests resolving to. */
export interface ResolutionChordInfo {
  pitched_common_name: string;
  key_context: string;
  pitch_names: string[];
  pitch_classes: number[];
}

/** How a chord is fingered on a guitar, string by string. */
export interface GuitarStringFingeringInfo {
  string_number: number;
  string_name: string;
  open_pitch_space: number;
  open_pitch_class: number;
  fret: number | undefined;
  finger: number | undefined;
  pitch_space: number | undefined;
  pitch_class: number | undefined;
  pitch_name: string | undefined;
}

export interface GuitarFingeringInfo {
  strings: GuitarStringFingeringInfo[];
  base_fret: number;
  fret_span: number;
  covered_pitch_spaces: number[];
  omitted_pitch_spaces: number[];
  covered_pitch_classes: number[];
  omitted_pitch_classes: number[];
  covered_names: string[];
  omitted_names: string[];
}

/** What the crate calls a chord and its pitches, in its own snake_case. */
export interface ChordInfo {
  input: string;
  common_name: string;
  common_names: string[];
  pitched_common_name: string;
  chord_symbols: string[];
  pitch_classes: number[];
  root_pitch_name: string | undefined;
  bass_pitch_name: string | undefined;
  forte_class: string | undefined;
  normal_form: number[] | undefined;
  interval_class_vector: number[] | undefined;
  inversion: number | undefined;
  /** music21's words for it: `First Inversion`. */
  inversion_text: string | undefined;
  pitches: RawPitchInfo[];
}

/** A chord's description with what the engine makes of it in a key. */
export interface ChordAnalysis extends ChordInfo {
  pitched_common_names: string[];
  chord_symbol: string | undefined;
  key_context: string | undefined;
  key_estimate: string | undefined;
  roman_numeral_context: RomanNumeralInfo | undefined;
  roman_numeral_estimate: RomanNumeralInfo | undefined;
  guitar_fingering: GuitarFingeringInfo | undefined;
  polyrhythm_input: string;
  resolution_chords: ResolutionChordInfo[];
  abc_notation: string;
}

/** A scale type the crate realizes, by music21's class name. */
export interface ScaleTypeInfo {
  id: string;
  name: string;
  steps: number;
}

/** A realized scale, in the crate's own snake_case. */
export interface ScaleInfo {
  id: string;
  name: string;
  tonic: string;
  /** The tonic without its octave: `Bb`. */
  tonic_name: string;
  pitches: string[];
  frequencies_hz: number[];
  /** Semitones from the tonic up to each pitch. */
  semitones: number[];
  /** Each pitch's scale degree, the octave above the tonic as the tonic's. */
  pitch_degrees: number[];
  pitch_names: string[];
  degrees: number[];
  steps: string[];
}

/** A pitch as the engine returns it, in its own snake_case. */
export interface RawPitchInfo {
  index: number;
  name: string;
  name_with_octave: string;
  display_name: string;
  midi: number;
  octave: number | undefined;
  pitch_space: number;
  pitch_class: number;
  alter: number;
  frequency_hz: number;
  /** Only in a chord's full analysis. */
  tuning_frequencies?: TuningFrequencyInfo[];
}

interface RawNoteInfo {
  pitch: RawPitchInfo;
  full_name: string;
  quarter_length: number | undefined;
}

interface RawIntervalInfo {
  name: string;
  nice_name: string;
  directed_name: string;
  specifier: string;
  semitones: number;
  generic_number: number;
}

interface RawTinyNotationElement {
  offset: number;
  kind: string;
  name_with_octave: string;
  midi: number | undefined;
  quarter_length: number | undefined;
}

export function toPitchInfo(raw: RawPitchInfo): PitchInfo {
  return {
    name: raw.name,
    nameWithOctave: raw.name_with_octave,
    displayName: raw.display_name,
    midi: raw.midi,
    octave: raw.octave,
    pitchSpace: raw.pitch_space,
    pitchClass: raw.pitch_class,
    alter: raw.alter,
    frequencyHz: raw.frequency_hz,
  };
}

let ready = false;
let loading: Promise<void> | null = null;

/** Loads the WebAssembly module; safe to call more than once. */
export function init(
  input?: Parameters<typeof wasmInit>[0],
): Promise<void> {
  if (loading === null) {
    loading = start(input).then(
      () => {
        ready = true;
      },
      (error) => {
        // Forget the failed load, so a later call can retry it.
        loading = null;
        throw error;
      },
    );
  }
  return loading;
}

async function start(
  input?: Parameters<typeof wasmInit>[0],
): Promise<void> {
  if (input !== undefined) {
    await wasmInit({ module_or_path: input });
    return;
  }

  // Browsers fetch the .wasm next to the module; Node cannot fetch a file
  // URL, so it reads the same file instead.
  if (typeof process !== "undefined" && process.versions?.node !== undefined) {
    const { readFile } = await import("node:fs/promises");
    const bytes = await readFile(
      new URL("./generated/music21_wasm_bg.wasm", import.meta.url),
    );
    await wasmInit({ module_or_path: bytes });
    return;
  }

  await wasmInit({ module_or_path: undefined });
}

function ensureReady(): void {
  if (!ready) {
    throw new Error(
      "Music21TS is not initialized; await init() before using the library",
    );
  }
}

export function pitchFromName(name: string): PitchInfo {
  ensureReady();
  return toPitchInfo(pitch_from_name(name) as RawPitchInfo);
}

export function pitchTunings(pitchSpace: number): TuningFrequencyInfo[] {
  ensureReady();
  return pitch_tunings(pitchSpace) as TuningFrequencyInfo[];
}

export function pitchFromMidi(midi: number): PitchInfo {
  ensureReady();
  return toPitchInfo(pitch_from_midi(midi) as RawPitchInfo);
}

export function pitchFromFrequency(hertz: number): PitchInfo {
  ensureReady();
  return toPitchInfo(pitch_from_frequency(hertz) as RawPitchInfo);
}

export function transposePitch(
  name: string,
  intervalName: string,
): PitchInfo {
  ensureReady();
  return toPitchInfo(transpose_pitch(name, intervalName) as RawPitchInfo);
}

export function noteFromName(
  name: string,
  quarterLength?: number,
): NoteInfo {
  ensureReady();
  const raw = note_from_name(name, quarterLength ?? null) as RawNoteInfo;
  return {
    pitch: toPitchInfo(raw.pitch),
    fullName: raw.full_name,
    quarterLength: raw.quarter_length,
  };
}

export function intervalFromName(name: string): IntervalInfo {
  ensureReady();
  return toIntervalInfo(interval_from_name(name) as RawIntervalInfo);
}

export function intervalBetween(from: string, to: string): IntervalInfo {
  ensureReady();
  return toIntervalInfo(interval_between(from, to) as RawIntervalInfo);
}

function toIntervalInfo(raw: RawIntervalInfo): IntervalInfo {
  return {
    name: raw.name,
    niceName: raw.nice_name,
    directedName: raw.directed_name,
    specifier: raw.specifier,
    semitones: raw.semitones,
    genericNumber: raw.generic_number,
  };
}

export function keyFromName(name: string): KeyInfo {
  ensureReady();
  return key_from_name(name) as KeyInfo;
}

export function tinyNotation(source: string): TinyNotationElementInfo[] {
  ensureReady();
  return (tiny_notation(source) as RawTinyNotationElement[]).map(
    (raw) => ({
      offset: raw.offset,
      kind: raw.kind as TinyNotationElementInfo["kind"],
      nameWithOctave: raw.name_with_octave,
      midi: raw.midi,
      quarterLength: raw.quarter_length,
    }),
  );
}

export function describeChord(input: string): ChordInfo {
  ensureReady();
  return describe_chord(input) as ChordInfo;
}

export function analyzeChord(
  input: string,
  keyContext?: string,
  guitarTuning?: string,
): ChordAnalysis {
  ensureReady();
  if (guitarTuning !== undefined) {
    return analyze_chord_with_options(
      input,
      keyContext ?? "",
      guitarTuning,
    ) as ChordAnalysis;
  }
  if (keyContext !== undefined) {
    return analyze_chord_with_key(input, keyContext) as ChordAnalysis;
  }
  return analyze_chord(input) as ChordAnalysis;
}

export function realizeRomanNumeral(
  figure: string,
  key: string,
): RomanInfo {
  ensureReady();
  return realize_roman(figure, key) as RomanInfo;
}

export function romanNumeralFromChord(chord: string, key?: string): RomanInfo {
  ensureReady();
  return roman_from_chord(chord, key ?? "") as RomanInfo;
}

export function scaleTypes(): ScaleTypeInfo[] {
  ensureReady();
  return scale_types() as ScaleTypeInfo[];
}

export function realizeScale(scaleType: string, tonic: string): ScaleInfo {
  ensureReady();
  return realize_scale(scaleType, tonic) as ScaleInfo;
}
