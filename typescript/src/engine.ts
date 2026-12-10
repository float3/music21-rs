/**
 * The music21-rs WebAssembly engine and the plain shapes it returns.
 *
 * The package under `src/generated/music21_wasm` is the `music21-rs-web`
 * crate (music21-rs's `examples/web`) built with
 * `wasm-pack build --target web` (see `scripts/build-wasm.mjs`).
 * Call {@link init} once before using any other export. The engine's raw
 * objects use the crate's own snake_case key names; the library's classes
 * present them as camelCase properties.
 */

import wasmInit, {
  analyze_chord,
  analyze_chord_with_key,
  analyze_chord_with_options,
  analyze_polyrhythm,
  derive_scales,
  harte_chord,
  harte_shorthands,
  historical_rows,
  interval_between,
  interval_from_name,
  key_from_name,
  middle_c_hz,
  note_from_name,
  pitch_class_names,
  pitch_from_frequency,
  pitch_from_midi,
  pitch_from_name,
  realize_roman,
  realize_scale,
  roman_from_chord,
  scale_types,
  tiny_notation,
  transpose_pitch,
  tuning_systems,
} from "./generated/music21_wasm/music21_wasm.js";

export interface TuningFrequencyInfo {
  id: string;
  name: string;
  frequency_hz: number;
  cents_from_equal_temperament: number;
}

export interface PitchInfo {
  name: string;
  nameWithOctave: string;
  /** `nameWithOctave` with flats written `b`: `Bb4`. */
  displayName: string;
  midi: number;
  octave: number | null;
  pitchSpace: number;
  pitchClass: number;
  alter: number;
  frequencyHz: number;
  tuningFrequencies: TuningFrequencyInfo[];
}

export interface NoteInfo {
  pitch: PitchInfo;
  fullName: string;
  quarterLength: number | null;
}

export interface IntervalInfo {
  name: string;
  specifier: string;
  semitones: number;
  genericNumber: number;
}

export interface KeyInfo {
  tonic: string;
  mode: string;
  sharps: number;
}

export interface TinyNotationElementInfo {
  offset: number;
  kind: "note" | "chord" | "rest" | "other";
  nameWithOctave: string;
  midi: number | null;
  quarterLength: number | null;
}

/** A roman numeral as the crate describes it, keys as it names them. */
export interface RomanNumeralInfo {
  [key: string]: unknown;
}

/** The crate's chord analysis, in its own snake_case. */
export interface ChordAnalysis {
  input: string;
  common_name: string;
  common_names: string[];
  pitched_common_name: string;
  pitched_common_names: string[];
  chord_symbol: string | null;
  chord_symbols: string[];
  pitch_classes: number[];
  root_pitch_name: string | null;
  bass_pitch_name: string | null;
  forte_class: string | null;
  normal_form: number[] | null;
  interval_class_vector: number[] | null;
  inversion: number | null;
  inversion_name: string | null;
  key_context: string | null;
  key_estimate: string | null;
  roman_numeral_context: RomanNumeralInfo | null;
  roman_numeral_estimate: RomanNumeralInfo | null;
  polyrhythm_input: string;
  pitches: PitchInfo[];
  abc_notation: string;
  [key: string]: unknown;
}

interface RawPitchInfo {
  name: string;
  name_with_octave: string;
  display_name: string;
  midi: number;
  octave: number | null;
  pitch_space: number;
  pitch_class: number;
  alter: number;
  frequency_hz: number;
  tuning_frequencies: TuningFrequencyInfo[];
}

interface RawNoteInfo {
  pitch: RawPitchInfo;
  full_name: string;
  quarter_length: number | null;
}

interface RawIntervalInfo {
  name: string;
  specifier: string;
  semitones: number;
  generic_number: number;
}

interface RawTinyNotationElement {
  offset: number;
  kind: string;
  name_with_octave: string;
  midi: number | null;
  quarter_length: number | null;
}

function toPitchInfo(raw: RawPitchInfo): PitchInfo {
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
    tuningFrequencies: raw.tuning_frequencies,
  };
}

let ready = false;
let loading: Promise<void> | null = null;

/** Loads the WebAssembly module; safe to call more than once. */
export function init(
  input?: Parameters<typeof wasmInit>[0],
): Promise<void> {
  if (loading === null) {
    loading = wasmInit({ module_or_path: input }).then(() => {
      ready = true;
    });
  }
  return loading;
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
  const raw = interval_from_name(name) as RawIntervalInfo;
  return {
    name: raw.name,
    specifier: raw.specifier,
    semitones: raw.semitones,
    genericNumber: raw.generic_number,
  };
}

export function intervalBetween(from: string, to: string): IntervalInfo {
  ensureReady();
  const raw = interval_between(from, to) as RawIntervalInfo;
  return {
    name: raw.name,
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

export function realizeRomanNumeral(figure: string, key: string): RomanNumeralInfo {
  ensureReady();
  return realize_roman(figure, key) as RomanNumeralInfo;
}

export function romanNumeralFromChord(
  chord: string,
  key?: string,
): RomanNumeralInfo {
  ensureReady();
  return roman_from_chord(chord, key ?? "") as RomanNumeralInfo;
}

export function scaleTypes(): unknown {
  ensureReady();
  return scale_types();
}

export function realizeScale(scaleType: string, tonic: string): unknown {
  ensureReady();
  return realize_scale(scaleType, tonic);
}

export function deriveScales(pitches: string, limit: number): unknown {
  ensureReady();
  return derive_scales(pitches, limit);
}

export function harteChord(label: string): unknown {
  ensureReady();
  return harte_chord(label);
}

export function harteShorthands(): unknown {
  ensureReady();
  return harte_shorthands();
}

export function tuningSystems(rootFrequencyHz: number): unknown {
  ensureReady();
  return tuning_systems(rootFrequencyHz);
}

export function historicalRows(): unknown {
  ensureReady();
  return historical_rows();
}

export function analyzePolyrhythm(
  components: number[],
  base: number,
  tempo: number,
  root: string,
): unknown {
  ensureReady();
  return analyze_polyrhythm(components, base, tempo, root);
}

export function pitchClassNames(): string[] {
  ensureReady();
  return pitch_class_names();
}

export function middleCHz(): number {
  ensureReady();
  return middle_c_hz();
}
