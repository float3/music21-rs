/**!
 * **music21j**: JavaScript reimplementation of Core music21 features.
 *
 * See https://www.trecento.com/music21docs/ for more details.
 *
 * Copyright (c) 2013-2026, Michael Scott Asato Cuthbert
 * Released under a BSD-3-clause license
 *
 */
/**
 *
 * Based on music21, Copyright (c) 2006-2026, Michael Scott Asato Cuthbert
 * The plan is to implement all core music21 features as Javascript and to expose
 * more sophisticated features via server-side connections to remote servers running the
 * python music21 (music21p).
 *
 * Requires a browser updated in the last 30 months (Baseline), naturally w/ SVG and Canvas.
 * Any recent version of Firefox, Safari, Edge, Chrome, etc. will do.
 *
 * All interfaces are beta and may change radically from day to day and release to release.
 * Do not use this in production code yet unless you are willing to pin to a release or change.
 *
 * Cuthbert acknowledges VexFlow and MIDI.js in particular for their great efforts without which
 * this library would not be possible.
 *
 */

import './engine/ready.js';

import * as MIDI from 'midicube';  // to be removed when export * from is okay.
import * as Vex from 'vexflow';

// order below doesn't matter, but good to give a sense
// of what will be needed by almost everyone, and then
// alphabetical.

import * as exceptions21 from './exceptions21.js';
import * as prebase from './prebase.js';
import * as base from './base.js';
import * as common from './common.js';

import * as articulations from './articulations.js';
import * as audioRecording from './audioRecording.js';
import * as audioSearch from './audioSearch.js';
import * as bar from './bar.js';
import * as beam from './beam.js';
import * as chord from './chord.js';
import * as chordTables from './chordTables.js';
import * as clef from './clef.js';
import * as converter from './converter.js';
import defaults from './defaults.js';
import * as derivation from './derivation.js';
import * as duration from './duration.js';
import * as dynamics from './dynamics.js';
import * as editorial from './editorial.js';
import * as expressions from './expressions.js';
import * as figuredBass from './figuredBass.js';
import * as fromPython from './fromPython.js';
import * as harmony from './harmony.js';
import * as instrument from './instrument.js';
import * as interval from './interval.js';
import * as key from './key.js';
import * as keyboard from './keyboard.js';
import * as layout from './layout.js';
import * as metadata from './metadata.js';
import * as meter from './meter.js';
import * as miditools from './miditools.js';
import * as musicxml from './musicxml.js';
import * as note from './note.js';
import * as parseLoader from './parseLoader.js';
import * as pitch from './pitch.js';
import * as renderOptions from './renderOptions.js';
import * as roman from './roman.js';
import * as scale from './scale.js';
import * as sites from './sites.js';
import * as stream from './stream.js';
import * as style from './style.js';
import * as svgs from './svgs.js';
import * as tempo from './tempo.js';
import * as tie from './tie.js';
import * as tinyNotation from './tinyNotation.js';
import * as vfShims from './vfShims.js';
import * as vfShow from './vfShow.js';
import * as voiceLeading from './voiceLeading.js';
import * as webmidi from './webmidi.js';

import { debug } from './debug.js';

export const VERSION = '0.24.0';

export {
    MIDI,
    Vex,

    exceptions21,
    base,
    prebase,
    common,

    debug,

    articulations,
    audioRecording,
    audioSearch,
    bar,
    beam,
    chord,
    chordTables,
    clef,
    converter,
    defaults,
    derivation,
    duration,
    dynamics,
    editorial,
    expressions,
    figuredBass,
    fromPython,
    harmony,
    instrument,
    interval,
    key,
    keyboard,
    layout,
    metadata,
    meter,
    miditools,
    musicxml,
    note,
    parseLoader,
    pitch,
    renderOptions,
    roman,
    scale,
    sites,
    stream,
    style,
    svgs,
    tempo,
    tie,
    tinyNotation,
    vfShims,
    vfShow,
    voiceLeading,
    webmidi,
};

parseLoader.runConfiguration();
