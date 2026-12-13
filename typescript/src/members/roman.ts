/** The members of music21j's `RomanNumeral` that the engine answers. */

import { raw } from '../engine/index.js';
import { Notation } from '../figuredBass.js';
import * as interval from '../interval.js';
import { Key } from '../key.js';
import { Accidental } from '../pitch.js';
import * as roman from '../roman.js';
import { allWritten, ask, pitchFrom, type EnginePitch } from './engine.js';
import { replaceMembers } from './replace.js';

const { NumeralCase } = raw;

/** The numerals that are augmented sixths, read in minor in any key. */
const AUGMENTED_SIXTHS = ['It', 'Ger', 'Fr', 'Sw'];

/** What the engine reads off a figure in a key. */
interface NumeralReading {
    primary_figure: string;
    numeral_alone: string;
    degree: number;
    front_alteration: string;
    alteration: number;
    implied_quality: string;
    figures_written: string;
    bracketed: [alteration: number, step: number][];
    omitted: number[];
    secondary?: string;
    key_tonic: string;
    key_mode: string;
    pitches: EnginePitch[];
    root?: EnginePitch;
}

/** Reads the numeral's figure in its key, which may be a scale instead. */
function read(rn: roman.RomanNumeral): NumeralReading {
    const { tonic, mode } = rn.key;
    const scale = mode === undefined ? allWritten(rn.key.getPitches()) : undefined;
    return ask(() => raw.read_numeral(
        rn.figure,
        tonic.name,
        mode ?? 'major',
        scale,
        rn.sixthMinor as number,
        rn.seventhMinor as number,
        rn.caseMatters ? NumeralCase.Quality : NumeralCase.Ignored,
    ));
}

/** An alteration as it is written in brackets: `##`, `b`. */
function marks(alteration: number): string {
    return (alteration > 0 ? '#' : 'b').repeat(Math.abs(alteration));
}

export class RomanNumeral extends roman.RomanNumeral {
    /** Nothing: `_updatePitches`, which always follows, reads the figure. */
    override _parseFigure(): void {}

    override _updatePitches(): void {
        const reading = read(this);
        this._takeFigure(reading);
        this._takeKeys(reading);

        this.pitches = reading.pitches.map(pitchFrom);
        if (reading.root !== undefined) {
            this.root(pitchFrom(reading.root));
        }
    }

    protected _takeFigure(reading: NumeralReading): void {
        this.primaryFigure = reading.primary_figure;
        this.romanNumeralAlone = reading.numeral_alone;
        this.scaleDegree = reading.degree;
        this.impliedQuality = reading.implied_quality;
        this.omittedSteps = reading.omitted;
        this.bracketedAlterations = reading.bracketed
            .map(([alteration, step]) => [marks(alteration), step]);

        const { alteration } = reading;
        this.frontAlterationString = reading.front_alteration;
        this.frontAlterationAccidental = alteration ? new Accidental(alteration) : undefined;
        this.frontAlterationTransposeInterval = alteration
            ? interval.intervalFromGenericAndChromatic(1, alteration)
            : undefined;
        this.scaleOffset = this.frontAlterationTransposeInterval;

        const figures = reading.figures_written;
        this.figuresNotationObj = new Notation(roman.expandShortHand(figures).toString());
        const digits = /\d+/.exec(figures);
        this.numbers = digits ? parseInt(digits[0]) : undefined;
    }

    protected _takeKeys(reading: NumeralReading): void {
        const { secondary } = reading;
        const isSixth = AUGMENTED_SIXTHS.includes(reading.numeral_alone);

        // Augmented sixths are read in minor; any other figure ends that.
        if (isSixth && (secondary !== undefined || this.key.mode === 'major')) {
            this.impliedScale = new Key(reading.key_tonic, 'minor');
            this.useImpliedScale = true;
        } else if (this.impliedScale?.mode === 'minor') {
            this.impliedScale = undefined;
            this.useImpliedScale = false;
        }

        if (secondary === undefined) {
            this.secondaryRomanNumeral = undefined;
            this.secondaryRomanNumeralKey = undefined;
            return;
        }
        const { sixthMinor, seventhMinor } = this;
        this.secondaryRomanNumeral = new roman.RomanNumeral(
            secondary,
            this.key,
            { sixthMinor, seventhMinor },
        );
        const mode = isSixth ? 'minor' : reading.key_mode;
        this.secondaryRomanNumeralKey = new Key(reading.key_tonic, mode);
    }

    override get romanNumeral(): string {
        const accidental = this.frontAlterationAccidental?.modifier ?? '';
        return accidental.replaceAll('-', 'b') + this.romanNumeralAlone;
    }
}

replaceMembers(roman.RomanNumeral, RomanNumeral);
