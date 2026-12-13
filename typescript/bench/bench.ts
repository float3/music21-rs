/**
 * Times Music21TS on the cases `xtask bench` times music21 and the crate on.
 * Writes one JSON row per case: its name, the answer as Python prints it, so
 * `xtask bench` can hold it to music21's, and the nanoseconds a run takes.
 * Run by `xtask bench`, against the built library.
 */

import { Chord, init, Interval, Note, Pitch } from "../dist/index.js";

/** The chords `xtask bench` asks every chord question of. */
const CHORDS = [
  "C4 E4 G4",
  "D3 F#3 A3 C4",
  "B-2 D3 F3 A-3",
  "F#4 A4 C#5 E5",
  "C4 E-4 G-4 A4",
];

const REPEATS = 5;
const BATCH_MS = 80;

/** A case's answer is a string, or a number, or a list of either or of lists. */
type Answer = string | number | Answer[];

const overChords = (ask: (chord: Chord) => Answer) => (): Answer =>
  CHORDS.map((names) => ask(Chord.fromString(names)));

/** Named as in `xtask/src/bench.rs`, which is what pairs the two. */
const CASES: Record<string, () => Answer> = {
  "Pitch('C#4')": () => Pitch.fromName("C#4").nameWithOctave,
  "Note('C#4')": () => Note.fromName("C#4").nameWithOctave,
  "Interval('P5')": () => Interval.fromName("P5").directedName,
  "Chord('C4 E4 G4')": () => Chord.fromString("C4 E4 G4").pitches.length,
  "Chord.commonName": overChords((chord) => chord.commonName),
  "Chord.inversion()": overChords((chord) => chord.inversion ?? "None"),
  "Chord.forteClass": overChords((chord) => chord.forteClass ?? "N/A"),
  "Chord.intervalVector": overChords((chord) => chord.intervalVector ?? []),
  "Chord.orderedPitchClasses": overChords(
    (chord) => chord.orderedPitchClasses,
  ),
  "Pitch.transpose('M3')": () =>
    Pitch.fromName("C#4").transpose("M3").nameWithOctave,
  "Pitch.frequency": () =>
    Math.round(Pitch.fromName("A4").frequency * 1e6) / 1e6,
  "Interval(p1, p2)": () =>
    Interval.between(Pitch.fromName("C4"), Pitch.fromName("A-5")).directedName,
};

/** An answer as Python's `str()` writes it. */
function pythonText(answer: Answer, floats: boolean): string {
  if (typeof answer === "string") {
    return answer;
  }
  if (typeof answer === "number") {
    return floats && Number.isInteger(answer) ? `${answer}.0` : `${answer}`;
  }
  const items = answer.map((item) =>
    typeof item === "string" ? `'${item}'` : pythonText(item, floats),
  );
  return `[${items.join(", ")}]`;
}

/** The best of several batches, each long enough to time well. */
function nanoseconds(run: () => Answer): number {
  const time = (batch: number): number => {
    const start = performance.now();
    for (let i = 0; i < batch; i += 1) {
      run();
    }
    return performance.now() - start;
  };

  let batch = 1;
  for (let spent = time(batch); spent < BATCH_MS; spent = time(batch)) {
    batch = Math.max(batch * 2, Math.floor((batch * BATCH_MS) / Math.max(spent, 0.01)));
  }

  let best = Infinity;
  for (let i = 0; i < REPEATS; i += 1) {
    best = Math.min(best, time(batch) / batch);
  }
  return best * 1e6;
}

await init();

const rows = Object.entries(CASES).map(([name, run]) => ({
  case: name,
  answer: pythonText(run(), name === "Pitch.frequency"),
  ns: nanoseconds(run),
}));
console.log(JSON.stringify(rows));
