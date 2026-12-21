"""The `music21_rs` wheel, checked against music21's own answers.

These are not a second copy of the doctest suite — `python-parity` runs
music21's docstrings verbatim and is the real measure. What is here is the
shape of the package as an importable thing: that every name is exported,
that the classes carry music21's reprs and module strings, and that the
handful of behaviours a caller reaches for first are right.
"""

import collections
import gc
import os
import pickle
import copy
import random
import math
import importlib.util
import pathlib
import re
import subprocess
import sys
import weakref

import pytest

import music21_rs as m


def test_every_public_name_is_exported():
    exported = set(m.__all__)
    assert "music21_rs" not in exported, "the extension submodule is not part of the API"
    for name in ("Pitch", "Interval", "Chord", "Note", "Key", "ToneRow", "Duration"):
        assert name in exported
    for name in exported:
        assert hasattr(m, name)
    assert not [name for name in exported if name.startswith("_")]
    # Private helpers stay reachable: pickles written by these classes name
    # `_thawed`.
    assert hasattr(m, "_thawed")


@pytest.mark.parametrize(
    ("cls", "module"),
    [
        (m.Pitch, "music21.pitch"),
        (m.Accidental, "music21.pitch"),
        (m.Interval, "music21.interval"),
        (m.Chord, "music21.chord"),
        (m.Note, "music21.note"),
        (m.Duration, "music21.duration"),
        (m.Key, "music21.key"),
        (m.Volume, "music21.volume"),
    ],
)
def test_classes_report_music21s_module(cls, module):
    # The module strings are what let python-parity swap these classes into
    # music21 and run its docstrings unchanged.
    assert cls.__module__ == module


def test_pitch_reads_a_name_and_transposes():
    assert repr(m.Pitch("C4")) == "<music21.pitch.Pitch C4>"
    assert m.Pitch("C4").transpose("M3").nameWithOctave == "E4"
    # An octave digit may sit anywhere after the name, as music21 reads it.
    assert m.Pitch("e4-").nameWithOctave == "E-4"
    assert m.Pitch(midi=61).nameWithOctave == "C#4"


def test_pitch_ordering_and_equality():
    assert m.Pitch("C4") == m.Pitch("C4")
    assert m.Pitch("D#4") != m.Pitch("E-4"), "enharmonics are not equal"
    assert m.Pitch("C4") < m.Pitch("D4")
    # music21's `__le__` is `<` or `==`, so two pitches of the same height
    # that are spelled differently are neither.
    assert not m.Pitch("E-4") <= m.Pitch("D#4")
    assert m.Pitch("D#4") <= m.Pitch("D#4")


def test_chord_analysis():
    chord = m.Chord("C4 E4 G4")
    assert repr(chord) == "<music21.chord.Chord C4 E4 G4>"
    assert chord.commonName == "major triad"
    assert chord.isMajorTriad()
    assert chord.inversion() == 0
    assert chord.root().nameWithOctave == "C4"
    assert chord.bass().nameWithOctave == "C4"
    assert [p.nameWithOctave for p in chord.transpose("M3").pitches] == [
        "E4",
        "G#4",
        "B4",
    ]


def test_a_chord_hands_out_one_object_per_note():
    chord = m.Chord("C4 E4 G4")
    assert chord[1] is chord.notes[1]
    assert chord.pitches[0] is chord[0].pitch
    # And so an edit through either reaches the chord.
    chord[0].octave = 3
    assert repr(chord) == "<music21.chord.Chord C3 E4 G4>"
    chord.pitches[1].getEnharmonic(inPlace=True)
    assert repr(chord) == "<music21.chord.Chord C3 F-4 G4>"


def test_note_keywords_build_the_pitch_and_the_duration():
    note = m.Note(step="C", accidental="sharp", octave=2, type="eighth", dots=2)
    assert note.nameWithOctave == "C#2"
    assert note.duration.quarterLength == 0.875
    assert m.Note("C4", type="half") != m.Note("C4", type="quarter")


def test_a_note_keeps_one_duration_object():
    note = m.Note("C4")
    duration = note.duration
    duration.type = "half"
    assert note.duration is duration
    assert note.quarterLength == 2.0


@pytest.mark.parametrize("copier", [copy.deepcopy, copy.copy])
def test_a_copied_note_keeps_its_volume(copier):
    # music21's `splitAtQuarterLength` makes the second piece by deep copy.
    note = m.Note("C4")
    note.volume.velocity = 64
    copied = copier(note)
    assert copied.hasVolumeInformation()
    assert copied.volume.velocity == 64
    assert copied.volume is not note.volume
    assert copied.volume.client is copied
    assert not copier(m.Note("C4")).hasVolumeInformation()


def test_a_grace_note_is_in_no_tuplet():
    note = m.Note("C4")
    note.duration.quarterLength = 1 / 3
    assert len(note.duration.tuplets) == 1
    assert note.duration.getGraceDuration().tuplets == ()
    assert note.duration.getGraceDuration(appoggiatura=True).tuplets == ()
    grace = note.getGrace()
    assert grace.duration.tuplets == ()
    assert grace.duration.type == "eighth"
    assert len(note.duration.tuplets) == 1
    note.getGrace(inPlace=True)
    assert note.duration.tuplets == ()


def test_an_appoggiatura_makes_time():
    duration = m.Duration(1.0).getGraceDuration(appoggiatura=True)
    assert type(duration).__name__ == "AppoggiaturaDuration"
    assert duration.slash is False
    assert duration.makeTime is True


def test_a_grace_note_read_from_a_file_keeps_its_grace_duration():
    score = m.from_humdrum("**kern\n*M2/4\n=1\n8cq\n4d\n4e\n=2\n*-\n")
    grace = score.recurse().notes[0]
    assert type(grace.duration).__name__ == "GraceDuration"
    assert grace.duration.isGrace
    assert grace.duration.type == "eighth"
    assert grace.duration.quarterLength == 0.0
    assert grace.duration.slash is True


def test_a_length_no_single_value_comes_to_is_a_value_in_a_tuplet():
    duration = m.Duration(5 / 6)
    assert duration.type == "quarter"
    (tuplet,) = duration.tuplets
    assert (tuplet.numberNotesActual, tuplet.numberNotesNormal) == (6, 5)


def test_interval_arithmetic():
    interval = m.Interval("P5")
    assert interval.directedName == "P5"
    assert interval.semitones == 7
    assert interval.complement.directedName == "P4"
    assert m.Interval(noteStart=m.Note("C4"), noteEnd=m.Note("E4")).name == "M3"


def test_key_and_signature():
    key = m.Key("f#")
    assert key.sharps == 3
    assert key.mode == "minor"
    assert key.tonic.name == "F#"
    assert [p.name for p in m.KeySignature(2).alteredPitches] == ["F#", "C#"]


def test_a_key_follows_its_tonic_edited_in_place():
    """music21's tonic is a plain attribute: an edit to it moves what the
    key reads off the tonic, while what it reads off its sharps stays."""
    key = m.Key("C")
    key.tonic.name = "B"
    assert str(key) == "B major"
    assert repr(key) == "<music21.key.Key of B major>"
    assert key.name == "B major"
    assert [p.nameWithOctave for p in key.pitches] == [
        "B4", "C#5", "D#5", "E5", "F#5", "G#5", "A#5", "B5",
    ]
    assert key.pitchFromDegree(3).nameWithOctave == "D#5"
    assert key.tonicPitchNameWithCase == "B"
    assert repr(key.getRelativeMinor()) == "<music21.scale.MinorScale G# minor>"
    assert repr(key.parallel) == "<music21.key.Key of b minor>"

    assert key.sharps == 0
    assert repr(key.relative) == "<music21.key.Key of a minor>"
    assert repr(key.asKey()) == "<music21.key.Key of C major>"
    assert repr(key.getScale()) == "<music21.scale.MajorScale C major>"
    assert repr(key.transpose(2)) == "<music21.key.Key of D major>"
    assert key.alteredPitches == []
    assert key != m.Key("B")


def test_a_key_follows_an_accidental_put_on_its_tonic():
    key = m.Key("C")
    key.tonic.accidental = m.Accidental("sharp")
    assert str(key) == "C# major"
    assert key.sharps == 0


def test_a_key_keeps_the_pitch_it_was_given():
    tonic = m.Pitch("E")
    key = m.Key(tonic)
    assert key.tonic is tonic
    tonic.name = "F"
    assert str(key) == "F major"
    assert key.sharps == 4

    note = m.Note("E")
    assert m.Key(note).tonic is note.pitch


def test_a_tonic_set_on_a_key_leaves_its_signature():
    key = m.Key("C")
    old = key.tonic
    key.tonic = m.Pitch("D")
    assert str(key) == "D major"
    assert key.sharps == 0
    assert repr(key.relative) == "<music21.key.Key of a minor>"
    assert repr(key.parallel) == "<music21.key.Key of d minor>"

    # The pitch handed over before is no longer the key's.
    old.name = "E"
    assert str(key) == "D major"

    line = m.Stream()
    line.insert(0.0, key)
    line.insert(0.0, m.Note("C4"))
    written = m.to_musicxml(line, make_notation=True)
    assert re.findall(r"<fifths>(-?\d+)</fifths>", written) == ["0"]


def test_a_mode_set_on_a_key_leaves_its_signature():
    """music21's mode setter rebuilds the key's scale and type, and leaves
    the sharps it was made with."""
    key = m.Key("B")
    key.mode = "Minor"
    assert str(key) == "b minor"
    assert key.mode == "minor"
    assert key.sharps == 5
    assert key.type == "minor"
    assert key.name == "B minor"
    assert [p.name for p in key.pitches] == ["B", "C#", "D", "E", "F#", "G", "A", "B"]
    assert key.tonicPitchNameWithCase == "b"
    assert repr(key.relative) == "<music21.key.Key of B major>"
    assert repr(key.parallel) == "<music21.key.Key of B major>"
    assert key != m.Key("b")
    assert key != m.Key("B")
    assert copy.deepcopy(key).type == "minor"


def test_a_key_state_holds_what_music21s_holds():
    """music21's `__getstate__` holds a key's tonic, sharps and mode, and
    a state from before `mode` was a property holds `mode`."""
    state = m.Key("e").__getstate__()
    assert state["_mode"] == "minor"
    assert state["_sharps"] == 1
    state["mode"] = state.pop("_mode")
    key = m.Key.__new__(m.Key)
    key.__setstate__(state)
    assert key.mode == "minor"
    assert str(key) == "e minor"
    assert key.sharps == 1


def test_a_numeral_and_a_score_read_a_key_edited_in_place():
    key = m.Key("C")
    key.tonic.name = "B"
    numeral = m.RomanNumeral("V", key)
    assert [p.nameWithOctave for p in numeral.pitches] == ["F#5", "A#5", "C#6"]

    line = m.Stream()
    line.insert(0.0, key)
    line.insert(0.0, m.Note("C4"))
    written = m.to_musicxml(line, make_notation=True)
    assert re.findall(r"<fifths>(-?\d+)</fifths>", written) == ["0"]


def test_a_key_edited_in_place_answers_as_music21s_once_installed():
    pytest.importorskip("music21.stream")
    code = """
import re
import music21_rs as m
m.install_into_music21()
from music21 import key, roman, stream, note
from music21.musicxml.m21ToXml import GeneralObjectExporter
k = key.Key('C')
k.tonic.name = 'B'
print(k, k.sharps, k.relative, k.parallel)
print([p.nameWithOctave for p in roman.RomanNumeral('V', k).pitches])
written = GeneralObjectExporter(stream.Stream([k, note.Note()])).parse().decode()
print(re.findall(r'<fifths>(-?[0-9]+)</fifths>', written))
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "B major 0 a minor b minor",
        "['F#5', 'A#5', 'C#6']",
        "['0']",
    ]


def test_tone_row_operations():
    row = m.pcToToneRow([0, 2, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11])
    assert row.pitchClasses() == [0, 2, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    assert row.isTwelveToneRow()
    assert row.zeroCenteredTransformation("I", 0).pitchClasses()[:3] == [0, 10, 11]
    webern = m.getHistoricalRowByName("RowWebernOp29")
    assert webern.pitchClasses() == [3, 11, 2, 1, 5, 4, 7, 6, 10, 9, 0, 8]
    assert webern.composer == "Webern"


def test_errors_are_music21s_exception_classes():
    with pytest.raises(m.PitchException):
        m.Pitch("Q")
    # music21 reads an octave written before the name as a bad argument
    # rather than as a musical failure, and raises Python's own ValueError.
    with pytest.raises(ValueError):
        m.Pitch("4c")
    with pytest.raises(m.NotRestException):
        m.Note("C4").notehead = "junk"


def test_duration_module_functions():
    assert m.nextLargerType("quarter") == "half"
    assert m.nextSmallerType("quarter") == "eighth"
    with pytest.raises(m.DurationException):
        m.nextLargerType("duplex-maxima")
    assert m.quarterLengthToClosestType(1.5) == ("quarter", False)
    assert m.convertQuarterLengthToType(2.0) == "half"
    assert m.dottedMatch(1.5) == (1, "quarter")
    assert m.dottedMatch(0.4) == (False, False)
    tuplet, component = m.quarterLengthToNonPowerOf2Tuplet(0.4)
    assert (tuplet.numberNotesActual, tuplet.numberNotesNormal) == (5, 4)
    assert component.type == "eighth"
    assert [(t.numberNotesActual, t.numberNotesNormal) for t in m.quarterLengthToTuplet(1 / 3)] == [(3, 2), (3, 1)]
    components, tuplet = m.quarterConversion(5.0)
    assert [c.type for c in components] == ["whole", "quarter"] and tuplet is None
    assert m.convertTypeToQuarterLength("quarter", 1) == 1.5
    assert m.convertTypeToQuarterLength("eighth", 0, [m.Tuplet(3, 2)]) == m.Duration(1 / 3).quarterLength
    assert m.convertTypeToNumber("eighth") == 8.0


def test_a_complex_type_has_no_number():
    with pytest.raises(m.DurationException, match="Could not determine durationNumber from complex"):
        m.convertTypeToNumber("complex")


def test_duration_infers_a_tuplet_no_tie_reaches():
    from fractions import Fraction

    assigned = m.Duration()
    assigned.quarterLength = Fraction(5, 6)
    for duration in (assigned, m.Duration(5 / 6)):
        assert duration.type == "quarter"
        (tuplet,) = duration.tuplets
        assert (tuplet.numberNotesActual, tuplet.numberNotesNormal) == (6, 5)
        assert tuplet.durationNormal.type == "32nd"
        assert duration.quarterLength == Fraction(5, 6)
    (triplet,) = m.Duration(1 / 3).tuplets
    assert (triplet.numberNotesActual, triplet.numberNotesNormal) == (3, 2)
    assert m.Duration(1.25).tuplets == ()
    assert m.Duration(5 / 6).fullName == "Quarter Tuplet of 6/5ths (5/6 QL)"
    assert m.Duration(21 / 5).fullName == "Breve Tuplet of 40/21st (4 1/5 QL)"
    assert m.Tuplet(3, 1).fullName == "Tuplet of 3/1st"


def test_sieve_module_functions():
    import itertools

    assert list(itertools.islice(m.eratosthenes(), 6)) == [2, 3, 5, 7, 11, 13]
    assert list(itertools.islice(m.eratosthenes(20), 3)) == [23, 29, 31]
    assert m.rabinMiller(7919) and not m.rabinMiller(561)
    assert m.discreteBinaryPad([3, 4, 6]) == [1, 1, 0, 1]
    assert m.unitNormRange([0, 3, 4]) == [0.0, 0.75, 1.0]
    assert m.unitNormEqual(3) == [0.0, 0.5, 1.0]
    assert m.unitNormStep(0.25) == [0.0, 0.25, 0.5, 0.75, 1.0]


def test_sieve_compression():
    sieve = m.Sieve("(5|2)&4&8")
    assert sieve.segment("cmp", segmentFormat="wid") == [8] * 12
    assert sieve.represent("cmp") == "8@0" and sieve.period() == 40
    sieve.compress()
    assert str(sieve) == "8@0" and sieve.period() == 8
    sieve.expand()
    assert str(sieve) == "{5@0|2@0}&4@0&8@0"
    assert m.Sieve("3@0^4@0").represent("cmp") == "6@3|12@4|12@6|12@8"
    with pytest.raises(m.SieveException):
        m.Sieve("-3@0&5").segment("cmp")


def test_harmony_module_functions():
    assert m.getAbbreviationListGivenChordType("dominant-seventh") == ["7", "dom7"]
    assert m.getCurrentAbbreviationFor("major") == ""
    assert m.getNotationStringGivenChordType("minor-seventh") == "1,-3,5,-7"
    with pytest.raises(KeyError):
        m.getCurrentAbbreviationFor("nonsense")


def test_a_grace_duration_is_never_inferred():
    """music21's `getGraceDuration` builds a fresh `GraceDuration`, which
    says its written value was not inferred, however the length it came
    from was given."""
    assert m.Duration(1.0).getGraceDuration().expressionIsInferred is False
    assert m.Duration(type="eighth").getGraceDuration().expressionIsInferred is False


def test_a_rest_read_keeps_where_it_is_shown():
    """A rest MusicXML shows at a pitch keeps the steps it is moved from the
    middle line: music21's `stepShift`."""
    xml = (
        '<score-partwise version="3.1"><part-list><score-part id="P1">'
        "<part-name>x</part-name></score-part></part-list><part id=\"P1\">"
        "<measure number=\"1\"><attributes><divisions>1</divisions>"
        "<time><beats>1</beats><beat-type>4</beat-type></time>"
        "<clef><sign>G</sign><line>2</line></clef></attributes>"
        "<note><rest><display-step>E</display-step><display-octave>4</display-octave>"
        "</rest><duration>1</duration><type>quarter</type></note></measure></part>"
        "</score-partwise>"
    )
    rests = [r for r in m.from_musicxml(xml).recurse().notesAndRests]
    assert [r.stepShift for r in rests] == [-4]


def test_chord_keeps_the_beams_it_is_given():
    """`Chord(notes, beams=b)` holds `b`, as music21's `NotRest` keeps the
    beams it is built with; music21's Humdrum reader beams its chords so."""
    b = m.Beams()
    b.append("start")
    made = m.Chord(["C4", "E4"], beams=b)
    assert made.beams is b
    assert [beam.type for beam in made.beams.beamsList] == ["start"]


def test_chord_module_functions():
    assert [p.name for p in m.fromForteClass("3-11").pitches] == ["C", "E-", "G"]
    assert [p.name for p in m.fromForteClass([3, 11]).pitches] == ["C", "E-", "G"]
    assert m.fromForteClass("4-z15").forteClass == "4-15A"
    assert m.fromIntervalVector([1, 1, 1, 1, 1, 1]).forteClass == "4-15A"
    assert m.fromIntervalVector([1, 1, 1, 1, 1, 1], True).forteClass == "4-29A"
    assert m.fromIntervalVector([0, 0, 0, 0, 0, 0]).forteClass == "1-1"
    assert m.fromIntervalVector([9, 9, 9, 9, 9, 9]) is None


def test_roman_module_functions():
    assert m.expandShortHand("65") == ["6", "5"]
    assert m.romanInversionName(m.Chord("E4 G4 C5")) == "6"
    assert m.romanInversionName(m.Chord("E G C")) == ""
    assert m.correctSuffixForChordQuality(m.Chord("B D F"), "6") == "o6"
    chord = m.Chord("G3 B3 D4")
    assert m.identifyAsTonicOrDominant(chord, m.Key("C")) == "V"
    assert chord.root().name == "G"
    assert m.identifyAsTonicOrDominant(m.Chord("G B D"), m.Key("C")) == "V64"
    assert m.identifyAsTonicOrDominant(["F", "A", "C"], m.Key("C")) == "I"
    assert m.identifyAsTonicOrDominant(["D", "F#", "A"], m.Key("C")) == "V43"
    assert m.identifyAsTonicOrDominant(["D", "F#", "A", "C"], m.Key("E")) == "V"
    assert m.identifyAsTonicOrDominant(["E", "F"], m.Key("C")) is False
    assert m.romanNumeralFromChord(m.Chord("G3 B3 D4 F4"), m.Key("C")).figure == "V7"
    assert m.romanNumeralFromChord(m.Chord("G B D F"), m.Key("C")).figure == "V43"
    assert m.romanNumeralFromChord(m.Chord("C4 E-4 G-4"), m.Key("C")).figure == "io5b3"
    assert m.romanNumeralFromChord(m.Chord("A-3 C4 E-4 F#4"), m.Key("c")).figure == "Ger65"
    assert m.romanNumeralFromChord(m.Chord("D F A")).figure == "i"
    assert m.romanNumeralFromChord(m.Chord("D F# A"), "G").figure == "V"
    tuples = m.figureTuples(m.Chord("B3 D4 F4 A4"), m.Key("C"))
    assert [t[:3] for t in tuples] == [(1, 0.0, ""), (3, 0.0, ""), (5, 0.0, ""), (7, 0.0, "")]
    assert tuples[0][3].name == "B"
    assert m.FigureTuple.fromPitchAndReference(
        m.Pitch("G#4"), m.Key("a"), m.Pitch("E4")
    ) == (3, 1.0, "#")
    assert m.correctRNAlterationForMinor((7, 0.0, ""), m.Key("a")) == (7, 0.0, "b")
    assert m.correctRNAlterationForMinor((7, 1.0, "#"), m.Key("a")) == (7, 0.0, "")


def _numeral_overrides(roman, copy_it):
    """What a numeral reports after its parsed fields are overwritten and
    its figure is set again, a key is set, or it is copied."""
    found = []
    rn = roman.RomanNumeral("V/V", "C")
    rn.secondaryRomanNumeral = None
    rn.figure = "V/V"
    found.append(repr(rn.secondaryRomanNumeral))
    rn = roman.RomanNumeral("bVI", "C")
    rn.frontAlterationAccidental = None
    rn.figure = "bVI"
    found.append(rn.frontAlterationAccidental.name)
    rn = roman.RomanNumeral("bVI", "C")
    rn.scaleDegree = 2
    rn.romanNumeralAlone = "x"
    rn.impliedQuality = "minor"
    rn.omittedSteps = [3]
    rn.figure = "V"
    found.append((rn.scaleDegree, rn.romanNumeralAlone, rn.impliedQuality, rn.omittedSteps))
    found.append(rn.frontAlterationString)
    # A figure with no slash clears an overwritten secondary too.
    rn = roman.RomanNumeral("V/V", "C")
    rn.secondaryRomanNumeral = roman.RomanNumeral("IV", "C")
    rn.secondaryRomanNumeralKey = roman.RomanNumeral("I", "F").key
    rn.figure = "V"
    found.append((repr(rn.secondaryRomanNumeral), repr(rn.secondaryRomanNumeralKey)))
    # A key is not a figure: what was written stays.
    rn = roman.RomanNumeral("bVI", "C")
    rn.scaleDegree = 2
    rn.key = "G"
    found.append(rn.scaleDegree)
    # Nor is a copy.
    rn = roman.RomanNumeral("V/V", "C")
    rn.scaleDegree = 2
    rn.secondaryRomanNumeral = None
    rn.frontAlterationAccidental = None
    copied = copy_it(rn)
    found.append((copied.scaleDegree, copied.secondaryRomanNumeral))
    return found


def test_setting_a_figure_reparses_what_was_overwritten():
    """music21's figure setter runs its parsing steps again, so a field a
    caller overwrote is read off the new figure; its key setter and a copy
    keep what was written."""
    expected = [
        "<music21.roman.RomanNumeral V in C major>",
        "flat",
        (5, "V", "major", []),
        "",
        ("None", "None"),
        2,
        (2, None),
    ]
    assert _numeral_overrides(m, copy.deepcopy) == expected
    assert _numeral_overrides(m, copy.copy) == expected
    roman = pytest.importorskip("music21.roman")
    assert _numeral_overrides(roman, copy.deepcopy) == expected


def _refigured(roman):
    """What a numeral given one figure and then another reports, beside a
    numeral made with the second figure."""
    found = []

    def report(rn):
        return (
            [p.nameWithOctave for p in rn.pitches],
            rn.root().name,
            repr(rn.secondaryRomanNumeral),
            repr(rn.secondaryRomanNumeralKey),
            rn.useImpliedScale,
            repr(rn.impliedScale),
        )

    for old, new in [
        ("V/V", "V"),
        ("V7/IV", "V7/ii"),
        ("Ger65/V", "V"),
        ("Ger65", "III"),
        ("It6", "iii"),
        ("Fr43", "bVI"),
        ("V", "Ger65"),
    ]:
        for key in ("C", None):
            rn = roman.RomanNumeral(old, key)
            rn.figure = new
            found.append((report(rn), report(roman.RomanNumeral(new, key))))
    return found


def test_setting_a_figure_starts_the_numeral_afresh():
    """music21's figure setter clears the secondary numeral and key, the
    implied scale an augmented sixth chose and a root found before, so a
    numeral given a new figure is the numeral made with it."""
    for refigured, fresh in _refigured(m):
        assert refigured == fresh
    roman = pytest.importorskip("music21.roman")
    for refigured, fresh in _refigured(roman):
        assert refigured == fresh


def _implied_scales(roman):
    """Whether a numeral reads in an implied scale, and which, as an
    augmented sixth in a major key leaves it and as setting the key or
    `_setImpliedScaleFromKey` puts it back."""
    found = []

    def report(rn):
        found.append((rn.useImpliedScale, repr(rn.impliedScale)))

    for figure, key in [("Ger65", None), ("Ger65", "C"), ("Ger65/V", "C"), ("It6", "d"), ("V", "C")]:
        report(roman.RomanNumeral(figure, key))
    rn = roman.RomanNumeral("Ger65")
    rn._setImpliedScaleFromKey()
    report(rn)
    rn = roman.RomanNumeral("Ger65", "C")
    rn.key = roman.RomanNumeral("I", "D").key
    report(rn)
    rn.figure = "Fr43"
    report(rn)
    return found


def test_an_augmented_sixth_in_major_implies_the_minor_key():
    """music21 reads an augmented sixth in a major key in the minor key on
    its tonic and keeps that as the implied scale until the key is set
    again; `_setImpliedScaleFromKey` is music21's way back."""
    expected = [
        (True, "<music21.key.Key of c minor>"),
        (True, "<music21.key.Key of c minor>"),
        (True, "<music21.key.Key of g minor>"),
        (False, "None"),
        (False, "None"),
        (True, "<music21.scale.MajorScale C major>"),
        (False, "None"),
        (True, "<music21.key.Key of d minor>"),
    ]
    assert _implied_scales(m) == expected
    roman = pytest.importorskip("music21.roman")
    assert _implied_scales(roman) == expected


def _augmented_sixth_secondary_keys(roman):
    """The key an augmented sixth over a secondary numeral is read in, as
    the numeral is made, after `_setImpliedScaleFromKey`, and as the parse
    steps leave it."""
    found = []
    for figure, key in [
        ("Ger65/V", None),
        ("Ger65/V", "C"),
        ("Ger65/V", "c"),
        ("It6/V", "C"),
        ("Fr43/V", "C"),
        ("Ger65/IV", "C"),
        ("Ger65/bVI", "C"),
        ("It6/iv", "C"),
        ("Fr43/vi", "a"),
        ("V/V", "C"),
    ]:
        found.append(repr(roman.RomanNumeral(figure, key).secondaryRomanNumeralKey))
    rn = roman.RomanNumeral("Ger65/V", "C")
    rn._setImpliedScaleFromKey()
    found.append(repr(rn.secondaryRomanNumeralKey))
    rn = roman.RomanNumeral("Ger65/V", "C")
    unused_rest, scale = rn._correctForSecondaryRomanNumeral(rn.key, "Ger65/V")
    found.append(repr(rn.secondaryRomanNumeralKey))
    rn._parseRNAloneAmidstAug6("Ger65", scale)
    found.append(repr(rn.secondaryRomanNumeralKey))
    return found


def test_an_augmented_sixth_makes_its_secondary_key_minor():
    """music21 reads an augmented sixth over a secondary numeral in the
    minor key on the secondary's root, so `Ger65/V` in C is in g minor."""
    expected = [
        "<music21.key.Key of g minor>",
        "<music21.key.Key of g minor>",
        "<music21.key.Key of g minor>",
        "<music21.key.Key of g minor>",
        "<music21.key.Key of g minor>",
        "<music21.key.Key of f minor>",
        "<music21.key.Key of a- minor>",
        "<music21.key.Key of f minor>",
        "<music21.key.Key of f# minor>",
        "<music21.key.Key of G major>",
        "<music21.key.Key of g minor>",
        "<music21.key.Key of G major>",
        "<music21.key.Key of g minor>",
    ]
    assert _augmented_sixth_secondary_keys(m) == expected
    roman = pytest.importorskip("music21.roman")
    assert _augmented_sixth_secondary_keys(roman) == expected


class _Placed:
    """A note or chord at an offset, as a stream would hold it."""

    def __init__(self, element, offset):
        self.element = element
        self.offset = offset

    def __getattr__(self, name):
        return getattr(self.element, name)

    @property
    def pitches(self):
        return self.element.pitches

    @pitches.setter
    def pitches(self, value):
        self.element.pitches = value


class _Stream:
    """The little of a music21 stream the meter and scale helpers read."""

    def __init__(self, elements):
        self.elements = []
        offset = 0.0
        for element in elements:
            self.elements.append(_Placed(element, offset))
            offset += float(element.duration.quarterLength)

    def __iter__(self):
        return iter(self.elements)

    def __len__(self):
        return len(self.elements)

    @property
    def notes(self):
        return [e for e in self.elements if not e.isRest]

    @property
    def notesAndRests(self):
        return list(self.elements)

    def flatten(self):
        return self

    def recurse(self):
        return self


def test_meter_functions_over_a_stream():
    notes = [m.Note("C4", quarterLength=1.0), m.Note("D4", quarterLength=1.0), m.Note("E4", quarterLength=1.0), m.Note("F4", quarterLength=1.0)]
    assert m.TimeSignature("4/4").averageBeatStrength(_Stream(notes)) == 0.5
    assert m.TimeSignature("3/4").averageBeatStrength(_Stream(notes)) == 0.75
    assert m.TimeSignature("4/4").averageBeatStrength(_Stream([])) == 0.0
    assert m.bestTimeSignature(_Stream(notes)).ratioString == "4/4"
    waltz = [m.Note("C4", quarterLength=1.5), m.Note("D4", quarterLength=0.5), m.Note("E4", quarterLength=1.0)]
    assert m.bestTimeSignature(_Stream(waltz)).ratioString == "6/8"
    eighths = [m.Note("C4", quarterLength=0.5) for _ in range(6)]
    assert m.bestTimeSignature(_Stream(eighths)).ratioString == "3/4"


def test_a_scale_tunes_a_stream():
    # An equal-tempered scale carries an enharmonic of every spelling it is
    # handed, so tuning keeps the names and moves nothing, as music21's does.
    notes = [m.Note(name) for name in ["G-4", "D-4", "E4", "B-3", "C5"]]
    chord = m.Chord(["G-4", "D-5", "A4"])
    m.MajorScale("D").tune(_Stream(notes + [chord]))
    assert [n.pitch.nameWithOctave for n in notes] == ["G-4", "D-4", "E4", "B-3", "C5"]
    assert [p.nameWithOctave for p in chord.pitches] == ["G-4", "D-5", "A4"]


SLENDRO = """! slendro.scl
!
Observed Javanese Slendro scale, Helmholtz/Ellis p. 518, nr.94
 5
!
 228.00000
 484.00000
 728.00000
 960.00000
 2/1
"""


def test_a_rest_is_a_length_with_words_under_it():
    # Each answer read off music21 11.0.0b9.
    rest = m.Rest(1.5)
    assert rest.fullName == "Dotted Quarter Rest"
    assert repr(rest) == "<music21.note.Rest dotted-quarter>"
    assert repr(m.Rest(5.0)) == "<music21.note.Rest 5ql>"
    assert m.Rest("half") == m.Rest(2.0)
    assert m.Rest("half") != m.Note("C4", quarterLength=2.0)
    assert rest.isRest and not rest.isNote and rest.name == "rest"
    assert rest.pitches == ()
    rest.addLyric("hel-")
    rest.addLyric("lo")
    assert rest.lyric == "hel\nlo"
    # Through the duration object, which keeps its dot: a dotted whole.
    rest.duration.type = "whole"
    assert rest.quarterLength == 6.0
    assert rest.fullMeasure == "auto" and m.Rest(fullMeasure=True).fullMeasure is True


def names_of(pitches):
    return [str(each) for each in pitches]


def test_a_chord_symbol_sounds_its_figure():
    # Each answer read off music21 11.0.0b9.
    symbol = m.ChordSymbol("C7/B-")
    assert names_of(symbol.pitches) == ["B-2", "C3", "E3", "G3"]
    assert symbol.chordKind == "dominant-seventh"
    assert symbol.inversion() == 3
    assert repr(symbol) == "<music21.harmony.ChordSymbol C7/B->"
    written = m.ChordSymbol(root="D", bass="F", kind="minor-seventh")
    assert names_of(written.pitches) == ["F3", "A3", "C4", "D4"]
    assert written.figure == "Dm7/F"
    added = m.ChordSymbol("Cm7")
    added.addChordStepModification(m.ChordStepModification("add", 9))
    assert names_of(added.pitches) == ["C3", "E-3", "G3", "B-3", "D4"]
    assert added.findFigure() == "Cm7 add 9"
    assert names_of(m.ChordSymbol("Am").transpose("M2").pitches) == ["B2", "D3", "F#3"]
    assert repr(m.NoChord()) == "<music21.harmony.NoChord N.C.>"
    assert m.NoChord().root() is None
    with pytest.raises(ValueError, match="Invalid chord abbreviation 'junk'"):
        m.ChordSymbol("Cjunk")


def a_three_part_score():
    upper = m.Part([m.Note(name) for name in ["C5", "D5", "E5", "E5", "G5"]], id="upper")
    middle = m.Part([m.Note(name) for name in ["E4", "G4", "G4", "C5", "B4"]], id="middle")
    lower = m.Part(id="lower")
    for name, length in [("C3", 1), ("B2", 2), ("A2", 1), ("G2", 1)]:
        lower.append(m.Note(name, quarterLength=length))
    return m.Score([upper, middle, lower])


def test_consecutive_notes_are_the_objects_held():
    # Each answer read off music21 11.0.0b9.
    line = m.Stream()
    for name in ["C4", "D5", None, "B4", "B5"]:
        line.append(m.Rest() if name is None else m.Note(name))
    found = line.findConsecutiveNotes()
    assert found[0] is line[0] and found[2] is None
    assert [None if each is None else each.nameWithOctave for each in found] == [
        "C4", "D5", None, "B4", "B5"
    ]
    skipped = line.findConsecutiveNotes(skipRests=True, skipOctaves=True, noNone=True)
    assert [each.nameWithOctave for each in skipped] == ["C4", "D5", "B4"]
    steps = line.melodicIntervals()
    assert [step.directedName for step in steps] == ["M9", "P8"]
    assert [steps.elementOffset(step) for step in steps] == [1.0, 4.0]
    assert steps[0].noteStart is line[0]
    rests_skipped = line.melodicIntervals(skipRests=True, skipOctaves=True)
    assert [step.directedName for step in rests_skipped] == ["M9", "m-3"]


def test_a_stream_holds_the_objects_it_is_given():
    # Each answer read off music21 11.0.0b9.
    c, d = m.Note("C"), m.Note("D", quarterLength=2)
    melody = m.Stream([c, d])
    assert [melody.elementOffset(each) for each in melody] == [0.0, 1.0]
    assert melody[0] is c and melody.highestTime == 3.0
    score = a_three_part_score()
    assert [score.elementOffset(part) for part in score] == [0.0, 0.0, 0.0]
    assert len(score.parts) == 3 and len(score.flatten()) == 14
    assert repr(score.parts[0]) == "<music21.stream.Part upper>"


def test_a_stream_finds_and_swaps_what_it_holds():
    """music21's `index`, `replace`, `getElementById` and `clear`."""
    line = m.Stream()
    first, second = m.Note("C4"), m.Note("D4")
    line.append([first, second])
    assert line.index(second) == 1
    with pytest.raises(m.StreamException, match="cannot find object"):
        line.index(m.Note("D4"))

    # A replacement stands where the target stood; one already held is
    # refused, and a target the stream lacks is passed over.
    third = m.Note("E4")
    line.replace(second, third)
    assert line.elements == (first, third)
    assert line.elementOffset(third) == 1.0
    with pytest.raises(m.StreamException):
        line.replace(first, third)
    line.replace(m.Note("F4"), m.Note("G4"))
    assert len(line) == 2

    # With recurse, a stream nested inside is searched too.
    outer, inner = m.Stream(), m.Stream()
    inner.id = "inner"
    inner.append(first)
    outer.insert(0, inner)
    fourth = m.Note("A4")
    outer.replace(first, fourth, recurse=True)
    assert inner.elements == (fourth,)

    assert outer.getElementById("inner") is inner
    assert outer.getElementById("nothing") is None

    line.clear()
    assert len(line) == 0
    bar = m.Measure()
    bar.append(m.Note("C4"))
    bar.rightBarline = "final"
    bar.clear()
    assert bar.rightBarline is None


def test_a_stream_has_a_duration_that_can_be_set_apart():
    """music21's `Stream.duration`: the highest time, unless a duration is
    set, which `quarterLength` then answers; `sort` leaves a stream that
    is always in order as it is."""
    line = m.Stream()
    line.append([m.Note("C4"), m.Note("D4", quarterLength=2)])
    assert line.duration.quarterLength == 3.0
    line.duration = m.Duration(8.0)
    assert line.duration.quarterLength == 8.0
    assert line.quarterLength == 8.0
    assert line.highestTime == 3.0
    assert copy.deepcopy(line).quarterLength == 8.0
    with pytest.raises(m.StreamException):
        line.duration = 4.0
    line.duration = None
    assert line.quarterLength == 3.0
    assert line.sort() is None
    assert line.sort(force=True) is None


def test_a_stream_finds_where_an_element_is_held():
    """music21's `iter`, `containerInHierarchy` and `recurseRepr`."""
    score, part, bar = m.Score(), m.Part(), m.Stream()
    bar.id = "m1"
    held = m.Note("D4")
    bar.append([held, m.Note("E4", quarterLength=1 / 3)])
    part.append(bar)
    score.insert(0, part)
    assert score.containerInHierarchy(held).id == "m1"
    assert score.containerInHierarchy(held, setActiveSite=False) is bar
    assert m.Stream().containerInHierarchy(held) is None

    walked = bar.iter()
    assert type(walked).__name__ == "StreamIterator"
    assert list(walked) == [held, bar[1]]
    assert len(part.iter().notes) == 0

    address = re.compile(r"0x[0-9a-f]+")
    shown = address.sub("ADDR", score.recurseRepr())
    assert shown == (
        "{0.0} <music21.stream.Part ADDR>\n"
        "    {0.0} <music21.stream.Stream m1>\n"
        "        {0.0} <music21.note.Note D>\n"
        "        {1.0} <music21.note.Note E>"
    )
    line = address.sub("ADDR", bar.recurseRepr(addBreaks=False, addEndTimes=True))
    assert line == (
        "{0.0 - 1.0} <music21.note.Note D> / "
        "{1.0 - 1.3333} <music21.note.Note E>"
    )
    mixed = bar.recurseRepr(addEndTimes=True, useMixedNumerals=True)
    assert mixed.splitlines()[1] == "{1 - 1 1/3} <music21.note.Note E>"


def test_a_negative_offset_is_a_mixed_numeral_as_music21_writes_it():
    """music21's `mixedNumeral` writes -4/3 as `-1 1/3`, its whole part
    towards nought."""
    from fractions import Fraction

    held = m.Stream()
    held.insert(Fraction(-4, 3), m.Note("C4"))
    held.insert(Fraction(7, 3), m.Note("D4"))
    assert held.recurseRepr(useMixedNumerals=True) == (
        "{-1 1/3} <music21.note.Note C>\n{2 1/3} <music21.note.Note D>"
    )


def test_a_stream_shows_itself_as_text(capsys):
    """music21's `show('text')`, which prints the `recurseRepr` listing,
    and `show('textline')`, which answers it on one line; the formats
    that render are the caller's to reach."""
    line = m.Stream()
    line.append([m.Note("C4"), m.Note("D4", quarterLength=0.5)])
    assert line.show("text") is None
    assert capsys.readouterr().out == (
        "{0.0} <music21.note.Note C>\n{1.0} <music21.note.Note D>\n"
    )
    line.show("txt", addEndTimes=True)
    assert capsys.readouterr().out == (
        "{0.0 - 1.0} <music21.note.Note C>\n{1.0 - 1.5} <music21.note.Note D>\n"
    )
    assert line.show("textline") == (
        "{0.0} <music21.note.Note C> / {1.0} <music21.note.Note D>"
    )
    with pytest.raises(m.StreamException):
        line.show("musicxml")


def test_a_measures_barlines_are_in_its_listings():
    """The listings that ask what a measure holds by class, flattened or
    walked list its barlines as music21 does: the left first, the right
    last at the end."""
    bar = m.Measure()
    bar.append([m.TrebleClef(), m.TimeSignature("2/4"), m.Note("C4"), m.Note("D4")])
    bar.leftBarline = "heavy-light"
    bar.rightBarline = "final"
    part = m.Part()
    part.append(bar)
    named = lambda found: [type(each).__name__ for each in found]
    assert named(bar.getElementsByClass("Barline")) == ["Barline", "Barline"]
    assert named(bar.getElementsNotOfClass("Note")) == [
        "Barline", "TrebleClef", "TimeSignature", "Barline",
    ]
    flat = part.flatten()
    assert named(flat) == [
        "Barline", "TrebleClef", "TimeSignature", "Note", "Note", "Barline",
    ]
    assert [float(flat.elementOffset(each)) for each in flat] == [
        0.0, 0.0, 0.0, 0.0, 1.0, 2.0,
    ]
    assert named(part.recurse()) == [
        "Measure", "Barline", "TrebleClef", "TimeSignature", "Note", "Note", "Barline",
    ]
    assert len(part.recurse().getElementsByClass("Barline")) == 2


def test_a_measure_pickled_by_0_21_keeps_its_barlines():
    """0.21 pickled a measure's barlines under their own keys, not among
    what it held; a score cached then keeps them when read back."""
    bar = m.Measure()
    bar.append(m.Note("C4"))
    state = bar.__getstate__()
    left, right = m.Barline("heavy-light"), m.Barline("final")
    state["leftBarline"] = left
    state["rightBarline"] = right

    thawed = m.Measure()
    thawed.__setstate__(state)
    assert thawed.leftBarline is left
    assert thawed.rightBarline is right
    assert len(thawed) == 3


def test_a_measure_holds_its_barlines():
    """A measure holds its left barline at nought and its right one at the
    end among its elements, as music21's does: `len`, indexing, iteration
    and `elements` count them, and the setters replace them."""
    bar = m.Measure()
    notes = [m.Note("C4"), m.Note("D4")]
    bar.append(notes)
    left, right = m.Barline("heavy-light"), m.Barline("final")
    bar.leftBarline = left
    bar.rightBarline = right

    assert len(bar) == 4
    assert bar[0] is left
    assert bar[1] is notes[0]
    assert bar[-1] is right
    assert list(bar) == [left, notes[0], notes[1], right]
    assert bar.elements == (left, notes[0], notes[1], right)
    assert bar._elements == [left, notes[0], notes[1]]
    assert bar._endElements == [right]
    assert (left.location, right.location) == ("left", "right")
    assert bar.isAtEnd(right)
    assert not bar.isAtEnd(left)
    assert (bar.index(left), bar.index(right)) == (0, 3)
    # A shallow copy holds the same barlines where they stood.
    copied = copy.copy(bar)
    assert copied.elements == bar.elements
    assert copied.isAtEnd(right)

    # A new barline takes the old one's place; `None` takes it away.
    double = m.Barline("double")
    bar.rightBarline = double
    assert bar.elements == (left, notes[0], notes[1], double)
    bar.leftBarline = None
    assert bar.leftBarline is None
    assert bar.elements == (notes[0], notes[1], double)
    bar.leftBarline = "heavy"
    assert bar.leftBarline is bar[0]
    assert bar.leftBarline.type == "heavy"

    # Taken out by `pop`, as music21's own setters take the old one out.
    assert bar.pop(0).type == "heavy"
    assert bar.leftBarline is None


def test_store_at_end_counts_what_it_keeps():
    """What `storeAtEnd` keeps is among the elements, last, as music21's
    `_endElements` are."""
    line = m.Stream()
    first = m.Note("C")
    line.append(first)
    clef = m.TrebleClef()
    line.storeAtEnd(clef)
    closing = m.Barline("final")
    line.storeAtEnd(closing)
    assert len(line) == 3
    assert list(line) == [first, closing, clef]
    assert line.rightBarline is closing


def test_a_spanner_keeps_its_notes_beside_held_barlines():
    """A measure holding barlines shifts where its notes stand among what
    it holds; a slur still joins the same notes, written, read back and
    walked."""
    bars = []
    notes = []
    for name in ("C4", "E4"):
        bar = m.Measure()
        bar.leftBarline = m.Repeat(direction="start")
        played = [m.Note(name, quarterLength=2.0), m.Note("G4", quarterLength=2.0)]
        bar.append(played)
        bar.rightBarline = m.Repeat(direction="end")
        notes.extend(played)
        bars.append(bar)
    part = m.Part()
    part.insert(0.0, m.TimeSignature("4/4"))
    part.append(bars)
    part.insert(0.0, m.Slur(notes[1], notes[2]))
    whole = m.Score()
    whole.insert(0.0, part)

    written = m.to_musicxml(whole)
    # The slur starts on the first measure's second note and stops on the
    # second measure's first.
    slurred = [
        [re.findall(r'<slur [^>]*type="(\w+)"', note) for note in each.split("<note>")[1:]]
        for each in written.split("<measure ")[1:]
    ]
    assert slurred == [[[], ["start"]], [["stop"], []]]

    read = m.from_musicxml(written)
    slur = list(read.spannerBundle)[0]
    read_notes = [e for e in read.recurse() if getattr(e, "isNote", False)]
    assert slur.getSpannedElements() == [read_notes[1], read_notes[2]]
    first_bar = read.parts[0].getElementsByClass("Measure")[0]
    assert len(first_bar) == 4
    assert first_bar[1] is read_notes[0]

    # The walks the crate answers by position carry their answers back
    # to the very notes.
    placed = [p.element for p in whole.placed() if getattr(p.element, "isNote", False)]
    assert placed == notes


def test_a_flattened_parts_barlines_stand_nowhere_again():
    """Flattening lists a measure's barlines, as music21's does; read back
    out of a flat stream they are no barline inside a measure, so music21's
    `makeMeasures` and braille, which pass over them, are matched."""
    bar = m.Measure()
    bar.append(m.Note("C4", quarterLength=4))
    bar.leftBarline = "heavy"
    bar.rightBarline = "double"
    part = m.Part()
    part.append([bar, m.Measure([m.Note("D4", quarterLength=4)])])
    flat = part.flatten()

    remade = flat.makeMeasures().getElementsByClass("Measure")
    # The closing barline is held, as music21 holds it.
    assert [len(each) for each in remade] == [3, 2]
    assert [str(each.rightBarline) for each in remade] == [
        "None",
        "<music21.bar.Barline type=final>",
    ]
    # music21: two whole notes, the last measure closed and nothing between.
    assert m.objectToBraille(flat) == "⠀⠀⠀⠼⠙⠲⠀⠀⠀\n⠼⠁⠀⠐⠽⠀⠵⠣⠅"


def test_a_measures_barlines_sort_by_when_they_were_put_in():
    """Two measures' final barlines sort by the index each was given when
    it was put in, as music21's do, not both at index nought."""
    first, second = m.Measure(), m.Measure()
    first.rightBarline = m.Barline("final")
    second.rightBarline = m.Barline("final")
    early = first.rightBarline.sortTuple(first)
    late = second.rightBarline.sortTuple(second)

    assert early.atEnd == 1
    assert early.insertIndex != 0
    assert early < late


def test_a_copied_pitch_keeps_its_groups():
    """A deep copy of a pitch, or of the note holding it, keeps the
    groups put on it, as music21's copies do; the copy's list is its
    own."""
    import copy

    pitch = m.Pitch("C4")
    pitch.groups.append("upper")
    copied = copy.deepcopy(pitch)
    assert list(copied.groups) == ["upper"]
    copied.groups.append("lower")
    assert list(pitch.groups) == ["upper"]
    note = m.Note("E4")
    note.pitch.groups.append("alto")
    assert list(copy.deepcopy(note).pitch.groups) == ["alto"]


@pytest.mark.parametrize(
    "make",
    [
        lambda: m.Note("C4"),
        lambda: m.Rest(),
        lambda: m.Chord("C4 E4 G4"),
        lambda: m.TrebleClef(),
        lambda: m.Dynamic("p"),
        lambda: m.TimeSignature("3/4"),
        lambda: m.Barline(),
    ],
)
def test_a_shallow_copy_shares_its_groups(make):
    """`copy.copy` of an element shares its `groups` list, as music21's
    does, whether or not the list was asked for before the copy."""
    import copy

    touched = make()
    touched.groups.append("first")
    copied = copy.copy(touched)
    assert copied.groups is touched.groups

    untouched = make()
    copied = copy.copy(untouched)
    assert copied.groups is untouched.groups


@pytest.mark.parametrize(
    "value, error, message",
    [
        (float("inf"), OverflowError, "cannot convert Infinity to integer ratio"),
        (float("-inf"), OverflowError, "cannot convert Infinity to integer ratio"),
        (float("nan"), ValueError, "cannot convert NaN to integer ratio"),
    ],
)
@pytest.mark.parametrize(
    "place",
    [
        lambda value: m.Stream().insert(value, m.Note("C4")),
        lambda value: m.Stream().insert([value, m.Note("C4")]),
        lambda value: setattr(m.Note("C4"), "offset", value),
        lambda value: setattr(m.Stream([m.Note("C4")]).notes[0], "offset", value),
        lambda value: setattr(m.Note("C4"), "quarterLength", value),
    ],
    ids=["insert", "insert list", "offset", "offset in a stream", "quarterLength"],
)
def test_an_offset_or_length_that_is_not_finite_is_refused(place, value, error, message):
    """music21 runs offsets and linked lengths through `opFrac`, whose
    ratio of a value that is not finite raises."""
    with pytest.raises(error, match=re.escape(message)):
        place(value)



def test_a_stream_is_indexed_by_an_id_as_music21s_is():
    """`'#id'` finds an element by its id: anywhere below a stream, its
    first or `None`; among an iterator's own, case aside, or a
    `KeyError`."""
    score = m.Score()
    for name in ("Soprano", "Alto"):
        part = m.Part()
        part.id = name
        score.insert(0, part)
    deep = m.Measure()
    deep.id = "deep"
    score.parts[1].append(deep)

    assert score["#Alto"].id == "Alto"
    assert score["#deep"] is deep
    assert score["#missing"] is None
    assert score.parts["#alto"].id == "Alto"
    assert score.iter()["#Soprano"].id == "Soprano"
    with pytest.raises(KeyError):
        score.iter()["#deep"]


def test_a_streams_flattening_is_kept_until_it_changes():
    """`flatten()` hands back the same stream until the stream, or one it
    holds, changes, as music21 caches it; so an element reached through
    it keeps it as its `activeSite`, and sorts after everything at its
    offset in a tree built before."""
    score = m.Score()
    for name in ("upper", "lower"):
        part = m.Part()
        part.id = name
        part.append([m.Note("C4"), m.Note("D4")])
        score.insert(0, part)
    tree = score.asTree(flatten=True)
    first = score.flatten().notes[0]
    after = tree.getNodeAfter(first.sortTuple())
    assert after.position.offset == 1.0

    flat = score.flatten()
    assert score.flatten() is flat
    score.parts[0].append(m.Note("E4"))
    refreshed = score.flatten()
    assert refreshed is not flat
    assert len(refreshed.notes) == 5

    bar = m.Measure()
    bar.append(m.Note("F4"))
    held = m.Part([bar])
    before = held.flatten()
    bar.rightBarline = m.Barline("final")
    assert held.flatten() is not before
    assert type(held.flatten()[-1]).__name__ == "Barline"


def test_a_fermata_is_music21s():
    """music21's `Fermata`: a normal arc drawn inverted, attached to the
    last note of a tie, its shape and type set as music21 sets them, any
    text as a type."""
    fermata = m.Fermata()
    assert (fermata.shape, fermata.type, fermata.tieAttach) == ("normal", "inverted", "last")
    fermata.type = "upright"
    fermata.shape = "square"
    assert (fermata.type, fermata.shape) == ("upright", "square")
    assert "Expression" in fermata.classes
    assert repr(fermata) == "<music21.expressions.Fermata>"
    fermata.type = "sideways"
    assert fermata.type == "sideways"


def test_a_fermata_is_copied():
    """A note carrying a fermata is copied with it, as `makeElement`
    copies the notes it gathers."""
    import copy

    fermata = m.Fermata()
    fermata.type = "upright"
    copied = copy.deepcopy(fermata)
    assert copied is not fermata
    assert (type(copied).__name__, copied.type) == ("Fermata", "upright")
    assert copy.copy(fermata).type == "upright"


def test_a_stream_is_always_sorted_and_sorts_itself():
    """music21's `isSorted` and `autoSort`: a stream here answers in
    order whenever it is read, so it says it is sorted, and marking it
    unsorted, as music21's callers do to force a sort, changes nothing."""
    stream = m.Stream()
    stream.insert(2.0, m.Note("D4"))
    stream.insert(0.0, m.Note("C4"))
    assert stream.isSorted and stream.autoSort
    stream.isSorted = False
    assert stream.isSorted
    assert [n.name for n in stream] == ["C", "D"]


def test_a_measures_barlines_are_found_where_they_are_listed():
    """What the listings show, the lookups find: music21's answers for a
    measure's own barlines, the left at nought, the right at its end."""
    bar = m.Measure()
    bar.append(m.Note("C4", quarterLength=4))
    bar.rightBarline = m.Barline("final")
    bar.leftBarline = m.Barline("heavy")
    right = bar.rightBarline
    named = lambda found: [type(each).__name__ for each in found]

    assert bar.index(right) == 2
    assert float(bar.elementOffset(right)) == 4.0
    assert right in bar
    assert named(bar.getElementsByOffset(4.0)) == ["Barline"]
    assert named(bar.getElementsByOffset(0.0)) == ["Barline", "Note"]
    assert bar.getElementAtOrBefore(4.0) is right
    assert bar.containerInHierarchy(right) is bar
    assert named(bar.iter()) == ["Barline", "Note", "Barline"]

    bar.remove(right)
    assert bar.rightBarline is None
    assert named(bar.getElementsByClass("Barline")) == ["Barline"]


def test_a_measure_names_itself_by_its_number():
    """A measure's repr names its number, suffix and all, and where it
    stands, as music21's does; an id a caller gave still wins, and other
    streams keep theirs."""
    bar = m.Measure(number=3)
    assert repr(bar) == "<music21.stream.Measure 3 offset=0.0>"
    bar.numberSuffix = "a"
    assert repr(bar) == "<music21.stream.Measure 3a offset=0.0>"
    line = m.Part()
    line.insert(4, bar)
    assert repr(bar) == "<music21.stream.Measure 3a offset=4.0>"
    bar.id = "pickup"
    assert repr(bar) == "<music21.stream.Measure pickup>"
    assert re.fullmatch(r"<music21\.stream\.Part 0x[0-9a-f]+>", repr(m.Part()))


def _site_namespaces():
    """The wheel's classes and music21's, under the same names, for running
    one scenario on both."""
    note = pytest.importorskip("music21.note")
    from music21 import meter, sites, stream

    ours = dict(
        Note=m.Note, Stream=m.Stream, Measure=m.Measure, Part=m.Part, Score=m.Score,
        Voice=m.Voice, TimeSignature=m.TimeSignature, SitesException=m.SitesException,
    )
    theirs = dict(
        Note=note.Note, Stream=stream.Stream, Measure=stream.Measure, Part=stream.Part,
        Score=stream.Score, Voice=stream.Voice, TimeSignature=meter.TimeSignature,
        SitesException=sites.SitesException,
    )
    return [type("Names", (), ours), type("Names", (), theirs)]


def _on_both(scenario):
    """What a scenario answers on the wheel and on music21, which must agree."""
    ours, theirs = (scenario(names) for names in _site_namespaces())
    assert ours == theirs
    return ours


def test_an_element_knows_the_streams_holding_it():
    """music21's `sites`, `activeSite` and `offset`: each stream an element
    is put in becomes a site, the last one reached is the active one, and
    the offset is the one there."""
    n = m.Note("C")
    first, second = m.Stream(id="first"), m.Stream(id="second")
    first.insert(10, n)
    second.insert(20, n)
    assert [site.id for site in n.sites] == ["first", "second"]
    assert n.sites.get()[0] is None
    assert (n.activeSite, n.offset) == (second, 20.0)
    for _ in first:
        pass
    assert (n.activeSite, n.offset) == (first, 10.0)
    assert (n.getOffsetBySite(second), n.getOffsetBySite(None)) == (20.0, 0.0)
    assert (len(n.sites), n.sites.getSiteCount()) == (3, 2)
    assert None in n.sites and first in n.sites and m.Stream() not in n.sites

    first.remove(n)
    assert (n.activeSite, n.offset, list(n.sites)) == (None, 0.0, [second])
    with pytest.raises(m.SitesException, match="is not stored in stream"):
        n.getOffsetBySite(first)
    with pytest.raises(m.SitesException, match="activeSite cannot be set"):
        n.activeSite = first


def test_an_element_offset_is_written_where_it_stands():
    """Writing `offset` moves an element in its `activeSite`, and sets its
    own where no stream holds it, which `insert` with no offset reads."""
    n, line = m.Note("C"), m.Stream()
    line.insert(2, n)
    n.offset = 3
    assert line.elementOffset(n) == 3.0
    free = m.Note("D")
    free.offset = 4.5
    assert (free.offset, free.activeSite) == (4.5, None)
    held = m.Stream()
    held.insert(free)
    assert held.elementOffset(free) == 4.5
    # Where the stream it stood in is gone, it answers where it stood.
    held.insert(1, m.Note("E"))
    held.setElementOffset(free, 6)
    del held
    gc.collect()
    assert (free.offset, free.activeSite) == (6.0, None)


def test_a_copied_element_has_no_sites():
    """music21's deepcopy leaves the sites behind: the copy stands nowhere."""
    n, line = m.Note("C"), m.Stream()
    line.insert(5, n)
    copied = copy.deepcopy(n)
    assert (copied.activeSite, copied.offset, copied.sites.getSiteCount()) == (None, 0.0, 0)
    assert n.sites.getSiteCount() == 1
    copied_line = copy.deepcopy(line)
    assert copied_line[0].activeSite is copied_line and copied_line[0].offset == 5.0
    assert n.activeSite is line


def test_a_stream_picked_from_reaches_into_the_one_picked_from():
    """`notes` and its kin stand in for music21's iterators: what is
    reached through them is reached in the stream they were picked from."""
    bar = m.Measure(number=4)
    first = m.Note("C")
    bar.append([first, m.Note("D")])
    other = m.Stream()
    other.insert(7, first)
    assert (first.activeSite, first.measureNumber) == (other, 4)
    for each in bar.notes:
        assert (each.activeSite, each.measureNumber) == (bar, 4)
    assert list(first.sites) == [bar, other]


def _beats(names, meter, lengths, pickup=0.0):
    part = names.Part()
    for at, notes in enumerate(lengths):
        bar = names.Measure(number=at + (0 if pickup else 1))
        if at == 0:
            bar.insert(0, names.TimeSignature(meter))
            bar.paddingLeft = pickup
        for length in notes:
            bar.append(names.Note("C", quarterLength=length))
        part.append(bar)
    found = []
    for n in part.recurse().notes:
        found.append((
            n.measureNumber, n.offset, n.beat, n.beatStr, n.beatStrength,
            n.beatDuration.quarterLength, n.getContextByClass("TimeSignature").ratioString,
            n.getOffsetInHierarchy(part),
        ))
    for n in part.flatten().notes:
        found.append((n.measureNumber, n.offset, n.beat, n.beatStr, n.beatStrength))
    return found


@pytest.mark.parametrize(
    "meter, lengths, pickup",
    [
        ("4/4", [[1, 0.5, 0.5, 2], [4]], 0.0),
        ("6/8", [[1.5, 0.5, 0.5, 0.5], [3]], 0.0),
        ("3/4", [[1], [1, 1, 1], [3]], 2.0),
        ("5/8", [[1, 0.5, 0.5, 0.5], [1.5, 1]], 0.0),
    ],
)
def test_the_beat_is_music21s(meter, lengths, pickup):
    """`beat`, `beatStr`, `beatStrength`, `beatDuration`, `measureNumber`
    and the meter in force, read through the sites as music21 reads them,
    in measures and in the stream flattening them."""
    _on_both(lambda names: _beats(names, meter, lengths, pickup))


def test_the_beat_without_measures_or_meter_is_music21s():
    """A meter carries on past its bar in a stream with no measures, and
    an element with no meter in force has no beat."""

    def scenario(names):
        line = names.Stream()
        line.append(names.TimeSignature("3/4"))
        line.append([names.Note("D") for _ in range(7)])
        found = [(n.beat, n.beatStrength, n.measureNumber) for n in line.notes]
        alone = names.Note()
        found.append((alone.offset, alone.activeSite, alone.beatStr, alone.measureNumber))
        found.append(alone.beatDuration.quarterLength)
        found.append(math.isnan(alone.beat) and math.isnan(alone.beatStrength))
        return found

    _on_both(scenario)


def test_contexts_are_music21s():
    """`getContextByClass`, `contextSites`, `next` and `previous` walk
    outwards through measures, voices, parts and scores as music21's do."""

    def scenario(names):
        found = []
        part = names.Part()
        for number, lengths in ((1, [1, 1, 1, 1]), (2, [2, 2])):
            bar = names.Measure(number=number)
            if number == 1:
                bar.insert(0, names.TimeSignature("4/4"))
            bar.append([names.Note("C", quarterLength=length) for length in lengths])
            part.append(bar)
        notes = list(part.recurse().notes)
        for n in notes:
            found.append([type(each).__name__ for each in (n.next(), n.previous(), n.next("Note"), n.previous("Note"))])
        second = part.getElementsByClass("Measure")[1]
        found.append((second.offset, second.activeSite is part, second.measureNumber))

        bar = names.Measure(number=3)
        bar.insert(0, names.TimeSignature("2/4"))
        upper, lower = names.Voice(), names.Voice()
        upper.append([names.Note("C", quarterLength=length) for length in (0.5, 0.5, 1)])
        lower.append(names.Note("E", quarterLength=2))
        bar.insert(0, upper)
        bar.insert(0, lower)
        names.Part().append(bar)
        found.append([(n.measureNumber, n.beat, n.beatStrength) for n in bar.recurse().notes])

        score = names.Score()
        for at in range(2):
            line, held = names.Part(), names.Measure(number=1)
            if at == 0:
                held.insert(0, names.TimeSignature("3/8"))
            held.append([names.Note("G", quarterLength=0.5) for _ in range(3)])
            line.append(held)
            score.insert(0, line)
        # A part's meter is no context of another part's notes.
        last = list(score.parts[1].recurse().notes)[-1]
        found.append((last.getContextByClass("TimeSignature"), math.isnan(last.beat)))
        found.append([(type(site).__name__, offset, str(kind)) for site, offset, kind in last.contextSites()])
        return found

    _on_both(scenario)


def test_every_element_class_answers_through_sites():
    """Every class standing in for one of music21's `Music21Object`s
    answers what music21 reads through sites, not only the few tried
    above."""
    base = pytest.importorskip("music21.base")
    import importlib

    missing = []
    for name in dir(m.music21_rs):
        cls = getattr(m.music21_rs, name)
        if not isinstance(cls, type) or issubclass(cls, BaseException):
            continue
        try:
            original = getattr(importlib.import_module(cls.__module__), cls.__name__)
        except (ImportError, AttributeError):
            continue
        if not (isinstance(original, type) and issubclass(original, base.Music21Object)):
            continue
        for member in ("sites", "activeSite", "offset", "getContextByClass", "beat"):
            if not hasattr(cls, member):
                missing.append((name, member))
    assert missing == []


def test_an_installed_element_answers_where_it_stands():
    """Installed, music21's own `offset` and `beat` answer: the refusal
    only runs where nothing else does."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
m.install_into_music21()
from music21 import meter, note, stream
n = note.Note()
print(n.offset, n.activeSite)
s = stream.Stream([meter.TimeSignature('3/4')])
s.append([note.Note(), note.Note()])
second = s.notes[1]
print(second.offset, second.beat, second.beatStr, second.measureNumber)
try:
    n.nonesuch
except AttributeError as error:
    print(type(error).__name__)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "0.0 None",
        "1.0 2.0 2 None",
        "AttributeError",
    ]


def test_store_at_end_keeps_a_barline_as_the_right_one():
    """music21's `storeAtEnd` and `isAtEnd`: a barline stored at the end is
    the stream's right barline, listed last and counted by `len`."""
    line = m.Stream()
    first = m.Note("C")
    line.append(first)
    closing = m.Barline("final")
    line.storeAtEnd(closing)
    assert line.rightBarline is closing
    assert line.isAtEnd(closing)
    assert not line.isAtEnd(first)
    assert closing in line
    assert len(line) == 2
    assert float(line.elementOffset(closing)) == 1.0
    assert list(line.getElementsByClass("Barline")) == [closing]
    with pytest.raises(m.StreamException):
        line.isAtEnd(m.Note("E"))

    repeated = m.Measure()
    repeat = m.Repeat(direction="start")
    repeated.storeAtEnd([repeat])
    assert repeated.rightBarline is repeat
    assert repeat.direction == "start"


def test_store_at_end_keeps_what_has_no_length():
    """A length is refused, as music21 refuses it; a second barline and a
    clef are kept, the first barline being the `rightBarline`."""
    line = m.Stream()
    with pytest.raises(m.StreamException, match="non-zero Duration"):
        line.storeAtEnd(m.Note("C"))
    first = m.Barline()
    line.storeAtEnd(first)
    for other in (m.Barline("double"), m.TrebleClef()):
        line.storeAtEnd(other)
    assert len(line.getElementsByClass("Barline")) == 2
    assert line.rightBarline is first


def test_placed_answers_where_each_element_stands():
    """`placed` answers, for every element, what music21 asks the element's
    sites for: the element itself, where it stands in the stream asked,
    its measure and its beat."""
    meter = m.TimeSignature("3/4")
    first_note, long_note, last_note = m.Note("C4"), m.Note("D4", quarterLength=2), m.Note("E4")
    first = m.Measure(number=1)
    first.insert(0, meter)
    first.append([first_note, long_note])
    second = m.Measure(number=2)
    second.append(last_note)
    part = m.Part()
    part.append([first, second])

    placed = part.placed()
    assert [each.element for each in placed] == [meter, first_note, long_note, last_note]
    assert all(
        each.element is held for each, held in zip(placed, [meter, first_note, long_note, last_note])
    )
    assert [float(each.offset) for each in placed] == [0.0, 0.0, 1.0, 3.0]
    assert [each.measureNumber for each in placed] == [1, 1, 1, 2]
    assert [each.beat for each in placed] == [1.0, 1.0, 2.0, 1.0]
    assert placed[2].beatStr == "2"
    assert placed[2].beatDuration.quarterLength == 1.0
    assert [each.beatStrength for each in placed] == [1.0, 1.0, 0.5, 1.0]
    with pytest.raises(AttributeError):
        placed[0].offset = 2.0


def test_placed_without_a_meter_answers_as_music21_does():
    """With no meter in force music21 answers `nan`, `'nan'` and a
    duration of nothing; outside a measure there is no measure number."""
    alone = m.Stream([m.Note("C4")]).placed()[0]
    assert math.isnan(alone.beat)
    assert alone.beatStr == "nan"
    assert alone.beatDuration.quarterLength == 0.0
    assert math.isnan(alone.beatStrength)
    assert alone.measureNumber is None


def test_placed_names_an_object_inserted_twice_once():
    """A second insert of one object is refused, as music21 refuses it, so
    the object is placed once, where it was put first."""
    line = m.Stream()
    twice = m.Note("C4")
    line.insert(0, twice)
    with pytest.raises(m.StreamException):
        line.insert(2, twice)
    assert [float(each.offset) for each in line.placed()] == [0.0]


def test_the_flags_music21_takes_more_than_truth_for():
    """`getTimeSignatures(sortByCreationTime='reverse')` is music21's own
    documented spelling, and `atSoundingPitch` takes what equals True or
    False as music21's `in [True, False, 'unknown']` does."""
    line = m.from_tiny_notation("3/4 c4 d e")
    assert len(line.getTimeSignatures(sortByCreationTime="reverse")) == 1
    line.atSoundingPitch = 1
    assert line.atSoundingPitch is True
    line.atSoundingPitch = 0
    assert line.atSoundingPitch is False
    with pytest.raises(m.StreamException):
        line.atSoundingPitch = 2


def test_a_tempo_marks_referent_is_changed_through_the_one_handed_out():
    """music21: a mark's referent written through the object it hands out
    is the mark's, in its tempo, its repr, a copy and a pickle."""
    mark = m.MetronomeMark(number=60)
    mark.referent.type = "half"
    assert mark.getQuarterBPM() == 120.0
    assert repr(mark) == "<music21.tempo.MetronomeMark larghetto Half=60>"
    assert copy.deepcopy(mark).referent.quarterLength == 2.0
    assert pickle.loads(pickle.dumps(mark)).referent.quarterLength == 2.0


def test_a_rests_full_measure_reaches_what_is_written():
    """music21's `fullMeasure` decides how a rest is written: `False`
    writes no measure rest though the rest fills its bar, and in braille
    `True` is a measure rest though it does not, where `'always'` is not."""
    def part_of(length, said, *more):
        bar = m.Measure()
        bar.append(m.TimeSignature("4/4"))
        rest = m.Rest(quarterLength=length)
        rest.fullMeasure = said
        assert rest.fullMeasure == said
        bar.append([rest, *more])
        part = m.Part()
        part.append(bar)
        return part

    def rests(said):
        written = m.to_musicxml(part_of(4, said))
        return re.findall(r"<rest[^>]*/?>", written)

    assert rests(False) == ["<rest />"]
    assert rests(True) == rests("always") == rests("auto") == ['<rest measure="yes" />']

    short = lambda said: m.objectToBraille(part_of(2, said, m.Note("C4", quarterLength=2)))
    assert short(True) == "⠀⠼⠙⠲⠀⠀\n⠼⠚⠀⠍⠐⠝"
    assert short("always") == short("auto") == "⠀⠼⠙⠲⠀⠀\n⠼⠚⠀⠥⠐⠝"


def test_a_stream_writes_itself_in_each_format_music21_writes(tmp_path):
    """music21's `Stream.write`: each format the wheel writes, to a path
    given (an extension added to a MusicXML file named without one) or to a
    temporary file, answered as a `pathlib.Path`."""
    part = m.from_tiny_notation("4/4 c4 d e f")
    musicxml = part.write("musicxml", fp=tmp_path / "out")
    assert musicxml == tmp_path / "out.musicxml"
    assert "<score-partwise" in musicxml.read_text(encoding="utf-8")
    assert part.write().suffix == ".musicxml"
    assert part.write("midi").read_bytes() == m.to_midi(part)
    assert part.write("lily", fp=tmp_path / "a.ly").read_text(encoding="utf-8") == m.to_lilypond(part)
    assert part.write("braille", fp=tmp_path / "b.txt").read_text(encoding="utf-8") == m.objectToBraille(part)
    assert part.write("text", fp=tmp_path / "t.txt").read_text(encoding="utf-8") == part.recurseRepr()
    assert part.write("volpiano", fp=tmp_path / "v.txt").read_text(encoding="utf-8") == m.to_volpiano(part)
    with pytest.raises(m.StreamException):
        part.write("png")


def test_the_stream_walks_answer_with_the_objects_held():
    # Each answer read off music21 11.0.0b9, which finds the same quartets,
    # the same verticality, the same lengths and the same loudness.
    score = a_three_part_score()
    quartets = m.iterateAllVoiceLeadingQuartets(score)
    assert len(quartets) == 11
    assert repr(quartets[0]) == (
        "<music21.voiceLeading.VoiceLeadingQuartet v1n1=C5, v1n2=D5, v2n1=E4, v2n2=G4>"
    )
    assert quartets[0].v1n1 is score.parts[0][0]
    third = score.parts[0][3]
    heard = m.getVerticalityFromObject(third, score).contentDict
    assert {part: [each.nameWithOctave for each in notes] for part, notes in heard.items()} == {
        0: ["E5"],
        1: ["C5"],
        2: ["A2"],
    }

    lead = m.Score()
    for figure in ["C", "G7", "Am"]:
        lead.append(m.ChordSymbol(figure))
        for _ in range(3):
            lead.append(m.Note("C"))
    lead.append(m.ChordSymbol("C"))
    lead.append(m.Note("D", quarterLength=2))
    flat = m.realizeChordSymbolDurations(lead)
    held = [
        (flat.elementOffset(each), each.quarterLength)
        for each in flat
        if isinstance(each, m.ChordSymbol)
    ]
    assert held == [(0.0, 3.0), (3.0, 3.0), (6.0, 3.0), (9.0, 2.0)]

    loud = m.Stream()
    loud.insert(0, m.Note("C4"))
    loud.insert(0, m.Dynamic("pp"))
    loud.insert(2, m.Dynamic("ff"))
    loud.insert(2, m.Note("D4"))
    m.realizeVolume(loud, setAbsoluteVelocity=True)
    assert [each.volume.velocity for each in loud.notes] == [45, 127]

    first, last = m.Note("C"), m.Note("C")
    between = [m.Note(name) for name in "DEF"]
    source, destination = m.Stream(), m.Stream()
    source.insert(10, first)
    for offset, each in zip([11, 12, 13], between):
        source.insert(offset, each)
    source.insert(14, last)
    destination.insert(20.5, first)
    destination.insert(25.0, last)
    m.interpolateElements(first, last, source, destination)
    assert [destination.elementOffset(each) for each in between] == [21.625, 22.75, 23.875]


def test_scales_stand_on_steps_a_caller_gives():
    # Each answer read off music21 11.0.0b19.
    triad = m.OctaveRepeatingScale("c4", ["m3", "M3"])
    assert [str(p) for p in triad.pitches] == ["C4", "E-4", "G4", "C5"]
    assert triad.getScaleDegreeFromPitch("e-") == 2
    assert triad.type == "Octave Repeating"

    fifths = m.CyclicalScale("c4", ["P5"])
    assert [str(p) for p in fifths.getPitches("g2", "g6")] == [
        "B-2", "F3", "C4", "G4", "D5", "A5", "E6"
    ]
    seconds = m.CyclicalScale("c4", ["m2", "m2"])
    assert seconds.abstract.getDegreeMaxUnique() == 12
    assert str(seconds.pitchFromDegree(1, "c2", "c3")) == "C2"

    whole = m.SieveScale("d4", "1@0", eld=2)
    assert [str(p) for p in whole.getPitches("c2", "c3")] == [
        "C2", "D2", "E2", "F#2", "G#2", "B-2", "C3"
    ]


def test_a_scala_scale_is_read_from_the_text_of_its_file():
    slendro = m.ScalaScale("c4", SLENDRO)
    assert [str(p) for p in slendro.getPitches("c3", "c5")] == [
        "C3", "D~3(-22c)", "F3(-16c)", "G~3(-22c)", "B-3(-40c)",
        "C4", "D~4(-22c)", "F4(-16c)", "G~4(-22c)", "A~4(+10c)", "C5",
    ]
    assert slendro.type == "Scala: slendro.scl"


# What music21 11.0.0b14 writes for `MajorScale('C').write('midi')` and
# `Key('G').write('midi')`: no notes, as a scale or a key is put in a stream
# as it is and sounds nothing; the key is a key signature in the conductor
# track.
SCALE_MIDI = (
    b"MThd\x00\x00\x00\x06\x00\x01\x00\x02'`MTrk\x00\x00\x00\x14\x00\xffQ\x03"
    b"\x07\xa1 \x00\xffX\x04\x04\x02\x18\x08\xce`\xff/\x00MTrk\x00\x00\x00\t"
    b"\x00\xff\x03\x00\xce`\xff/\x00"
)
G_MAJOR_MIDI = (
    b"MThd\x00\x00\x00\x06\x00\x01\x00\x02'`MTrk\x00\x00\x00\x1a\x00\xffQ\x03"
    b"\x07\xa1 \x00\xffY\x02\x01\x00\x00\xffX\x04\x04\x02\x18\x08\xce`\xff/\x00"
    b"MTrk\x00\x00\x00\t\x00\xff\x03\x00\xce`\xff/\x00"
)


def test_a_scale_and_a_key_show_themselves_as_text(capsys):
    """Not being streams, a scale and a key show as their `repr`: printed
    for `'text'`, answered for `'textline'`. The formats that render are
    the caller's to open."""
    assert m.MajorScale("C").show("text") is None
    m.Key("G").show("txt")
    assert capsys.readouterr().out == (
        "<music21.scale.MajorScale C major>\n<music21.key.Key of G major>\n"
    )
    assert m.Key("G").show("textline") == "<music21.key.Key of G major>"
    with pytest.raises(m.ScaleException):
        m.MajorScale("C").show("musicxml")
    with pytest.raises(m.ScaleException):
        m.Key("G").show()


def test_a_scale_and_a_key_write_text_scala_and_midi(tmp_path):
    written = m.Key("G").write("text", fp=tmp_path / "key.txt")
    assert written == tmp_path / "key.txt"
    assert written.read_text() == "<music21.key.Key of G major>"

    # Each line after the description as music21 writes it.
    scala = m.MajorScale("C").write("scala", fp=str(tmp_path / "c.scl"))
    lines = scala.read_text().splitlines()
    assert lines[0] == "!" and lines[1].startswith("<music21.scale.Abstract")
    assert lines[2:] == [
        "7", "!", "200.0", "400.0", "500.0", "700.0", "900.0", "1100.0", "1200.0"
    ]
    octatonic = m.OctatonicScale("C").write("scl", fp=tmp_path / "o.scl")
    assert octatonic.read_text().splitlines()[2:5] == ["8", "!", "200.0"]

    assert m.MajorScale("C").write("midi", fp=tmp_path / "c.mid").read_bytes() == SCALE_MIDI
    assert m.Key("G").write(".mid", fp=tmp_path / "g.mid").read_bytes() == G_MAJOR_MIDI

    # With nowhere given, a temporary file with the format's extension.
    temporary = m.Key("G").write("midi")
    assert temporary.suffix == ".mid" and temporary.read_bytes() == G_MAJOR_MIDI
    temporary.unlink()
    with pytest.raises(m.ScaleException):
        m.MajorScale("C").write("lilypond")


def test_a_scale_and_a_key_write_musicxml(tmp_path):
    """A measure of the scale's degrees, the tonic held for a whole note and
    a diatonic scale's dominant for a half, the first under the scale's
    name, as music21's exporter writes one."""
    # music21 puts its own extension on a file named without one.
    written = m.Key("G").write("musicxml", fp=tmp_path / "g")
    assert written == tmp_path / "g.musicxml"
    text = written.read_text()
    assert re.search(r"<encoding-date>\d{4}-\d\d-\d\d</encoding-date>", text)
    notes = list(m.from_musicxml(text).recurse().notes)
    assert [n.nameWithOctave for n in notes] == ["G4", "A4", "B4", "C5", "D5", "E5", "F#5"]
    assert [n.quarterLength for n in notes] == [4, 1, 1, 1, 2, 1, 1]
    assert notes[0].lyric == "G major"

    # musicxml is the format written when none is named.
    octatonic = m.OctatonicScale("C").write(fp=tmp_path / "o.musicxml")
    lengths = [n.quarterLength for n in m.from_musicxml(octatonic.read_text()).recurse().notes]
    assert lengths == [4, 1, 1, 1, 1, 1, 1, 1]


def test_a_scale_and_a_key_write_the_musicxml_music21_writes(tmp_path):
    key = pytest.importorskip("music21.key")
    scale = pytest.importorskip("music21.scale")

    def normalized(path):
        # The date, the software and the part's random id are the volatile
        # parts of a document.
        text = pathlib.Path(path).read_text()
        text = re.sub(r"\s*<(encoding-date|software)>[^<]*</\1>", "", text)
        return re.sub(r'id="P[0-9a-f]*"', 'id="P1"', text)

    cases = [
        (m.MajorScale("C"), scale.MajorScale("C")),
        (m.OctatonicScale("C"), scale.OctatonicScale("C")),
        (m.Key("G"), key.Key("G")),
        (m.Key("b-", "minor"), key.Key("b-", "minor")),
    ]
    for ours, theirs in cases:
        written = ours.write("musicxml", fp=tmp_path / "ours.musicxml")
        assert normalized(written) == normalized(theirs.write("musicxml")), repr(ours)


def test_a_scale_and_a_key_write_and_show_once_installed():
    """Under `install_into_music21` a key's and a scale's `write` and `show`
    are the wheel's rather than blocked as unported."""
    pytest.importorskip("music21.stream")
    # In a process of its own, as installing cannot be undone.
    code = (
        "import music21_rs; music21_rs.install_into_music21()\n"
        "from music21 import key, scale\n"
        "key.Key('G').write('musicxml').unlink()\n"
        "print(scale.MajorScale('C').show('textline'))\n"
        "print(scale.MajorScale('C').write('midi').read_bytes() == %r)\n" % SCALE_MIDI
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["<music21.scale.MajorScale", "C", "major>", "True"]


@pytest.mark.parametrize(
    ("cls", "argument", "linked"),
    [
        (m.Note, "C4", "pitch"),
        (m.Note, "C4", "duration"),
        (m.Note, "C4", "volume"),
        (m.Pitch, "C#4", "accidental"),
        (m.Chord, "C4 E4 G4", "notes"),
    ],
)
def test_an_object_and_what_it_hands_out_are_freed_together(cls, argument, linked):
    """What a note hands out points back at the note, through Rust.

    A subclass, because that is what `install_into_music21` makes and because
    a bare facade class cannot be weakly referenced.
    """
    held = type("Held", (cls,), {})(argument)
    getattr(held, linked)
    freed = weakref.ref(held)
    del held
    gc.collect()
    assert freed() is None


def _editorial_cycle():
    note = type("Held", (m.Note,), {})("C4")
    note.editorial.back = note
    return note


def _spanner_cycle():
    note = type("HeldNote", (m.Note,), {})("C4")
    slur = type("HeldSlur", (m.Slur,), {})(note)
    note.slur = slur
    return slur


def _song_cycle():
    song = type("HeldSong", (m.CTSong,), {})("Song: x\nVP: I | IV |\nS: [C] $VP\n")
    assert song.rules["VP"].parent is song
    return song


def _chord_editorial_cycle():
    chord = type("HeldChord", (m.Chord,), {})("C4 E4")
    chord.editorial.back = chord
    return chord


def _rest_editorial_cycle():
    rest = type("HeldRest", (m.Rest,), {})()
    rest.editorial.back = rest
    return rest


@pytest.mark.parametrize(
    "made",
    [
        _editorial_cycle,
        _chord_editorial_cycle,
        _rest_editorial_cycle,
        _spanner_cycle,
        _song_cycle,
    ],
)
def test_an_object_pointing_back_through_rust_is_freed(made):
    """A note its editorial points back at, a slur its note points back at,
    and a song whose rules name it as their parent: each is a cycle through
    a Rust field, which Python's collector frees only if it is shown it."""
    held = made()
    freed = weakref.ref(held)
    del held
    gc.collect()
    assert freed() is None


def _untraversed(src: pathlib.Path):
    """Each #[pyclass] struct holding a Py<...> field whose impl blocks
    define no __traverse__."""
    found = {}
    for path in sorted(src.glob("*.rs")):
        text = path.read_text()
        for match in re.finditer(
            r"#\[pyclass[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*pub(?:\(crate\))?\s+struct\s+(\w+)\s*\{(.*?)\n\}",
            text,
            re.S,
        ):
            name, body = match.group(1), match.group(2)
            if not re.search(r":\s*[^,\n]*\bPy<", body):
                continue
            traversed = False
            for block in re.finditer(r"\bimpl\s+%s\s*\{" % re.escape(name), text):
                depth, at = 0, block.end() - 1
                while at < len(text):
                    depth += {"{": 1, "}": -1}.get(text[at], 0)
                    if depth == 0:
                        break
                    at += 1
                if "fn __traverse__" in text[block.end():at]:
                    traversed = True
                    break
            if not traversed:
                found[name] = path.name
    return found


# A class holding Python objects in Rust fields with no `__traverse__`, and
# why no cycle runs through it: Python's collector frees a cycle only where
# each object in it shows what it holds.
_UNTRAVERSED = {
    # RomanText tokens: numbers, text and an open file, none of which
    # holds the token.
    "RTChord": "an offset and a length",
    # An interval network's edge: the interval and id it was given, which
    # hold nothing of the edge.
    "Edge": "an interval and an id",
    "RTFile": "an open file and its name",
    "RTNoChord": "an offset and a length",
    "RTTagged": "a tag and its text",
    # Tools built over a stream or a score they analyse, search or correct,
    # holding it and their own results; nothing they hold is given a way
    # back to the tool.
    "ActivityMatch": "an analysis over a stream",
    "Ambitus": "an analysis over a stream",
    "ContiguousSegmentOfNotes": "a search result over a stream",
    "ContiguousSegmentSearcher": "a search over a stream",
    "EnharmonicFixer": "a corrector over two streams",
    "Hasher": "settings and the hashes it made",
    "IndexedLyric": "a search result over a stream",
    "KeyAnalyzer": "an analysis over a stream",
    "KeyWeightKeyAnalysis": "an analysis over a stream",
    "LyricSearcher": "a search over a stream",
    "MeasureHash": "a hash over a measure",
    "MeasureSlice": "a corrector's slice of a score",
    "MelodicIntervalDiversity": "an analysis over a stream",
    "ScoreReduction": "a reduction over a score",
    "SegmentMatcher": "a search over a stream",
    "SinglePart": "a corrector's part of a score",
    "StreamAligner": "an alignment over two streams",
    "StreamSearcher": "a search over a stream",
    "TranspositionChecker": "pitches and the chords made of them",
    "WindowedAnalysis": "an analysis over a stream",
    # Values: numbers, names, pitches, keys, meters and lists of them, which
    # hold nothing of their own.
    "Articulation": "a bend's interval",
    "Barline": "a pause, a fermata or a rest",
    "Contributor": "dates",
    "DataSet": "feature extractor classes",
    "EnharmonicScoreRules": "penalty weights",
    "EnharmonicSimplifier": "pitches and spellings",
    "FiguredBassLine": "a key and a meter",
    "FiguredBassScale": "a scale and a key signature",
    "MeterSequence": "meter terminals and sequences, which hold no parent",
    "Ornament": "accidentals and a size",
    "Realization": "a key and a meter",
    "Rules": "voice-leading limits",
    "ScoreLayout": "page, system and staff layouts",
    "StaffLayout": "a size",
    "TabChord": "the text and numbers of a TSV row",
    "TabChordV2": "the text and numbers of a TSV row",
    "TempoText": "a text expression",
    "TextBox": "a style and a place",
    "TurnRecognizer": "the intervals a turn may step by",
    # Braille's working parts, made and dropped inside one transcription.
    "BrailleElementGrouping": "a transcription's grouping",
    "BrailleText": "lines of braille",
    "NoteGroupingTranscriber": "a transcription's settings",
    # Unpitched notes, which the wheel exposes only once installed, where
    # music21's own collector-visible classes hold them.
    "PercussionChord": "its unpitched notes",
    # music21's preferences: names, paths and numbers, and the objects
    # that read them.
    "Environment": "a module's name",
    "EnvironmentCore": "preferences: names, paths and numbers",
    "UserSettings": "an Environment, which holds a name",
}


def test_every_class_holding_python_objects_is_traversed_or_says_why():
    """A Rust field holding a Python object is invisible to Python's
    collector unless its class says what it holds; before the classes said
    so, every note put into a stream leaked. A new class either says, or
    gives here the reason no cycle runs through it."""
    source = pathlib.Path(__file__).resolve().parents[1] / "src"
    found = _untraversed(source)
    unexplained = sorted(set(found) - set(_UNTRAVERSED))
    stale = sorted(set(_UNTRAVERSED) - set(found))
    assert unexplained == [], f"traverse these or say why: {unexplained}"
    assert stale == [], f"these traverse now; drop them here: {stale}"


def _struct_fields(src: pathlib.Path):
    """Each #[pyclass] struct's fields, name to type, comments and
    attributes left out, keyed by class name."""
    found = {}
    for path in sorted(src.rglob("*.rs")):
        text = path.read_text()
        for match in re.finditer(
            r"#\[pyclass[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*pub(?:\(crate\))?\s+struct\s+(\w+)\s*\{(.*?)\n\}",
            text,
            re.S,
        ):
            name, body = match.group(1), match.group(2)
            assert name not in found, f"two #[pyclass] structs named {name}"
            lines = [
                line
                for line in body.splitlines()
                if not line.strip().startswith(("//", "#["))
            ]
            fields, depth, current = {}, 0, ""
            for char in "\n".join(lines) + ",":
                depth += {"<": 1, "(": 1, ">": -1, ")": -1}.get(char, 0)
                if char == "," and depth == 0:
                    field = re.match(
                        r"\s*(?:pub(?:\([^)]*\))?\s+)?(\w+)\s*:\s*(.+)", current, re.S
                    )
                    if field:
                        fields[field.group(1)] = " ".join(field.group(2).split())
                    current = ""
                    continue
                current += char
            found[name] = fields
    return found


def test_every_python_object_a_facade_holds_is_accounted_for():
    """An object handed out and edited in place is lost if the crate reads
    the value and never the object. `data/py_fields.toml` says, for every
    Python object a class carrying a crate value holds, how an edit to it
    reaches the value, and why a class with no value has none to reach."""
    tomllib = pytest.importorskip("tomllib")

    root = pathlib.Path(__file__).resolve().parents[2]
    table = tomllib.loads((root / "data" / "py_fields.toml").read_text())
    structs = _struct_fields(root / "python" / "src")
    holding = {
        name: [field for field, kind in fields.items() if re.search(r"\bPy<", kind)]
        for name, fields in structs.items()
    }
    holding = {name: held for name, held in holding.items() if held}

    problems = []
    for name in sorted(set(table) - set(holding)):
        problems.append(f"{name}: no #[pyclass] holding Python objects")
    for name, held in sorted(holding.items()):
        rows = table.get(name)
        if rows is None:
            problems.append(f"{name}: not listed")
            continue
        if rows.get("kind") == "facade-only":
            if not rows.get("reason"):
                problems.append(f"{name}: facade-only with no reason")
            for carried in ("inner", "stored"):
                if carried in structs[name]:
                    problems.append(f"{name}: has `{carried}`, so list its fields")
            continue
        for field in sorted(set(held) - set(rows)):
            problems.append(f"{name}.{field}: not listed")
        for field in sorted(set(rows) - set(held)):
            problems.append(f"{name}.{field}: no such Py field")
        for field, row in rows.items():
            kind = row.get("kind") if isinstance(row, dict) else None
            if kind == "identity":
                sync = row.get("sync")
                if not sync or (sync == "read live" and not row.get("why")):
                    problems.append(f"{name}.{field}: identity needs a sync or a why")
            elif kind in ("value", "cache"):
                if not row.get("note"):
                    problems.append(f"{name}.{field}: {kind} needs a note")
            else:
                problems.append(f"{name}.{field}: unknown kind {kind!r}")
    assert problems == [], "\n".join(problems)


# What each `kind = "value"` row of `data/py_fields.toml` costs: an object
# handed out, edited in place, then read through the crate. The answers are
# music21's.


def test_a_stored_instrument_edited_in_place_is_unbundled():
    # music21 puts the very instrument the note holds into the stream.
    note = m.Note("C4")
    note.storedInstrument = m.Violin()
    note.storedInstrument.instrumentName = "Fiddle"
    note.storedInstrument.midiProgram = 41
    chord = m.Chord("E4 G4")
    chord.storedInstrument = m.Flute()
    chord.storedInstrument.instrumentName = "Fife"
    line = m.Stream()
    line.insert(0.0, note)
    line.insert(1.0, chord)
    unbundled = m.unbundleInstruments(line)
    assert [
        (e.instrumentName, e.midiProgram)
        for e in unbundled
        if isinstance(e, m.Instrument)
    ] == [("Fiddle", 41), ("Fife", 73)]


def test_a_bend_edited_in_place_is_written():
    bend = m.FretBend(bendAlter=m.ChromaticInterval(2))
    bend.bendAlter.semitones = 3
    note = m.Note("C4", quarterLength=4.0)
    note.articulations.append(bend)
    measure = m.Measure()
    measure.append(note)
    written = m.to_musicxml(measure, make_notation=True)
    assert re.findall(r"<bend-alter>.*?</bend-alter>", written) == [
        "<bend-alter>3</bend-alter>"
    ]


def test_a_contributors_date_edited_in_place_is_kept():
    # music21 copies, pickles and compares the date objects themselves.
    contributor = m.Contributor(name="X", birth=1800, death=1850)
    contributor.birth.relevance = "approximate"
    assert copy.deepcopy(contributor).birth.relevance == "approximate"
    assert pickle.loads(pickle.dumps(contributor)).birth.relevance == "approximate"
    assert contributor != m.Contributor(name="X", birth=1800, death=1850)
    contributor.death.relevance = "uncertain"
    assert copy.deepcopy(contributor).death.relevance == "uncertain"


def _figured_line():
    line = m.FiguredBassLine(m.Key("C"), m.TimeSignature("4/4"))
    for name in ("C3", "F3", "G3", "C3"):
        line.addElement(m.Note(name, quarterLength=2.0), "")
    return line


def test_a_figured_bass_lines_meter_edited_in_place_is_written():
    line = _figured_line()
    line.inTime.ratioString = "2/4"
    written = line.generateBassLine()
    assert len(written.getElementsByClass("Measure")) == 4
    assert [
        ts.ratioString for ts in written.recurse().getElementsByClass("TimeSignature")
    ] == ["2/4"]


def test_a_figured_bass_lines_key_edited_in_place_is_written():
    # music21 writes `inKey.sharps` as it stands, but counts the figures in
    # the scale it built from the key when the line was made.
    line = _figured_line()
    line.inKey.sharps = 1
    written = line.generateBassLine()
    assert [k.sharps for k in written.recurse().getElementsByClass("KeySignature")] == [1]
    realization = line.realize()
    assert realization.getNumSolutions() == 105
    progression = realization.getAllPossibilityProgressions()[0]
    score = realization.generateRealizationFromPossibilityProgression(progression)
    signatures = score.recurse().getElementsByClass("KeySignature")
    assert {k.sharps for k in signatures} == {1}


def test_a_figured_bass_scale_edited_in_place_is_counted_in():
    scale = m.FiguredBassScale("C", "major")
    scale.realizerScale.tonic = m.Pitch("D")
    assert scale.getPitchNames("E3", "6") == ["E", "G", "C#"]
    # C is on no degree of D major until the key signature sharpens it.
    scale.keySig.sharps = 2
    assert scale.getPitchNames("C3", "4") == ["C", "F#"]
    assigned = m.FiguredBassScale("C", "major")
    assigned.realizerScale = m.MajorScale("D")
    assert assigned.getPitchNames("E3", "6") == ["E", "G", "C#"]


def test_a_volume_realized_in_a_stream_reads_its_dynamic():
    """A note's volume asks its note's context for the dynamic over it,
    and the note is read while the volume is asked, as in music21."""
    held = m.Stream()
    held.append(m.Dynamic("f"))
    first = m.Note("C4")
    held.append(first)
    held.append(m.Rest())
    second = m.Note("D4")
    held.append(second)
    for note in (first, second):
        assert note.volume.getRealized() == 0.992124
        assert note.volume.cachedRealizedStr == "0.99"


def test_an_appoggiaturas_size_edited_in_place_is_realized():
    appoggiatura = m.Appoggiatura()
    appoggiatura.size = m.ChromaticInterval(1)
    appoggiatura.size.semitones = 3
    before, _, _ = appoggiatura.realize(m.Note("C4", quarterLength=1.0))
    assert [n.nameWithOctave for n in before] == ["E-4"]


def test_a_voice_leading_quartets_notes_edited_in_place():
    # music21 works the intervals out when a note is set, and reads the
    # notes themselves everywhere else.
    quartet = m.VoiceLeadingQuartet(m.Note("C5"), m.Note("D5"), m.Note("A4"), m.Note("B4"))
    quartet.v1n1.pitch.nameWithOctave = "G4"
    assert repr(quartet) == (
        "<music21.voiceLeading.VoiceLeadingQuartet v1n1=G4, v1n2=D5, v2n1=A4, v2n2=B4>"
    )
    assert [i.name for i in quartet.vIntervals] == ["m3", "m3"]
    assert quartet.parallelMotion()
    assert quartet.voiceCrossing()
    assert quartet.voiceOverlap()

    closing = m.VoiceLeadingQuartet(
        m.Note("D5"), m.Note("C5"), m.Note("B4"), m.Note("C5"), key=m.Key("C")
    )
    closing.v2n2.pitch.name = "D"
    assert not closing.clausulaVera()


def test_a_voice_leading_quartets_key_edited_in_place():
    quartet = m.VoiceLeadingQuartet(
        m.Note("D5"), m.Note("C5"), m.Note("B4"), m.Note("C5"), key=m.Key("C")
    )
    assert quartet.clausulaVera()
    quartet.key.tonic = m.Pitch("G")
    assert not quartet.clausulaVera()


def test_what_a_facade_hands_out_is_built_without_an_import(monkeypatch):
    """Each object a facade builds is made as the class music21 has installed
    under its name, where there is one. Nothing is installed here, and asking
    must not send Python searching `sys.path` for music21 on every note."""
    m.Chord("C4 E4 G4").pitches
    asked = []

    class Watch:
        def find_spec(self, name, path=None, target=None):
            asked.append(name)

    monkeypatch.setattr(sys, "meta_path", [Watch(), *sys.meta_path])
    chord = m.Chord("C4 E4 G4")
    chord.pitches
    chord.notes
    m.Note("D4").duration
    m.Pitch("C#4").transpose("M3")
    assert asked == []


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_a_pitch_space_number_that_is_not_finite_is_refused(value):
    """music21 raises here, out of the `int()` its own conversion goes
    through. Answering instead is worse than failing: the cast these classes
    used read every one of these as nought, so a nonsense pitch came back as
    a plain C with nothing to say it was nonsense."""
    with pytest.raises(Exception):
        m.Pitch(ps=value)
    pitch = m.Pitch("A4")
    with pytest.raises(Exception):
        pitch.ps = value
    assert pitch.nameWithOctave == "A4"


def test_a_frequency_that_is_not_finite_is_refused():
    pitch = m.Pitch("A4")
    with pytest.raises(Exception):
        pitch.frequency = math.inf
    with pytest.raises(Exception):
        pitch.frequency = math.nan
    with pytest.raises(Exception):
        pitch.frequency = 0.0
    assert pitch.nameWithOctave == "A4"
    pitch.frequency = 880.0
    assert pitch.nameWithOctave == "A5"


@pytest.mark.parametrize("value", [math.nan, math.inf])
def test_an_interval_of_no_number_of_semitones_is_refused(value):
    with pytest.raises(ValueError):
        m.Interval(value)
    with pytest.raises(ValueError):
        m.ChromaticInterval(value)
    assert m.Interval(7).name == "P5"


def test_a_mark_of_no_tempo_divides_by_no_zero():
    """music21 divides sixty by the number and raises `ZeroDivisionError`.
    Answering an infinity instead put it into whatever arithmetic followed."""
    with pytest.raises(ZeroDivisionError):
        m.MetronomeMark(number=0).secondsPerQuarter()
    assert m.MetronomeMark(number=120).secondsPerQuarter() == 0.5


def test_importing_the_package_imports_no_music21():
    """Every exception here is built on music21's own, so building one
    imports music21 — the whole of it, half a second of it. Nothing asked for
    them at import, and they were built anyway; now they are not."""
    code = "import sys, music21_rs; print('music21' in sys.modules)"
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == "False"

    # Where music21 cannot be imported at all, as in this suite, an
    # exception stands on a plain `Exception` and importing nothing is no
    # feat. The submodule is where the question has teeth, so ask it there
    # too whenever it is checked out.
    submodule = pathlib.Path(__file__).resolve().parents[2] / "music21"
    if not (submodule / "music21" / "__init__.py").exists():
        return
    environment = dict(os.environ, PYTHONPATH=str(submodule))
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        env=environment,
    )
    assert done.stdout.strip() == "False", (
        "importing the package pulled music21 in, which it must not do: "
        "something builds an exception, or reaches music21, at import time"
    )


def test_sort_tuple_looks_for_no_music21(tmp_path):
    """`sortTuple` asked music21 whether the element was one of its own by
    importing `music21.base` and `music21.sorting`: standing alone, with
    music21 absent, every call searched the path for it again, about 90
    microseconds a call. Counts the searches after a first call."""
    code = """
import sys
import music21_rs as m

class Counting:
    asked = []
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] == 'music21':
            self.asked.append(name)
        return None

s = m.Stream()
n = m.Note('C4')
s.append(n)
n.sortTuple()
counting = Counting()
sys.meta_path.insert(0, counting)
for i in range(3):
    n.sortTuple()
print(counting.asked)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "[]"


def test_an_exception_is_the_class_music21_keeps_under_that_name():
    # The module string is what `install_into_music21` leaves music21 holding,
    # and what a traceback prints.
    assert m.PitchException.__module__ == "music21.pitch"
    assert m.ChordException.__module__ == "music21.chord"
    assert m.IntervalNetworkException.__module__ == "music21.scale.intervalNetwork"
    assert m.PitchException is m.PitchException
    with pytest.raises(AttributeError):
        m.NoSuchException


def test_an_interval_network_realizes_a_scale_on_any_degree():
    net = m.IntervalNetwork(["M2", "M2", "m2", "M2", "M2", "M2", "m2"])
    assert [str(p) for p in net.realizePitch("c#", 7)] == [
        "D3", "E3", "F#3", "G3", "A3", "B3", "C#4", "D4",
    ]
    pitches, nodes = net.realize("c4", 1)
    assert [str(n) for n in nodes] == [
        "Terminus.LOW", "0", "1", "2", "3", "4", "5", "Terminus.HIGH",
    ]
    assert net.getRelativeNodeDegree("e-2", 1, "d3") == 7
    assert str(net.find(["g", "a", "b", "d", "f#"])[0][1]) == "G"
    assert repr(net.nodes[m.Terminus.LOW]) == (
        "<music21.scale.intervalNetwork.Node id=Terminus.LOW>"
    )
    assert repr(net.edges[0]) == (
        "<music21.scale.intervalNetwork.Edge Direction.BI M2 "
        "[(Terminus.LOW, 0), (0, Terminus.LOW)]>"
    )


def test_a_melodic_minor_network_comes_down_another_way():
    net = m.IntervalNetwork()
    net.fillMelodicMinor()
    assert str(net.getPitchFromNodeDegree("c4", 1, 6, m.Direction.DESCENDING)) == "A-4"
    assert str(net.nextPitch("c4", 1, "c5", direction=m.Direction.DESCENDING)) == "B-4"
    assert net.getNeighborNodeIds("c4", 1, "c#") == (m.Terminus.HIGH, 0)


def test_a_weighted_network_draws_from_the_generator_given():
    n1 = m.Node(id=1, degree=1, weight=1000000)
    n2 = m.Node(id=2, degree=1, weight=1)
    e1 = m.Edge("m3", id=1)
    e2 = m.Edge("m3", id=2)
    net = m.IntervalNetwork()
    _, node = net.weightedSelection([e1, e2], [n1, n2], randomGenerator=lambda: 0.9999999)
    assert node.id == 2


def test_an_abstract_scale_hands_out_the_wheels_own_network():
    net = m.MajorScale("g").abstract._net
    assert isinstance(net, m.IntervalNetwork)
    assert sorted(net.edges.keys()) == [0, 1, 2, 3, 4, 5, 6]
    assert [str(p) for p in net.realizePitch("D5")][:3] == ["D5", "E5", "F#5"]


def test_a_note_is_drawn_with_a_style_of_the_wheels_own():
    # Where there is no music21 to lend its own, as in this suite.
    note = m.Note("C4")
    note.style.color = "blue"
    assert type(note.style).__name__ == "NoteStyle" and note.hasStyleInformation
    style = m.Style()
    assert (style.units, style.hideObjectOnPrint, style.absoluteY) == ("tenths", False, None)
    style.absoluteY = "below"
    assert style.absoluteY == -70
    with pytest.raises(m.TextFormatException):
        style.enclosure = "parabola"


def test_the_wheels_objects_pickle_without_music21():
    import pickle

    for thing in (m.Note("C4"), m.Chord("C4 E4 G4"), m.Key("a"), m.Rest(1.5), m.Style()):
        # What it *is* comes back, not necessarily the very class: where
        # music21 is there to be held by, `_thawed` answers the subclass
        # music21's own streams will hold -- still one of this package's,
        # and the only kind a score read out of music21's pickle cache can
        # come back as.
        assert isinstance(pickle.loads(pickle.dumps(thing)), type(thing))
    assert pickle.loads(pickle.dumps(m.Chord("C4 E4 G4"))) == m.Chord("C4 E4 G4")


def test_a_metric_modulation_moves_a_number_to_another_note_value():
    # Each answer read off music21 11.0.0b9.
    modulation = m.MetricModulation()
    modulation.oldMetronome = m.MetronomeMark(number=60, referent="quarter")
    modulation.newReferent = "half"
    assert modulation.number == 60
    assert modulation.newMetronome.getQuarterBPM() == 120
    equal = m.MetricModulation()
    equal.newMetronome = m.MetronomeMark(number=60)
    equal.setEqualityByReferent(None, "half")
    assert equal.oldMetronome.number == 30
    with pytest.raises(m.MetricModulationException):
        equal.oldMetronome = "sixty"


def test_an_instrument_starts_out_as_music21s_class_does():
    # Each answer read off music21 11.0.0b9.
    piano = m.Piano()
    assert repr(piano) == "<music21.instrument.Piano 'Piano'>"
    assert piano.midiProgram == 0 and piano.lowestNote.nameWithOctave == "A0"
    assert isinstance(piano, m.KeyboardInstrument) and isinstance(piano, m.Instrument)
    clarinet = m.fromString("Clarinet in A")
    assert isinstance(clarinet, m.Clarinet) and isinstance(clarinet, m.WoodwindInstrument)
    assert clarinet.instrumentName == "Clarinet in A"
    assert clarinet.transposition.directedName == "m-3"
    assert type(m.instrumentFromMidiProgram(56)).__name__ == "Trumpet"
    assert m.Triangle().percMapPitch == 81
    assert m.Violin().autoAssignMidiChannel([0, 1]) == 2
    assert m.ensembleNameBySize(3) == "trio"
    with pytest.raises(m.InstrumentException):
        m.fromString("kazoo concerto")


def test_fresh_instrument_ids_are_counted_not_drawn():
    piano, violin = m.Piano(), m.Violin()
    piano.partIdRandomize()
    violin.partIdRandomize()
    piano.instrumentIdRandomize()
    assert piano.partId != violin.partId
    for given, prefix in ((piano.partId, "P"), (violin.partId, "P"), (piano.instrumentId, "I")):
        assert given[0] == prefix and len(given) == 33
        int(given[1:], 16)
    assert int(violin.partId[1:], 16) == int(piano.partId[1:], 16) + 1

    # Counted after a prefix drawn once per process, so two processes
    # writing a score each do not both name their first part the same.
    code = "import music21_rs as m; p = m.Piano(); p.partIdRandomize(); print(p.partId)"
    firsts = {
        subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        ).stdout.strip()
        for _ in range(2)
    }
    assert len(firsts) == 2


def test_a_note_a_scale_stands_twice_is_read_as_its_lowest_degree():
    # Rag Marwa's A is its fifth degree and its seventh, and its D- coming
    # down is its second and its seventh.
    marwa = m.RagMarwa("c4")
    for _ in range(20):
        assert marwa.getScaleDegreeFromPitch("A1", m.Direction.ASCENDING) == 5
        assert marwa.getScaleDegreeFromPitch("D-3", m.Direction.DESCENDING) == 2
        assert str(marwa.nextPitch("A1", m.Direction.ASCENDING)) == "B1"
        assert str(marwa.nextPitch("D-2", m.Direction.DESCENDING)) == "C2"


def test_a_figured_bass_segment_voices_as_music21s_does():
    # Each answer read off music21 11.0.0b9.
    dominant = m.Segment(m.Note("G2"), "7")
    assert dominant.pitchNamesInChord == ["G", "B", "D", "F"]
    voicings = dominant.allCorrectSinglePossibilities()
    assert len(voicings) == 8
    assert [p.nameWithOctave for p in voicings[7]] == ["B5", "F5", "D5", "G2"]
    tonic = m.Segment(m.Note("C3"), "")
    pairs = list(dominant.resolveDominantSeventhSegment(tonic))
    assert len(pairs) == 7
    assert [p.nameWithOctave for p in pairs[0][1]] == ["E3", "C3", "C3", "C3"]
    scale = m.FiguredBassScale("d", "minor")
    assert scale.getPitchNames("C#3", "-7") == ["C#", "E", "G", "B--"]
    crossing = tuple(m.Pitch(name) for name in ("C5", "G5", "E4", "C4"))
    assert m.voiceCrossing(crossing)
    rules = m.Rules()
    rules.partMovementLimits.append((1, 2))
    assert m.Segment(fbRules=rules).fbRules.partMovementLimits == [(1, 2)]


class _Restarting:
    """An iterator that starts again when asked its length, as music21's
    StreamIterator does."""

    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def __iter__(self):
        self.index = 0
        return self

    def __next__(self):
        if self.index >= len(self.items):
            raise StopIteration
        self.index += 1
        return self.items[self.index - 1]

    def __len__(self):
        self.index = 0
        return len(self.items)


def test_an_iterator_that_restarts_is_read_once():
    notes = [m.Note(name) for name in ("C4", "E4", "G4")]
    chord = m.Chord(_Restarting(notes))
    assert [p.nameWithOctave for p in chord.pitches] == ["C4", "E4", "G4"]


@pytest.mark.parametrize(
    ("tonic", "mode", "scale"),
    [("E-", "major", "MajorScale"), ("c", "minor", "MinorScale"), ("d", "dorian", "DorianScale")],
)
def test_a_key_answers_as_the_scale_of_its_mode(tonic, mode, scale):
    # music21's Key is a DiatonicScale, and answers every scale question
    # as the scale of its mode does.
    key = m.Key(tonic, mode)
    same = getattr(m, scale)(tonic.upper())
    asks = [
        lambda s: s.getPitches(),
        lambda s: s.getPitches("C4", "C6"),
        lambda s: s.getTonic(),
        lambda s: s.getDominant(),
        lambda s: s.getLeadingTone(),
        lambda s: s.nextPitch("F4"),
        lambda s: s.nextPitch("F4", direction="descending"),
        lambda s: s.pitchesFromScaleDegrees([1, 3, 5]),
        lambda s: s.intervalBetweenDegrees(1, 5),
        lambda s: s.getDegreeMaxUnique(),
        lambda s: s.isNext("F4", "E-4"),
        lambda s: s.getChord("C4", "C5"),
        lambda s: s.match(["C", "D", "E-"]),
        lambda s: s.findMissing(["C", "D"]),
        lambda s: s.extractPitchList(["C", "D"]),
        lambda s: s.getRelativeMinor(),
        lambda s: s.getRelativeMajor(),
        lambda s: s.getParallelMinor(),
        lambda s: s.getParallelMajor(),
        lambda s: s.chord,
        lambda s: s.isConcrete,
    ]
    for ask in asks:
        assert repr(ask(key)) == repr(ask(same))


def test_a_key_derives_keys_and_numerals_in_itself():
    minor = m.Key("c")
    assert repr(minor.derive(["C", "D", "E-"])) == "<music21.key.Key of G major>"
    assert [repr(k) for k in minor.deriveAll(["C", "D", "E-"])] == [
        "<music21.key.Key of G major>",
        "<music21.key.Key of C major>",
    ]
    assert repr(minor.deriveRanked(["C", "D", "E-"])[0][1]).startswith("<music21.key.Key of")
    assert repr(m.Key("E-").romanNumeral(5)) == "<music21.roman.RomanNumeral V in E- major>"


def test_a_scale_builds_its_chord_without_music21():
    chord = m.MajorScale("E-").getChord("E-4", "B-4")
    assert repr(chord) == "<music21.chord.Chord E-4 F4 G4 A-4 B-4>"


@pytest.mark.parametrize(
    ("degree", "key_or_scale", "figure"),
    [
        (2, lambda: m.Key("C", "dorian"), "II"),
        (3, lambda: m.Key("C", "lydian"), "III"),
        (2, lambda: m.Key("C"), "ii"),
        (2, lambda: m.Key("c"), "ii"),
        (4, lambda: m.Key("c"), "iv"),
        (2, lambda: m.MajorScale("C"), "ii"),
        (2, lambda: m.MinorScale("C"), "ii"),
        (2, lambda: "C", "ii"),
        (6, lambda: "E-", "vi"),
        (5, lambda: None, "V"),
    ],
)
def test_a_degree_is_written_in_the_case_music21_writes_it(degree, key_or_scale, figure):
    # music21 lowers a degree's numeral in a major or minor key alone; a
    # modal key keeps it upper case, and so a major triad.
    assert m.RomanNumeral(degree, key_or_scale()).figure == figure


def test_an_interval_hands_back_notes_without_music21():
    interval = m.Interval(m.Pitch("C4"), m.Pitch("E4"))
    assert repr(interval.noteStart) == "<music21.note.Note C>"
    assert repr(interval.noteEnd) == "<music21.note.Note E>"
    assert interval.noteStart.pitch is interval.pitchStart


def test_additive_meters_divide_their_beats_as_music21_does():
    meter = m.TimeSignature("2+3/8")
    assert [d.quarterLength for d in meter.beatDivisionDurations] == [0.5, 0.5]
    assert [d.quarterLength for d in meter.beatSubDivisionDurations] == [0.25] * 4
    with pytest.raises(m.TimeSignatureException):
        m.TimeSignature("2/4+3/8").beatDivisionDurations
    with pytest.raises(m.TimeSignatureException):
        m.TimeSignature("2/4+3/8").beatSubDivisionDurations


@pytest.mark.parametrize("figure", ["C#-7", "A-#9", "F#-7/E"])
def test_a_chord_symbol_root_no_pitch_spells_is_an_accidental_error(figure):
    with pytest.raises(m.AccidentalException):
        m.ChordSymbol(figure)


def test_a_chord_symbol_reads_degrees_as_python_reads_numbers():
    # music21 hands `-7` to Python's int, which takes the sign: a flat seventh.
    added = m.ChordSymbol("Cb-7").chordStepModifications
    assert [(mod.degree, mod.interval.semitones) for mod in added] == [(7, -1)]


@pytest.mark.parametrize(
    ("figure", "root", "bass", "inversion"),
    [
        ("A10/C", "A3", "C2", 1),
        ("B-10/D", "B-3", "D2", 1),
        ("Ab10/F#", "A3", "F#2", 6),
        ("C5/G", "C4", "G3", 2),
        ("B-5/E", "B-3", "E2", 5),
    ],
)
def test_a_chord_symbol_keeps_the_root_and_bass_music21_voices(figure, root, bass, inversion):
    # music21's root and bass are its own objects, moved with the chord, and
    # need not be the first note of their name.
    symbol = m.ChordSymbol(figure)
    assert symbol.root().nameWithOctave == root
    assert symbol.bass().nameWithOctave == bass
    assert symbol.inversion() == inversion


MUSICXML = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part-list>
    <score-part id="P1"><part-name>Flute</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>2</divisions>
        <key><fifths>2</fifths><mode>major</mode></key>
        <time><beats>2</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <note><pitch><step>D</step><octave>4</octave></pitch>
        <duration>2</duration><voice>1</voice><type>quarter</type></note>
      <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch>
        <duration>1</duration><voice>1</voice><type>eighth</type></note>
      <note><chord/><pitch><step>A</step><octave>4</octave></pitch>
        <duration>1</duration><voice>1</voice><type>eighth</type></note>
      <note><rest/><duration>1</duration><voice>1</voice><type>eighth</type></note>
    </measure>
  </part>
</score-partwise>
"""


def test_musicxml_is_read_into_the_wheels_own_streams():
    score = m.from_musicxml(MUSICXML)
    assert type(score).__name__ == "Score"
    (part,) = score.parts
    assert part.partName == "Flute"
    (measure,) = part.getElementsByClass("Measure")
    assert measure.number == 1
    kinds = [type(element).__name__ for element in measure]
    assert kinds == ["TrebleClef", "Key", "TimeSignature", "Note", "Chord", "Rest"]
    note, chord, rest = list(measure)[3:]
    assert note.nameWithOctave == "D4"
    assert [pitch.nameWithOctave for pitch in chord.pitches] == ["F#4", "A4"]
    assert measure.elementOffset(chord) == 1.0
    assert rest.quarterLength == 0.5


def test_what_is_read_is_written_back_as_musicxml():
    written = m.to_musicxml(m.from_musicxml(MUSICXML), encoding_date="2026-01-01")
    assert "<encoding-date>2026-01-01</encoding-date>" in written
    assert "<part-name>Flute</part-name>" in written
    assert "<fifths>2</fifths>" in written
    assert written.count("<note>") == 4
    assert "<chord />" in written
    # And what was written reads back the same.
    again = m.to_musicxml(m.from_musicxml(written), encoding_date="2026-01-01")
    assert again == written


def test_a_lyric_keeps_how_it_is_drawn_through_musicxml():
    sung = MUSICXML.replace(
        "<duration>2</duration><voice>1</voice><type>quarter</type></note>",
        "<duration>2</duration><voice>1</voice><type>quarter</type>"
        '<lyric number="1" justify="left" placement="below">'
        "<syllabic>single</syllabic><text>la</text></lyric></note>",
    )
    score = m.from_musicxml(sung)
    assert (
        '<lyric justify="left" name="1" number="1" placement="below">'
        in m.to_musicxml(score)
    )
    # The lyric's style says the same, and what is written there is written
    # out.
    note = [e for e in score.parts[0].getElementsByClass("Measure")[0]][3]
    lyric = note.lyrics[0]
    assert lyric.hasStyleInformation
    assert lyric.style.justify == "left"
    assert lyric.style.placement == "below"
    lyric.style.justify = "right"
    assert 'justify="right"' in m.to_musicxml(score)


def test_loose_notes_are_written_once_their_notation_is_made():
    part = m.Part()
    part.insert(0, m.TimeSignature("3/4"))
    for offset, (name, length) in enumerate(
        [("C4", 1), ("D4", 1), ("F#4", 1), ("F4", 1)]
    ):
        part.insert(offset, m.Note(name, quarterLength=length))
    # A half note running past the second barline.
    part.insert(4, m.Note("G4", quarterLength=3))
    part.insert(8, m.Note("A4", quarterLength=0.5))
    part.insert(8.5, m.Note("B4", quarterLength=0.5))

    # As it stands it has no measures, and is refused as music21 refuses it.
    with pytest.raises(Exception):
        m.to_musicxml(part)

    written = m.to_musicxml(part, make_notation=True)
    assert written.count("<measure ") == 3
    # The note across the barline is cut and tied.
    assert written.count('<tie type="start" />') == 1
    assert written.count('<tie type="stop" />') == 1
    # The gap before the last two notes is a rest that is not printed.
    assert 'print-object="no"' in written
    # F natural after F sharp is given its natural, and the eighths a beam.
    assert "<accidental>natural</accidental>" in written
    assert '<beam number="1">begin</beam>' in written
    # The part handed in is left as it was.
    assert len(list(part.getElementsByClass("Measure"))) == 0


def test_making_notation_leaves_a_notated_score_as_it_reads():
    read = m.from_musicxml(MUSICXML)
    plain = m.to_musicxml(read, encoding_date="2026-01-01")
    made = m.to_musicxml(read, encoding_date="2026-01-01", make_notation=True)
    assert made.count("<note>") == plain.count("<note>") == 4
    assert made.count("<measure ") == 1


def test_a_document_that_is_not_musicxml_is_refused():
    with pytest.raises(m.StreamException):
        m.from_musicxml("<html></html>")


def measures_of(stream):
    return list(stream.getElementsByClass("Measure"))


def pitches_of(stream):
    return [
        pitch.nameWithOctave
        for measure in measures_of(stream)
        for element in measure
        if type(element).__name__ in ("Note", "Chord")
        for pitch in element.pitches
    ]


def test_every_reader_is_exported():
    for name in (
        "from_musicxml",
        "from_abc",
        "from_abc_number",
        "from_midi",
        "from_tiny_notation",
        "from_humdrum",
        "from_mei",
        "from_roman_text",
        "from_tsv",
        "from_clercq_temperley",
        "from_noteworthy",
        "from_nwc",
        "from_musedata",
        "from_capella",
        "from_volpiano",
    ):
        assert name in m.__all__


ABC_TUNES = """X:1
T:One
M:2/4
L:1/4
K:G
G A | B c |

X:2
T:Two
M:3/4
L:1/4
K:D
D E F | A3 |
"""


def test_abc_is_read_into_a_score_of_parts_and_measures():
    score = m.from_abc("X:1\nT:Scale\nM:2/4\nL:1/4\nK:G\nG A | B c | d e |\n")
    assert type(score).__name__ == "Score"
    (part,) = score.parts
    measures = measures_of(part)
    assert [measure.number for measure in measures] == [1, 2, 3]
    assert [type(element).__name__ for element in measures[0]] == [
        "TrebleClef",
        "Key",
        "TimeSignature",
        "Note",
        "Note",
    ]
    assert pitches_of(part) == ["G4", "A4", "B4", "C5", "D5", "E5"]


def test_several_abc_tunes_are_an_opus_and_one_can_be_read_by_number():
    opus = m.from_abc(ABC_TUNES)
    assert type(opus).__name__ == "Opus"
    first, second = list(opus)
    assert type(first).__name__ == type(second).__name__ == "Score"
    assert pitches_of(first.parts[0]) == ["G4", "A4", "B4", "C5"]
    assert pitches_of(second.parts[0]) == ["D4", "E4", "F#4", "A4"]
    score = m.from_abc_number(ABC_TUNES, 2)
    assert type(score).__name__ == "Score"
    assert pitches_of(score.parts[0]) == ["D4", "E4", "F#4", "A4"]
    with pytest.raises(m.StreamException):
        m.from_abc_number(ABC_TUNES, 3)


def vlq(number):
    out = [number & 0x7F]
    number >>= 7
    while number:
        out.insert(0, (number & 0x7F) | 0x80)
        number >>= 7
    return bytes(out)


def midi_file(*tracks):
    def track(events):
        body = b"".join(vlq(delta) + event for delta, event in events)
        body += vlq(0) + b"\xff\x2f\x00"
        return b"MTrk" + len(body).to_bytes(4, "big") + body

    header = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big")
    header += len(tracks).to_bytes(2, "big") + (480).to_bytes(2, "big")
    return header + b"".join(track(events) for events in tracks)


def test_midi_is_read_from_bytes_into_measures_of_notes_and_chords():
    conductor = [(0, b"\xff\x58\x04\x03\x02\x18\x08"), (0, b"\xff\x51\x03\x07\xa1\x20")]
    piano = [(0, b"\xff\x03\x05Piano"), (0, b"\xc0\x00")]
    for key in (60, 62, 64, 65):
        piano += [(0, bytes([0x90, key, 80])), (480, bytes([0x80, key, 0]))]
    piano += [(0, b"\x90\x3c\x50"), (0, b"\x90\x40\x50"), (960, b"\x80\x3c\x00"), (0, b"\x80\x40\x00")]
    drums = [(0, b"\xff\x03\x05Drums"), (0, b"\x99\x24\x64"), (480, b"\x89\x24\x00")]
    score = m.from_midi(midi_file(conductor, piano, drums))
    assert type(score).__name__ == "Score"
    keys, strokes = score.parts
    first, second = measures_of(keys)
    kinds = [type(element).__name__ for element in first]
    assert kinds == ["Piano", "TrebleClef", "MetronomeMark", "TimeSignature", "Note", "Note", "Note"]
    assert first.getElementsByClass("MetronomeMark")[0].number == 120
    assert pitches_of(keys) == ["C4", "D4", "E4", "F4", "C4", "E4"]
    assert type(list(second)[1]).__name__ == "Chord"
    # A stroke with no pitch has no class here; its measure keeps the rest
    # after it, then its closing barline.
    (drum_measure,) = measures_of(strokes)
    assert [type(element).__name__ for element in drum_measure][-2:] == ["Rest", "Barline"]
    assert pitches_of(strokes) == []


def test_a_score_is_written_as_abc_and_read_back():
    tune = "X:1\nT:Scale\nM:4/4\nL:1/4\nK:G\nGABc|defg|a4|]\n"
    written = m.to_abc(m.from_abc(tune))
    # The title comes back now that a score carries its metadata; the
    # barline style is still not kept.
    assert written.startswith("X:1\nT:Scale\nM:4/4\nL:1/4\nK:G\n"), written
    assert "G A B c | d e f g | a4 |" in written
    assert m.to_abc(m.from_abc(written)) == written
    assert "L:1/8" in m.to_abc(m.from_abc(tune), unit_length=(1, 8))


def test_noteworthy_text_is_read_into_a_part_per_staff():
    score = m.from_noteworthy(
        "!NoteWorthyComposer(2.0)\n|AddStaff|Name:\"Upper\"\n|Key|Signature:Bb\n"
        "|Note|Dur:Half|Pos:0\n|Note|Dur:Half|Pos:#0\n|Bar\n"
        "|AddStaff|\n|Clef|Type:Bass\n|Chord|Dur:Whole|Pos:-1,1,3\n"
    )
    upper, lower = score.parts
    # A position counts from the middle line: the key's flat, then a sharp
    # written over it.
    assert pitches_of(upper) == ["B-4", "B#4"]
    assert pitches_of(lower) == ["C3", "E3", "G3"]
    # music21 keeps the quotation marks round a staff's name.
    assert upper.partName == '"Upper"'


def test_a_binary_noteworthy_file_is_read_compressed_or_not():
    import pathlib
    import zlib

    nwctxt = pathlib.Path(__file__).parents[2] / "music21" / "music21" / "noteworthy"
    if not nwctxt.is_dir():
        pytest.skip("music21's NoteWorthy files are not here")
    plain = (nwctxt / "cuthbert_test1_uncompressed.nwc").read_bytes()
    score = m.from_nwc(plain)
    assert len(score.parts) == 4
    squeezed = b"[NWZ]\x00" + zlib.compress(plain)
    assert pitches_of(m.from_nwc(squeezed).parts[0]) == pitches_of(score.parts[0])


MUSEDATA = "\n".join([
    "",
    "",
    "",
    "01/01/01 x",
    "WK#:1 MV#:1",
    "source",
    "Work",
    "Movement",
    "Flute",
    "1 0",
    "Group memberships: score",
    "score: part 1 of 1",
    "$  K:-1   Q:2   T:2/4   C:4",
    "C5     2        q     u",
    "Bf4    2        q     u",
    "measure 2",
    "A4     4        h     u",
    "/END",
])


def test_musedata_is_read_from_one_file_or_several():
    score = m.from_musedata(MUSEDATA)
    (part,) = score.parts
    assert part.partName == "Flute"
    assert pitches_of(part) == ["C5", "B-4", "A4"]
    assert len(m.from_musedata([MUSEDATA, MUSEDATA]).parts) == 2



def test_a_musedata_slur_is_in_its_part():
    # music21's `musedataPartToStreamPart` puts each slur in the part.
    slurred = MUSEDATA.replace("C5     2        q     u", "C5     2        q     u        (")
    slurred = slurred.replace("A4     4        h     u", "A4     4        h     u        )")
    (part,) = m.from_musedata(slurred).parts
    slurs = list(part.recurse().getElementsByClass("Slur"))
    assert [[n.nameWithOctave for n in slur.getSpannedElements()] for slur in slurs] == [
        ["C5", "A4"]
    ]

CAPELLA = (
    '<score xmlns="http://www.capella.de/CapXML/2.0"><systems><system><staves>'
    '<staff layout="S"><voices><voice><noteObjects>'
    '<clefSign clef="treble"/><timeSign time="2/4"/>'
    '<chord><duration base="1/4"/><heads><head pitch="C5"/></heads></chord>'
    '<chord><duration base="1/4"/><heads><head pitch="E5"><alter step="-1"/></head>'
    '</heads></chord>'
    '</noteObjects></voice></voices></staff></staves></system></systems></score>'
)


def test_capella_is_read_from_its_document_or_its_archive():
    import io
    import zipfile

    (part,) = m.from_capella(CAPELLA).parts
    # Capella writes its octaves one higher.
    assert pitches_of(part) == ["C4", "E-4"]
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("score.xml", CAPELLA)
    (again,) = m.from_capella(packed.getvalue()).parts
    assert pitches_of(again) == pitches_of(part)


def test_a_file_that_is_not_noteworthy_is_refused():
    with pytest.raises(m.StreamException):
        m.from_noteworthy("|Note|Dur:4th|Pos:1\n")


def test_volpiano_is_read_and_written_back():
    part = m.from_volpiano("1---c--d---fg---3--wE")
    assert type(part).__name__ == "Part"
    assert pitches_of(part) == ["C4", "D4", "F4", "G4", "E-4"]
    # Written back whole: the barline as `----3` and the neume joining
    # `fg`, which is music21's own answer for the same string. Both were
    # lost before the package had a class for a barline or a spanner.
    assert m.to_volpiano(part) == "1---c-d-fg----3wE-"
    assert [type(s).__name__ for s in part.spannerBundle] == ["Neume"]
    bars = part.getElementsByClass("Measure")
    assert [b.rightBarline.type if b.rightBarline else None for b in bars] == [
        "regular",
        None,
    ]


def test_a_score_is_written_as_midi_and_read_back():
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 d e~ e g1")
    written = m.to_midi(part)
    assert written[:4] == b"MThd"
    # A conductor track and the part's own.
    assert int.from_bytes(written[10:12], "big") == 2
    again = m.from_midi(written)
    # The tied notes sound as one.
    (read,) = again.parts
    assert pitches_of(read) == ["C4", "D4", "E4", "G4"]


def test_a_file_that_is_not_midi_is_refused():
    with pytest.raises(m.StreamException):
        m.from_midi(b"not a MIDI file")


def test_tiny_notation_is_read_into_a_part_of_measures():
    part = m.from_tiny_notation("tinyNotation: 3/4 E4 r f# g trip{b-8 a g} c'2.")
    assert type(part).__name__ == "Part"
    measures = measures_of(part)
    assert len(measures) == 3
    first = list(measures[0])
    assert [type(element).__name__ for element in first] == [
        "TrebleClef",
        "TimeSignature",
        "Note",
        "Rest",
        "Note",
    ]
    # Upper case is the octave below middle C; the number is the length.
    assert pitches_of(part) == ["E3", "F#4", "G4", "B-4", "A4", "G4", "C5"]
    triplet = list(measures[1])[1]
    assert triplet.duration.tuplets[0].numberNotesActual == 3
    assert triplet.quarterLength == pytest.approx(1 / 3)


def test_humdrum_is_read_with_a_part_for_each_spine():
    score = m.from_humdrum(
        "**kern\t**kern\n*clefF4\t*clefG2\n*M2/4\t*M2/4\n"
        "=1\t=1\n4C\t4c\n4D\t4d\n=2\t=2\n2E\t2e\n==\t==\n*-\t*-\n"
    )
    upper, lower = score.parts
    # The last spine in the file is the first part.
    assert type(measures_of(upper)[0].getElementsByClass("Clef")[0]).__name__ == "TrebleClef"
    assert type(measures_of(lower)[0].getElementsByClass("Clef")[0]).__name__ == "BassClef"
    assert [measure.number for measure in measures_of(upper)] == [1, 2]
    assert pitches_of(upper) == ["C4", "D4", "E4"]
    assert pitches_of(lower) == ["C3", "D3", "E3"]


MEI = """<mei xmlns="http://www.music-encoding.org/ns/mei"><music><score>
<scoreDef meter.count="2" meter.unit="4">
  <staffGrp>
    <staffDef n="1" clef.shape="G" clef.line="2"/>
    <staffDef n="2" clef.shape="F" clef.line="4"/>
  </staffGrp>
</scoreDef>
<section>
  <measure n="1">
    <staff n="1"><layer n="1"><note pname="c" oct="5" dur="4"/><note pname="e" oct="5" dur="4" accid="f"/></layer></staff>
    <staff n="2"><layer n="1"><chord dur="2"><note pname="c" oct="3"/><note pname="g" oct="3"/></chord></layer></staff>
  </measure>
  <measure n="2">
    <staff n="1"><layer n="1"><rest dur="2"/></layer></staff>
    <staff n="2"><layer n="1"><note pname="c" oct="3" dur="2"/></layer></staff>
  </measure>
</section>
</score></music></mei>"""


def test_mei_is_read_with_a_part_for_each_staff():
    upper, lower = m.from_mei(MEI).parts
    assert [measure.number for measure in measures_of(upper)] == [1, 2]
    # Every layer is a voice.
    (voice,) = measures_of(upper)[0].getElementsByClass("Voice")
    assert [note.nameWithOctave for note in voice.notes] == ["C5", "E-5"]
    (rest,) = measures_of(upper)[1].getElementsByClass("Voice")[0]
    assert type(rest).__name__ == "Rest"
    (chord,) = measures_of(lower)[0].getElementsByClass("Voice")[0]
    assert [pitch.nameWithOctave for pitch in chord.pitches] == ["C3", "G3"]


def test_roman_text_is_read_as_chords_carrying_their_figures():
    score = m.from_roman_text("Title: Test\nTime Signature: 3/4\nm1 G: I b3 V6\nm2 I\nm3 NC\n")
    (part,) = score.parts
    first, second, third = measures_of(part)
    key = first.getElementsByClass("Key")[0]
    assert (key.tonic.name, key.mode) == ("G", "major")
    chords = list(first.getElementsByClass("Chord"))
    assert [chord.lyric for chord in chords] == ["G: I", "V6"]
    assert [first.elementOffset(chord) for chord in chords] == [0.0, 2.0]
    assert [pitch.name for pitch in chords[1].pitches] == ["F#", "A", "D"]
    assert chords[1].quarterLength == 1.0
    assert [pitch.name for pitch in second.getElementsByClass("Chord")[0].pitches] == ["G", "B", "D"]
    assert [type(element).__name__ for element in third] == ["NoChord", "Rest"]
    assert [type(chord).__name__ for chord in chords] == ["RomanNumeral", "RomanNumeral"]
    assert [chord.figure for chord in chords] == ["I", "V6"]


def test_a_dcml_table_is_read_and_written():
    table = (
        "chord\tmeasure\tbeat\ttimesig\tglobal_key\tlocal_key\tnumeral\n"
        "I\t1\t1.0\t4/4\tC\tC\tI\n"
        "V\t1\t3.0\t4/4\tC\tC\tV\n"
        "I\t2\t1.0\t4/4\tC\tC\tI\n"
    )
    score = m.from_tsv(table)
    (part,) = score.parts
    first, second = measures_of(part)
    chords = list(first.getElementsByClass("Chord"))
    assert [chord.figure for chord in chords] == ["I", "V"]
    assert [first.elementOffset(chord) for chord in chords] == [0.0, 2.0]
    assert [chord.quarterLength for chord in chords] == [2.0, 2.0]
    assert [pitch.name for pitch in chords[1].pitches] == ["G", "B", "D"]
    # music21 gives the last chord what is left of the part, which for a
    # table whose last measure holds one chord is nothing at all.
    assert second.getElementsByClass("Chord")[0].quarterLength == 0.0
    written = m.to_tsv(score, dcml_version=1).splitlines()
    assert written[0].split("\t")[:3] == ["chord", "altchord", "measure"]
    assert written[1].split("\t")[:6] == ["I", "", "1", "1.0", "", "4/4"]
    assert len(written) == 4
    with pytest.raises(ValueError):
        m.from_tsv(table, dcml_version=3)
def test_a_rock_corpus_analysis_is_read_as_a_part_of_chords():
    part = m.from_clercq_temperley("% Simple Gifts\nVr: I | I IV |\nS: [A] $Vr\n")
    assert type(part).__name__ == "Part"
    first, second = measures_of(part)
    key = first.getElementsByClass("Key")[0]
    assert (key.tonic.name, key.mode) == ("A", "major")
    assert first.getElementsByClass("TimeSignature")[0].ratioString == "4/4"
    (held,) = first.getElementsByClass("Chord")
    assert [pitch.nameWithOctave for pitch in held.pitches] == ["A4", "C#5", "E5"]
    assert held.lyric == "I\nVr"
    assert held.quarterLength == 4.0
    assert held.tie.type == "start"
    chords = list(second.getElementsByClass("Chord"))
    assert [chord.figure for chord in chords] == ["I", "IV"]
    assert [chord.quarterLength for chord in chords] == [2.0, 2.0]
    assert chords[0].tie.type == "stop"
    assert chords[1].tie is None


def test_roman_numerals_are_written_as_roman_text():
    analysis = "Time Signature: 3/4\nm1 G: I b3 V6\nm2 I\n"
    written = m.to_roman_text(m.from_roman_text(analysis))
    assert written.startswith("Composer: Composer unknown\nTitle: Title unknown\n")
    assert written.endswith(analysis)


def test_a_line_is_written_as_lilypond():
    written = m.to_lilypond(m.from_tiny_notation("4/4 c4 d8 e f#4. g8"))
    assert written.startswith('\\version "2.24"')
    assert "fis' 4." in written
    assert m.to_lilypond(m.from_tiny_notation("c1"), version=(2, 18)).startswith(
        '\\version "2.18"'
    )


def test_a_reader_refuses_what_it_cannot_read():
    with pytest.raises(m.StreamException):
        m.from_mei("<html></html>")


def test_a_score_is_chordified_into_one_line_of_chords():
    upper = m.from_tiny_notation("tinyNotation: 2/4 c'2")
    lower = m.from_tiny_notation("tinyNotation: 2/4 e4 g4")
    score = m.Score()
    score.insert(0, upper)
    score.insert(0, lower)
    chords = score.chordify()
    assert type(chords).__name__ == "Part"
    (measure,) = measures_of(chords)
    made = [element for element in measure if type(element).__name__ == "Chord"]
    assert [[pitch.nameWithOctave for pitch in chord.pitches] for chord in made] == [
        ["E4", "C5"],
        ["G4", "C5"],
    ]
    # The upper note sounds on through both chords, tied.
    assert [note.tie.type if note.tie else None for note in made[0].notes] == [None, "start"]
    assert [note.tie.type if note.tie else None for note in made[1].notes] == [None, "stop"]
    with pytest.raises(m.StreamException):
        score.chordify(addPartIdAsGroup=True)


def _flat_notes(stream):
    flat = stream.flatten()
    return [
        (n.nameWithOctave, flat.elementOffset(n), n.quarterLength) for n in flat.notes
    ]


def test_streams_are_sliced_scaled_and_inverted_as_music21_does():
    # Each answer read off music21 11.0.0b12.
    part = m.from_tiny_notation("tinyNotation: 4/4 c2 d4 e4 f1")
    quarters = [
        ("C4", 0.0, 1.0), ("C4", 1.0, 1.0), ("D4", 2.0, 1.0), ("E4", 3.0, 1.0),
        ("F4", 4.0, 1.0), ("F4", 5.0, 1.0), ("F4", 6.0, 1.0), ("F4", 7.0, 1.0),
    ]
    assert _flat_notes(part.sliceByQuarterLengths(1)) == quarters
    assert _flat_notes(part.sliceByBeat()) == quarters
    assert _flat_notes(part.sliceAtOffsets([1.0, 5.0])) == [
        ("C4", 0.0, 1.0), ("C4", 1.0, 1.0), ("D4", 2.0, 1.0), ("E4", 3.0, 1.0),
        ("F4", 4.0, 1.0), ("F4", 5.0, 3.0),
    ]
    assert _flat_notes(part.sliceByGreatestDivisor()) == quarters[:4] + [("F4", 4.0, 4.0)]
    assert _flat_notes(part.augmentOrDiminish(2)) == [
        ("C4", 0.0, 4.0), ("D4", 4.0, 2.0), ("E4", 6.0, 2.0), ("F4", 8.0, 8.0),
    ]
    assert _flat_notes(part.scaleDurations(0.5)) == [
        ("C4", 0.0, 1.0), ("D4", 2.0, 0.5), ("E4", 3.0, 0.5), ("F4", 4.0, 2.0),
    ]
    stretched = part.scaleOffsets(2)
    assert [stretched.elementOffset(measure) for measure in stretched] == [0.0, 8.0]
    assert [n.nameWithOctave for n in part.invertDiatonic().flatten().notes] == [
        "C4", "B3", "A3", "G3",
    ]
    assert [n.nameWithOctave for n in part.invertDiatonic(m.Note("E4")).flatten().notes] == [
        "G4", "F4", "E4", "D4",
    ]
    assert (part.highestOffset, part.lowestOffset) == (4.0, 0.0)
    assert part.hasMeasures() and not part.hasVoices()
    assert part.isGapless and part.isSequence() and part.isWellFormedNotation()
    with pytest.raises(m.StreamException, match="inPlace=True"):
        part.augmentOrDiminish(2, inPlace=True)


def test_parts_become_voices_and_voices_parts_as_music21_does():
    # Each answer read off music21 11.0.0b12.
    upper = m.from_tiny_notation("tinyNotation: 4/4 e1")
    lower = m.from_tiny_notation("tinyNotation: 4/4 C1")
    score = m.Score([upper, lower])
    joined = score.partsToVoices()
    assert len(joined.parts) == 1
    assert [n.stemDirection for n in joined.flatten().notes] == ["up", "down"]
    apart = joined.voicesToParts()
    assert [[n.nameWithOctave for n in p.flatten().notes] for p in apart.parts] == [
        ["E4"], ["C3"],
    ]
    assert len(joined.explode().parts) == 2
    assert len(score.implode().parts) == 1
    assert len(score.partsToVoices(1, permitOneVoicePerPart=True).parts) == 2
    assert len(score.partsToVoices([[1, 0]]).parts) == 1


def test_metadata_carries_its_names_as_music21_does():
    """Every value here is music21's own answer for the same metadata."""
    md = m.Metadata(title="Maple Leaf Rag")
    md.addContributor("composer", "Joplin, Scott")
    assert md.title == "Maple Leaf Rag"
    # A name is read by its unique name, its work id or its abbreviation.
    assert md.otl == "Maple Leaf Rag"
    assert md.composer == "Joplin, Scott"
    # Every reading of a name answers the primitive that name takes.
    (title,) = md["title"]
    assert isinstance(title, m.Text)
    assert str(title) == "Maple Leaf Rag"
    (composer,) = md["composer"]
    assert isinstance(composer, m.Contributor)
    assert composer.role == "composer"
    assert composer.name == "Joplin, Scott"
    # A new metadata is signed under `software`, as music21 signs one.
    assert len(md.software) == 1
    assert md.all(skipNonContributors=True) == (("composer", "Joplin, Scott"),)

    md.number = "3"
    assert md.number == "3"
    assert md.onm == "3"
    # A name outside music21's vocabulary is no attribute at all.
    with pytest.raises(AttributeError):
        md.madeUp
    # A date is read as the date it says.
    md.dateCreated = "1899/12/01"
    (made,) = md["dateCreated"]
    assert isinstance(made, m.DateSingle)
    assert str(made) == "1899/12/01"
    assert made.relevance == "certain"
    # A copyright is a text with a role.
    md.copyright = "Public domain"
    (rights,) = md["copyright"]
    assert isinstance(rights, m.Copyright)
    assert rights.role is None
    # A plural name writes under the name it stands for.
    md.composers = ["Joplin, Scott", "Hayden, Scott"]
    assert md.composers == ("Joplin, Scott", "Hayden, Scott")
    # Asked for the primitives, `all` answers them.
    kinds = {name: type(value).__name__ for name, value in md.all(returnPrimitives=True)}
    assert kinds["title"] == "Text"
    assert kinds["composer"] == "Contributor"
    assert kinds["dateCreated"] == "DateSingle"
    assert kinds["copyright"] == "Copyright"


def test_metadata_values_are_the_primitives_music21_keeps():
    """A date that may be approximate, a text with a language, somebody
    with a role: music21's `metadata.primitives`, over the crate's."""
    # A date any part of which may be missing and any part of which may say
    # how sure it is.
    date = m.Date(year=1805, month=3, monthError="approximate")
    assert str(date) == "1805/03~/--"
    read = m.Date()
    read.loadStr("1030?/12~/?4")
    assert str(read) == "1030?/12~/04?"
    assert (read.year, read.yearError) == (1030, "uncertain")
    assert read.hasError is True
    assert read.hasTime is False
    # A month no calendar has is refused when a date is loaded.
    with pytest.raises(Exception, match="Month must be between 1 and 12"):
        m.Date().load("1999/14/32")

    # The four classes music21 keeps for a date, each refusing a relevance
    # that is not its own.
    assert str(m.DateSingle("2009/12/31", "approximate")) == "2009/12/31"
    assert str(m.DateRelative("2009/12/31", "prior")) == "prior to 2009/12/31"
    assert str(m.DateBetween(["2009/12/31", "2010/1/28"])) == (
        "2009/12/31 to 2010/01/28"
    )
    assert str(m.DateSelection([1750, "1775/03?"], "and")) == (
        "1750/--/-- and 1775/03?/--"
    )
    for call in (
        lambda: m.DateRelative("2009/12/31", "certain"),
        lambda: m.DateBetween(["2009/12/31"], "certain"),
        lambda: m.DateSelection(["2009/12/31"], "certain"),
    ):
        with pytest.raises(Exception, match="not supported by this object"):
            call()

    # A text keeps what it says of itself.
    text = m.Text("Ale is Dear, The", "en")
    assert str(text) == "Ale is Dear, The"
    assert text.language == "en"
    assert text.getNormalizedArticle() == "The Ale is Dear"
    assert text != m.Text("Ale is Dear, The")
    assert m.Text("some text") == m.Text("some text")

    # A contributor goes under one or more names, and a Humdrum
    # abbreviation is read as the role it stands for.
    who = m.Contributor(names=["Chopin, Fryderyk", "Chopin, Frederick"], role="com")
    assert who.role == "composer"
    assert who.name == "Chopin, Fryderyk"
    assert who.names == ["Chopin, Fryderyk", "Chopin, Frederick"]
    assert m.Contributor.abbreviationToRole("lib") == "librettist"
    assert m.Contributor.roleToAbbreviation("composer") == "com"
    # How long somebody lived, which music21 answers as a timedelta: only a
    # date with all three parts makes one, as Python's own constructor asks.
    lived = m.Contributor(
        name="The Composer", role="composer", birth="1923/07/21", death="2013/11/01"
    )
    assert lived.age().days == 32976
    assert str(lived.birth) == "1923/07/21"
    assert m.Contributor(name="Nobody").age() is None


def test_metadata_is_searched_as_music21_searches_it():
    md = m.Metadata(title="Maple Leaf Rag")
    md.addContributor("composer", "Joplin, Scott")
    assert md.search("joplin", field="composer") == (True, "composer")
    assert md.search("joplin", field="compos") == (True, "composer")
    assert md.search("leaf") == (True, "title")
    assert md.search("leaf", field="composer") == (False, None)
    assert md.search("Wagner") == (False, None)
    assert md.search(composer="Joplin") == (True, "composer")
    assert md.search() == (False, None)


def test_an_opus_looks_up_its_scores_as_music21_does():
    opus = m.Opus()
    for number, title in (("1", "Vrienden, kommt alle gaere"), ("2", "O Venus bant")):
        score = m.Score()
        score.metadata = m.Metadata(title=title, number=number)
        opus.insert(0.0, score)

    assert len(opus.scores) == 2
    assert opus.getNumbers() == ["1", "2"]
    assert opus.getScoreByNumber("2").metadata.title == "O Venus bant"
    assert opus.getScoreByTitle("kommt").metadata.title == "Vrienden, kommt alle gaere"
    assert opus.getScoreByNumber("9") is None
    # The score handed back is the one the opus holds, not a copy.
    assert opus.getScoreByNumber("1") is opus.scores[0]


def test_a_stream_keeps_its_metadata_among_its_elements():
    score = m.Score()
    assert score.metadata is None
    md = m.Metadata(title="Wer nur den lieben Gott")
    score.metadata = md
    assert score.metadata is md
    # music21 keeps it among the elements, at the start.
    assert md in list(score.elements)
    # Writing another takes the place of the first.
    score.metadata = m.Metadata(title="Another")
    assert score.metadata.title == "Another"
    assert len([e for e in score.elements if isinstance(e, m.Metadata)]) == 1
    score.metadata = None
    assert score.metadata is None


def test_a_read_collection_is_looked_up_by_number_and_title():
    """Every answer is music21's own for the same ABC."""
    text = (
        "X:1\nT:One\nM:2/4\nL:1/4\nK:C\nC D | E F |]\n\n"
        "X:2\nT:Two\nM:2/4\nL:1/4\nK:C\nG A | B c |]\n"
    )
    opus = m.from_abc(text)
    assert isinstance(opus, m.Opus)
    # The reader fills the metadata in, so a tune can be asked for.
    assert opus.getNumbers() == ["1", "2"]
    assert [score.metadata.title for score in opus.scores] == ["One", "Two"]
    assert opus.getScoreByTitle("Two").metadata.title == "Two"
    assert opus.getScoreByNumber("1").metadata.title == "One"

    merged = opus.mergeScores()
    assert len(merged.parts) == 2
    assert merged.metadata.title == "One"


def test_a_stream_is_analyzed_as_music21_analyzes_it():
    """Every answer is music21's own for the same stream."""
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 e4 g4 c'4")
    assert str(part.analyze("key")) == "C major"
    # The name need not be exact: music21 reads its own names loosest last.
    assert str(part.analyze("kostka")) == "C major"
    assert str(part.analyze("krumhansl")) == "C major"
    for name in ("ambitus", "span", "range"):
        assert part.analyze(name).name == "P8", name
    assert repr(part.analyze("ambitus")) == "<music21.interval.Interval P8>"

    # A stream with no pitches has no ambitus, and a key analysis of one
    # raises, which is what music21 answers and raises.
    assert m.Stream().analyze("ambitus") is None
    with pytest.raises(m.DiscreteAnalysisException):
        m.Stream().analyze("key")
    with pytest.raises(m.DiscreteAnalysisException):
        part.analyze("nonsense")


def test_elements_are_found_by_offset_as_music21_finds_them():
    """Every answer is music21's own for the same flattened part."""
    flat = m.from_tiny_notation("tinyNotation: 4/4 c2 d4 e4").flatten()

    def offsets(found):
        return [round(flat.elementOffset(e), 4) for e in found]

    # Under music21's defaults an element is found only where it begins,
    # so the half note at nought is not found at 1.
    assert offsets(flat.getElementsByOffset(1.0)) == []
    assert offsets(flat.getElementsByOffset(1.0, mustBeginInSpan=False)) == [0.0]
    assert offsets(flat.getElementsByOffset(0.0, 2.0)) == [0.0, 0.0, 0.0, 2.0]
    assert offsets(flat.getElementsByOffset(0.0, 2.0, includeEndBoundary=False)) == [
        0.0,
        0.0,
        0.0,
    ]
    # A class list narrows it, as music21's does.
    assert offsets(flat.getElementsByOffset(0.0, 4.0, classList="Note")) == [
        0.0,
        2.0,
        3.0,
    ]


@pytest.mark.filterwarnings("ignore:Stream.hasElementOfClass was deprecated")
def test_a_stream_is_asked_what_classes_it_holds():
    flat = m.from_tiny_notation("tinyNotation: 4/4 c2 d4 e4").flatten()
    assert flat.hasElementOfClass("Note")
    assert flat.hasElementOfClass("Clef")
    assert not flat.hasElementOfClass("Dynamic")
    # The clef, the meter and the measure's final barline, as music21.
    assert len(flat.getElementsNotOfClass("Note")) == 3
    assert len(flat.getElementsByClass("Note")) == 3


def test_a_stream_answers_for_its_pitches_and_its_staff():
    part = m.from_tiny_notation("tinyNotation: 4/4 c2 d4 e4")
    assert part.isTwelveTone()
    # Five lines where no layout says otherwise, as music21 answers.
    assert part.staffLines == 5


def test_elements_are_stretched_to_the_next_as_music21_stretches_them():
    """Every length here is music21's own for the same stream."""
    spread = m.Stream()
    for place in (0.0, 10.0, 20.0):
        spread.insert(place, m.Note("C4"))
    spread.insert(15.0, m.Dynamic("ff"))

    def lengths(stream):
        return [e.quarterLength for e in stream.getElementsByClass("Note")]

    # Ten to the next note, ten again past the dynamic, and the last keeps
    # the length it came with to the end of the stream.
    assert lengths(spread.extendDuration("GeneralNote")) == [10.0, 10.0, 1.0]
    # A class answers as its name does.
    assert lengths(spread.extendDuration(m.Note)) == [10.0, 10.0, 1.0]
    # The answer is a copy: music21 deep-copies unless asked for inPlace.
    assert lengths(spread) == [1.0, 1.0, 1.0]
    with pytest.raises(m.StreamException):
        spread.extendDuration("Note", inPlace=True)


def test_a_stream_takes_in_what_another_holds():
    """Every answer is music21's own for the same streams."""
    spread = m.Stream()
    for place in (0.0, 10.0, 20.0):
        spread.insert(place, m.Note("C4"))
    spread.insert(15.0, m.Dynamic("ff"))

    into = m.Stream()
    assert into.mergeElements(spread) is None
    assert len(into) == 4
    assert [into.elementOffset(e) for e in into] == [0.0, 10.0, 15.0, 20.0]
    # The objects themselves come, as music21's do, so both streams hold
    # the same notes.
    assert all(a is b for a, b in zip(list(into), list(spread)))

    notes_only = m.Stream()
    notes_only.mergeElements(spread, classFilterList=("Note",))
    assert len(notes_only) == 3


def test_an_emptied_copy_keeps_what_music21_keeps():
    """What music21's three `mergeAttributes` copy, of what this keeps."""
    part = m.Part()
    part.id = "hi"
    part.partName = "Flute"
    part.insert(0.0, m.Note("C4"))

    empty = part.cloneEmpty()
    assert isinstance(empty, m.Part)
    assert empty.id == "hi"
    assert empty.partName == "Flute"
    assert len(empty) == 0

    # A measure's number, suffix and padding, which music21's
    # `Measure.mergeAttributes` copies. They are set here rather than given
    # to the constructor, which this package does not read them from.
    measure = m.Measure()
    measure.number = 4
    measure.numberSuffix = "a"
    measure.paddingLeft = 1.0
    measure.insert(0.0, m.Note("C4"))

    empty = measure.cloneEmpty()
    assert (empty.number, empty.numberSuffix, empty.paddingLeft) == (4, "a", 1.0)
    assert len(empty) == 0


def tempo_line():
    """A part of four quarters, at sixty and then at a hundred and twenty."""
    part = m.Part()
    for place in range(4):
        part.insert(float(place), m.Note("C4", quarterLength=1.0))
    part.insert(0.0, m.MetronomeMark(number=60))
    part.insert(2.0, m.MetronomeMark(number=120))
    return part


def test_a_stream_says_how_long_it_lasts_in_seconds():
    """Every answer is music21's own for the same stream."""
    # Two quarters at sixty and two at a hundred and twenty.
    assert tempo_line().seconds == 3.0

    bare = m.Part()
    for place in range(4):
        bare.insert(float(place), m.Note("C4", quarterLength=1.0))
    # music21 answers nan where its own search for a tempo finds nothing,
    # and nought where nothing in the stream lasts.
    assert math.isnan(bare.seconds)
    assert m.Part().seconds == 0.0

    # Only the tempi a stream holds itself count, so a score whose tempo is
    # written on a part has none of its own -- which is nan upstream too.
    score = m.Score()
    score.insert(0.0, tempo_line())
    assert math.isnan(score.seconds)


def test_the_tempo_in_force_through_each_stretch_is_music21s():
    """Every answer is music21's own for the same stream."""
    part = tempo_line()
    boundaries = part.metronomeMarkBoundaries()
    assert [(start, end, mark.number) for start, end, mark in boundaries] == [
        (0.0, 2.0, 60.0),
        (2.0, 4.0, 120.0),
    ]
    # The mark handed back is the stream's own object, as music21's is.
    held = [e for e in part.elements if isinstance(e, m.MetronomeMark)]
    assert all(mark is held[at] for at, (_, _, mark) in enumerate(boundaries))

    # The stream is read flattened, so a tempo written on a part is found
    # from the score.
    score = m.Score()
    score.insert(0.0, part)
    assert [(s, e, mark.number) for s, e, mark in score.metronomeMarkBoundaries()] == [
        (0.0, 2.0, 60.0),
        (2.0, 4.0, 120.0),
    ]

    # A stream that states no tempo is counted at a quarter at 120, which
    # is nobody's mark: music21 builds that one afresh as well.
    bare = m.Part()
    bare.insert(0.0, m.Note("C4", quarterLength=4.0))
    [(start, end, mark)] = bare.metronomeMarkBoundaries()
    assert (start, end, mark.number) == (0.0, 4.0, 120.0)
    assert mark not in list(bare.elements)


def test_the_lyrics_are_gathered_as_music21_gathers_them():
    """Every answer is music21's own for the same part."""

    def sung(name, words):
        note = m.Note(name)
        for number, text in words:
            note.lyrics.append(m.Lyric(text=text, number=number))
        return note

    def shown(line):
        return [
            "-" if each is None else shown(each) if isinstance(each, list) else each.text
            for each in line
        ]

    part = m.Part()
    first = m.Measure()
    first.append(m.TrebleClef())
    first.append(m.Rest(quarterLength=1.0))
    first.append(sung("C4", [(1, "first"), (2, "below")]))
    second = m.Measure()
    second.append(sung("D4", [(1, "second")]))
    second.append(sung("E4", []))
    part.append(first)
    part.append(second)

    found = part.lyrics()
    assert sorted(found) == [1, 2]
    # Every note read keeps a place in each line, so the lines stay level
    # with the notes: the clef and the rest sing nothing and keep none.
    assert shown(found[1]) == ["first", "second", "-"]
    assert shown(found[2]) == ["below", "-", "-"]
    # The lyric handed back is the note's own object, as music21's is.
    assert found[1][0] is first.notes[0].lyrics[0]

    # Asked to recurse rather than to read through the barlines, each
    # measure answers a list of its own, padded within itself.
    recursed = part.lyrics(ignoreBarlines=False, recurse=True)
    assert {n: shown(line) for n, line in recursed.items()} == {
        1: [["first"], ["second", "-"]],
        2: [["below"]],
    }
    # Neither, and the measures are not read at all.
    assert part.lyrics(ignoreBarlines=False) == {}

    tied = m.Part()
    tied.append(sung("C4", [(1, "held")]))
    over = sung("C4", [(1, "over")])
    over.tie = m.Tie("stop")
    tied.append(over)
    assert shown(tied.lyrics()[1]) == ["held", "over"]
    assert shown(tied.lyrics(skipTies=True)[1]) == ["held"]


def outline(stream):
    """Every element of a stream in order, as a line apiece."""
    out = []
    for element in stream.recurse():
        if getattr(element, "isStream", False):
            out.append(f"[{type(element).__name__}]")
        else:
            pitches = " ".join(p.nameWithOctave for p in getattr(element, "pitches", ()))
            length = getattr(element, "quarterLength", 0.0)
            out.append(f"{type(element).__name__} {pitches} ql={length}")
    return out


def test_a_stream_is_transposed_as_music21_transposes_it():
    """Every answer is music21's own for the same part."""
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4")
    assert outline(part.transpose("P5"))[3:] == [
        "Note G4 ql=1.0",
        "Note A4 ql=1.0",
        "Note B4 ql=1.0",
        "Note C5 ql=1.0",
        "Barline  ql=0.0",
    ]
    # A count of semitones, which music21 reads as an interval too.
    assert outline(part.transpose(2))[3:] == [
        "Note D4 ql=1.0",
        "Note E4 ql=1.0",
        "Note F#4 ql=1.0",
        "Note G4 ql=1.0",
        "Barline  ql=0.0",
    ]
    # The answer is a copy, as music21's is unless asked for inPlace.
    assert outline(part)[3] == "Note C4 ql=1.0"
    with pytest.raises(m.StreamException):
        part.transpose("P5", inPlace=True)


def test_tied_notes_are_joined_as_music21_joins_them():
    """Every answer is music21's own for the same part."""
    tied = m.from_tiny_notation("tinyNotation: 4/4 c2~ c2 d4 e4 f4 g4")
    stripped = outline(tied.stripTies())
    # The two halves across the barline are one whole note.
    assert stripped[3] == "Note C4 ql=4.0"
    assert stripped[4] == "[Measure]"
    assert stripped[5:] == [
        "Note D4 ql=1.0",
        "Note E4 ql=1.0",
        "Note F4 ql=1.0",
        "Note G4 ql=1.0",
        "Barline  ql=0.0",
    ]


def test_a_template_keeps_the_skeleton_as_music21_keeps_it():
    """Every answer is music21's own for the same part."""
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4")
    # The clef and the meter stay; the notes become one rest as long as
    # the run they filled.
    assert outline(part.template()) == [
        "[Measure]",
        "TrebleClef  ql=0.0",
        "TimeSignature  ql=0.0",
        "Rest  ql=4.0",
        "Barline  ql=0.0",
    ]
    assert outline(part.template(removeAll=True)) == ["[Measure]", "Rest  ql=4.0"]
    assert outline(part.template(fillWithRests=False)) == [
        "[Measure]",
        "TrebleClef  ql=0.0",
        "TimeSignature  ql=0.0",
        "Barline  ql=0.0",
    ]
    # The classes taken out are music21's own default set here, so naming
    # others is refused rather than answered differently.
    with pytest.raises(m.StreamException):
        part.template(removeClasses=["Clef"])


def test_offsets_are_quantized_as_music21_quantizes_them():
    """Every answer is music21's own for the same stream."""
    loose = m.Stream()
    for name, offset, length in (
        ("C4", 0.0, 0.26),
        ("D4", 0.48, 0.52),
        ("E4", 1.01, 0.99),
    ):
        loose.insert(offset, m.Note(name, quarterLength=length))

    quantized = loose.quantize()
    assert [
        (quantized.elementOffset(e), e.quarterLength) for e in quantized.notes
    ] == [(0.0, 0.25), (0.5, 0.5), (1.0, 1.0)]
    # Quantizing part of a stream, or only its offsets, is refused.
    with pytest.raises(m.StreamException):
        loose.quantize(processDurations=False)


def test_a_stream_is_cut_into_measures_as_music21_cuts_it():
    """Every answer is music21's own for the same part."""
    loose = m.Part()
    loose.insert(0.0, m.TimeSignature("3/4"))
    for at, name in enumerate(["C4", "D4", "E4", "F4", "G4", "A4"]):
        loose.insert(float(at), m.Note(name, quarterLength=1.0))

    assert outline(loose.makeMeasures()) == [
        "[Measure]",
        "TrebleClef  ql=0.0",
        "TimeSignature  ql=0.0",
        "Note C4 ql=1.0",
        "Note D4 ql=1.0",
        "Note E4 ql=1.0",
        "[Measure]",
        "Note F4 ql=1.0",
        "Note G4 ql=1.0",
        "Note A4 ql=1.0",
        "Barline  ql=0.0",
    ]

    # The meters may be given in a stream of their own, as music21 takes
    # them: two-four here rather than the stream's own four-four.
    given = m.Stream()
    given.insert(0.0, m.TimeSignature("2/4"))
    bare = m.Part()
    for at, name in enumerate(["C4", "D4", "E4", "F4"]):
        bare.insert(float(at), m.Note(name, quarterLength=1.0))
    assert outline(bare.makeMeasures(given)) == [
        "[Measure]",
        "TrebleClef  ql=0.0",
        "TimeSignature  ql=0.0",
        "Note C4 ql=1.0",
        "Note D4 ql=1.0",
        "[Measure]",
        "Note E4 ql=1.0",
        "Note F4 ql=1.0",
        "Barline  ql=0.0",
    ]


def test_what_runs_past_a_barline_is_cut_and_tied():
    """Every answer is music21's own for the same part."""
    over = m.Part()
    over.insert(0.0, m.TimeSignature("4/4"))
    over.insert(0.0, m.Note("C4", quarterLength=6.0))
    over.insert(6.0, m.Note("D4", quarterLength=2.0))

    tied = over.makeMeasures().makeTies()
    notes = [e for e in tied.recurse() if getattr(e, "isNote", False)]
    assert [(n.nameWithOctave, n.quarterLength) for n in notes] == [
        ("C4", 4.0),
        ("C4", 2.0),
        ("D4", 2.0),
    ]
    assert [n.tie.type if n.tie else None for n in notes] == ["start", "stop", None]


def test_notes_are_beamed_and_accidentals_decided_as_music21_does():
    """Every answer is music21's own for the same part."""
    eighths = m.from_tiny_notation("tinyNotation: 4/4 c8 d8 e8 f8 g8 a8 b8 c'8")
    beamed = [e for e in eighths.makeBeams().recurse() if getattr(e, "isNote", False)]
    # Beamed in pairs by the beat, as music21 beams them.
    assert [str(n.beams) for n in beamed[:4]] == [
        "<music21.beam.Beams <music21.beam.Beam 1/start>>",
        "<music21.beam.Beams <music21.beam.Beam 1/stop>>",
        "<music21.beam.Beams <music21.beam.Beam 1/start>>",
        "<music21.beam.Beams <music21.beam.Beam 1/stop>>",
    ]

    # The second sharp in the measure is not written again.
    sharps = m.from_tiny_notation("tinyNotation: 4/4 c#4 c#4 d4 e4")
    decided = [
        e for e in sharps.makeAccidentals().recurse() if getattr(e, "isNote", False)
    ]
    assert [
        (n.nameWithOctave, n.pitch.accidental.displayStatus if n.pitch.accidental else None)
        for n in decided
    ] == [("C#4", True), ("C#4", False), ("D4", None), ("E4", None)]


def test_overlapping_notes_go_into_voices():
    """Every answer is music21's own for the same stream."""
    together = m.Stream()
    together.insert(0.0, m.Note("C4", quarterLength=4.0))
    together.insert(0.0, m.Note("E4", quarterLength=2.0))

    assert outline(together.makeVoices(fillGaps=False)) == [
        "[Voice]",
        "Note C4 ql=4.0",
        "[Voice]",
        "Note E4 ql=2.0",
    ]
    # music21 fills the gaps its voices leave by default; nothing here
    # does, so that is refused rather than answered without the rests.
    with pytest.raises(m.StreamException):
        together.makeVoices()


def test_a_stream_is_notated_as_music21_notates_it():
    """Every answer is music21's own for the same part."""
    raw = m.Part()
    raw.insert(0.0, m.TimeSignature("3/4"))
    for at, name in enumerate(["C4", "D4", "E4", "F4"]):
        raw.insert(float(at), m.Note(name, quarterLength=1.0))

    assert outline(raw.makeNotation()) == [
        "[Measure]",
        "TrebleClef  ql=0.0",
        "TimeSignature  ql=0.0",
        "Note C4 ql=1.0",
        "Note D4 ql=1.0",
        "Note E4 ql=1.0",
        "[Measure]",
        "Note F4 ql=1.0",
        "Barline  ql=0.0",
    ]
    # Each step is taken at music21's own defaults, so asking for others
    # is refused.
    with pytest.raises(m.StreamException):
        raw.makeNotation(bestClef=True)


def test_a_part_is_turned_to_sounding_and_written_pitch():
    """Every answer is music21's own for the same part."""
    line = m.Part()
    line.insert(0.0, m.Clarinet())
    for at, name in enumerate(["C4", "D4", "E4"]):
        line.insert(float(at), m.Note(name, quarterLength=1.0))
    line.atSoundingPitch = False

    def names(stream):
        return [n.nameWithOctave for n in stream.recurse() if getattr(n, "isNote", False)]

    # A clarinet in B flat sounds a tone below what it reads.
    sounding = line.toSoundingPitch()
    assert names(sounding) == ["B-3", "C4", "D4"]
    assert sounding.atSoundingPitch is True
    assert names(sounding.toWrittenPitch()) == ["C4", "D4", "E4"]
    # The answer is a copy, as music21's is unless asked for inPlace.
    assert names(line) == ["C4", "D4", "E4"]


def test_two_streams_are_asked_where_they_strike_together():
    """Every answer is music21's own for the same streams."""
    first = m.Stream()
    for at in (0.0, 1.0, 2.0):
        first.insert(at, m.Note("C4", quarterLength=1.0))
    second = m.Stream()
    for at in (1.0, 3.0):
        second.insert(at, m.Note("E4", quarterLength=1.0))
    assert first.simultaneousAttacks(second) == [1.0]

    score = m.Stream()
    score.insert(0.0, m.Part())
    score.insert(0.0, m.Part())
    assert score.hasPartLikeStreams()
    assert not first.hasPartLikeStreams()


def test_a_stream_says_whether_its_accidentals_have_been_decided():
    """music21's `haveAccidentalsBeenMade`, which it documents as true
    where any accidental has a display status -- "regardless of if
    makeAccidentals has actually been run" -- and which it works out by
    walking the pitches on first asking. Nothing is remembered here, which
    answers the same thing without a flag to remember wrongly."""
    line = m.Stream()
    line.insert(0.0, m.Note("C#4", quarterLength=1.0))
    line.insert(1.0, m.Note("D4", quarterLength=1.0))
    assert not line.haveAccidentalsBeenMade()

    # Said to be shown, and said *not* to be: either is a decision.
    for shown in (True, False):
        decided = m.Stream()
        note = m.Note("C#4", quarterLength=1.0)
        note.pitch.accidental.displayStatus = shown
        decided.insert(0.0, note)
        assert decided.haveAccidentalsBeenMade()


def test_the_gaps_in_a_stream_are_found_as_music21_finds_them():
    """Every answer is music21's own for the same stream."""
    gappy = m.Stream()
    gappy.insert(1.0, m.Note("E4", quarterLength=2.0))
    gappy.insert(5.0, m.Note("F4", quarterLength=4.0))

    gaps = gappy.findGaps()
    # A quarter before the first note, and two between the two, each a
    # rest here where music21 answers a bare object of the same length.
    assert [(gaps.elementOffset(e), e.quarterLength) for e in gaps] == [
        (0.0, 1.0),
        (3.0, 2.0),
    ]
    assert m.Stream().findGaps() is None
    full = m.Stream()
    for at in (0.0, 1.0):
        full.insert(at, m.Note("C4", quarterLength=1.0))
    assert full.findGaps() is None


def test_a_measure_is_cut_in_two_as_music21_cuts_it():
    """Every answer is music21's own for the same measure."""
    whole = m.from_tiny_notation("tinyNotation: 4/4 c2 d2")
    bar = [e for e in whole if getattr(e, "isStream", False)][0]

    first, second = bar.splitAtQuarterLength(1.0)
    assert outline(first) == [
        "TrebleClef  ql=0.0",
        "TimeSignature  ql=0.0",
        "Note C4 ql=1.0",
    ]
    # The second piece opens with the clef and meter in force, as
    # music21's searchContext finds them, and the half note is tied.
    assert outline(second) == [
        "TrebleClef  ql=0.0",
        "TimeSignature  ql=0.0",
        "Note C4 ql=1.0",
        "Note D4 ql=2.0",
        "Barline  ql=0.0",
    ]
    notes = [e for e in first.recurse() if getattr(e, "isNote", False)]
    assert notes[0].tie.type == "start"
    assert [e for e in second.recurse() if getattr(e, "isNote", False)][0].tie.type == (
        "stop"
    )


def test_notes_struck_twice_are_tied_in_place():
    """Every answer is music21's own for the same stream."""
    again = m.Stream()
    again.insert(0.0, m.Note("C4", quarterLength=1.0))
    again.insert(1.0, m.Note("C4", quarterLength=1.0))
    again.insert(2.0, m.Note("D4", quarterLength=1.0))

    # music21 writes the ties onto the notes it was given and answers
    # nothing, and the notes here are the stream's own.
    assert again.extendTies() is None
    assert [n.tie.type if n.tie else None for n in again.notes] == [
        "start",
        "stop",
        None,
    ]
    with pytest.raises(m.StreamException):
        again.extendTies(pitchAttr="name")

    # And across the measures of a part, where the clef and the meter
    # stand among the elements the positions are counted over.
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 c2 c2 g4 g4")
    part.extendTies()
    notes = [e for e in part.recurse() if getattr(e, "isNote", False)]
    assert [n.tie.type if n.tie else None for n in notes] == [
        None,
        None,
        None,
        "start",
        "stop",
        "start",
        "stop",
    ]


def test_elements_are_shifted_and_voices_flattened():
    """Every answer is music21's own for the same streams."""
    shifted = m.Stream()
    for at in (0.0, 1.0, 2.0):
        shifted.insert(at, m.Note("C4", quarterLength=1.0))
    # In place and answering nothing, as music21's does, and only what
    # starts at or after the offset given moves.
    assert shifted.shiftElements(2.0, startOffset=1.0) is None
    assert sorted(shifted.elementOffset(e) for e in shifted) == [0.0, 3.0, 4.0]

    holder = m.Measure()
    inner = m.Voice()
    inner.insert(0.0, m.Note("C4", quarterLength=1.0))
    inner.insert(1.0, m.Note("D4", quarterLength=1.0))
    holder.insert(0.0, inner)
    # One voice in a measure is dissolved into the measure itself.
    assert outline(holder.flattenUnnecessaryVoices()) == [
        "Note C4 ql=1.0",
        "Note D4 ql=1.0",
    ]


def test_what_stands_at_one_offset_is_listed_in_music21s_order():
    """Every order here is music21's own `classSortOrder`."""
    line = m.Stream()
    for at, name in enumerate(["C4", "D4", "E4"]):
        line.insert(float(at), m.Note(name, quarterLength=1.0))
    # Put in last and listed first, the clef sorting before a note.
    line.insert(0.0, m.TrebleClef())
    assert [type(e).__name__ for e in line] == ["TrebleClef", "Note", "Note", "Note"]

    opening = m.Measure()
    for element in (
        m.Note("C4", quarterLength=1.0),
        m.TimeSignature("4/4"),
        m.MetronomeMark(number=120),
        m.KeySignature(2),
        m.TrebleClef(),
        m.Piano(),
    ):
        opening.insert(0.0, element)
    assert [type(e).__name__ for e in opening] == [
        "Piano",
        "TrebleClef",
        "MetronomeMark",
        "KeySignature",
        "TimeSignature",
        "Note",
    ]
    # A voice sorts after its measure's clef, key and meter, where every
    # other stream sorts before them.
    assert m.Voice().classSortOrder == 5
    assert m.Part().classSortOrder == -20


def _edited_stream_log(stream_class, note_class, measure_class, barline_class):
    """What a stream answers through a run of edits to it and to what it
    holds, for comparing with music21's own answers."""
    log = []
    names = lambda s: [each.name for each in s]
    s = stream_class()
    a = note_class("C4")
    s.append(a)
    # A note lengthened after it went in: the next goes after its new end.
    a.duration.quarterLength = 3
    b = note_class("D4")
    s.append(b)
    log.append(("lengthened", float(s.elementOffset(b)), float(s.highestTime)))
    a.quarterLength = 0.5
    c = note_class("E4")
    s.append(c)
    log.append(("shortened", float(s.elementOffset(c)), float(s.highestTime)))

    s.setElementOffset(c, 0.0)
    log.append(("moved", names(s), s.index(c), s[1].name, s[-1].name))
    s.remove(a)
    log.append(("removed", names(s), s.index(b), a in s, len(s)))
    # Equal offsets keep the order they were put in.
    f, g = note_class("F4"), note_class("G4")
    s.insert(1.0, f)
    s.insert(1.0, g)
    log.append(("equal", names(s), s.index(g), [x.name for x in s[1:3]]))
    s.shiftElements(2.0, startOffset=1.0)
    log.append(("shifted", names(s), [float(s.elementOffset(x)) for x in s]))
    h = note_class("A4")
    s.insertAndShift(3.0, h)
    log.append(("inserted", names(s), s.index(h), float(s.elementOffset(b))))

    bar = measure_class()
    held = note_class("B4", quarterLength=2)
    bar.append(held)
    right = barline_class("final")
    bar.rightBarline = right
    log.append(("barline", bar.index(right), float(bar.elementOffset(right))))
    held.quarterLength = 3
    log.append(("barline after", bar.index(right), float(bar.elementOffset(right)),
                right in bar, [type(x).__name__ for x in bar.flatten()]))
    return log


EDITED_STREAM_LOG = [
    ("lengthened", 3.0, 4.0),
    ("shortened", 4.0, 5.0),
    ("moved", ["C", "E", "D"], 1, "E", "D"),
    ("removed", ["E", "D"], 1, False, 2),
    ("equal", ["E", "F", "G", "D"], 2, ["F", "G"]),
    ("shifted", ["E", "F", "G", "D"], [0.0, 3.0, 3.0, 5.0]),
    ("inserted", ["E", "A", "F", "G", "D"], 1, 6.0),
    ("barline", 1, 2.0),
    ("barline after", 1, 3.0, True, ["Note", "Barline"]),
]


def test_a_stream_answers_after_edits_to_it_and_what_it_holds():
    """Lookups, indexing and appends follow every edit: to the stream, and
    to the lengths of notes it already holds, which it is not told of."""
    log = _edited_stream_log(m.Stream, m.Note, m.Measure, m.Barline)
    assert log == EDITED_STREAM_LOG


def test_a_streams_answers_after_edits_are_music21s():
    """The same run of edits on music21's own stream answers the same."""
    pytest.importorskip("music21.stream")
    from music21 import bar, note, stream

    log = _edited_stream_log(stream.Stream, note.Note, stream.Measure, bar.Barline)
    assert log == EDITED_STREAM_LOG


def test_an_object_inserted_twice_stays_where_it_was_put_first():
    """A second insert of one object raises music21's StreamException and
    leaves the object where it was put first; removing it then removes
    it."""
    s = m.Stream()
    twice, other = m.Note("C4"), m.Note("D4")
    s.insert(2.0, twice)
    s.insert(0.0, other)
    with pytest.raises(m.StreamException):
        s.insert(0.0, twice)
    assert float(s.elementOffset(twice)) == 2.0
    assert s.index(twice) == 1
    assert [each.name for each in s] == ["D", "C"]

    s.remove(twice)
    assert twice not in s and len(s) == 1

    replacement = m.Note("E4")
    s.replace(other, replacement)
    assert s[0] is replacement and other not in s
    assert s.index(replacement) == 0

    first = m.Metadata()
    s.metadata = first
    assert s[0] is first and s.index(first) == 0
    s.metadata = m.Metadata()
    assert len(s) == 2 and first not in s


def test_many_lookups_still_follow_edits():
    """Asked often enough, a stream finds its objects by a map it keeps;
    every edit lets the map go, so what it answers after one is fresh."""
    s = m.Stream()
    notes = [m.Note("C4") for _ in range(20)]
    s.append(notes)
    extra = m.Note("D4")
    s.insert(0.5, extra)
    with pytest.raises(m.StreamException):
        s.insert(0.5, notes[5])
    for _ in range(3):
        assert [s.index(each) for each in notes][:7] == [0, 2, 3, 4, 5, 6, 7]
        assert [float(s.elementOffset(each)) for each in notes][:6] == [
            0.0, 1.0, 2.0, 3.0, 4.0, 5.0,
        ]

    s.remove(extra)
    assert extra not in s
    for each in notes:
        s.index(each)
    s.setElementOffset(notes[0], 30.0)
    assert s.index(notes[0]) == 19 and s[-1] is notes[0]
    s.remove(notes[1])
    assert notes[1] not in s and s.index(notes[2]) == 0
    with pytest.raises(m.StreamException):
        s.index(notes[1])
    replacement = m.Note("D4")
    s.replace(notes[2], replacement)
    assert s.index(replacement) == 0 and notes[2] not in s


def test_elements_are_taken_out_by_class_and_by_index():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    for at, name in enumerate(["C4", "D4", "E4"]):
        line.insert(float(at), m.Note(name, quarterLength=1.0))
    line.insert(0.0, m.TrebleClef())

    # pop answers the object itself, by its place in `elements`.
    assert type(line.pop(0)).__name__ == "TrebleClef"
    assert line.pop().nameWithOctave == "E4"
    assert type(line.pop(-1)).__name__ == "Note"
    assert len(line) == 1
    with pytest.raises(IndexError):
        m.Stream().pop()

    held = m.Stream()
    held.insert(0.0, m.TrebleClef())
    for at, name in enumerate(["C4", "D4"]):
        held.insert(float(at), m.Note(name, quarterLength=1.0))
    assert held.removeByClass("Note") is None
    assert [type(e).__name__ for e in held] == ["TrebleClef"]

    other = m.Stream()
    other.insert(0.0, m.TrebleClef())
    for at, name in enumerate(["C4", "D4"]):
        other.insert(float(at), m.Note(name, quarterLength=1.0))
    assert other.removeByNotOfClass("Note") is None
    assert [type(e).__name__ for e in other] == ["Note", "Note"]


def test_the_voices_a_stream_holds_are_its_own():
    holder = m.Stream()
    first = m.Voice()
    first.insert(0.0, m.Note("C4", quarterLength=1.0))
    second = m.Voice()
    second.insert(0.0, m.Note("E4", quarterLength=1.0))
    holder.insert(0.0, first)
    holder.insert(0.0, second)

    voices = list(holder.voices)
    assert len(voices) == 2
    # The voices handed back are the stream's own, as music21's are.
    assert voices[0] is first and voices[1] is second


def test_what_a_stream_opens_with_is_read_and_written():
    """Every answer is music21's own for the same measure."""
    bar = m.Measure()
    assert (bar.clef, bar.keySignature, bar.timeSignature) == (None, None, None)

    first = m.TrebleClef()
    bar.clef = first
    bar.keySignature = m.KeySignature(2)
    bar.timeSignature = m.TimeSignature("3/4")
    bar.append(m.Note("C4", quarterLength=1.0))
    assert bar.clef.sign == "G"
    assert bar.keySignature.sharps == 2
    assert bar.timeSignature.ratioString == "3/4"
    # The clef handed back is the measure's own object.
    assert bar.clef is first

    # Writing another takes the first out, as music21's setter does.
    bar.clef = m.BassClef()
    assert bar.clef.sign == "F"
    assert [type(e).__name__ for e in bar] == [
        "BassClef",
        "KeySignature",
        "TimeSignature",
        "Note",
    ]
    bar.clef = None
    assert bar.clef is None
    assert len(bar) == 3

    # Only what stands at the very start is what the stream opens with.
    later = m.Measure()
    later.insert(2.0, m.TrebleClef())
    assert later.clef is None


def test_the_meters_and_instruments_a_stream_holds_are_found():
    """Every answer is music21's own for the same part."""
    line = m.Part()
    first = m.Measure()
    first.insert(0.0, m.TimeSignature("3/4"))
    first.append(m.Note("C4", quarterLength=1.0))
    second = m.Measure()
    second.insert(0.0, m.TimeSignature("2/2"))
    second.append(m.Note("D4", quarterLength=1.0))
    line.insert(0.0, first)
    line.insert(3.0, second)

    found = line.getTimeSignatures()
    assert [(found.elementOffset(t), t.ratioString) for t in found] == [
        (0.0, "3/4"),
        (3.0, "2/2"),
    ]
    # The meters handed back are the measures' own objects.
    assert list(found)[0] is first.timeSignature
    # The part itself states none, so nothing is found without recursing.
    assert len(line.getTimeSignatures(recurse=False, returnDefault=False)) == 0
    # And a four-four is made up where one is asked for, as music21 does.
    assert [t.ratioString for t in line.getTimeSignatures(recurse=False)] == ["4/4"]

    played = m.Part()
    flute = m.Flute()
    played.insert(0.0, flute)
    played.append(m.Note("C4", quarterLength=1.0))
    assert list(played.getInstruments())[0] is flute
    assert played.getInstrument() is flute

    none = m.Part()
    none.append(m.Note("C4", quarterLength=1.0))
    default = none.getInstruments()
    assert [type(i).__name__ for i in default] == ["Instrument"]
    # music21 gives the one it makes up the default part name, which is
    # the empty string.
    assert list(default)[0].partName == ""
    assert len(none.getInstruments(returnDefault=False)) == 0
    assert none.getInstrument(returnDefault=False) is None


def test_an_element_is_found_at_or_before_an_offset():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    for at, name in ((0.0, "C4"), (10.0, "D4"), (20.0, "E4"), (30.0, "F4")):
        line.insert(at, m.Note(name, quarterLength=1.0))
    clef = m.BassClef()
    line.insert(20.0, clef)

    assert line.getElementAtOrBefore(21).nameWithOctave == "E4"
    # Of two things standing at one offset the later in the listing wins,
    # which is the note rather than the clef sorting before it.
    assert line.getElementAtOrBefore(20).nameWithOctave == "E4"
    assert line.getElementAtOrBefore(20, ["Note"]).nameWithOctave == "E4"
    assert line.getElementAtOrBefore(0).nameWithOctave == "C4"
    assert line.getElementAtOrBefore(-1) is None
    # What stands at the offset itself does not count here.
    assert line.getElementBeforeOffset(20).nameWithOctave == "D4"
    assert line.getElementBeforeOffset(20, ["Note"]).nameWithOctave == "D4"

    first = line.notes[0]
    assert line.getElementAfterElement(first).nameWithOctave == "D4"
    assert line.getElementAfterElement(clef).nameWithOctave == "E4"
    assert line.getElementAfterElement(first, ["Clef"]) is clef
    assert line.getElementAfterElement(line.notes[-1]) is None
    with pytest.raises(m.StreamException):
        line.getElementAfterElement(m.Note("C4"))


def test_an_object_is_repeated_into_a_stream_as_copies():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    one = m.Note("C4", quarterLength=2.0)
    assert line.repeatAppend(one, 3) is None
    assert sorted(line.elementOffset(e) for e in line) == [0.0, 2.0, 4.0]
    # Copies, as music21's deepcopy makes them: the object handed in is
    # not one of the three.
    assert not any(e is one for e in line)
    assert [e.nameWithOctave for e in line] == ["C4", "C4", "C4"]

    other = m.Stream()
    other.repeatInsert(m.Note("E4", quarterLength=1.0), [0.0, 4.0, 8.0])
    assert sorted(other.elementOffset(e) for e in other) == [0.0, 4.0, 8.0]
    # And each copy is its own note.
    list(other)[0].pitch.name = "G"
    assert sorted(e.nameWithOctave for e in other) == ["E4", "E4", "G4"]


def test_the_measures_of_a_score_are_gathered_by_offset():
    """Every answer is music21's own for the same score."""
    first = m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4 g4 a4 b4 c'4")
    second = m.from_tiny_notation("tinyNotation: 4/4 C4 D4 E4 F4 G4 A4 B4 c4")
    whole = m.Score()
    whole.insert(0.0, first)
    whole.insert(0.0, second)

    def shown(the_map):
        return {at: [bar.number for bar in bars] for at, bars in the_map.items()}

    assert shown(first.measureOffsetMap()) == {0.0: [1], 4.0: [2]}
    # A score answers out of its parts, so the measures standing together
    # in the two parts are listed together.
    assert shown(whole.measureOffsetMap()) == {0.0: [1, 1], 4.0: [2, 2]}
    assert list(whole.measureOffsetMap()) == [0.0, 4.0]
    # An OrderedDict, as music21's, which its repr shows.
    assert type(whole.measureOffsetMap()) is collections.OrderedDict
    # The measures are the parts' own objects.
    assert whole.measureOffsetMap()[0.0][0] is first.getElementsByClass("Measure")[0]
    # Gathering by another class is refused rather than answered without
    # the sites it would need.
    with pytest.raises(m.StreamException):
        whole.measureOffsetMap(["Note"])


def test_an_object_is_inserted_and_what_follows_shifted():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    for at, name in ((0.0, "C4"), (1.0, "D4"), (2.0, "E4")):
        line.insert(at, m.Note(name, quarterLength=1.0))

    def shown(stream):
        return sorted((stream.elementOffset(e), e.nameWithOctave) for e in stream)

    # Everything from the element nearest after the offset is moved far
    # enough that it starts where the new note ends.
    assert line.insertAndShift(1.0, m.Note("F4", quarterLength=2.0)) is None
    assert shown(line) == [(0.0, "C4"), (1.0, "F4"), (3.0, "D4"), (4.0, "E4")]

    # Nothing standing after the offset means nothing to move.
    tail = m.Stream()
    tail.insert(0.0, m.Note("C4", quarterLength=1.0))
    tail.insertAndShift(4.0, m.Note("A4", quarterLength=1.0))
    assert shown(tail) == [(0.0, "C4"), (4.0, "A4")]


def test_a_stream_is_divided_by_what_a_function_says():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    for at, name in enumerate(["C4", "G5", "E4", "B5"]):
        line.insert(float(at), m.Note(name, quarterLength=1.0))
    line.insert(0.0, m.TrebleClef())

    high, low = line.splitByClass("Note", lambda n: n.octave > 4)
    assert [e.nameWithOctave for e in high] == ["G5", "B5"]
    assert [e.nameWithOctave for e in low] == ["C4", "E4"]
    # Each keeps the offset it stood at, and the objects are the stream's
    # own, so the clef -- of another class -- is in neither.
    assert [high.elementOffset(e) for e in high] == [1.0, 3.0]
    assert list(low)[0] is line.notes[0]

    # No class at all takes everything the stream holds, as music21 does.
    every, none = line.splitByClass(None, lambda e: True)
    assert len(every) == 5
    assert len(none) == 0


def test_measures_are_taken_from_a_part_as_music21_takes_them():
    """Every answer is music21's own for the same part and score."""
    line = m.from_tiny_notation(
        "tinyNotation: 4/4 c4 d4 e4 f4 g4 a4 b4 c'4 d'4 e'4 f'4 g'4"
    )

    def shown(stream):
        out = []
        for element in stream:
            at = stream.elementOffset(element)
            if getattr(element, "isStream", False):
                out.append(f"[{type(element).__name__} {element.number}@{at}]")
            else:
                out.append(f"{type(element).__name__}@{at}")
        return out

    # The first measure stands at nought, and before it what was in force
    # where it begins: the clef and the meter, which music21 puts first by
    # giving them the measure's priority less one.
    assert shown(line.measures(2, 3)) == [
        "TrebleClef@0.0",
        "TimeSignature@0.0",
        "[Measure 2@0.0]",
        "[Measure 3@4.0]",
    ]
    assert shown(line.measures(3, 3)) == [
        "TrebleClef@0.0",
        "TimeSignature@0.0",
        "[Measure 3@0.0]",
    ]
    # With indices music21 slices, so the end is left out.
    assert shown(line.measures(0, 1, indicesNotNumbers=True)) == ["[Measure 1@0.0]"]
    assert shown(line.measures(9, 10)) == []

    one = line.measure(2)
    assert one.number == 2
    assert [n.nameWithOctave for n in one.notes] == ["G4", "A4", "B4", "C5"]
    # The measure is the part's own object.
    assert one is line.getElementsByClass("Measure")[1]
    assert line.measure(9) is None

    # A score answers a score of each part's measures of that number.
    whole = m.Score()
    whole.insert(0.0, m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4 g4 a4 b4 c'4"))
    whole.insert(0.0, m.from_tiny_notation("tinyNotation: 4/4 C4 D4 E4 F4 G4 A4 B4 c4"))
    cut = whole.measures(2, 2)
    assert isinstance(cut, m.Score)
    assert [shown(part) for part in cut] == [
        ["TrebleClef@0.0", "TimeSignature@0.0", "[Measure 2@0.0]"],
        ["BassClef@0.0", "TimeSignature@0.0", "[Measure 2@0.0]"],
    ]


def test_a_stream_says_where_each_element_begins_and_ends():
    """Every answer is music21's own for the same streams."""
    line = m.Stream()
    line.insert(0.0, m.TrebleClef())
    for at, name in ((0.0, "C4"), (1.0, "D4"), (2.0, "E4")):
        line.insert(at, m.Note(name, quarterLength=1.0))

    def shown(the_map):
        return [
            (type(e.element).__name__, e.offset, e.endTime, e.voiceIndex)
            for e in the_map
        ]

    assert shown(line.offsetMap()) == [
        ("TrebleClef", 0.0, 0.0, None),
        ("Note", 0.0, 1.0, None),
        ("Note", 1.0, 2.0, None),
        ("Note", 2.0, 3.0, None),
    ]
    assert line.offsetMap()[0]._fields == ("element", "offset", "endTime", "voiceIndex")
    # The element is the stream's own object.
    assert line.offsetMap()[0].element is list(line)[0]

    # A measure with voices is read voice by voice, what stands outside
    # them first and with no voice of its own, as music21 reads it.
    bar = m.Measure()
    first = m.Voice()
    first.insert(0.0, m.Note("C4", quarterLength=2.0))
    second = m.Voice()
    second.insert(0.0, m.Note("E4", quarterLength=1.0))
    second.insert(1.0, m.Note("F4", quarterLength=1.0))
    bar.insert(0.0, m.TrebleClef())
    bar.insert(0.0, first)
    bar.insert(0.0, second)
    assert shown(bar.offsetMap()) == [
        ("TrebleClef", 0.0, 0.0, None),
        ("Note", 0.0, 2.0, 0),
        ("Note", 0.0, 1.0, 1),
        ("Note", 1.0, 2.0, 1),
    ]


def test_every_pitch_a_stream_holds_is_gathered():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    line.insert(0.0, m.Key("G"))
    line.insert(0.0, m.Note("C4", quarterLength=1.0))
    line.insert(1.0, m.Chord(["E4", "G4"]))
    line.insert(2.0, m.Rest(quarterLength=1.0))

    # A note's one pitch and a chord's two; the key's are not the music's
    # and music21 passes it over.
    assert [p.nameWithOctave for p in line.pitches] == ["C4", "E4", "G4"]
    # Each is the very object the note holds.
    assert line.pitches[0] is line.notes[0].pitch

    # The pitches of a nested stream come too, so a part answers for its
    # measures without being flattened.
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4")
    assert [p.nameWithOctave for p in part.pitches] == ["C4", "D4", "E4", "F4"]


def test_what_stands_around_an_element_is_extracted():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    for at, name in enumerate(["C4", "D4", "E4", "F4", "G4", "A4", "B4", "c5"]):
        line.insert(float(at), m.Note(name, quarterLength=1.0))
    middle = list(line)[4]

    around = line.extractContext(middle, 2.0, 2.0)
    # From two quarters before it begins to two past where it ends, the
    # elements keeping the offsets they stood at.
    assert [(around.elementOffset(e), e.nameWithOctave) for e in around] == [
        (2.0, "E4"),
        (3.0, "F4"),
        (4.0, "G4"),
        (5.0, "A4"),
        (6.0, "B4"),
    ]
    assert list(around)[0] is list(line)[2]
    assert [e.nameWithOctave for e in line.extractContext(middle, 0.0, 1.0)] == [
        "G4",
        "A4",
    ]
    with pytest.raises(m.StreamException):
        line.extractContext(m.Note("C4"))


def test_a_measure_is_filled_out_with_rests():
    """Every answer is music21's own for the same part."""
    line = m.Part()
    bar = m.Measure()
    bar.insert(0.0, m.TimeSignature("4/4"))
    bar.insert(0.0, m.Note("C4", quarterLength=1.0))
    bar.insert(3.0, m.Note("D4", quarterLength=1.0))
    line.insert(0.0, bar)

    filled = line.makeRests(fillGaps=True, timeRangeFromBarDuration=True)
    assert [
        (type(e).__name__, getattr(e, "quarterLength", 0.0))
        for e in filled.recurse()
        if not getattr(e, "isStream", False)
    ] == [("TimeSignature", 0.0), ("Note", 1.0), ("Rest", 2.0), ("Note", 1.0)]

    # That one combination of music21's keywords is what the crate
    # answers, so its defaults are refused rather than answered as though
    # they had been asked for.
    with pytest.raises(m.StreamException):
        line.makeRests()


def test_what_sounds_while_another_part_sounds_is_found():
    """Every answer is music21's own for the same two streams."""
    upper = m.Stream()
    upper.insert(0.0, m.Note("C5", quarterLength=2.0))
    upper.insert(2.0, m.Note("D5", quarterLength=2.0))
    lower = m.Stream()
    for at, name in enumerate(["C3", "D3", "E3", "F3"]):
        lower.insert(float(at), m.Note(name, quarterLength=1.0))

    held = list(upper)[1]
    found = lower.allPlayingWhileSounding(held, upper)
    # Each at its offset from where the note searched for stands.
    assert [(found.elementOffset(e), e.nameWithOctave) for e in found] == [
        (0.0, "E3"),
        (1.0, "F3"),
    ]
    # And they are the lower stream's own notes.
    assert list(found)[0] is list(lower)[2]

    found = lower.allPlayingWhileSounding(list(upper)[0], upper)
    assert [(found.elementOffset(e), e.nameWithOctave) for e in found] == [
        (0.0, "C3"),
        (1.0, "D3"),
    ]


def test_what_sounds_where_a_note_is_struck_is_found():
    """Every answer is music21's own for the same two streams."""
    upper = m.Stream()
    upper.insert(0.0, m.Note("C5", quarterLength=2.0))
    upper.insert(2.0, m.Note("D5", quarterLength=2.0))
    lower = m.Stream()
    lower.insert(0.0, m.Note("C3", quarterLength=3.0))
    lower.insert(3.0, m.Note("D3", quarterLength=1.0))

    # The long note below is sounding where each of the two above starts.
    assert lower.playingWhenAttacked(list(upper)[0], upper).nameWithOctave == "C3"
    assert lower.playingWhenAttacked(list(upper)[1], upper).nameWithOctave == "C3"
    assert lower.playingWhenAttacked(list(upper)[0], upper) is list(lower)[0]

    # Of several standing there the first of the searched element's class
    # wins, so the note rather than the clef.
    mixed = m.Stream()
    mixed.insert(0.0, m.TrebleClef())
    mixed.insert(0.0, m.Note("E3", quarterLength=1.0))
    assert mixed.playingWhenAttacked(list(upper)[0], upper).nameWithOctave == "E3"
    assert m.Stream().playingWhenAttacked(list(upper)[0], upper) is None


@pytest.mark.filterwarnings("ignore:Stream.hasElementOfClass was deprecated")
def test_a_class_filter_reads_what_music21_says_a_thing_is():
    """Every count is music21's own for the same stream.

    A class of this package's answers to its own name and to the classes
    it extends; what music21 says a thing *is* besides -- a `GeneralNote`,
    a `NotRest`, a `Music21Object` -- is a class nothing here is named
    after, and the crate's hierarchy is what answers for it.
    """
    line = m.Stream()
    for at, element in enumerate(
        (
            m.TrebleClef(),
            m.KeySignature(2),
            m.TimeSignature("4/4"),
            m.MetronomeMark(number=96),
            m.Dynamic("mf"),
            m.Note("C4"),
            m.Chord(["E4", "G4"]),
            m.Rest(quarterLength=1.0),
            m.ChordSymbol("C"),
        )
    ):
        line.insert(float(at), element)

    def count(name):
        return len(line.getElementsByClass(name))

    # The leaves of music21's hierarchy, which the class names alone answer.
    assert (count("Note"), count("Rest"), count("Dynamic")) == (1, 1, 1)
    assert (count("TrebleClef"), count("MetronomeMark")) == (1, 1)
    # And the classes above them, which they do not.
    assert count("GeneralNote") == 4
    assert count("NotRest") == 3
    assert count("ChordBase") == 2
    assert count("Chord") == 2
    assert count("Harmony") == 1
    assert count("TempoIndication") == 1
    assert count("TimeSignatureBase") == 1
    assert count("Music21Object") == 9
    # A list of classes takes anything answering to one of them.
    assert len(line.getElementsByClass(["Clef", "NotRest"])) == 4
    assert sorted(
        type(e).__name__ for e in line.getElementsNotOfClass("GeneralNote")
    ) == ["Dynamic", "KeySignature", "MetronomeMark", "TimeSignature", "TrebleClef"]
    assert line.hasElementOfClass("NotRest")
    assert not line.hasElementOfClass("Unpitched")

    # A stream is asked by its kind, and is a Music21Object like anything
    # else the stream holds.
    holder = m.Part()
    holder.insert(0.0, m.Measure())
    assert len(holder.getElementsByClass("Music21Object")) == 1
    assert len(holder.getElementsByClass("Stream")) == 1
    assert len(holder.getElementsByClass("Measure")) == 1
    assert len(holder.getElementsByClass("Voice")) == 0


def test_a_thing_says_what_it_is_as_music21_says_it():
    """Every chain is music21's own `classes` for the same object."""
    assert m.Note("C4").classes == [
        "Note",
        "NotRest",
        "GeneralNote",
        "Music21Object",
        "ProtoM21Object",
        "object",
    ]
    assert m.Rest().classes == [
        "Rest",
        "GeneralNote",
        "Music21Object",
        "ProtoM21Object",
        "object",
    ]
    assert m.Chord(["C4", "E4"]).classes[:3] == ["Chord", "ChordBase", "NotRest"]
    assert m.ChordSymbol("C").classes[:4] == [
        "ChordSymbol",
        "Harmony",
        "Chord",
        "ChordBase",
    ]
    # A clef of a kind, an instrument of a kind and a key carry the chains
    # music21 gives them, which the crate's lineage table says and
    # `class_lineage_parity` holds to music21.
    assert m.TrebleClef().classes[:4] == ["TrebleClef", "GClef", "PitchClef", "Clef"]
    assert m.Ocarina().classes[:4] == [
        "Ocarina",
        "Flute",
        "WoodwindInstrument",
        "Instrument",
    ]
    assert m.Key("G").classes[:5] == [
        "Key",
        "KeySignature",
        "DiatonicScale",
        "ConcreteScale",
        "Scale",
    ]
    # A stream is a `Generic` to music21, being typed by what it holds.
    assert m.Measure().classes == [
        "Measure",
        "Stream",
        "StreamCore",
        "Music21Object",
        "ProtoM21Object",
        "Generic",
        "object",
    ]
    # And what a thing says it is, a filter finds it by.
    line = m.Stream()
    line.insert(0.0, m.Key("G"))
    assert len(line.getElementsByClass("Scale")) == 1


def test_the_overlaps_in_a_stream_are_gathered_by_offset():
    """Every answer is music21's own for the same streams."""

    def shown(found):
        return {
            at: [e.nameWithOctave for e in held] for at, held in sorted(found.items())
        }

    line = m.Stream()
    line.insert(0.0, m.Note("C4", quarterLength=2.0))
    line.insert(1.0, m.Note("E4", quarterLength=1.0))
    line.insert(3.0, m.Note("G4", quarterLength=1.0))
    # The one overlapped is listed before the one that found it, which is
    # the order music21's own dictionary takes them in.
    assert shown(line.getOverlaps()) == {0.0: ["E4", "C4"]}

    none = m.Stream()
    for at in (0.0, 1.0, 2.0):
        none.insert(at, m.Note("C4", quarterLength=1.0))
    assert none.getOverlaps() == {}
    assert none.isSequence()

    # The stream is read flattened, so notes overlapping inside a measure
    # are found from the part, and they are the measure's own objects.
    held = m.Part()
    first = m.Measure()
    first.insert(0.0, m.Note("C4", quarterLength=4.0))
    first.insert(0.0, m.Note("E4", quarterLength=1.0))
    first.insert(2.0, m.Note("G4", quarterLength=1.0))
    held.insert(0.0, first)
    assert shown(held.getOverlaps()) == {0.0: ["E4", "G4", "C4"]}
    assert held.getOverlaps()[0.0][0] is list(first)[1]


def test_which_beat_of_which_measure_an_offset_falls_on():
    """Every answer is music21's own for the same part and score."""
    line = m.from_tiny_notation("tinyNotation: 3/4 c4 d4 e4 f4 g4 a4 b4 c'4 d'4")

    def asked(at):
        beat, measure = line.beatAndMeasureFromOffset(at)
        return (beat, measure.number)

    assert [asked(at) for at in (0.0, 1.0, 2.5)] == [(1.0, 1), (2.0, 1), (3.5, 1)]
    assert [asked(at) for at in (3.0, 4.0)] == [(1.0, 2), (2.0, 2)]
    assert [asked(at) for at in (6.0, 8.5)] == [(1.0, 3), (3.5, 3)]
    # Past the end music21 refuses, and so does this.
    with pytest.raises(m.StreamException):
        line.beatAndMeasureFromOffset(99.0)

    # A score is asked through the first of its parts that has measures,
    # and the measure handed back is that part's own object.
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4 g4 a4 b4 c'4")
    whole = m.Score()
    whole.insert(0.0, part)
    assert whole.beatAndMeasureFromOffset(2.0)[0] == 3.0
    assert whole.beatAndMeasureFromOffset(5.0)[1].number == 2
    assert whole.beatAndMeasureFromOffset(0.0)[1] is part.getElementsByClass("Measure")[0]


def test_whether_a_stream_is_at_sounding_pitch_is_said_as_music21_says_it():
    """Every answer, and the refusal, is music21's own."""
    part = m.Part()
    # Nothing has decided, which music21 calls 'unknown'.
    assert part.atSoundingPitch == "unknown"
    part.atSoundingPitch = True
    assert part.atSoundingPitch is True
    part.atSoundingPitch = False
    assert part.atSoundingPitch is False
    part.atSoundingPitch = "unknown"
    assert part.atSoundingPitch == "unknown"
    with pytest.raises(m.StreamException):
        part.atSoundingPitch = "junk"

    # A reader says it, and turning the part to sounding pitch says so.
    read = m.from_musicxml(MUSICXML)
    assert read.parts[0].atSoundingPitch is True
    written = read.parts[0].toWrittenPitch()
    assert written.atSoundingPitch is False


ARTICULATED = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN"
  "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="4.0">
  <part-list><score-part id="P1"><part-name>Music</part-name></score-part></part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>1</divisions>
        <key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <note>
        <pitch><step>C</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type>
        <notations>
          <articulations><staccato/><accent/></articulations>
          <ornaments><trill-mark/></ornaments>
        </notations>
        <lyric number="1"><syllabic>single</syllabic><text>sung</text></lyric>
      </note>
      <note>
        <pitch><step>D</step><octave>4</octave></pitch>
        <duration>3</duration><type>half</type><dot/>
      </note>
    </measure>
  </part>
</score-partwise>
"""


def test_a_note_is_inserted_into_what_already_stands_there():
    """Every answer is music21's own for the same streams."""

    def shown(line):
        return [
            (
                line.elementOffset(e),
                type(e).__name__,
                " ".join(p.nameWithOctave for p in getattr(e, "pitches", ())),
                e.quarterLength,
            )
            for e in line
        ]

    # A note where a note stands makes a chord as long as what stood there.
    line = m.Stream()
    line.insert(0.0, m.Note("C4", quarterLength=2.0))
    line.insertIntoNoteOrChord(0.0, m.Note("E4", quarterLength=1.0))
    assert shown(line) == [(0.0, "Chord", "C4 E4", 2.0)]

    # A chord into a note, and a note into a chord.
    line = m.Stream()
    line.insert(0.0, m.Note("C4", quarterLength=2.0))
    line.insertIntoNoteOrChord(0.0, m.Chord(["E4", "G4"], quarterLength=1.0))
    assert shown(line) == [(0.0, "Chord", "C4 E4 G4", 2.0)]
    line = m.Stream()
    line.insert(0.0, m.Chord(["C4", "E4"], quarterLength=2.0))
    line.insertIntoNoteOrChord(0.0, m.Note("G4", quarterLength=1.0))
    assert shown(line) == [(0.0, "Chord", "C4 E4 G4", 2.0)]

    # A rest gives way, and one pitch is a note unless chords are asked for.
    line = m.Stream()
    line.insert(0.0, m.Rest(quarterLength=2.0))
    line.insertIntoNoteOrChord(0.0, m.Note("G4", quarterLength=1.0))
    assert shown(line) == [(0.0, "Note", "G4", 2.0)]
    line = m.Stream()
    line.insert(0.0, m.Rest(quarterLength=2.0))
    line.insertIntoNoteOrChord(0.0, m.Note("G4", quarterLength=1.0), chordsOnly=True)
    assert shown(line) == [(0.0, "Chord", "G4", 2.0)]

    # Where nothing stands, the object handed in is the one held.
    line = m.Stream()
    given = m.Note("A4", quarterLength=1.0)
    line.insertIntoNoteOrChord(2.0, given)
    assert list(line)[0] is given

    # Two things starting in the span is what music21 refuses.
    line = m.Stream()
    line.insert(0.0, m.Note("C4", quarterLength=1.0))
    line.insert(0.5, m.Note("D4", quarterLength=1.0))
    with pytest.raises(m.StreamException):
        line.insertIntoNoteOrChord(0.0, m.Note("E4", quarterLength=2.0))

    # The merged chord keeps what stood there carried: its articulations
    # and its lyrics.
    line = m.Stream()
    held = m.Note("C4", quarterLength=2.0)
    held.articulations = [m.Staccato()]
    held.lyric = "sung"
    line.insert(0.0, held)
    line.insertIntoNoteOrChord(0.0, m.Note("E4", quarterLength=1.0))
    made = list(line)[0]
    assert [type(a).__name__ for a in made.articulations] == ["Staccato"]
    assert [ly.text for ly in made.lyrics] == ["sung"]


def test_a_reader_carries_the_articulations_and_ornaments_through():
    """music21 answers the same for the same document."""
    read = m.from_musicxml(ARTICULATED)
    notes = [e for e in read.recurse() if getattr(e, "isNote", False)]
    assert [type(a).__name__ for a in notes[0].articulations] == ["Staccato", "Accent"]
    assert [type(e).__name__ for e in notes[0].expressions] == ["Trill"]
    assert notes[1].articulations == []


REPEATED = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN"
  "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="4.0">
  <part-list><score-part id="P1"><part-name>Music</part-name></score-part></part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>1</divisions>
        <key><fifths>0</fifths></key>
        <time><beats>2</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <barline location="left">
        <bar-style>heavy-light</bar-style>
        <repeat direction="forward"/>
      </barline>
      <note><pitch><step>C</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
      <note><pitch><step>D</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
    </measure>
    <measure number="2">
      <note><pitch><step>E</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
      <note><pitch><step>F</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
      <barline location="right">
        <bar-style>light-heavy</bar-style>
        <repeat direction="backward"/>
      </barline>
    </measure>
  </part>
</score-partwise>
"""


def test_a_barline_says_what_music21s_says():
    """Every answer, and every refusal, is music21's own."""
    assert m.Barline().type == "regular"
    assert m.Barline().location is None
    # A name is read as music21's standardizeBarType reads it, MusicXML's
    # two spellings included.
    assert m.Barline("double").type == "double"
    assert m.Barline("light-heavy").type == "final"
    assert m.Barline("double").musicXMLBarStyle() == "light-light"
    assert m.Barline("final").musicXMLBarStyle() == "light-heavy"
    assert repr(m.Barline("double")) == "<music21.bar.Barline type=double>"
    with pytest.raises(m.BarException):
        m.Barline("junk")

    # A repeat is drawn as its direction says: heavy-light where a repeat
    # starts, final where it ends.
    one = m.Repeat()
    assert (one.direction, one.times, one.type) == ("start", None, "heavy-light")
    assert repr(one) == "<music21.bar.Repeat direction=start>"
    other = m.Repeat(direction="end", times=3)
    assert (other.direction, other.times, other.type) == ("end", 3, "final")
    assert repr(other) == "<music21.bar.Repeat direction=end times=3>"
    # Turning it round turns the drawing round, as music21's setter does.
    other.direction = "start"
    assert other.type == "heavy-light"
    with pytest.raises(m.BarException):
        m.Repeat(direction="sideways")
    # And a repeat is a RepeatMark and a Barline, in music21's order,
    # which is what a filter finds it by.
    assert m.Repeat().classes[:3] == ["Repeat", "RepeatMark", "Barline"]
    assert m.Barline().classes[:1] == ["Barline"]


def test_a_measure_keeps_its_two_barlines():
    """Every answer is music21's own for the same measure and part."""
    bar = m.Measure()
    bar.append(m.Note("C4", quarterLength=1.0))
    assert (bar.leftBarline, bar.rightBarline) == (None, None)
    bar.rightBarline = m.Barline("final")
    assert bar.rightBarline.type == "final"
    # A name is taken as the type, as music21's setter takes one.
    bar.rightBarline = "double"
    assert bar.rightBarline.type == "double"
    bar.rightBarline = None
    assert bar.rightBarline is None

    # finalBarline is the last measure's right barline, and a score
    # answers one for each of its parts.
    line = m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4 g4 a4 b4 c'4")
    assert line.finalBarline.type == "final"
    line.finalBarline = "double"
    assert line.finalBarline.type == "double"
    whole = m.Score()
    whole.insert(0.0, m.from_tiny_notation("tinyNotation: 4/4 c4 d4 e4 f4"))
    whole.insert(0.0, m.from_tiny_notation("tinyNotation: 4/4 C4 D4 E4 F4"))
    whole.finalBarline = "double"
    assert [b.type for b in whole.finalBarline] == ["double", "double"]


def test_repeats_are_read_and_played_out():
    """Every answer is music21's own for the same document."""
    read = m.from_musicxml(REPEATED)
    part = read.parts[0]
    bars = list(part.getElementsByClass("Measure"))
    assert [b.number for b in bars] == [1, 2]
    assert bars[0].leftBarline.direction == "start"
    assert bars[0].rightBarline is None
    assert bars[1].rightBarline.direction == "end"

    played = part.expandRepeats()
    assert [
        (measure.number, measure.numberSuffix, [n.nameWithOctave for n in measure.notes])
        for measure in played.getElementsByClass("Measure")
    ] == [
        (1, None, ["C4", "D4"]),
        (2, None, ["E4", "F4"]),
        (1, "a", ["C4", "D4"]),
        (2, "a", ["E4", "F4"]),
    ]


WORDED = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN"
  "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="4.0">
  <part-list><score-part id="P1"><part-name>Music</part-name></score-part></part-list>
  <part id="P1">
    <measure number="1">
      <attributes><divisions>1</divisions><key><fifths>0</fifths></key>
        <time><beats>2</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef></attributes>
      <direction placement="above"><direction-type><words>dolce</words></direction-type></direction>
      <note><pitch><step>C</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
      <note><pitch><step>D</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
    </measure>
  </part>
</score-partwise>
"""


def test_words_are_read_and_carried_through():
    """music21 answers the same for the same document."""
    read = m.from_musicxml(WORDED)
    words = [e for e in read.recurse() if isinstance(e, m.TextExpression)]
    assert [(w.content, w.placement) for w in words] == [("dolce", "above")]
    # What music21 says it is, and how it writes it.
    assert words[0].classes[:2] == ["TextExpression", "Expression"]
    assert repr(m.TextExpression("dolce")) == (
        "<music21.expressions.TextExpression 'dolce'>"
    )
    # Long words are cut short in a repr, as music21 cuts them.
    assert repr(m.TextExpression("repeat 3 times")) == (
        "<music21.expressions.TextExpression 'repeat 3 t...'>"
    )

    # A repeat says its count in words: music21's getTextExpression.
    said = m.Repeat(direction="end", times=3).getTextExpression()
    assert said.content == "3x"
    assert m.Repeat(direction="end", times=3).getTextExpression(
        prefix="repeat ", postfix=" times"
    ).content == "repeat 3 times"
    # A repeat with no count has nothing to say; music21 writes the word
    # None into the text there, which is not worth reproducing.
    assert m.Repeat(direction="end").getTextExpression() is None


SLURRED = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN"
  "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="4.0">
  <part-list><score-part id="P1"><part-name>Music</part-name></score-part></part-list>
  <part id="P1">
    <measure number="1">
      <attributes><divisions>1</divisions><key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef></attributes>
      <note><pitch><step>C</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type>
        <notations><slur number="1" placement="above" type="start"/></notations></note>
      <note><pitch><step>D</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
      <note><pitch><step>E</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type>
        <notations><slur number="1" type="stop"/></notations></note>
      <note><pitch><step>F</step><octave>4</octave></pitch>
        <duration>1</duration><type>quarter</type></note>
    </measure>
  </part>
</score-partwise>
"""


def test_a_spanner_joins_the_notes_a_stream_holds():
    """Every answer is music21's own for the same document and stream."""
    # A spanner joins this package's own notes whether or not music21 is
    # there to be imported. It keeps its objects in music21's own
    # `SpannerStorage` where music21 can be asked for one, and a stream of
    # music21's holds nothing that is not a `Music21Object` -- so a note of
    # this package's, which is one only where something is installed over
    # music21, was refused and the slur could not be built at all. The
    # wheel was worse for having music21 beside it than without, which is
    # the one thing it must never be.
    joined = m.Slur(m.Note("C4"), m.Note("E4"))
    assert [held.nameWithOctave for held in joined.getSpannedElements()] == ["C4", "E4"]

    read = m.from_musicxml(SLURRED)
    # Asked of the whole tree, which is how music21's own code asks: the
    # crate's readers gather a part's spanners onto the score, where
    # music21's reader leaves them on the part, so `spanners` differs of
    # the two while the bundle does not.
    found = list(read.spannerBundle)
    assert [type(s).__name__ for s in found] == ["Slur"]
    slur = found[0]
    joined = slur.getSpannedElements()
    assert [n.nameWithOctave for n in joined] == ["C4", "E4"]
    # The notes it joins are the score's own.
    notes = [e for e in read.recurse() if getattr(e, "isNote", False)]
    assert joined[0] is notes[0]
    assert (slur.getFirst(), slur.getLast()) == (joined[0], joined[1])
    assert len(slur) == 2
    assert slur.placement == "above"
    assert slur.classes[:2] == ["Slur", "Spanner"]
    assert slur.hasSpannedElement(notes[0])
    assert not slur.hasSpannedElement(notes[1])

    # A slur built here reaches the writer, which is what one is for.
    bar = m.Measure()
    bar.insert(0.0, m.TimeSignature("4/4"))
    notes = [m.Note(name, quarterLength=1.0) for name in ("C4", "D4", "E4", "F4")]
    for at, note in enumerate(notes):
        bar.insert(float(at), note)
    part = m.Part()
    part.insert(0.0, bar)
    part.insert(0.0, m.Slur(notes[0], notes[2]))
    whole = m.Score()
    whole.insert(0.0, part)
    assert len(whole.spannerBundle) == 1
    # Two tags, a start and a stop, which is music21's count for the same
    # score.
    assert m.to_musicxml(whole).count("<slur") == 2

    # The bundle answers getByClass, as music21's does.
    assert len(whole.spannerBundle.getByClass("Slur")) == 1
    assert len(whole.spannerBundle.getByClass("Crescendo")) == 0
    # And every kind music21 has a class for has one here.
    for kind in (
        m.Slur,
        m.Crescendo,
        m.Diminuendo,
        m.Ottava,
        m.Line,
        m.Glissando,
        m.TrillExtension,
        m.TremoloSpanner,
        m.ArpeggioMarkSpanner,
        m.PedalMark,
        m.Neume,
        m.MultiMeasureRest,
    ):
        one = kind(notes[0], notes[1])
        assert len(one) == 2
        assert one.classes[-4:] == [
            "Spanner",
            "Music21Object",
            "ProtoM21Object",
            "object",
        ]
    # A hairpin is a DynamicWedge to music21 before it is a Spanner.
    assert m.Crescendo().classes[:3] == ["Crescendo", "DynamicWedge", "Spanner"]


def _rested_score(said):
    """A score of a note's measure and three of whole rests, the rests
    joined as one by a rest of several measures made with `said`."""
    part = m.Part()
    rests = []
    for number in range(1, 5):
        bar = m.Measure()
        bar.number = number
        if number == 1:
            bar.insert(0.0, m.TimeSignature("4/4"))
            bar.insert(0.0, m.Note("C4", quarterLength=4.0))
        else:
            rest = m.Rest(quarterLength=4.0)
            rests.append(rest)
            bar.insert(0.0, rest)
        part.insert(float(number - 1) * 4.0, bar)
    joined = m.MultiMeasureRest(*rests, **said)
    part.insert(0.0, joined)
    score = m.Score()
    score.insert(0.0, part)
    return score, joined


def test_a_multi_measure_rest_counts_its_measures():
    """music21's own `MultiMeasureRest` answers the same."""
    rests = [m.Rest(quarterLength=4.0) for _ in range(6)]
    joined = m.MultiMeasureRest(*rests)
    assert repr(joined) == "<music21.spanner.MultiMeasureRest 6 measures>"
    assert joined.numRests == 6
    assert joined.useSymbols is True
    assert joined.maxSymbols == 11
    joined.numRests = 10
    assert joined.numRests == 10
    joined.numRests = None
    assert joined.numRests == 6
    assert repr(m.MultiMeasureRest(rests[0])) == (
        "<music21.spanner.MultiMeasureRest 1 measure>"
    )
    assert not m.MultiMeasureRest(useSymbols=False).useSymbols
    with pytest.raises(AttributeError):
        m.Slur().numRests


def test_a_multi_measure_rest_is_written_and_read_back():
    """A `<multiple-rest>` in the measure its first rest stands in, as
    music21 writes one, and read back as music21 reads it."""
    score, joined = _rested_score({"useSymbols": False})
    joined.numRests = 5
    written = m.to_musicxml(score, encoding_date="2026-01-01")
    assert written.count("<multiple-rest") == 1
    assert '<multiple-rest use-symbols="no">5</multiple-rest>' in written
    before = written.index("<multiple-rest")
    assert written.rindex('number="2"', 0, before) > written.rindex('number="1"', 0, before)

    read = m.from_musicxml(written)
    found = list(read.spannerBundle.getByClass("MultiMeasureRest"))
    # Said to be of five, it takes the three rests there are and counts
    # those, as music21's reader and writer do.
    assert [repr(one) for one in found] == ["<music21.spanner.MultiMeasureRest 3 measures>"]
    assert found[0].useSymbols is False


def test_a_multi_measure_rest_is_written_as_music21_writes_it():
    pytest.importorskip("music21.stream")
    from music21 import converter

    score, _ = _rested_score({})
    written = m.to_musicxml(score, encoding_date="2026-01-01")
    theirs = converter.parse(written, format="musicxml")
    found = list(theirs.recurse().getElementsByClass("MultiMeasureRest"))
    assert [repr(one) for one in found] == ["<music21.spanner.MultiMeasureRest 3 measures>"]
    assert found[0].useSymbols is True


def test_a_slur_is_read_from_abc_as_music21_reads_it():
    """music21 answers the same for the same tune."""
    read = m.from_abc("X:1\nT:Slurred\nM:4/4\nL:1/4\nK:C\n(CDE) F |]\n")
    found = list(read.spannerBundle)
    assert [type(s).__name__ for s in found] == ["Slur"]
    assert [n.nameWithOctave for n in found[0].getSpannedElements()] == [
        "C4",
        "D4",
        "E4",
    ]


def test_a_measure_answers_for_its_bar():
    """Every answer is music21's own for the same measure."""
    bar = m.Measure()
    bar.number = 14
    bar.numberSuffix = "a"
    bar.insert(0.0, m.TimeSignature("3/4"))
    bar.insert(0.0, m.Note("C4", quarterLength=1.0))

    assert bar.measureNumberWithSuffix() == "14a"
    assert bar.barDuration.quarterLength == 3.0
    # A third of its bar. music21 answers the Fraction 1/3 where this
    # answers the float, as it does for every length and offset.
    assert bar.barDurationProportion() == pytest.approx(1 / 3)
    # The meter its one quarter note best fits.
    assert bar.bestTimeSignature().ratioString == "1/4"

    # A pickup is padded on the left by what it lacks of its bar.
    pickup = m.Measure()
    pickup.insert(0.0, m.TimeSignature("4/4"))
    pickup.insert(0.0, m.Note("C4", quarterLength=1.0))
    padded = pickup.padAsAnacrusis()
    assert padded.paddingLeft == 3.0
    # music21 changes the measure it is given; the answer here is a new
    # one, as every other edit in this package is.
    assert pickup.paddingLeft == 0.0

    # With useInitialRests the rests it starts with go, and what follows
    # moves back, which is music21's own answer for the same measure.
    resty = m.Measure()
    resty.insert(0.0, m.TimeSignature("4/4"))
    resty.insert(0.0, m.Rest(quarterLength=2.0))
    resty.insert(2.0, m.Note("C4", quarterLength=1.0))
    used = resty.padAsAnacrusis(useInitialRests=True)
    assert used.paddingLeft == 3.0
    assert [type(e).__name__ for e in used] == ["TimeSignature", "Note"]


def test_a_measure_is_numbered_and_padded_as_music21_does():
    """Every answer is music21's own for the same measure."""
    bar = m.Measure()
    # What music21's own `Measure.__init__` gives every measure.
    assert (bar.number, bar.numberSuffix) == (0, None)
    assert (bar.paddingLeft, bar.paddingRight) == (0.0, 0.0)

    # The constructor reads a name as music21 reads one.
    assert (m.Measure(number="12b").number, m.Measure(number="12b").numberSuffix) == (
        12,
        "b",
    )
    assert (m.Measure(number=7).number, m.Measure(number=7).numberSuffix) == (7, None)

    # A number leaves the suffix as it stands, as music21's attribute
    # does. Assigning a *name* splits it here, where music21 would keep
    # the whole string as the number -- the number is a number here.
    bar.number = 14
    bar.numberSuffix = "a"
    assert bar.measureNumberWithSuffix() == "14a"
    bar.number = 15
    assert (bar.number, bar.numberSuffix) == (15, "a")
    bar.number = "16c"
    assert (bar.number, bar.numberSuffix) == (16, "c")


def test_instruments_rearrange_a_stream_as_music21s_do():
    """Every answer is music21's own for the same part."""
    line = m.Part()
    line.insert(0.0, m.Flute())
    line.insert(0.0, m.Note("C4", quarterLength=1.0))
    line.insert(1.0, m.Note("D4", quarterLength=1.0))
    line.insert(2.0, m.Violin())
    line.insert(2.0, m.Note("E4", quarterLength=1.0))
    line.insert(3.0, m.Note("F4", quarterLength=1.0))

    # A part per instrument, each holding what that instrument plays.
    score = m.partitionByInstrument(line)
    assert [
        (
            [type(i).__name__ for i in part.recurse() if hasattr(i, "instrumentName")],
            [n.nameWithOctave for n in part.recurse() if getattr(n, "isNote", False)],
        )
        for part in score
    ] == [(["Flute"], ["C4", "D4"]), (["Violin"], ["E4", "F4"])]

    # Bundling puts the instrument onto the notes that sound it, so
    # nothing but notes is left standing in the stream.
    bundled = m.bundleInstruments(line)
    assert [type(e).__name__ for e in bundled] == ["Note"] * 4

    # Unbundling takes each note's own instrument back out beside it.
    stored = m.Part()
    for at, (name, kind) in enumerate((("C4", m.Flute), ("D4", m.Violin))):
        one = m.Note(name, quarterLength=1.0)
        one.storedInstrument = kind()
        stored.insert(float(at), one)
    assert [type(e).__name__ for e in m.unbundleInstruments(stored)] == [
        "Flute",
        "Note",
        "Violin",
        "Note",
    ]

    # Two instruments of a kind at one offset settle into one.
    twice = m.Part()
    twice.insert(0.0, m.Flute())
    twice.insert(0.0, m.Flute())
    twice.insert(0.0, m.Note("C4", quarterLength=1.0))
    assert [type(e).__name__ for e in m.deduplicate(twice)] == ["Flute", "Note"]

    # Each answers a new stream, as every edit in this package does, so
    # music21's inPlace is refused rather than answered differently.
    with pytest.raises(m.StreamException):
        m.deduplicate(twice, inPlace=True)


def test_a_line_is_measured_as_music21_measures_it():
    """Every answer is music21's own for the same stream."""
    line = m.Stream()
    at = 0.0
    for name, length in (
        ("C4", 1.0),
        ("D4", 0.5),
        ("E4", 0.5),
        ("F4", 2.0),
        ("G4", 1.0),
        ("A4", 1.0),
        ("B4", 2.0),
    ):
        line.insert(at, m.Note(name, quarterLength=length))
        at += length

    # To nine places, which is as far as music21's own answer goes.
    assert round(m.nPVI(line), 9) == 53.333333333
    assert round(m.melodicIntervalVariability(line), 9) == 22.268088571
    # The keywords are findConsecutiveNotes', which music21 passes on.
    assert round(m.melodicIntervalVariability(line, skipUnisons=True), 9) == (
        22.268088571
    )

    # nPVI counts every element, clefs and the final barline among them,
    # as music21's docstring says: 3.2 over nine elements.
    part = m.from_tiny_notation("tinyNotation: 4/4 c4 d8 e8 f2 g4 a4 b2")
    assert round(m.nPVI(part.flatten()), 6) == 35.555556

    # A lyric under each note saying how deep in the beat it falls.
    labelled = m.labelBeatDepth(
        m.from_tiny_notation("tinyNotation: 4/4 c8 d8 e8 f8 g8 a8 b8 c'8")
    )
    assert [
        "".join(ly.text for ly in n.lyrics)
        for n in labelled.recurse()
        if getattr(n, "isNote", False)
    ] == ["****", "*", "**", "*", "***", "*", "**", "*"]

    # Thomassen's melodic accent goes onto each note's editorial, which is
    # where music21 writes it, and answers nothing.
    notes = [m.Note(name, quarterLength=1.0) for name in ("C4", "E4", "G4", "C5")]
    holder = m.Stream()
    for at, note in enumerate(notes):
        holder.insert(float(at), note)
    assert m.thomassenMelodicAccent(holder) is None
    assert [round(n.editorial.melodicAccent, 6) for n in notes] == [
        1.0,
        0.33,
        0.2211,
        0.67,
    ]


def test_a_notes_editorial_holds_what_an_analysis_found():
    """music21's own `Editorial` behaves this way."""
    note = m.Note("C4")
    # The same object every time, so what is written on it stays.
    assert note.editorial is note.editorial
    note.editorial.melodicAccent = 0.5
    assert note.editorial.melodicAccent == 0.5
    assert "melodicAccent" in note.editorial
    assert note.editorial["melodicAccent"] == 0.5

    # Three names answer None before anything writes them and two answer
    # an empty list, which is music21's own predefined set.
    assert m.Editorial().harmonicInterval is None
    assert m.Editorial().melodicInterval is None
    assert m.Editorial().ficta is None
    assert m.Editorial().footnotes == []
    assert m.Editorial().comments == []
    # Anything else raises until written, as music21's does.
    with pytest.raises(AttributeError):
        m.Editorial().nonsense


def test_the_interval_against_another_part_is_written_on_each_note():
    """Every answer is music21's own for the same two parts."""
    upper = m.from_tiny_notation("tinyNotation: 4/4 e'2 d'2 c'2 b2").flatten()
    lower = m.from_tiny_notation("tinyNotation: 4/4 c1 g1").flatten()
    assert upper.attachIntervalsBetweenStreams(lower) is None

    notes = [n for n in upper if getattr(n, "isNote", False)]
    assert [
        (n.nameWithOctave, n.editorial.harmonicInterval.name) for n in notes
    ] == [("E5", "M10"), ("D5", "M9"), ("C5", "P4"), ("B4", "M3")]

    # Asked again against a part of rests, every note's answer is cleared
    # rather than kept, which is what music21 does first thing.
    rests = m.from_tiny_notation("tinyNotation: 4/4 r1 r1").flatten()
    upper.attachIntervalsBetweenStreams(rests)
    assert [n.editorial.harmonicInterval for n in notes] == [None] * 4


def test_a_part_is_named_as_music21_names_it():
    """Every answer is music21's own for the same part."""
    bare = m.Part()
    assert (bare.partName, bare.partAbbreviation) == (None, None)

    named = m.Part()
    named.partName = "Flauto"
    assert named.partName == "Flauto"

    # Unsaid, a part answers for the first instrument it holds: its own
    # partName, else its instrumentName, and the abbreviation likewise.
    played = m.Part()
    played.insert(0.0, m.Flute())
    assert (played.partName, played.partAbbreviation) == ("Flute", "Fl")

    # music21 looks into the substreams too, a part's instrument often
    # standing in its first measure.
    nested = m.Part()
    bar = m.Measure()
    bar.insert(0.0, m.Flute())
    bar.insert(0.0, m.Note("C4", quarterLength=1.0))
    nested.insert(0.0, bar)
    assert nested.partName == "Flute"


def test_a_line_is_cut_into_its_runs_of_notes():
    """Every answer is music21's own for the same line."""
    line = m.from_tiny_notation("4/4 C4 r D E r r F r G r A B r c")
    runs = m.Segmenter.getSegmentsList(line)
    assert [[n.nameWithOctave for n in run] for run in runs] == [
        ["C3"],
        ["D3", "E3"],
        ["F3"],
        ["G3"],
        ["A3", "B3"],
        ["C4"],
    ]

    # A rest standing after another gives an empty run, as music21's does.
    kept = m.Segmenter.getSegmentsList(line, removeEmptyLists=False)
    assert [len(run) for run in kept] == [0, 1, 2, 0, 1, 1, 2, 1]

    # A run is the stream's own notes, and an interval is built on two of
    # them, so it keeps the very notes it was measured between.
    notes = [n for n in line.recurse() if getattr(n, "isNote", False)]
    assert runs[1][0] is notes[1]
    intervals = m.Segmenter.getIntervalList(line)
    assert [i.name for i in intervals] == ["M2", "M2"]
    assert intervals[0].noteStart is notes[1]
    assert intervals[0].noteEnd is notes[2]


def test_a_property_of_every_pitch_is_counted():
    """Every answer is music21's own for the same line."""
    line = m.from_tiny_notation("4/4 c4 d c e f# g a b-")
    assert sorted(m.pitchAttributeCount(line).items()) == [
        ("A", 1),
        ("B-", 1),
        ("C", 2),
        ("D", 1),
        ("E", 1),
        ("F#", 1),
        ("G", 1),
    ]
    assert sorted(m.pitchAttributeCount(line, "pitchClass").items()) == [
        (0, 2),
        (2, 1),
        (4, 1),
        (6, 1),
        (7, 1),
        (9, 1),
        (10, 1),
    ]
    # A Counter, as music21 answers, so ties order by what was met first.
    counted = m.pitchAttributeCount(m.from_tiny_notation("4/4 c4 c d d d e"))
    assert counted.most_common(2) == [("D", 3), ("C", 2)]


def test_a_chord_diagram_says_what_it_sounds():
    """Every answer is music21's own for the same diagram."""
    board = m.GuitarFretBoard(
        [m.FretNote(6, 3, 3), m.FretNote(5, 2, 2), m.FretNote(4, 0)]
    )
    assert repr(board) == "<music21.tablature.GuitarFretBoard 6 strings, 3 notes, 4 frets>"
    assert board.numStrings == 6
    assert [n.string for n in board.fretNotesLowestFirst()] == [6, 5, 4]
    assert board.getFretNoteByString(5).fret == 2
    assert board.getFretNoteByString(1) is None
    # Each string's open pitch raised by the fret stopping it, and nothing
    # for a string nobody stops.
    assert [p.nameWithOctave if p else None for p in board.getPitches()] == [
        "G2",
        "B2",
        "D3",
        None,
        None,
        None,
    ]
    assert repr(m.FretNote()) == "<music21.tablature.FretNote>"
    assert repr(m.FretNote(3, 2, 1)) == "<music21.tablature.FretNote 3rd string, 2nd fret, 1st finger>"


def test_words_are_read_off_a_score_and_stood_on_its_page():
    """Every answer is music21's own for the same words."""
    line = m.from_tiny_notation("4/4 c4_hel-   d_lo e_there f_now")
    assert m.assembleLyrics(line) == "hello there now"
    assert m.assembleAllLyrics(line) == "hello there now"
    assert m.prependArticle("Ale is Dear, The") == "The Ale is Dear"
    assert m.postpendArticle("The Ale is Dear") == "Ale is Dear, The"
    # A text box stands where it is told and keeps the style it is drawn
    # with, so writing into that style is writing into the box's.
    box = m.TextBox("Hello there, this is long", 250, 1000)
    assert repr(box) == "<music21.text.TextBox 'Hello ther...'>"
    assert (box.page, box.style.absoluteX, box.style.absoluteY) == (1, 250, 1000)
    assert (box.style.alignVertical, box.style.alignHorizontal) == ("top", "center")
    box.style.fontSize = 40
    assert box.style.fontSize == 40
    assert box.hasStyleInformation
    box.page = 3
    assert box.page == 3
    try:
        box.page = 0
    except Exception as error:  # noqa: BLE001 - the class is music21's
        assert "positive integer" in str(error)
    else:
        raise AssertionError("page zero was allowed")


def test_a_repeat_mark_says_what_it_is_written_with():
    """Every answer is music21's own for the same marks."""
    import copy

    segno = m.Segno()
    assert (segno.getText(), segno.useSymbol) == ("Segno", True)
    coda = m.Coda()
    assert (coda.getText(), coda.useSymbol) == ("Coda", True)
    # A coda given words it may be written with is written, not drawn.
    told = m.Coda("to Coda")
    assert (told.getText(), told.useSymbol) == ("to Coda", False)
    # And words it may not are passed over, as music21 passes them over.
    other = m.Coda("D.C. al fine")
    assert (other.getText(), other.useSymbol) == ("Coda", True)
    assert m.DaCapoAlFine().getText() == "Da Capo al fine"
    assert m.DalSegnoAlCoda().isValidText("d.s. al coda")
    assert not m.DalSegnoAlCoda().isValidText("Fine")
    # What music21 says each is, down to `Music21Object`.
    assert m.DaCapo().classes[:3] == ["DaCapo", "RepeatExpressionCommand", "RepeatExpression"]
    assert m.Segno().classes[1] == "RepeatExpressionMarker"
    copied = copy.deepcopy(told)
    assert (copied.getText(), copied.useSymbol) == ("to Coda", False)


def test_a_barline_is_copied_and_frozen():
    """Copying one rebuilt it by calling the class with the object itself,
    which is what Python's `copyreg` does for a class it knows nothing
    else about, and a barline read that as the type it is drawn with."""
    import copy
    import pickle

    line = m.Repeat(direction="end", times=3)
    copied = copy.deepcopy(line)
    assert copied is not line
    assert (copied.direction, copied.times, copied.type) == ("end", 3, "final")
    thawed = pickle.loads(pickle.dumps(line))
    assert (thawed.direction, thawed.times) == ("end", 3)
    # music21 refuses a count on a repeat that starts a passage, and one
    # below nought, each in its own words.
    start = m.Repeat(direction="start")
    for value, said in ((3, "start Repeat"), (-3, "less than zero")):
        try:
            start.times = value
        except Exception as error:  # noqa: BLE001 - the class is music21's
            assert said in str(error)
        else:
            raise AssertionError(f"times = {value} was allowed")


def test_a_pitch_is_read_from_its_name_in_another_language():
    """Every answer is music21's own for the same names."""
    assert m.toPitch("Es", "de").name == "E-"
    assert m.toPitch("H", "de").name == "B"
    assert [m.toPitch(name, "de").name for name in ("As", "A", "Ais")] == ["A-", "A", "A#"]
    assert m.toPitch("si", "it").name == "B"
    assert m.toPitch("ré", "fr").name == "D"
    # A name the language calls nothing is a C, as music21 answers.
    assert m.toPitch("Es", "it").name == "C"
    assert m.toPitch("Es", "la").name == "C"
    # The note is built on the pitch read, which carries no octave, as
    # music21's does: `<music21.note.Note E->`.
    assert m.toNote("Es", "de").nameWithOctave == "E-"
    assert [p.name for p in m.toChord(["Es", "Gis", "B"], "de").pitches] == ["E-", "G#", "B-"]
    # The dictionary music21 builds by writing every name out.
    german = m.generateLanguageDictionary("de")
    assert len(german) == 63
    assert german["H"] == "B"
    assert m.generateLanguageDictionary("la") == {}


def test_a_walk_answers_what_music21_s_walk_answers():
    """music21's `recurse` answers a RecursiveIterator, a StreamIterator,
    which its own code filters again; a list could not be filtered and a
    stream would sort what the walk met in order."""
    score = m.from_tiny_notation("4/4 c4 d8 e8 f2 g1")
    walked = score.recurse()
    assert type(walked).__name__ == "RecursiveIterator"
    assert isinstance(walked, m.StreamIterator)
    # The walk's order: each measure before what it holds.
    assert [type(e).__name__ for e in walked][:3] == ["Measure", "TrebleClef", "TimeSignature"]
    assert len(walked) == len([e for e in walked])
    assert walked[0] is walked.first()
    assert walked[-1] is walked.last()
    # A stretch of a walk is a list of what it found, as music21's
    # iterator answers and as music21's own search docstrings ask for.
    notes = walked.notes
    assert [n.nameWithOctave for n in notes[1:3]] == ["D4", "E4"]
    assert [n.nameWithOctave for n in notes[::2]] == ["C4", "E4", "G4"]
    assert notes[100:] == []
    # Filtered again, as music21's own code filters it.
    assert [n.nameWithOctave for n in walked.notes] == ["C4", "D4", "E4", "F4", "G4"]
    assert len(walked.notesAndRests) == 5
    assert len(walked.getElementsByClass("Measure")) == 2
    assert len(walked.getElementsNotOfClass("Measure")) == len(walked) - 2
    # Gathered back into a stream, each where it stood.
    gathered = walked.notes.stream()
    assert [gathered.elementOffset(n) for n in gathered] == [0.0, 1.0, 1.5, 2.0, 4.0]


def test_a_property_of_every_element_is_counted():
    """Every answer music21 gives for the same line, as far as the wheel's
    elements carry the property: a clef or a meter here has no length of
    its own, where music21's is counted as a nought."""
    line = m.from_tiny_notation("4/4 c4 d8 e8 f2")
    measure = line.getElementsByClass("Measure")[0]
    assert sorted(m.attributeCount(measure).items()) == [(0.5, 2), (1.0, 1), (2.0, 1)]
    # A clef answers to a name as well as a note does, as music21's does.
    assert sorted(m.attributeCount(measure, "name").items()) == [
        ("C", 1),
        ("D", 1),
        ("E", 1),
        ("F", 1),
        ("treble", 1),
    ]
    # A Counter, as music21 answers, so ties order by what was met first.
    counted = m.attributeCount(m.from_tiny_notation("4/4 c4 c4 d4 d4").flatten(), "name")
    assert counted.most_common(2) == [("C", 2), ("D", 2)]


def test_an_alteration_is_written_as_a_chord_symbol_writes_it():
    """Every answer is music21's own."""
    assert [m.alterToChordSymbolString(n) for n in (-2, -1, 0, 1, 2)] == [
        "bb",
        "b",
        "",
        "#",
        "##",
    ]


def test_a_key_is_read_for_every_measure():
    """Every answer is music21's own for the same line."""
    assert [m.divide(4.0, -1), m.divide(3.0, 0), m.divide(6.0, 2)] == [2.0, 3.0, 2.0]

    with pytest.raises(m.FloatingKeyException):
        m.KeyAnalyzer()
    bare = m.Part()
    bare.insert(0.0, m.Note("C4"))
    with pytest.raises(m.FloatingKeyException):
        m.KeyAnalyzer(bare)

    line = m.from_tiny_notation(
        "4/4 c4 e g c' c e g c' g b d' g d f# a d' e g# b e' a c# e a'"
    )
    analyzer = m.KeyAnalyzer(line)
    assert (analyzer.numMeasures, analyzer.windowSize) == (6, 4)
    assert analyzer.stream is line

    # Each measure on its own, by the Aarden-Essen weighting music21's
    # analyze('key') reads with, each key carrying how well it fitted and
    # the twenty-three that fitted less well.
    raw = analyzer.getRawKeyByMeasure()
    assert [str(k) for k in raw] == [
        "C major",
        "C major",
        "G major",
        "D major",
        "E major",
        "A major",
    ]
    assert len(raw[0].alternateInterpretations) == 23
    assert round(raw[0].correlationCoefficient, 6) == 0.71926
    assert len(analyzer.rawKeyByMeasure) == 6

    # The readings of one measure, spelled as music21 spells a key.
    readings = analyzer.getInterpretationByMeasure(0)
    assert sorted((n, round(v, 6)) for n, v in readings.items())[:4] == [
        ("A", -0.174943),
        ("A-", 0.18564),
        ("B", -0.351549),
        ("B-", 0.081055),
    ]

    # Smoothed by the measures around each, through the window said.
    assert [str(k) for k in analyzer.run()] == [
        "C major",
        "C major",
        "C major",
        "G major",
        "a minor",
        "A major",
    ]
    analyzer.windowSize = 1
    assert [str(k) for k in analyzer.run()] == [
        "C major",
        "C major",
        "G major",
        "D major",
        "A major",
        "A major",
    ]

    # The weighting is a function, as music21's is, so a caller may weigh
    # the window however it likes.
    analyzer.windowSize = 2
    analyzer.weightAlgorithm = lambda coefficient, distance: coefficient / (
        (abs(distance) + 1) ** 2
    )
    assert [str(k) for k in analyzer.run()] == [
        "C major",
        "C major",
        "G major",
        "D major",
        "E major",
        "A major",
    ]

    # A measure with no notes has no reading and no key of its own, so the
    # keys answered are one short, as music21's are.
    quiet = m.from_tiny_notation("4/4 c4 e g c' r1 d f a d'")
    hushed = m.KeyAnalyzer(quiet)
    hushed.windowSize = 1
    assert [None if k is None else str(k) for k in hushed.getRawKeyByMeasure()] == [
        "C major",
        None,
        "G major",
        "B- major",
        "D major",
        "G major",
    ]
    assert hushed.getInterpretationByMeasure(1) is None
    assert [str(k) for k in hushed.run()] == [
        "C major",
        "B- major",
        "d minor",
        "d minor",
        "d minor",
    ]


def test_the_span_of_what_a_stream_sounds():
    """Every answer is music21's own for the same stream."""
    ambitus = m.Ambitus()
    assert (ambitus.name, list(ambitus.identifiers)) == (
        "Ambitus Analysis",
        ["ambitus", "span"],
    )

    held = m.Chord(["a2", "b4", "c8"])
    stream = m.Stream()
    stream.append(held)
    low, high = ambitus.getPitchSpan(stream)
    assert (str(low), str(high)) == ("A2", "C8")
    # The stream's own pitch objects, not copies of them.
    assert low is held.pitches[0] and high is held.pitches[2]

    span = ambitus.getSolution(stream)
    assert span.name == "m38"
    assert span.pitchStart is held.pitches[0]

    # Nothing where the stream sounds nothing, and a chord symbol is
    # passed over, as music21 passes it over.
    quiet = m.Stream()
    quiet.append(m.Rest())
    assert ambitus.getPitchSpan(quiet) is None
    assert ambitus.getSolution(quiet) is None
    symbols = m.Stream()
    symbols.append(m.ChordSymbol("C6"))
    assert ambitus.getPitchSpan(symbols) is None

    # `process` answers a solution and a colour upstream, and the colour is
    # a keyscape's; the package leaves it out rather than answer half.
    assert not hasattr(ambitus, "process")


def test_the_key_a_stream_is_most_likely_in():
    """Every answer is music21's own for the same line."""
    line = m.from_tiny_notation("4/4 c4 e g c' c e g c' g b d' g")

    weighings = {
        "KeyWeightKeyAnalysis": ("KeyWeightKeyAnalysis Base Class", 0.873542),
        "KrumhanslSchmuckler": (
            "Krumhansl Schmuckler/Kessler Key Analysis",
            0.873542,
        ),
        "AardenEssen": ("Aarden Essen Key Analysis", 0.821518),
        "SimpleWeights": ("Simple Weight Key Analysis", 0.862911),
        "BellmanBudge": ("Bellman Budge Key Analysis", 0.836727),
        "TemperleyKostkaPayne": ("Temperley Kostka Payne Key Analysis", 0.843534),
    }
    for kind, (name, coefficient) in weighings.items():
        weigher = getattr(m, kind)()
        assert weigher.name == name
        assert len(weigher.getWeights("major")) == 12
        assert weigher.getWeights("MAJOR") == weigher.getWeights("major")
        with pytest.raises(m.DiscreteAnalysisException):
            weigher.getWeights("lydian")
        found = weigher.getSolution(line)
        assert str(found) == "C major"
        assert round(found.correlationCoefficient, 6) == coefficient
        assert len(found.alternateInterpretations) == 23
        # The base class weighs as Krumhansl-Schmuckler does, as music21's
        # does, and the subclasses by their own profile.
        assert not hasattr(weigher, "process")

    # The weights themselves are music21's, Krumhansl-Schmuckler for the
    # base class.
    assert m.KeyWeightKeyAnalysis().getWeights("major") == [
        6.35,
        2.23,
        3.48,
        2.33,
        4.38,
        4.09,
        2.52,
        5.19,
        2.39,
        3.66,
        2.29,
        2.88,
    ]
    assert m.SimpleWeights().getWeights("minor")[:3] == [2.0, 0.0, 1.0]
    assert [str(k) for k in m.AardenEssen().getSolution(line).alternateInterpretations[:3]] == [
        "G major",
        "c minor",
        "a minor",
    ]

    nothing = m.Stream()
    nothing.append(m.Rest())
    with pytest.raises(m.DiscreteAnalysisException):
        m.KrumhanslSchmuckler().getSolution(nothing)


def test_how_many_melodic_intervals_a_stream_uses():
    """Every count is music21's own for the same line."""
    diversity = m.MelodicIntervalDiversity()
    assert (diversity.name, list(diversity.identifiers)) == (
        "Interval Diversity",
        ["interval.diversity", "intervals"],
    )
    line = m.from_tiny_notation("4/4 c4 e g c' c e g c' g b d' g")
    found = diversity.countMelodicIntervals(line)
    assert sorted((k, v[1]) for k, v in found.items()) == [
        ("M3", 3),
        ("P4", 3),
        ("P5", 1),
        ("P8", 1),
        ("m3", 3),
    ]
    # An interval is built on the notes the stream holds, as music21 builds
    # it, so the count carries the score's own notes.
    notes = [n for n in line.recurse() if getattr(n, "isNote", False)]
    assert found["M3"][0].noteStart is notes[0]

    # Direction counts where music21 counts it, and a unison is passed over
    # unless it is asked for.
    assert sorted(
        (k, v[1]) for k, v in diversity.countMelodicIntervals(line, ignoreDirection=False).items()
    ) == [("M3", 3), ("P-4", 1), ("P-5", 1), ("P-8", 1), ("P4", 2), ("m3", 3)]
    unisons = diversity.countMelodicIntervals(
        m.from_tiny_notation("4/4 c4 c d d e e"), ignoreUnison=False
    )
    assert sorted((k, v[1]) for k, v in unisons.items()) == [("M2", 2), ("P1", 3)]

    # A dictionary given is counted into and handed back.
    again = diversity.countMelodicIntervals(line, found=dict(found))
    assert sorted((k, v[1]) for k, v in again.items()) == [
        ("M3", 6),
        ("P4", 6),
        ("P5", 2),
        ("P8", 2),
        ("m3", 6),
    ]

    # music21's own `process` passes `ignoreDirection` where `found` goes,
    # so it raises for any line of two notes; this does what its docstring
    # says, and its colour is the one white string music21 answers.
    assert diversity.process(line) == (5, "#ffffff")
    assert diversity.getSolution(line) == 5
    assert diversity.solutionToColor(5) == "#ffffff"


def outline_of(score):
    """Every part of a score, and in each the elements measure by measure."""
    out = []
    for part in score.getElementsByClass("Part"):
        written = []
        for measure in part.getElementsByClass("Measure"):
            held = []
            for element in measure:
                kind = type(element).__name__
                if getattr(element, "pitches", None):
                    names = "+".join(p.nameWithOctave for p in element.pitches)
                    held.append(f"{kind}({names},{element.quarterLength})")
                else:
                    held.append(kind)
            written.append(f"m{measure.number}[" + " ".join(held) + "]")
        out.append(" ".join(written))
    return out


def test_a_figured_bass_line_is_written_out():
    """Every answer is music21's own for the same line."""
    line = m.FiguredBassLine(m.Key("B"), m.TimeSignature("3/4"))
    assert (str(line.inKey), str(line.inTime)) == (
        "B major",
        "<music21.meter.TimeSignature 3/4>",
    )

    # As music21 does, the figures are written onto the note handed in.
    bass = m.Note("B2")
    line.addElement(bass)
    line.addElement(m.Note("C#3"), "6")
    line.addElement(m.Note("D#3"), "6")
    assert [lyric.text for lyric in bass.lyrics] == [""]
    assert bass.editorial.notationString is None

    written = line.generateBassLine()
    score = m.Score()
    score.insert(0.0, written)
    assert outline_of(score) == [
        "m1[BassClef KeySignature TimeSignature "
        "Note(B2,1.0) Note(C#3,1.0) Note(D#3,1.0) Barline]"
    ]
    assert [
        str(bar.rightBarline) for bar in written.getElementsByClass("Measure")
    ] == ["<music21.bar.Barline type=final>"]
    assert [
        [lyric.text for lyric in note.lyrics]
        for note in written.recurse()
        if getattr(note, "isNote", False)
    ] == [[""], ["6"], ["6"]]

    # Anything that is not a bass object is refused where music21 refuses
    # it: on reading the editorial it writes the figures onto.
    with pytest.raises(AttributeError):
        m.FiguredBassLine().addElement("C3")


def test_a_figured_bass_line_is_realized():
    """Every count and every voicing is music21's own for the same line."""
    line = m.FiguredBassLine()
    line.addElement(m.Note("C3", quarterLength=2.0))
    line.addElement(m.Note("G2", quarterLength=2.0), "7")
    line.addElement(m.Note("C3", quarterLength=4.0))

    segments = line.retrieveSegments()
    assert [
        (str(s.bassNote.pitch), s.bassNote.quarterLength, list(s.pitchNamesInChord))
        for s in segments
    ] == [
        ("C3", 2.0, ["C", "E", "G"]),
        ("G2", 2.0, ["G", "B", "D", "F"]),
        ("C3", 4.0, ["C", "E", "G"]),
    ]
    assert [(s.numParts, str(s._maxPitch)) for s in segments] == [(4, "B5")] * 3

    realization = line.realize()
    assert realization.getNumSolutions() == 20
    progressions = realization.getAllPossibilityProgressions()
    assert len(progressions) == 20
    assert [tuple(str(p) for p in voicing) for voicing in progressions[0]] == [
        ("G3", "E3", "C3", "C3"),
        ("B3", "F3", "D3", "G2"),
        ("C4", "E3", "C3", "C3"),
    ]

    # Keyboard style to begin with, as music21's is: the upper parts as
    # chords over the bass.
    assert realization.keyboardStyleOutput
    score = realization.generateRealizationFromPossibilityProgression(progressions[0])
    assert outline_of(score) == [
        "m1[TrebleClef KeySignature TimeSignature "
        "Chord(G3+E3+C3,2.0) Chord(B3+F3+D3,2.0)] m2[Chord(C4+E3+C3,4.0) Barline]",
        "m1[BassClef KeySignature TimeSignature Note(C3,2.0) Note(G2,2.0)] "
        "m2[Note(C3,4.0) Barline]",
    ]
    realization.keyboardStyleOutput = False
    chorale = realization.generateRealizationFromPossibilityProgression(progressions[0])
    assert len(outline_of(chorale)) == 4
    realization.keyboardStyleOutput = True

    # The rules and the parts are the caller's to say.
    loose = m.Rules()
    loose.forbidVoiceCrossing = False
    assert line.realize(loose).getNumSolutions() == 20
    assert line.realize(None, 3).getNumSolutions() == 0
    assert line.realize(None, 4, "F5").getNumSolutions() == 18

    # A line of one segment, and a line of chord symbols.
    short = m.FiguredBassLine()
    short.addElement(m.Note("C3", quarterLength=4.0))
    assert short.realize().getNumSolutions() == 21
    chords = m.FiguredBassLine()
    chords.addElement(m.ChordSymbol("C"))
    chords.addElement(m.ChordSymbol("G"))
    assert chords.realize().getNumSolutions() == 31

    # music21's own retrieveSegments raises an IndexError for a line with
    # nothing in it; this answers what realize's own docstring says.
    with pytest.raises(m.FiguredBassLineException):
        m.FiguredBassLine().realize()


def test_a_realization_chosen_at_random():
    """Chosen through Python's own random, which is where music21 chooses."""
    line = m.FiguredBassLine()
    line.addElement(m.Note("C3", quarterLength=2.0))
    line.addElement(m.Note("G2", quarterLength=2.0), "7")
    realization = line.realize()
    every = [
        [[p.nameWithOctave for p in voicing] for voicing in progression]
        for progression in realization.getAllPossibilityProgressions()
    ]

    random.seed(7)
    chosen = realization.getRandomPossibilityProgression()
    names = [[p.nameWithOctave for p in voicing] for voicing in chosen]
    assert names in every
    # A caller who seeds random gets the same realization twice.
    random.seed(7)
    again = realization.getRandomPossibilityProgression()
    assert [[p.nameWithOctave for p in voicing] for voicing in again] == names

    random.seed(7)
    assert len(outline_of(realization.generateRandomRealization())) == 2
    random.seed(7)
    assert len(outline_of(realization.generateRandomRealizations(2))) == 2
    # Asked for more than there are, it answers every one of them.
    asked = outline_of(realization.generateRandomRealizations(1000))
    assert len(asked) == len(outline_of(realization.generateAllRealizations()))


def test_a_part_laid_over_a_figured_bass_line():
    """Every answer is music21's own for the same line."""

    def overlaid():
        # A fresh line each time: music21's own retrieveSegments appends
        # the bass line to its overlaid parts, so asking it twice is not
        # asking the same thing twice. This one reads the line and leaves
        # it as it was.
        line = m.FiguredBassLine()
        line.addElement(m.Note("C3", quarterLength=1.0))
        line.addElement(m.Note("D3", quarterLength=1.0), "6")
        line.addElement(m.Note("E3", quarterLength=2.0), "6")
        top = m.Part()
        for name in ("E5", "F5", "G5", "C5"):
            top.append(m.Note(name, quarterLength=1.0))
        line.overlayPart(top)
        return line

    segments = overlaid().retrieveSegments()
    # Four segments for three bass notes: where the melody moves and the
    # bass holds, music21 makes a segment of no length whose other parts
    # must stay where they are.
    assert [float(s.quarterLength) for s in segments] == [1.0, 1.0, 2.0, 0.0]
    assert [
        [(part, str(held)) for part, held in s.fbRules._partPitchLimits]
        for s in segments
    ] == [
        [],
        [(1, "<music21.note.Note F>")],
        [(1, "<music21.note.Note G>")],
        [(1, "<music21.note.Note C>")],
    ]
    assert [list(s.fbRules._partsToCheck) for s in segments] == [[], [], [2, 3, 4], []]

    realization = overlaid().realize()
    assert realization.getNumSolutions() == 9
    score = realization.generateRealizationFromPossibilityProgression(
        realization.getAllPossibilityProgressions()[0]
    )
    assert outline_of(score) == [
        "m1[TrebleClef KeySignature TimeSignature "
        "Chord(E5+C5+G4,1.0) Chord(F5+B4+B4,1.0) Chord(G5+C5+G4,2.0) Barline]",
        "m1[BassClef KeySignature TimeSignature "
        "Note(C3,1.0) Note(D3,1.0) Note(E3,2.0)] m2[Note(E3,2.0) Barline]",
    ]


class _Counter:
    """A processor of the shape music21's WindowedAnalysis asks for."""

    def process(self, window):
        names = [
            n.nameWithOctave for n in window.recurse() if getattr(n, "isNote", False)
        ]
        if not names:
            raise m.DiscreteAnalysisException("nothing to analyse")
        return "+".join(names), "#%02x0000" % min(len(names), 255)


def test_an_analysis_run_over_windows_of_a_stream():
    """Every answer is music21's own for the same line and the same processor.

    The processor is the test's own, which is how the colour comes to be
    answered at all: a window's answer is (data, colour), and nothing in
    the package knows the colour a key or a pitch span is drawn in.
    """
    line = m.from_tiny_notation("4/4 c4 e g c' c e g c'")
    analysis = m.WindowedAnalysis(line, _Counter())

    # The stream cut into measures a quarter note long, and into any other
    # length the caller says.
    assert len(analysis.getMinimumWindowStream().getElementsByClass("Measure")) == 8
    assert len(analysis.getMinimumWindowStream("1/2").getElementsByClass("Measure")) == 4

    # One window at a time, then two, overlapping as music21 overlaps them.
    data, colours = analysis.analyze(1)
    assert data == ["C4", "E4", "G4", "C5", "C4", "E4", "G4", "C5"]
    assert colours == ["#010000"] * 8
    data, colours = analysis.analyze(2)
    assert data == ["C4+E4", "E4+G4", "G4+C5", "C5+C4", "C4+E4", "E4+G4", "G4+C5"]

    # Side by side, with music21's own warning where the windows do not
    # divide evenly, and the last window short.
    with pytest.warns(UserWarning, match="not divisible by windowSize"):
        data, colours = analysis.analyze(3, windowType="noOverlap")
    assert data == ["C4+E4+G4", "C5+C4+E4", "G4+C5"]

    # Averaged: for each quarter, every overlapping window holding it, put
    # end to end.
    data, colours = analysis.analyze(2, windowType="adjacentAverage")
    assert data == [
        "C4+E4",
        "C4+E4+E4+G4",
        "E4+G4+G4+C5",
        "G4+C5+C5+C4",
        "C5+C4+C4+E4",
        "C4+E4+E4+G4",
        "E4+G4+G4+C5",
        "G4+C5",
    ]

    # A window type nobody answers to is refused, as music21 refuses it.
    with pytest.raises(Exception):
        analysis.analyze(1, windowType="sideways")

    # Every window size, each with its answers, its colours and a note of
    # the size.
    solutions, colours, meta = analysis.process(1, 3, includeTotalWindow=False)
    assert [len(row) for row in solutions] == [8, 7, 6]
    assert [len(row) for row in colours] == [8, 7, 6]
    assert meta == [{"windowSize": 1}, {"windowSize": 2}, {"windowSize": 3}]
    # The whole stream is one of the sizes unless it is asked not to be.
    assert analysis.process(1, 2)[2] == [
        {"windowSize": 1},
        {"windowSize": 2},
        {"windowSize": 8},
    ]
    # A step written as a string doubles the size, as music21 reads it.
    assert analysis.process(1, 8, "2x", includeTotalWindow=False)[2] == [
        {"windowSize": 1},
        {"windowSize": 2},
        {"windowSize": 4},
    ]
    # `process` reads the window type loosely where `analyze` reads it
    # exactly, as music21 reads them.
    assert analysis.process(2, 2, 1, "nonoverlapping")[2] == [
        {"windowSize": 2},
        {"windowSize": 8},
    ]

    # A window the processor cannot read answers music21's own pair.
    quiet = m.WindowedAnalysis(m.from_tiny_notation("4/4 c4 r r e"), _Counter())
    data, colours = quiet.analyze(1)
    assert data == ["C4", (None, None, 0), (None, None, 0), "E4"]
    assert colours == ["#010000", "#ffffff", "#ffffff", "#010000"]

    # A score is flattened, as music21 flattens it: part-like substreams
    # are not supported there either.
    scored = m.Score()
    scored.insert(0.0, m.from_tiny_notation("4/4 c4 e g c'"))
    scored.insert(0.0, m.from_tiny_notation("4/4 e4 g c' e'"))
    assert m.WindowedAnalysis(scored, _Counter()).analyze(1)[0] == [
        "C4+E4",
        "E4+G4",
        "G4+C5",
        "C5+E5",
    ]

    with pytest.raises(m.WindowedAnalysisException):
        m.WindowedAnalysis("C4", _Counter())


def test_a_dynamic_says_what_it_is():
    """music21 writes a dynamic as its mark, and the class alone for none."""
    assert repr(m.Dynamic("mf")) == "<music21.dynamics.Dynamic mf>"
    assert repr(m.Dynamic("")) == "<music21.dynamics.Dynamic>"
    # Nothing said is music21's `n`, as the value itself says.
    assert repr(m.Dynamic()) == "<music21.dynamics.Dynamic n>"


def test_a_percussion_chord_says_what_it_strikes():
    """Several drums struck at once, which is not a chord by pitch."""
    struck = m.PercussionChord([m.Note("E5"), m.Note("C4")])
    # music21 writes what is struck, in the order it was given.
    assert repr(struck) == "<music21.percussion.PercussionChord [E5 C4]>"
    assert struck.isChord is False
    assert len(struck) == 2
    assert [pitch.nameWithOctave for pitch in struck.pitches] == ["E5", "C4"]
    # One holding nothing says where it sits instead, as music21's does.
    assert repr(m.PercussionChord()).startswith(
        "<music21.percussion.PercussionChord object at 0x"
    )

    # The same objects every time, and the ones a caller handed over.
    note = m.Note("D4")
    struck.notes = [note]
    assert struck.notes[0] is note

    # Writing the pitches replaces everything struck with notes of them,
    # which is music21's own setter.
    struck.pitches = [60]
    assert [held.pitch.nameWithOctave for held in struck.notes] == ["C4"]

    # Only a note or a stroke may be struck; a rest sounds nothing at all.
    with pytest.raises(TypeError):
        struck.notes = [m.Rest()]

    # Two are equal where they strike the same things in the same order,
    # and a copy strikes copies.
    copied = copy.deepcopy(struck)
    assert copied == struck
    assert copied.notes[0] is not struck.notes[0]
    assert m.PercussionChord([m.Note("C4"), m.Note("E4")]) != m.PercussionChord(
        [m.Note("E4"), m.Note("C4")]
    )


def test_a_midi_key_names_the_drum_it_plays():
    """The General MIDI percussion map, read either way."""
    mapper = m.PercussionMapper()
    # A key says which drum *and how it is played*: 36 is a bass drum
    # played `midi-1` and 35 the same drum played `acoustic`.
    played = mapper.midiPitchToInstrument(36)
    assert (played.instrumentName, played.modifier) == ("Bass Drum", "midi-1")
    assert mapper.midiPitchToInstrument(35).modifier == "acoustic"
    # A pitch is read as the key it is struck on.
    assert mapper.midiPitchToInstrument(m.Pitch(57)).instrumentName == "Crash Cymbals"

    # And back: the key a drum is struck on.
    assert mapper.midiInstrumentToPitch(played).nameWithOctave == "C2"

    # The key is the drum struck, not the class's own: a muted conga is
    # key 62 with the high drum's modifier, where 63 is it struck open.
    muted = mapper.midiPitchToInstrument(62)
    assert (muted.modifier, muted.percMapPitch, muted.muted) == ("high", 62, True)
    assert mapper.midiPitchToInstrument(63).muted is False

    # Every key the map names a drum for, against the class of that drum.
    mapping = mapper.reverseInstrumentMapping
    assert len(mapping) == 52
    assert mapping[36].__name__ == "BassDrum"

    # Nine of the map's sounds are no instrument, and each is a bare
    # unpitched percussion instrument under the sound's own name.
    sounds = mapper.namedSoundMapping
    assert len(sounds) == 9
    assert sounds[39] == "Hand Clap"
    clap = mapper.midiPitchToInstrument(39)
    assert (clap.instrumentName, clap.percMapPitch) == ("Hand Clap", 39)

    # A key the map names nothing for, and an instrument it has no key
    # for, are refused in music21's own words.
    with pytest.raises(m.MIDIPercussionException):
        mapper.midiPitchToInstrument(0)
    with pytest.raises(m.MIDIPercussionException):
        mapper.midiInstrumentToPitch(m.Piano())

    # Unless the caller asks for one anyway, which keeps the key.
    other = mapper.midiPitchToInstrument(22, raiseIfUnmapped=False)
    assert (other.instrumentName, other.percMapPitch) == ("Percussion", 22)


def test_lyrics_are_found_in_a_stream_as_text():
    """Each verse read as one text, and the notes a stretch is sung to."""
    line = m.from_tiny_notation("4/4 c4_Et d_in f_terra a_pax")
    searcher = m.LyricSearcher(line)
    assert searcher.indexText == "Et in terra pax"

    # Every lyric with where its text sits, on the stream's own notes.
    indexed = searcher.index()
    assert len(indexed) == 4
    first = indexed[0]
    assert (first.start, first.end, first.measure, first.text) == (0, 2, 1, "Et")
    assert first.el is line.recurse().notes[0]
    assert first.lyric is first.el.lyrics[0]
    assert repr(first) == (
        "IndexedLyric(el=<music21.note.Note C>, start=0, end=2, measure=1, "
        "lyric=<music21.note.Lyric number=1 syllabic=single text='Et'>, "
        "text='Et', identifier=1)"
    )
    # music21's is a namedtuple, so it is read as a tuple too, and one part
    # may be written afresh.
    assert len(first) == 9
    assert tuple(first)[1:4] == (0, 2, 1)
    assert first.modify(text="ET").text == "ET"
    assert first.text == "Et"

    # A stretch of text across a word break is sung to both its notes.
    found = searcher.search("in ter")
    assert len(found) == 1
    assert found[0].matchText == "in ter"
    assert (found[0].mStart, found[0].mEnd, found[0].identifier) == (1, 1, 1)
    sung = line.recurse().notes
    # A walk answers a list for a stretch of it, as music21's iterator
    # does and as music21's own code asks for.
    assert found[0].els == tuple(sung[1:3])
    # A match is music21's own `SearchMatch` where music21 is installed and
    # a plain named tuple of the same parts otherwise, holding nothing of
    # the crate's either way.
    assert [index.text for index in found[0].indices] == ["in", "terra"]
    assert type(found[0]).__name__ == "SearchMatch"

    # A plain string is read as itself, where a compiled pattern is matched
    # as a pattern: `.` is a character in the first and anything in the
    # second.
    assert searcher.search("t.rra") == []
    assert len(searcher.search(re.compile("t.rra"))) == 1

    # Nothing to search, and something that is neither a string nor a
    # pattern, are refused in music21's words.
    with pytest.raises(m.LyricSearcherException):
        m.LyricSearcher().index()
    with pytest.raises(m.LyricSearcherException):
        searcher.search(5)


def test_a_part_is_cut_into_overlapping_segments():
    """A part written as text and cut into stretches, and the stretches of
    some scores compared with one another."""
    line = m.from_tiny_notation("4/4 c4 d e f g a b c' d' e' f' g'")
    segments, measures = m.translateMonophonicPartToSegments(
        line, segmentLengths=4, overlap=2
    )
    assert segments == ["<>@A", "@ACE", "CEGH", "GHJL", "JLMO", "MO"]
    # Each stretch's first and last measure, as music21 reads them off the
    # translation.
    assert measures == [(1, 1), (1, 2), (2, 2), (2, 3), (3, 3), (3, 3)]

    # A score is indexed part by part, each as music21's pair of lists.
    score = m.Score()
    score.insert(0.0, line)
    indexed = m.indexScoreParts(score, segmentLengths=4, overlap=2)
    assert indexed == [{"segmentList": segments, "measureList": measures}]

    # Every stretch of one score against every stretch of the next, by
    # difflib's ratio; a score is never compared with itself.
    alike = m.scoreSimilarity(
        {"first": indexed, "second": indexed}, minimumLength=2, forceDifflib=True
    )
    assert alike[0] == ("first", 0, 0, (1, 1), "second", 0, 0, (1, 1), 1.0)
    assert len(alike) == len(segments) ** 2
    assert len(m.scoreSimilarity({"only": indexed}, minimumLength=2, forceDifflib=True)) == 0

    # What the crate cannot do honestly is said rather than answered
    # another way: a jitter moves each start at random.
    with pytest.raises(m.StreamException):
        m.translateMonophonicPartToSegments(line, jitter=2)
    # And a comparison by Levenshtein is a different measure from
    # difflib's, which is the only one here -- so it is refused wherever
    # music21 would reach for that library, and answered where music21
    # would fall back to difflib itself.
    if importlib.util.find_spec("Levenshtein") is not None:
        with pytest.raises(m.StreamException):
            m.scoreSimilarity({"first": indexed}, minimumLength=2)
    else:
        assert m.scoreSimilarity({"first": indexed}, minimumLength=2) == []


def test_a_stream_is_searched_for_a_run_of_notes():
    """Runs of notes found by name and by rhythm, and the text a line is
    written as so that two lines can be compared."""
    line = m.from_tiny_notation("3/4 c4. d8 e4 g4. a8 f4 c'8 d'4.")
    notes = line.recurse().notes

    # The text of a line: a character for each note's pitch and one for its
    # length, and the shorter readings beside it.
    assert m.translateStreamToString(notes) == "<U>F@PCUEFAPHFJU"
    assert m.translateStreamToStringNoRhythm(notes) == "<>@CEAHJ"
    assert m.translateStreamToStringOnlyRhythm(notes) == "UFPUFPFU"
    assert m.translateDiatonicStreamToString(notes) == "CRLNOMQK"
    # One note at a time, which is what the text is made of.
    first = notes.first()
    assert m.translateNoteToByte(first) == "<"
    assert m.translateDurationToBytes(first) == "U"
    assert m.translateNoteWithDurationToBytes(first) == "<U"
    assert m.translateNoteTieToByte(first) == ""

    # A dotted quarter followed by an eighth, twice over.
    dotted = [m.Note("C4"), m.Note("C4")]
    dotted[0].duration.quarterLength = 1.5
    dotted[1].duration.quarterLength = 0.5
    assert m.rhythmicSearch(notes, dotted) == [0, 3]
    assert m.noteNameSearch(notes, [m.Note("D4"), m.Note("E4")]) == [1]

    # The searcher itself, whose algorithms are a list of functions a
    # caller adds to, as music21's are.
    searcher = m.StreamSearcher(line, dotted)
    searcher.recurse = True
    searcher.filterNotes = True
    assert [function.__name__ for function in searcher.algorithms] == [
        "wildcardAlgorithm"
    ]
    searcher.algorithms.append(m.StreamSearcher.rhythmAlgorithm)
    found = searcher.run()
    assert [match.index for match in found] == [0, 3]
    assert found[0].elStart is notes.first()
    assert len(found[0].els) == 2
    # Each algorithm answers that a pair matches, that it does not, or
    # nothing at all, leaving the next to say.
    assert searcher.wildcardAlgorithm(m.Note("C"), m.Note("D")) is None
    assert searcher.rhythmAlgorithm(m.Note("C"), m.Note("D")) is None

    # An algorithm of one's own is said rather than run another way.
    searcher.algorithms.append(lambda me, streamEl, searchEl: True)
    with pytest.raises(m.SearchException):
        searcher.run()

    # How alike other lines are, each told what it scored.
    others = [
        m.from_tiny_notation("3/4 c4. d8 e4"),
        m.from_tiny_notation("3/4 g4 a b"),
    ]
    ranked = m.approximateNoteSearch(line, others)
    assert ranked[0] is others[0]
    assert ranked[0].matchProbability > ranked[1].matchProbability

    # The rhythms the measures share, most common first, each with a copy
    # of the first measure moved to start on C5.
    rhythms = m.mostCommonMeasureRhythms(line)
    assert [(found["number"], found["rhythmString"]) for found in rhythms] == [
        (2, "UFP"),
        (1, "FU"),
    ]
    assert [
        held.pitch.nameWithOctave for held in rhythms[0]["rhythm"].recurse().notes
    ] == ["C5", "D5", "E5"]
    assert rhythms[0]["measures"][0] is line.recurse().getElementsByClass("Measure").first()


def test_a_harm_token_is_read_as_a_roman_numeral():
    """`**harm`'s notation is not music21's: an inversion letter stands for
    the figured bass, so `V7b` is a `V65`."""
    assert m.convertHarmToRoman("V7b") == "V65"
    assert m.convertHarmToRoman("Gnc") == "Ger43"
    # A token that says no chord says nothing.
    assert m.convertHarmToRoman("zzz") is None

    # The parts a token is read into, as music21's own groups come out.
    assert m.HarmParser().parse("V7b") == {
        "accidental": None,
        "root": "V",
        "attribute": None,
        "intervals": "7",
        "inversion": "b",
        "alternative": None,
        "secondary": None,
        "implied": False,
    }
    # A token in brackets is implied harmony, and one that cannot be read
    # at all is nothing read.
    assert m.HarmParser().parse("(I)")["implied"] is True
    assert m.HarmParser().parse("zzz") == {}


def test_what_sounds_under_each_dynamic():
    """Every pitch against the dynamic it sounds under, which is where it
    stands among music21's short names."""
    line = m.from_tiny_notation("4/4 c4 d e f")
    line.insert(0.0, m.Dynamic("p"))
    line.insert(2.0, m.Dynamic("f"))
    matched = m.ActivityMatch(line)
    # `e` starts just where the piano ends and the forte begins, so it
    # sounds under both, as music21 reads it.
    assert matched.pitchToDynamic() == [
        (60.0, 5),
        (62.0, 5),
        (64.0, 5),
        (64.0, 8),
        (65.0, 8),
    ]
    # Asked for coordinates instead, each pair comes once with how many
    # times it was matched.
    assert matched.pitchToDynamic(False) == [
        (60.0, 5, 1),
        (62.0, 5, 1),
        (64.0, 5, 1),
        (64.0, 8, 1),
        (65.0, 8, 1),
    ]

    # Anything but a stream, and a stream with no dynamic in it, are
    # refused in music21's words.
    with pytest.raises(m.CorrelateException):
        m.ActivityMatch("not a stream")
    with pytest.raises(m.CorrelateException):
        m.ActivityMatch(m.from_tiny_notation("4/4 c4 d e f")).pitchToDynamic()


def test_a_stream_is_searched_for_a_row_of_pitch_classes():
    """Runs of notes read as pitch classes, matched against segments and
    marked where they are found."""
    line = m.from_tiny_notation("4/4 c4 d e f g a b c'")

    # Every run of three notes, as the searcher reads repetitions.
    searcher = m.ContiguousSegmentSearcher(line, "skipConsecutive", False)
    runs = searcher.byLength(3)
    assert len(runs) == 6
    assert repr(runs[0]) == (
        "<music21.search.serial.ContiguousSegmentOfNotes ['C4', 'D4', 'E4']>"
    )
    assert runs[0].readPitchClassesFromBottom() == [0, 2, 4]
    assert runs[0].getDistinctPitchClasses() == [0, 2, 4]
    # A run's notes are the stream's own.
    assert list(runs[0].segment) == list(line.recurse().notes)[:3]

    # The runs that are the segments searched for, each told what it was
    # read as and what it was matched to.
    matcher = m.SegmentMatcher(line, includeChords=False)
    found = matcher.find([[0, 2, 4], [7, 9, 11]])
    assert [run.activeSegment for run in found] == [[0, 2, 4], [7, 9, 11]]
    assert [run.matchedSegment for run in found] == [[0, 2, 4], [7, 9, 11]]
    assert found[0].containerStream is line

    # A transposed matcher reads a run as the intervals it makes, and a
    # transformed one as the row it is.
    assert m.TransposedSegmentMatcher.normalize([3, 4, 5]) == "11"
    assert m.SegmentMatcher.normalize(["B", -24, "1"]) == [11, 0, 1]
    assert repr(m.TransformedSegmentMatcher.normalize([3, 4, 5])) == (
        "<music21.serial.ToneRow 345>"
    )
    transformed = m.TransformedSegmentMatcher
    assert transformed.getTransformations(
        transformed.normalize([3, 4, 5]), transformed.normalize([4, 5, 6])
    ) == [("P", 3), ("RI", 5)]

    # A segment looked for already is passed over, which for a transformed
    # matcher means one looked for in another form.
    asked = m.SegmentMatcher(None)
    assert asked.checkSearchedAlready([4, 5, 6]) is False
    assert asked.checkSearchedAlready([1, 2, 3]) is False
    assert asked.checkSearchedAlready([4, 5, 6]) is True
    rows = m.TransformedSegmentMatcher(None)
    assert rows.checkSearchedAlready([0, 1, 3]) is False
    # The retrograde inversion of the same row.
    assert rows.checkSearchedAlready([3, 5, 6]) is True

    # Labelling marks a copy: a lyric on the first note of each run found
    # and a line joining its ends.
    labelled = m.labelSegments(line, {"CDE": [0, 2, 4]}, includeChords=False)
    assert [
        [lyric.text for lyric in note.lyrics] for note in labelled.recurse().notes
    ][:3] == [["CDE"], [], []]
    assert len(labelled.recurse().getElementsByClass("Line")) == 1
    # The stream it was given is left as it was.
    assert [lyric.text for lyric in line.recurse().notes.first().lyrics] == []


def test_music_is_written_in_braille():
    """One element at a time, as music21's `braille.basic` writes it."""
    note = m.Note("C4")
    assert m.noteToBraille(note) == "⠐⠹"
    # Without its octave mark, which a segment decides.
    assert m.noteToBraille(note, showOctave=False) == "⠹"
    # What each sign says is written onto the object, as music21 writes it.
    assert note.editorial.brailleEnglish == ["C quarter ⠹"]

    chord = m.Chord(["G4", "B4", "D5", "G5"])
    chord.quarterLength = 4.0
    assert m.chordToBraille(chord, descending=True) == "⠨⠷⠼⠴⠤"
    assert m.restToBraille(m.Rest()) == "⠧"
    assert m.timeSigToBraille(m.TimeSignature("4/8")) == "⠼⠙⠦"
    assert m.keySigToBraille(m.KeySignature(3)) == "⠩⠩⠩"
    # A mark that says no number is written as nothing at all.
    assert m.metronomeMarkToBraille(m.MetronomeMark(numberSounding=80)) == ""

    # The octave mark alone, from a pitch or from the octave itself.
    assert m.pitchToOctave(m.Pitch("C4")) == m.pitchToOctave(4)
    # A note within a third of the one before carries no octave mark.
    assert m.showOctaveWithNote(m.Note("C4"), m.Note("E4")) is False
    assert m.showOctaveWithNote(None, m.Note("E4")) is True

    # Words, numbers and the two writings of braille itself.
    assert m.wordToBraille("Andante") == "⠠⠁⠝⠙⠁⠝⠞⠑"
    assert m.numberToBraille(37) == "⠼⠉⠛"
    assert m.brailleUnicodeToBrailleAscii("⠜⠋⠂") == ">F1"
    assert m.brailleAsciiToBrailleUnicode("_>") == "⠸⠜"
    assert list(m.yieldDots("⠇")) == ["⠄", "⠄", "⠄"]


def test_braille_is_laid_out_in_lines():
    """Lines of so many cells, as music21's `braille.text` lays them out."""
    text = m.BrailleText(lineLength=10, showHand="right")
    assert repr(text) == "<music21.braille.text.BrailleText 1 line, 0 headings, 10 cols>"
    assert (text.lineLength, text.rightHandSymbol, text.leftHandSymbol) == (
        10,
        True,
        False,
    )
    assert text.allHeadings == []

    text.addHeading(m.timeSigToBraille(m.TimeSignature("4/8")))
    text.addMeasureNumber(7)
    assert len(text.allLines) == 2
    assert text.allLines[0].isHeading is True
    assert str(text.allLines[0]) == "⠼⠙⠦"
    assert text.allHeadings == [(0, 1)]

    # A caller holding a line is holding the text's: writing through it
    # reaches the text.
    line = text.currentLine
    line.append("⠽", addSpace=False)
    assert text.currentLine is line
    assert str(text).splitlines()[-1].endswith("⠽")

    # The two hands at a keyboard are the text's own lines.
    keyboard = m.BrailleKeyboard(lineLength=10)
    keyboard.highestMeasureNumberLength = 2
    keyboard.makeNewLines()
    assert keyboard.rightHandLine is keyboard.allLines[0]
    assert keyboard.leftHandLine is keyboard.allLines[1]

    # One line on its own, which is what a text is made of.
    bare = m.BrailleTextLine(5)
    assert repr(bare) == "<music21.braille.text.BrailleTextLine '⠀⠀⠀⠀⠀'>"
    assert bare.allChars == 5 * ["⠀"]
    assert bare.canAppend("⠹", addSpace=False) is True
    bare.append("⠹", addSpace=False)
    assert str(bare) == "⠹"
    assert bare.textLocation == 1


def test_a_score_is_written_in_braille():
    """A part, a measure or a whole score, as music21's `braille.translate`
    writes them."""
    line = m.from_tiny_notation("4/4 c1")
    assert m.objectToBraille(line) == "⠀⠀⠼⠙⠲⠀⠀\n⠼⠁⠀⠐⠽⠣⠅"
    # A measure on its own is written with no heading and no measure
    # number, as music21 writes one.
    measure = line.getElementsByClass("Measure")[0]
    assert m.measureToBraille(measure) == "⠼⠙⠲⠀⠐⠽⠣⠅"
    # The same part through the other two names music21 gives.
    assert m.streamToBraille(line) == m.objectToBraille(line)
    assert m.partToBraille(line) == m.objectToBraille(line)

    # One element on its own, which is what a stream is written out of.
    assert m.objectToBraille(m.Note("C4")) == "⠐⠹"

    # The English listing of each segment, which music21 writes instead of
    # braille when asked to debug.
    listing = m.objectToBraille(line, debug=True)
    assert "---begin segment---" in listing
    assert "Time Signature 4/4" in listing

    # What the crate cannot do honestly is said: music21's segmentBreaks
    # says where to break a segment by hand.
    with pytest.raises(m.BrailleTranslateException):
        m.objectToBraille(line, segmentBreaks=[(1, 2.0)])


def test_music21s_segment_division_divides_braille():
    """music21's `BrailleSegmentDivision` in a measure starts a new
    segment there, as its `getRawSegments` example shows."""
    objects = pytest.importorskip("music21.braille.objects")
    part = m.from_tiny_notation("3/4 c4 c c e e e g g g c'2.").makeNotation()
    part.measure(2).insert(1.0, objects.BrailleSegmentDivision())
    assert m.objectToBraille(part) == (
        "⠀⠀⠀⠼⠉⠲⠀⠀⠀⠀\n⠼⠁⠀⠐⠹⠹⠹⠀⠫⠐\n⠼⠃⠄⠀⠐⠫⠫⠀⠳⠳⠳⠀⠨⠝⠄⠣⠅"
    )


def test_a_part_is_cut_into_segments_of_its_own_objects():
    """music21's `findSegments`: groupings of the part's own objects by
    key, written onto as music21 writes them, and written out by the
    segment."""
    part = m.Part()
    for number, names in enumerate([["C4", "D4", "E4", "F4"], ["G4", "A4", "B4", "C5"]], 1):
        measure = m.Measure(number=number)
        if number == 1:
            measure.append(m.TimeSignature("4/4"))
        for name in names:
            measure.append(m.Note(name))
        part.append(measure)
    notes = list(part.recurse().notes)
    (segment,) = m.findSegments(part)
    assert repr(segment) == "<music21.braille.segment.BrailleSegment 1 line, 0 headings, 40 cols>"
    keys = list(segment.keys())
    assert [(key.measure, key.ordinal, int(key.affinity)) for key in keys] == [
        (1, 0, 3),
        (1, 0, 9),
        (2, 0, 9),
    ]
    # The groupings hold the part's own notes, not copies of them.
    assert all(held is note for held, note in zip(segment[keys[1]], notes[:4]))
    assert notes[0].editorial.brailleEnglish == ["<music21.note.Note C>"]
    assert str(segment).splitlines()[2:5] == [
        "Measure 1, Signature Grouping 1:",
        "<music21.meter.TimeSignature 4/4>",
        "===",
    ]
    assert segment.transcribe() == "⠀⠀⠀⠀⠀⠼⠙⠲⠀⠀⠀⠀⠀\n⠼⠁⠀⠐⠹⠱⠫⠻⠀⠳⠪⠺⠹"
    # Transcribing writes each sign's English onto its note.
    assert notes[0].editorial.brailleEnglish == ["Octave 4 ⠐", "C quarter ⠹"]
    assert segment.brailleText == "⠀⠀⠀⠀⠀⠼⠙⠲⠀⠀⠀⠀⠀\n⠼⠁⠀⠐⠹⠱⠫⠻⠀⠳⠪⠺⠹"

    # A dictionary that makes a grouping for a key it lacks.
    fresh = m.BrailleSegment()
    key = type(keys[0])(4, 1, 9)
    assert len(fresh[key]) == 0 and key in fresh and len(fresh) == 1
    fresh.addRepeatSymbols(2)
    assert fresh.brailleText == "⠶⠀⠶"

    # Two hands' keys paired measure by measure.
    grand = m.BrailleGrandSegment(lineLength=36)
    assert grand.lineLength == 36
    SegmentKey = type(keys[0])
    grand[SegmentKey(1, 0, 9, "right")] = "r"
    grand[SegmentKey(1, 0, 9, "left")] = "l"
    grand[SegmentKey(2, 0, 9, "right")] = "r2"
    assert [
        (right.measure if right else None, left.measure if left else None)
        for right, left in grand.yieldCombinedGroupingKeys()
    ] == [(1, 1), (2, None)]


def test_find_segments_answers_as_music21s_once_installed():
    """Installed, `findSegments` cuts a part as music21's does, holds the
    part's own objects and writes onto them what music21 writes: slurs,
    beams, affinities, English, full-measure rests, doubled
    articulations."""
    pytest.importorskip("music21.braille.segment")
    code = """
import sys
if sys.argv[1] == 'installed':
    import music21_rs
    music21_rs.install_into_music21()
from music21 import articulations, converter, spanner, tie
from music21.braille import segment, test
part = converter.parse(
    "tinynotation: 4/4 c8 c c c c c c c d16 d d d d d d d d4 e4 "
    "e2 r2 r1 f1 f1 g2 r2"
).makeNotation()
notes = list(part.recurse().notes)
for n in notes[:8]:
    n.articulations.append(articulations.Staccato())
notes[18].tie = tie.Tie('start')
notes[19].tie = tie.Tie('stop')
notes[19].articulations.append(articulations.Tenuto())
part.insert(0, spanner.Slur(notes[0], notes[6]))
part.insert(0, spanner.Slur(notes[8], notes[10]))
for p, kw in [(part, {}), (test.example11_2(), {'maxLineLength': 14})]:
    segments = segment.findSegments(p, **kw)
    held = {id(x) for s in segments for g in s.values() for x in g}
    print(all(id(x) in held for x in p.recurse().notesAndRests))
    for s in segments:
        print(s)
        print(s.transcribe())
    for x in p.recurse():
        if 'BrailleSegmentDivision' in x.classes:
            continue
        d = getattr(x, '__dict__', {})
        marks = sorted(a for a in ('shortSlur', 'beamStart', 'beamContinue',
                                   'beginLongBracketSlur', 'endLongBracketSlur') if d.get(a))
        e = getattr(x, 'editorial', {})
        print(repr(x), marks, e.get('brailleEnglish'), repr(e.get('affinityCode')),
              d.get('classSortOrder'), getattr(x, 'tie', None), getattr(x, 'fullMeasure', None),
              [a.name for a in getattr(x, 'articulations', [])])
"""
    runs = [
        subprocess.run(
            [sys.executable, "-c", code, which], capture_output=True, text=True, check=True
        ).stdout
        for which in ("music21", "installed")
    ]
    assert runs[0].splitlines()[0] == "True"
    assert runs[1] == runs[0]


def test_a_grouping_of_elements_is_written_in_braille():
    """The elements braille writes together, and the transcriber that
    writes them one at a time."""
    grouping = m.BrailleElementGrouping()
    # music21's mimics a list, so this one hands `append` on to the list it
    # holds.
    grouping.append(m.Note("C4"))
    grouping.append(m.Note("D4"))
    grouping.append(m.Rest())
    assert len(grouping) == 3
    assert repr(grouping) == (
        "<music21.braille.segment.BrailleElementGrouping ["
        "<music21.note.Note C>, <music21.note.Note D>, "
        "<music21.note.Rest quarter>]>"
    )
    # The defaults music21 starts a grouping with.
    assert repr(grouping.keySignature) == (
        "<music21.key.KeySignature of no sharps or flats>"
    )
    assert repr(grouping.timeSignature) == "<music21.meter.TimeSignature 4/4>"
    assert (grouping.descendingChords, grouping.showClefSigns) == (True, False)
    assert (grouping.upperFirstInNoteFingering, grouping.withHyphen) == (True, False)
    assert grouping.numRepeats == 0

    transcriber = m.NoteGroupingTranscriber()
    # What a caller says wins over the grouping, which wins over the
    # default.
    assert transcriber.showClefSigns is False
    transcriber.brailleElementGrouping = grouping
    grouping.showClefSigns = True
    assert transcriber.showClefSigns is True
    transcriber.showClefSigns = False
    assert transcriber.showClefSigns is False
    grouping.showClefSigns = False

    assert transcriber.transcribeGroup(grouping) == "⠐⠹⠱⠧"
    # What each sign says is written onto the element, as music21 writes it.
    assert grouping[0].editorial.brailleEnglish == ["Octave 4 ⠐", "C quarter ⠹"]
    assert str(grouping).splitlines()[-1] == "Rest quarter ⠧"

    # One element at a time, which is how music21 writes a grouping and
    # what its own examples ask for.
    one = m.NoteGroupingTranscriber()
    note = m.Note("C4")
    one.transcribeOneElement(note)
    assert "".join(one.trans) == "⠐⠹"
    assert one.previousElement is note

    # A copy shares the elements and holds a list of its own, which is what
    # music21's own splitting of a grouping asks for.
    shallow = copy.copy(grouping)
    assert shallow[0] is grouping[0]
    assert shallow.internalList is not grouping.internalList
    assert copy.deepcopy(grouping)[0] is not grouping[0]


def test_a_streams_notes_are_hashed():
    """What of each note is hashed, and the hashing itself, as music21's
    `alpha.analysis.hasher` does it."""
    hasher = m.Hasher()
    # music21's defaults: a note is its MIDI pitch, its length and its
    # offset, each rounded to a 32nd of a quarter.
    assert (hasher.hashMIDI, hasher.granularity) == (True, 32)
    assert (hasher.includeReference, hasher.hashChordsAsNotes) == (False, True)

    line = m.from_tiny_notation("4/4 c4 d e f")
    hashes = hasher.hashStream(line)
    assert hasher.tupleList == ["Pitch", "Duration", "Offset"]
    assert len(hashes) == 4
    assert tuple(hashes[0]) == (60, 1.0, 0.0)

    # Asked for it, each hash says what it was made from -- the score's own
    # note.
    hasher.includeReference = True
    referenced = hasher.hashStream(line)
    assert referenced[0].reference is line.recurse().notes.first()

    # What is remembered while hashing, by the flags that ask for it.
    counting = m.Hasher()
    counting.hashIntervalFromLastNote = True
    counting.setupValidTypesAndStateVars()
    assert counting.stateVars == {"IntervalFromLastNote": None}

    # One value at a time, which is how music21 documents its own hashing.
    assert counting._hashOctave(m.Note("C5")) == 5
    assert counting._hashMIDIPitchName(m.Note(72)) == 72
    assert counting._hashRoundedDuration(m.Note("C4")) == 1.0

    # Each measure on its own.
    assert len(hasher.hashMeasures(line)) == 1

def test_two_streams_are_aligned_note_by_note():
    """Two streams aligned as the cheapest edit from one to the other, as
    music21's `alpha.analysis.aligner` aligns them. The matrix is numpy's,
    which is what music21 works in, so without numpy there is nothing to
    align in."""
    pytest.importorskip("numpy")
    target = m.from_tiny_notation("4/4 c4 d e f")
    source = m.from_tiny_notation("4/4 c4 d e")
    aligner = m.StreamAligner(target, source)
    # music21's default hasher: no offset hashed, and every hash says what
    # it was made from.
    assert (aligner.hasher.hashOffset, aligner.hasher.includeReference) == (False, True)

    aligner.align()
    assert (aligner.n, aligner.m) == (4, 3)
    assert aligner.distanceMatrix.tolist() == [
        [0, 2, 4, 6],
        [2, 0, 2, 4],
        [4, 2, 0, 2],
        [6, 4, 2, 0],
        [8, 6, 4, 2],
    ]
    assert aligner.similarityScore == 0.75
    assert aligner.changesCount[m.ChangeOps.NoChange] == 3
    assert aligner.changesCount[m.ChangeOps.Insertion] == 1

    # Every change is between the score's own notes, and the last of these
    # is the note the source has not got.
    notes = list(target.recurse().notes)
    assert aligner.changes[0][0] is notes[0]
    assert aligner.changes[-1][0] is notes[-1]
    assert aligner.changes[-1][2] == m.ChangeOps.Insertion
    assert aligner.changes[-1][2].color == "green"
    assert repr(m.ChangeOps.NoChange) == "<ChangeOps.NoChange: 3>"
    assert m.ChangeOps.NoChange.color is None

    # One step at a time, which is how music21 documents the alignment.
    assert aligner.getPossibleMovesFromLocation(0, 0) == [None, None, None]
    assert aligner.getPossibleMovesFromLocation(2, 2) == [2, 2, 0]
    assert aligner.getOpFromLocation(2, 2) == m.ChangeOps.NoChange
    assert aligner.getOpFromLocation(4, 3) == m.ChangeOps.Insertion
    first = aligner.hashedTargetStream[0]
    assert (aligner.insertCost(first), aligner.deleteCost(first)) == (2, 2)
    assert aligner.substitutionCost(first, aligner.hashedSourceStream[0]) == 0
    assert aligner.tupleEqualityWithoutReference(first, aligner.hashedSourceStream[0])
    assert aligner.calculateNumSimilarities(first, aligner.hashedSourceStream[2]) == 1

def test_a_note_read_wrong_is_respelled_against_the_performance():
    """Where the reading and the performance spell one sound differently,
    the performance's spelling wins, as music21's `EnharmonicFixer` has
    it. A change names two notes and no streams, which is how music21's
    own examples build one."""
    # music21's own cases, as its docstring prints them: a played note, a
    # note read, and what the reading becomes.
    for played, read, fixed in [
        ("A4", "An4", None),
        ("G#4", "An4", "flat"),
        ("G-4", "Fn4", "sharp"),
        ("G#4", "Gn4", "sharp"),
        ("G#4", "G-4", "sharp"),
        ("G#4", "A#4", "flat"),
        ("A-4", "G-4", "sharp"),
        # Two spellings of one sound on different letters: nothing is
        # written, so the reading keeps the sharp it was read with.
        ("B-4", "A#4", "sharp"),
    ]:
        midi, omr = m.Note(played), m.Note(read)
        fixer = m.EnharmonicFixer([(midi, omr, m.ChangeOps.Substitution)], None, None)
        fixer.fix()
        written = omr.pitch.accidental
        assert (written.name if written is not None else None) == fixed, f"{played}/{read}"
        # Every note a change names is coloured black.
        assert omr.style.color == "black"

    # Nothing is written where the alignment found no change, nor where the
    # two are too far apart to be two spellings of one sound.
    for op, played, read in [
        (m.ChangeOps.NoChange, "A4", "An4"),
        (m.ChangeOps.Substitution, "C4", "F#4"),
    ]:
        omr = m.Note(read)
        m.EnharmonicFixer([(m.Note(played), omr, op)], None, None).fix()
        assert omr.pitch.accidental.name == m.Note(read).pitch.accidental.name

    # A reading that missed a key signature takes the pitch played whole.
    midi, omr = m.Note("B-4"), m.Note("B4")
    m.EnharmonicFixer([(midi, omr, m.ChangeOps.Substitution)], None, None).fix()
    assert omr.pitch.nameWithOctave == "B-4"

    # The predicates music21 reads its cases with, each the crate's.
    fixer = m.EnharmonicFixer([], None, None)
    sharp, flat, natural = m.Note("A#4"), m.Note("B-4"), m.Note("An4")
    assert fixer.checkIfNoteInstance(sharp, flat)
    assert not fixer.checkIfNoteInstance(sharp, m.Rest())
    assert fixer.isEnharmonic(sharp, flat)
    assert fixer.hasAcc(sharp) and fixer.hasAcc(natural)
    assert fixer.hasNatAcc(natural) and not fixer.hasNatAcc(sharp)
    assert fixer.hasSharpFlatAcc(sharp) and not fixer.hasSharpFlatAcc(natural)
    assert fixer.stepEq(sharp, natural) and fixer.stepNotEq(sharp, flat)
    assert not fixer.intervalTooBig(m.Note("C4"), m.Note("F4"))
    assert fixer.intervalTooBig(m.Note("C4"), m.Note("F#4"))
    assert fixer.intervalTooBig(m.Note("C4"), m.Note("F4"), setInt=4)

def test_a_score_read_by_an_optical_reader_is_mended():
    """A measure whose notes do not fill its bar is flagged, and its
    rhythm compared with another's, as music21's `omr.correctors` does
    it."""
    whole = m.from_tiny_notation("4/4 c4 d e f  g a b c'  d'4 e' f' g'")
    short = m.from_tiny_notation("4/4 c4 d e f  g a b c'  d'4 e' f'")

    part = m.SinglePart(whole, 0)
    assert part.hashedNotes == ["PPPP", "PPPP", "PPPP"]
    assert part.incorrectMeasures == []
    assert len(part.measureStream) == 3
    flagged = m.SinglePart(short, 1)
    assert flagged.incorrectMeasures == [2]
    assert flagged.hashedNotes[2] == "PPP"
    # Each measure's own bar, rather than the first measure's.
    assert flagged.getIncorrectMeasureIndices(runFast=False) == [2]
    # How likely a measure that far from a flagged one corrects it: one
    # entry for every distance either way, as music21 sizes it.
    distribution = flagged.horizontalProbabilityDist()
    assert len(distribution) == len(flagged.hashedNotes) * 2 - 1
    assert all(0.0 <= odds <= 1.0 for odds in distribution)
    # No distance at all is the measure itself, which music21 counts as
    # certain so that the indices line up.
    assert distribution[len(flagged.hashedNotes) - 1] == 1.0
    assert flagged.indexArray[len(flagged.hashedNotes) - 1] == 0

    # One measure's rhythm as text: music21's own `VFUF` example.
    line = m.from_tiny_notation("4/4 c4. c8 r4. b8")
    hashed = m.MeasureHash(line.getElementsByClass("Measure")[0])
    assert hashed.hashString == "VFUF"
    assert hashed.getHashString() == "VFUF"
    hashed.setSequenceMatcher()
    assert hashed.getMeasureDifference("VGUF") == 0.25
    assert hashed.getMeasureDifference("VFUF") == 1.0
    assert hashed.getOpCodes("VGUF") == [
        ("equal", 0, 1, 0, 1),
        ("replace", 1, 2, 1, 2),
        ("equal", 2, 4, 2, 4),
    ]

    # The characters a note, a rest and a grace note are written as.
    assert hashed.hashQuarterLength(1.0) == 80
    assert hashed.hashNote(m.Note("C4")) == "P"
    assert hashed.hashRest(m.Rest()) == "Q"

    # And how likely each of music21's four kinds of change is.
    assert hashed.getProbabilityOnEquality() == 0.9675
    assert hashed.getProbabilityOnOmission() == 0.009
    assert hashed.getProbabilityOnAddition() == 0.004
    assert hashed.getProbabilityFromOneCharSub("P", "P") == 1.0
    assert hashed.getProbabilityFromOneCharSub("Z", "P") == 0.0165
    assert (
        hashed.differenceProbabilityForOneOpCode(
            ("equal", 0, 4, 0, 4), "PFPFFF", "PFPFGF"
        )
        == 0.8762013031640626
    )
    assert (
        hashed.differenceProbabilityForOneOpCode(("delete", 0, 5, 0, 0), "e", "GFPGF")
        == 1.024e-12
    )
    bare = m.MeasureHash()
    bare.hashString = "GFPGF"
    assert bare.getProbabilityBasedOnChanges("e") == 2.9472832125e-14

def test_a_recording_is_turned_into_notes():
    """A recorded signal read as frequencies, those as pitches, and the
    pitches as notes, as music21's `audioSearch` does it."""
    # music21's own `histogram` example: the first edge is the least of the
    # data as it was given, and the rest are shares of the span.
    counts, edges = m.histogram([1, 1, 4, 5, 6, 0, 8, 8, 8, 8, 8], 8)
    assert counts == [3, 0, 0, 1, 1, 1, 0, 5]
    assert edges == [0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    assert m.histogram([1, 1, 4, 5, 6, 0, 8, 8, 8, 8, 8], 4)[0] == [3, 1, 2, 5]

    # The frequency a signal sounds, by correlating it with itself.
    rate = 44100.0
    signal = [
        math.sin(2 * math.pi * 441.0 * i / rate) * 10000.0 for i in range(1024)
    ]
    # music21 finds 442.2033 for this window: the interpolated peak sits a
    # little early.
    assert abs(m.autocorrelationFunction(signal, rate) - 442.2033) < 1e-3

    # The thresholds between a scale's pitches, and the pitch a frequency
    # falls nearest -- music21's own 441.72 example.
    thresholds, pitches = m.prepareThresholds()
    assert len(thresholds) == len(pitches) - 1
    assert [p.nameWithOctave for p in pitches][:3] == ["C4", "C#4", "D4"]
    frequency, pitch = m.normalizeInputFrequency(441.72)
    assert (round(frequency, 4), pitch.nameWithOctave) == (440.0, "A4")
    assert m.normalizeInputFrequency(441.72, thresholds, pitches)[1].nameWithOctave == "A4"

    # music21's own `detectPitchFrequencies` example, in C major.
    heard = [143.627689055, 99.0835452019, 211.004784689, 4700.31347962, 2197.9431119]
    found = m.detectPitchFrequencies(heard, useScale=m.MajorScale("C4"))
    assert [int(round(hertz)) for hertz in found] == [147, 98, 220, 4699, 2093]

    # One bad reading smoothed away, and music21's two refusals.
    inputPitches = [
        440, 220, 440, 440, 442, 443, 441, 470, 440, 441, 440, 442, 440, 440,
        440, 397, 440, 440, 440, 442, 443, 441, 440, 440, 440, 440, 440, 442,
        443, 441, 440, 440,
    ]
    smoothed = m.smoothFrequencies(inputPitches)
    assert smoothed[:4] == [409, 409, 409, 428]
    assert inputPitches[1] == 220, "the list given is left alone"
    assert m.smoothFrequencies(list(inputPitches), inPlace=True) is None
    for levels in (0, 40):
        with pytest.raises(ValueError):
            m.smoothFrequencies(inputPitches, smoothLevels=levels)

    # A length snapped to one music21 writes, and the quarter estimated.
    assert m.quantizeDuration(0.24) == 0.25
    assert m.quantizeDuration(1.1) == 1.0
    assert m.quarterLengthEstimation([20, 19, 10, 30, 6, 21]) > 0.0

    # Runs of one pitch joined into notes, each note keeping the very pitch
    # object its run ended on.
    heard = [m.Pitch("C4") for _ in range(8)] + [m.Pitch("D4") for _ in range(8)]
    notes, lengths = m.joinConsecutiveIdenticalPitches(heard)
    assert [note.name for note in notes] == ["C", "D"]
    # music21 writes the rest frequency onto the first pitch it is given
    # and passes over the first pitch after every run, so the two runs of
    # eight count six and seven.
    assert lengths == [6, 7]
    # The rest frequency is written onto the first pitch, which music21
    # spells as the nearest note it can and so answers a hair above.
    assert abs(heard[0].frequency - 10.0) < 1e-6
    assert notes[1].pitch is heard[-1]

    # music21's own transcription example: the notes it is given, each as
    # long as its share of the estimated quarter.
    durations = [20, 19, 10, 30, 6, 21]
    written = [m.Note(name) for name in ("C#4", "D5", "B4", "F#5", "C5")] + [m.Rest()]
    score, count = m.notesAndDurationsToStream(written, durations)
    assert count == 6
    assert score.metadata.title == "Automatic Music21 Transcription"
    part = score.getElementsByClass("Part")[0]
    assert [part.elementOffset(note) for note in part] == [
        0.0,
        1.0,
        2.0,
        2.5,
        4.0,
        4.25,
    ]
    # The notes in it are the caller's own.
    assert part[0] is written[0]

def test_a_tabular_analysis_is_read_as_roman_numerals():
    """The Digital and Cognitive Musicology Lab's tables read as roman
    numerals, as music21's `romanText.tsvConverter` reads them."""
    # music21's own documented answers for the seven readings.
    assert (m.isMinor("F"), m.isMinor("f")) == (False, True)
    assert m.characterSwaps("ii%", minor=False, direction="DCML-m21") == "iiø"
    assert m.getLocalKey("V", "G") == "D"
    assert m.getLocalKey("ii", "C") == "d"
    assert m.getLocalKey("#vii", "a") == "g#"
    assert m.getLocalKey("vii", "a", convertDCMLToM21=True) == "g"
    assert m.localKeyAsRn(m.Key("C"), m.Key("e")) == "VI"
    assert m.localKeyAsRn(m.Key("C#"), m.Key("e")) == "#VI"
    assert m.localKeyAsRn(m.Key("e"), m.Key("C")) == "iii"
    assert m.getSecondaryKey("V/vi", "C") == "a"
    assert m.getForm(m.RomanNumeral("viio7")) == "o"
    assert m.getForm(m.RomanNumeral("IVM7")) == "M"
    assert m.handleAddedTones("V(64)") == "Cad64"
    assert m.handleAddedTones("i(4+2)") == "i[no3][add4][add2]"
    assert m.handleAddedTones("ii6(11#7b6)") == "ii6[no8][no5][add11][add#7][addb6]"

    # A row of the lab's second standard, spelled the lab's way and then
    # music21's -- music21's own `_changeRepresentation` example.
    row = m.TabChordV2()
    row.global_key = "F"
    row.local_key = "vi"
    row.numeral = "ii"
    row.chord = "ii%7(6)"
    row.representationType = "DCML"
    assert row.combinedChord == "ii%7(6)"
    row._changeRepresentation()
    assert row.representationType == "m21"
    assert row.chord == "iiø7[no5][add6]"

    # The lab renamed four columns, and a version 2 row answers the older
    # names by reading the newer ones.
    row.mn_onset = 0.0
    assert row.beat == 1.0
    row.mn_onset = 0.5
    assert row.beat == 3.0
    row.beat = 1.5
    assert (row.beat, row.mn_onset) == (1.5, 0.125)
    row.measure = 4
    assert (row.measure, row.mn) == (4, 4)
    assert (row.local_key, row.global_key) == (row.localkey, row.globalkey)

    # A row of the first standard as the numeral it stands for: music21's
    # own `tabToM21` example.
    first = m.TabChord()
    first.numeral = "vii"
    first.global_key = "F"
    first.local_key = "V"
    first.representationType = "m21"
    numeral = first.tabToM21()
    assert numeral.figure == "vii"
    assert numeral.key.tonicPitchNameWithCase == "C"
    assert numeral.quarterLength == 0.0

def test_the_notation_a_score_leaves_unsaid_is_worked_out():
    """Beams, stem directions and tuplet brackets written onto the notes
    they belong to, as music21's `stream.makeNotation` writes them."""
    line = m.from_tiny_notation("4/4 c16 c c c c c c c c c c c c c c c")
    measure = line.getElementsByClass("Measure")[0]

    # Beamed in place: the notes are the ones that were there.
    notes = list(measure.recurse().notes)
    assert m.makeBeams(measure, inPlace=True) is None
    assert measure.recurse().notes[0] is notes[0]
    said = [str(note.beams) for note in measure.recurse().notes[:4]]
    assert said[0].endswith("1/start>/<music21.beam.Beam 2/start>>")
    assert said[1].endswith("1/continue>/<music21.beam.Beam 2/stop>>")
    assert said[3].endswith("1/stop>/<music21.beam.Beam 2/stop>>")
    # And the stems of each beamed group point one way.
    assert {note.stemDirection for note in measure.recurse().notes} == {"up"}

    # Asked not to, it beams a copy and leaves the stream alone.
    plain = m.from_tiny_notation("4/4 c8 c c c c c c c")
    bare = plain.getElementsByClass("Measure")[0]
    beamed = m.makeBeams(bare, inPlace=False)
    assert beamed is not None
    assert str(bare.recurse().notes[0].beams) == "<music21.beam.Beams>"
    assert str(beamed.recurse().notes[0].beams).endswith("1/start>>")

    # The groups those beams make, which music21 yields one at a time.
    groups = list(m.iterateBeamGroups(beamed))
    assert [len(group) for group in groups] == [2, 2, 2, 2]
    assert groups[0][0] is beamed.recurse().notes[0]

    # What a note or chord ties forward, and what ties nothing.
    first, second, third = m.Note("C4"), m.Note("D4"), m.Note("E4")
    second.tie = m.Tie("start")
    third.tie = m.Tie("stop")
    assert m.getTiePitchSet(m.Chord([first, second, third])) == {"D4"}
    assert m.getTiePitchSet(m.Note("F#5")) == set()
    assert m.getTiePitchSet(m.Rest()) is None

    # A tuplet drawn with the bracket its place in its run asks for.
    triplet = m.from_tiny_notation("4/4 trip{c8 c c} c4 c c")
    held = triplet.getElementsByClass("Measure")[0]
    assert m.makeTupletBrackets(held, inPlace=True) is None
    tuplets = [note.duration.tuplets for note in held.recurse().notes]
    assert tuplets[0] and tuplets[0][0].type == "start"
    assert tuplets[2] and tuplets[2][0].type == "stop"


def test_a_rock_corpus_song_is_read_from_its_text_and_never_from_a_file():
    """Where music21's `CTSong` opens a string with no `|` and no `S:` as
    a file, this one reads every string as the song, and takes nothing
    else."""
    here = os.path.abspath(__file__)
    for text in (here, here + ".missing", "Vr: I | IV |"):
        song = m.CTSong(text)
        assert song.text == text
        assert song.lines == [text]
    assert m.CTSong().text == ""
    assert m.CTSong(None).text == ""
    for given in (3, pathlib.Path(here), b"S: [C] I |"):
        with pytest.raises(TypeError):
            m.CTSong(given)


def test_keys_take_only_the_modes_music21_builds():
    assert m.Key("c", "Dorian").mode == "dorian"
    assert m.Key("c", "hypolydian").mode == "hypolydian"
    with pytest.raises(Exception, match="Cannot create a scale"):
        m.Key("c", 'major #(system "touch x") %')
    key = m.Key("c")
    with pytest.raises(Exception, match="Cannot create a scale"):
        key.mode = "blues-like"
    assert key.mode == "minor"


def test_a_rock_corpus_analysis_is_read_into_a_part():
    """A de Clercq-Temperley analysis read as its text says it, and played
    through to a part, as music21's `romanText.clercqTemperley` reads
    one."""
    text = """% Brown-Eyed Girl
VP: I | IV | I | V |
In: $VP*2
Vr: $VP*4 IV | V | I | vi | IV | V | I | V |     % Second half
Ch: V | | $VP*2 I |*4
S: [G] $In $Vr $Ch"""

    song = m.CTSong(text)
    assert song.title == "Brown-Eyed Girl"
    assert song.lines[0] == "% Brown-Eyed Girl"
    assert song.lines[-1] == "S: [G] $In $Vr $Ch"
    assert song.comments == [["Vr:", "Second half"]]
    assert song.homeKey.tonicPitchNameWithCase == "G"
    assert song.homeTimeSig.ratioString == "4/4"
    assert list(song.rules) == ["VP", "In", "Vr", "Ch", "S"]
    assert repr(song) == (
        "<music21.romanText.clercqTemperley.CTSong "
        "title='Brown-Eyed Girl' year=None>"
    )

    # A rule says its name, its chords, its comment and the section it
    # stands for.
    verse = song.rules["Vr"]
    assert verse.LHS == "Vr"
    assert verse.sectionName == "Verse"
    assert verse.comment == "Second half"
    assert verse.musicText.startswith("$VP*4 IV | V |")
    assert m.CTRule.fixupChordAtom("iix") == "iio"
    assert [group[1] for group in m.CTRule("In: $VP*2")._measureGroups()] == ["$"]

    # The song played through to a part, each chord carrying its figure.
    part = song.toPart()
    numerals = list(part.recurse().notes)
    assert numerals[0].figure == "I"
    assert numerals[0].lyrics[0].text == "I"
    # The part holds every measure the S: rule plays through: eight for
    # the introduction, twenty-four for the verse and fourteen for the
    # chorus. (It is music21's own `Part` wherever music21 can be asked
    # for one, and this package's otherwise, which is what the doctest
    # suite checks.)
    assert len(part.getElementsByClass("Measure")) == 8 + 24 + 14
    # The name of every rule that brought a section stands on its first
    # chord, both as a lyric under the figure and in its editorial -- the
    # innermost rule first, as music21 writes them.
    assert numerals[0].lyric == "I" + chr(10) + "VP" + chr(10) + "In"
    assert numerals[0].editorial.formalDivision == ["VP", "In"]
    assert numerals[1].lyric == "IV"
    assert numerals[1].editorial.formalDivision == []

    # A rule with a song behind it is expanded by the song, which keeps the
    # state music21 keeps on the rule.
    with pytest.raises(Exception):
        verse.expand()
    assert len(m.CTRule("In: I | IV |").expand()) == 2


def test_a_score_is_reduced_to_the_notes_an_analyst_marked():
    """The notes a lyric marks gathered into a part of their own, as
    music21's `analysis.reduction` gathers them."""
    part = m.from_tiny_notation("4/4 c4 d e f  g a b c'")
    notes = list(part.recurse().notes)
    notes[0].addLyric("::/o:5/g:Ursatz/tb:I")
    notes[4].addLyric("::/o:5/g:Ursatz/tb:V")

    reduction = m.ScoreReduction()
    reduction.score = part
    # The score it keeps is a copy, in a score of its own since the part
    # has no parts under it.
    assert len(reduction.score.getElementsByClass("Part")) == 1
    assert reduction.score.getElementsByClass("Part")[0] is not part

    reduced = reduction.reduce()
    parts = list(reduced.getElementsByClass("Part"))
    # music21 names the part it gathers and leaves the other's id as it
    # found it -- which for a stream of music21's own is `id(obj)`, a
    # number, where a stream of this package's answers nothing. Asked of
    # music21's own `ScoreReduction` the pair reads `['Ursatz', 2738...]`
    # too, so only the name is pinned here.
    assert len(parts) == 2
    assert parts[0].id == "Ursatz"
    marked = list(parts[0].recurse().notes)
    assert [note.name for note in marked] == ["C", "G"]
    assert [note.lyric for note in marked] == ["I", "V"]
    # The part the marks were read off is still there.
    assert len(list(parts[1].recurse().notes)) == 8

    # Nothing to reduce is refused, as music21 refuses it.
    with pytest.raises(Exception):
        m.ScoreReduction().reduce()
    with pytest.raises(Exception):
        m.ScoreReduction().score = m.Note("C4")


def test_two_readings_of_a_stream_are_merged_as_variants():
    """Where two readings of one stream differ, what differs is kept as a
    variant, as music21's `variant` module keeps it.

    Without music21 the variants are the package's own `Variant`."""
    one = m.from_tiny_notation("4/4 a4 b c d  e2 f2")
    two = m.from_tiny_notation("4/4 a4 b c e  e2 f2")
    try:
        from music21 import variant as m21variant
    except ImportError:
        merged = m.mergeVariants(one, two, variantName="london")
        found = merged.recurse().getElementsByClass("Variant")
        assert [type(v) for v in found] == [m.Variant]
        assert list(found[0].groups) == ["london"]
        return

    from music21 import converter

    one = converter.parse("tinyNotation: 4/4 a4 b c d  e2 f2")
    two = converter.parse("tinyNotation: 4/4 a4 b c e  e2 f2")

    merged = m.mergeVariants(one, two, variantName="london")
    variants = list(merged.getElementsByClass(m21variant.Variant))
    assert len(variants) == 1
    # `list(...)`, because music21's own `Groups` is a list subclass whose
    # `__eq__` answers `False` against a plain list -- on its own
    # `mergeVariants` output as much as on this package's.
    assert list(variants[0].groups) == ["london"]
    # The whole measure that differs, which is what music21's own
    # `mergeVariants` keeps: it compares measure by measure, so the variant
    # is the measure the two readings disagree in and not the one note.
    assert [note.name for note in variants[0].containedSite.recurse().notes] == [
        "A",
        "B",
        "C",
        "E",
    ]
    # The reading it was merged into is unchanged.
    assert not list(one.getElementsByClass(m21variant.Variant))

    # Asked for in place, the variants go into the stream it was given and
    # nothing else of it moves.
    notes = list(one.recurse().notes)
    assert m.mergeVariants(one, two, variantName="london", inPlace=True) is None
    assert len(list(one.getElementsByClass(m21variant.Variant))) == 1
    assert list(one.recurse().notes)[0] is notes[0]

    # One reading added by hand, and said to stand in for four quarters.
    plain = converter.parse("tinyNotation: 4/4 a4 b c d  e2 f2")
    other = converter.parse("tinyNotation: 4/4 a4 b c e")
    m.addVariant(
        plain,
        0.0,
        other,
        variantName="draft",
        replacementQuarterLength=4.0,
    )
    added = list(plain.getElementsByClass(m21variant.Variant))
    assert len(added) == 1
    assert list(added[0].groups) == ["draft"]
    assert added[0].replacementQuarterLength == 4.0

    # music21 leaves every variant exactly as it is where they are named,
    # both branches of its own test skipping, so the stream comes back
    # unchanged.
    before = [v.lengthType for v in plain.getElementsByClass(m21variant.Variant)]
    named = m.makeAllVariantsReplacements(plain, variantNames=["draft"])
    assert [v.lengthType for v in named.getElementsByClass(m21variant.Variant)] == before


def test_a_piece_is_measured_by_every_feature_extractor():
    """What each extractor reads of a piece, and the table a set of them
    makes, as music21's `features` module makes it.

    An extractor class is music21's, so `extractorsById` needs music21
    beside it; an extractor's bare id does instead, which is how a wheel
    on its own names one."""
    line = m.from_tiny_notation("4/4 c4 d e2")

    # Where in its library the extractor of a name stands.
    assert m.getIndex("Range") == (61, "jsymbolic")
    assert m.getIndex("Tonal Certainty", "native") == (1, "native")
    assert m.getIndex("aBrandNewFeature!") is None

    # Every feature of the piece, each as a list of its own.
    every = m.allFeaturesAsList(line)
    assert every[2:5] == [[2], [2], [1.0]]
    assert len(every) > 85

    # One extractor over a stream of this package's own.
    one = m.Stream()
    one.append(m.Note("A4"))
    assert m.vectorById(one, "p20") == [1.0] + [0.0] * 11
    assert m.vectorById(one, "not an extractor") is None

    # A table of two extractors over one piece.
    ds = m.DataSet(classLabel="Composer")
    ds.addFeatureExtractors(["P20", "R31"])
    assert ds.getClassLabel() == "Composer"
    assert ds.getAttributeLabels()[-3:] == [
        "Initial_Time_Signature_0",
        "Initial_Time_Signature_1",
        "Composer",
    ]
    # The id's column says nothing of itself and the class's is discrete.
    assert ds.getDiscreteLabels()[:2] == [None, False]
    assert ds.getDiscreteLabels()[-2:] == [True, True]
    assert ds.getClassPositionLabels()[-2:] == [False, True]

    ds.addData(line, classValue="Bach", id="a line")
    ds.process()
    (row,) = ds.getFeaturesAsList()
    # A space in an id is written as an underscore, as music21 writes it.
    assert row[0] == "a_line"
    assert row[-1] == "Bach"
    assert row[-3:-1] == [4, 4]
    assert ds.getUniqueClassValues() == ["Bach"]
    # Asked for unconcatenated, each feature is a list of its own.
    (shaped,) = ds.getFeaturesAsList(concatenateLists=False)
    assert shaped[-2] == [4, 4]
    assert ds._getOutputFormatFromFilePath("junk") is None
    # A wheel on its own writes the table with the crate's own writer,
    # which `features_parity` holds to music21's byte for byte.
    assert ds.getString("csv").splitlines() == [
        "Identifier,Pitch_Class_Distribution_0,Pitch_Class_Distribution_1,"
        "Pitch_Class_Distribution_2,Pitch_Class_Distribution_3,"
        "Pitch_Class_Distribution_4,Pitch_Class_Distribution_5,"
        "Pitch_Class_Distribution_6,Pitch_Class_Distribution_7,"
        "Pitch_Class_Distribution_8,Pitch_Class_Distribution_9,"
        "Pitch_Class_Distribution_10,Pitch_Class_Distribution_11,"
        "Initial_Time_Signature_0,Initial_Time_Signature_1,Composer",
        "a_line,0.3333333333333333,0.0,0.3333333333333333,0.0,"
        "0.3333333333333333,0.0,0.0,0.0,0.0,0.0,0.0,0.0,4,4,Bach",
    ]
    with pytest.raises(Exception, match="no output format"):
        ds.getString("nonsense")

    # Nothing can be added to a set with no class label at all.
    with pytest.raises(Exception, match="class label"):
        m.DataSet().addData(line)

    try:
        from music21 import features as m21features
    except ImportError:
        # An extractor class is music21's own, and so is the writer a
        # format names.
        for call in (
            lambda: m.extractorsById("p20"),
            lambda: m.extractorById("p20"),
            lambda: m.DataSet(classLabel="Composer").addData("bwv66.6"),
            lambda: m.allFeaturesAsList("bwv66.6"),
        ):
            with pytest.raises(Exception, match="needs music21 beside it"):
                call()
        return

    # With music21 beside it, an id names music21's own class -- which is
    # what a caller then calls with a stream.
    found = m.extractorsById(["p-20", "p 21"])
    assert [fe.id for fe in found] == ["P20", "P21"]
    assert m.extractorById("p20") is found[0]
    assert m.extractorsById("nothing of the sort") == []
    assert m.extractorById("nothing of the sort") is None

    # A set given one of music21's own extractor classes reads it as the
    # crate's row of the same id.
    named = m.DataSet(classLabel="Composer")
    named.addFeatureExtractors(m21features.jSymbolic.ChangesOfMeterFeature)
    assert named.getAttributeLabels() == ["Identifier", "Changes_of_Meter", "Composer"]
    # A music21 stream added to it is read by `install_into_music21`'s
    # classes, which this suite does not install; `doctest_features` is
    # where that half runs.


def test_a_feature_extractor_is_a_class_of_its_own():
    """Each of music21's feature extractors as its own class, over the
    crate's row for it.

    What the class says of the feature -- its id, its name, how many values
    it has -- is read off that row, and a wheel on its own answers all of
    it. The feature object `extract` hands back is music21's own `Feature`,
    which this package does not stand in for, so that one member says it
    needs music21 beside it."""
    assert m.PitchClassDistributionFeature.id == "P20"
    assert m.PitchClassDistributionFeature.name == "Pitch Class Distribution"
    assert m.PitchClassDistributionFeature.dimensions == 12
    assert m.PitchClassDistributionFeature.discrete is False
    assert m.PitchClassDistributionFeature.normalize is True
    assert m.PitchClassDistributionFeature.isSequential is True
    # The one extractor music21 reads out of order.
    assert m.DurationFeature.isSequential is False
    # A native extractor is a class here too.
    assert m.TonalCertainty.id == "K1"

    line = m.from_tiny_notation("4/4 c4 d e2")
    fe = m.ChangesOfMeterFeature(line)
    assert fe.getAttributeLabels() == ["Changes_of_Meter"]
    assert fe.data is line
    assert fe.stream is line

    labels = m.FifthsPitchHistogramFeature().getAttributeLabels()
    assert labels[0] == "Fifths_Pitch_Histogram_0"
    assert len(labels) == 12

    try:
        from music21 import features as m21features
    except ImportError:
        # The feature an extractor hands back is music21's own object.
        with pytest.raises(Exception, match="needs music21 beside it"):
            fe.extract()
        return

    assert fe.extract().vector == [0]
    assert isinstance(fe.extract(), m21features.base.Feature)


# A line in each of the languages music21 knows, and some it does not.
LANGUAGE_TEXTS = [
    "Guten Morgen Frau Wieck. Ich bin Robert.",
    "Hello there, how are you doing today? I haven't seen you in a while.",
    "Ciao come stai? Sono molto lento oggi, ma non so perche.",
    "Credo in unum deum. Patrem omnipotentem. Factorum celi",
    "Je ne sais pas pourquoi, mais c'est très bien, mon ami.",
    "Het is een mooie dag vandaag, ik ga fietsen met mijn broer.",
    "长亭外古道边芳草碧连天",
    "☃☃☃",
    "",
]


def test_a_text_is_read_for_its_language():
    """`LanguageDetector` and `Trigram` answer from the excerpts the wheel
    carries, and answer as music21's own do, float for float."""
    ld = m.LanguageDetector()
    found = [ld.mostLikelyLanguage(each) for each in LANGUAGE_TEXTS]
    # A line like none of the seven is the empty string, and no line at
    # all is None, as music21 has them.
    assert found == ["de", "en", "it", "la", "fr", "nl", "", "", None]
    assert ld.mostLikelyLanguageNumeric(LANGUAGE_TEXTS[1]) == 1
    assert ld.mostLikelyLanguageNumeric() == 0
    with pytest.raises(m.TextException, match="not in the codes"):
        ld.mostLikelyLanguageNumeric("☃☃☃")
    assert m.LanguageDetector.languageCodes == ["en", "fr", "it", "de", "cn", "la", "nl"]
    assert m.LanguageDetector.languageLong["la"] == "Latin"
    assert 0.50 < ld.trigrams["fr"] - ld.trigrams["it"] < 0.55

    # Nothing counted is no length at all; a list is read word by word.
    trigram = m.Trigram()
    assert trigram.length is None
    trigram.parseExcerpt(["  hello ", "world"])
    assert trigram.length == pytest.approx(math.sqrt(12))
    assert trigram - m.Trigram("hello world ") == pytest.approx(0.0)
    with pytest.raises(TypeError, match="non-Trigram"):
        trigram.similarity("hello")
    with pytest.raises(ZeroDivisionError):
        m.Trigram("").similarity(trigram)

    try:
        from music21 import text
    except ImportError:
        return
    theirs = text.LanguageDetector()
    for each in LANGUAGE_TEXTS:
        assert ld.mostLikelyLanguage(each) == theirs.mostLikelyLanguage(each), each
    for code in theirs.languageCodes:
        assert ld.trigrams[code].length == theirs.trigrams[code].length
        for other in theirs.languageCodes:
            ours = ld.trigrams[code] - ld.trigrams[other]
            assert ours == theirs.trigrams[code] - theirs.trigrams[other], (code, other)
    for each in LANGUAGE_TEXTS[:6]:
        ours = m.Trigram(each)
        ours.parseExcerpt(each.split())
        reference = text.Trigram(each)
        reference.parseExcerpt(each.split())
        assert ours.length == reference.length
        assert ours.similarity(m.Trigram(LANGUAGE_TEXTS[0])) == reference.similarity(
            text.Trigram(LANGUAGE_TEXTS[0])
        )


def test_the_language_classes_install_over_music21s():
    """Installed, music21's `text` builds the wheel's detector, and the
    language feature reads a piece's lyrics with it."""
    pytest.importorskip("music21.stream")
    # In a process of its own, as installing cannot be undone.
    code = (
        "import music21_rs; music21_rs.install_into_music21()\n"
        "from music21 import corpus, features, text\n"
        "print(issubclass(text.LanguageDetector, music21_rs.LanguageDetector))\n"
        "print(issubclass(text.Trigram, music21_rs.Trigram))\n"
        "print(text.LanguageDetector().mostLikelyLanguage('Guten Morgen Frau Wieck. Ich bin Robert.'))\n"
        "s = corpus.parse('handel/rinaldo/lascia_chio_pianga')\n"
        "print(music21_rs.LanguageFeature(s).extract().vector)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["True", "True", "de", "[3]"]


def test_a_score_is_reduced_to_the_chords_that_carry_it():
    """A score thinned out to the few chords that carry each measure, as
    music21's `analysis.reduceChords` thins it.

    The steps that take music21's own mutable timespan tree and walk it
    while editing it are refused with that reason: the crate reads a score
    as a list of spans of its own, which is what `run` weighs."""
    cr = m.ChordReducer()
    assert cr.positionInMeasure == 0
    assert cr.numberOfElementsInMeasure == 0

    # How much each chord of a measure weighs, keyed by the classes it
    # sounds -- a chord struck twice weighing as one.
    first = m.Chord("C4 E4 G4 C5")
    first.quarterLength = 2.0
    second = m.Chord("C4 E4 F4 B4")
    third = m.Chord("C4 E4 G4 C5")
    chords = [first, second, third]
    # In a measure, so each has a beat strength to weigh by.
    bar = m.Measure()
    bar.insert(0, m.TimeSignature("4/4"))
    bar.append(chords)
    weights = cr.computeMeasureChordWeights(chords)
    assert weights == {(0, 4, 7): 3.0, (0, 4, 5, 11): 1.0}
    # Consonance counts for a lot, and the last chord of the measure
    # counts as a full beat.
    scored = cr.computeMeasureChordWeights(chords, weightAlgorithm=cr.qlbsmpConsonance)
    assert scored[(0, 4, 7)] == 3.0
    assert round(scored[(0, 4, 5, 11)], 1) == 0.1
    # Each of music21's four algorithms weighs one chord on its own.
    assert cr.quarterLengthOnly(first) == 2.0
    assert cr.quarterLengthBeatStrength(first) == 2.0
    assert cr.quarterLengthBeatStrengthMeasurePosition(first) == 2.0
    assert cr.qlbsmpConsonance(first) == 2.0

    # A step that wants music21's mutable timespan tree says so.
    for call in (
        lambda: cr.collapseArpeggios(None),
        lambda: cr.splitByBass(None),
        lambda: cr.fillBassGaps(None, None),
        lambda: cr.removeNonChordTones(None),
    ):
        with pytest.raises(Exception, match="mutable timespan tree"):
            call()

    # The reduction itself is of a score, as music21 refuses anything else.
    with pytest.raises(Exception, match="stream.Score"):
        cr.run(m.from_tiny_notation("4/4 c4 d e2"))

    # A slice weighs its length times its accent, its length alone if it is
    # the last, and a tenth of that if it is dissonant.
    assert cr.sliceWeight(2.0, 0.5, False, True) == 1.0
    assert round(cr.sliceWeight(2.0, 0.5, True, False), 6) == 0.2

    # Consonance as a chord's own, unless its interval-class set is one
    # allowed or forbidden.
    assert cr.isConsonant([m.Pitch("C4"), m.Pitch("E4"), m.Pitch("G4")])
    assert not cr.isConsonant([m.Pitch("C4"), m.Pitch("D4")])
    assert cr.isConsonant([m.Pitch("C4"), m.Pitch("D4")], {frozenset({2})})
    assert not cr.isConsonant(
        [m.Pitch("C4"), m.Pitch("E4"), m.Pitch("G4")], None, {frozenset({3, 4, 5})}
    )

    # A weight algorithm of the caller's own is called for each slice, and
    # what it raises is raised.
    score = m.Score([m.from_tiny_notation("tinyNotation: 4/4 e1"),
                     m.from_tiny_notation("tinyNotation: 4/4 C1")])
    weighed = []

    def byLength(quarterLength, accent, isLast, isConsonant):
        weighed.append((quarterLength, isLast, isConsonant))
        return quarterLength

    reduction = cr.run(score, closedPosition=True, forceOctave=None,
                       weightAlgorithm=byLength)
    assert weighed == [(4.0, True, True)]
    assert [p.nameWithOctave for c in reduction.recurse().notes for p in c.pitches] == [
        "C3", "E3",
    ]

    def refuses(quarterLength, accent, isLast, isConsonant):
        raise ValueError("no weight")

    with pytest.raises(ValueError, match="no weight"):
        cr.run(score, weightAlgorithm=refuses)


def _live_notes():
    return sum(isinstance(held, m.Note) for held in gc.get_objects())


def test_a_chords_pitches_are_handed_out_without_its_notes():
    """Asking a chord for its pitches, or its root, builds no notes: under
    `install_into_music21` each note runs music21's own object machinery,
    which is most of what a chord costs. The pitch objects are still the
    chord's own, and the notes built later carry the same ones."""
    gc.collect()
    before = _live_notes()
    chord = m.Chord("C4 E4 G4")
    pitches = chord.pitches
    assert chord.root() is pitches[0]
    assert chord.pitches[1] is pitches[1]
    assert _live_notes() == before

    # An edit through one reaches the chord.
    pitches[1].name = "E-"
    assert chord.commonName == "minor triad"

    # The notes, once built, hold the pitches already handed out, and the
    # pitch knows its note.
    notes = chord.notes
    assert [note.pitch for note in notes] == list(pitches)
    assert all(note.pitch is pitch for note, pitch in zip(notes, pitches))
    assert pitches[0]._client is notes[0]
    pitches[2].name = "G#"
    assert chord.pitchNames == ["C", "E-", "G#"]


def test_a_loose_pitch_reaches_its_note_when_asked_for_its_client():
    """music21 reads `pitch._client` to find the note around a pitch; a
    pitch handed out before its note was built answers the note."""
    chord = m.Chord("D4 F#4 A4")
    third = chord.pitches[1]
    client = third._client
    assert client.pitch is third
    assert chord.notes[1] is client


def test_has_element_of_class_warns_it_is_deprecated_once():
    """music21 deprecated `hasElementOfClass` in v11 and warns on the first
    call in a process, as its `common.deprecated` does. Run apart, since
    the warning is spent once given."""
    code = """
import warnings
import music21_rs as m
line = m.Stream()
line.append(m.Note("C4"))
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    first = line.hasElementOfClass("Note")
    second = line.hasElementOfClass("Rest")
print(first, second, len(caught))
print(caught[0].category.__name__)
print(caught[0].message)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    lines = done.stdout.splitlines()
    assert lines[0] == "True False 1"
    # music21's own class where music21 is there, Python's where not.
    assert lines[1] in ("Music21DeprecationWarning", "DeprecationWarning")
    assert lines[2] == (
        "Stream.hasElementOfClass was deprecated on v11 and will disappear at "
        "or after v12. use `bool(s.getElementsByClass(className))` instead"
    )


def test_readers_hand_back_music21_streams_once_installed():
    """Once the wheel is installed into music21 its readers hand back
    music21's own streams, so a note answers its offset and the score can
    be written and nested as music21's; before that, the wheel's own."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
from music21 import stream
before = m.from_tiny_notation("3/4 c4 d e f g a")
print(isinstance(before, stream.Stream))
m.install_into_music21()
part = m.from_tiny_notation("3/4 c4 d e f g a")
print(isinstance(part, stream.Stream))
print([float(n.offset) for n in part.recurse().notes])
print(part.recurse().notes[4].measureNumber, part.recurse().notes[4].beat)
print(len(stream.Score([part]).parts))
print("<score-partwise" in m.to_musicxml(part))
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "False",
        "True",
        "[0.0, 1.0, 2.0, 0.0, 1.0, 2.0]",
        "2 2.0",
        "1",
        "True",
    ]


def test_a_note_read_with_a_velocity_has_volume_information():
    """A note a reader made with a velocity says it has volume information,
    as music21's own reader's does, so music21's MusicXML writer writes how
    loud it is."""
    pytest.importorskip("music21.stream")
    code = """
from music21 import common, converter
import music21_rs as m
m.install_into_music21()
path = common.getSourceFilePath() / 'midi' / 'testPrimitive' / 'test03.mid'
for score in (converter.parse(path, forceSource=True, storePickle=False), m.from_midi(path.read_bytes())):
    first = score.recurse().getElementsByClass('Note').first()
    print(first.hasVolumeInformation(), first.volume.velocity)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["True 87", "True 87"]


def test_converter_parse_reads_midi_through_the_crate_once_installed():
    """Installed, `converter.parse` reads a MIDI file, or its bytes, through
    the crate and hands back the score music21's own reader makes of it; a
    keyword only music21's reader takes is read by music21's."""
    pytest.importorskip("music21.stream")
    code = """
import io
import contextlib
import re
from music21 import common, converter
from music21.converter import subConverters
from music21.musicxml.m21ToXml import GeneralObjectExporter
import music21_rs as m
m.install_into_music21()
print(converter.Converter.getSubConverterFormats()['midi'] is subConverters.ConverterMidi)
path = common.getSourceFilePath() / 'midi' / 'testPrimitive' / 'test03.mid'

def read(**keywords):
    made = converter.Converter()
    made.parseFile(path, forceSource=True, storePickle=False, **keywords)
    return made.stream, getattr(made.subConverter, 'readByCrate', None)

# What names an object by where it is in memory, which differs every read.
ADDRESS = re.compile(r'0x[0-9a-f]+|[0-9]{9,}')

def shown(score):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        score.show('text', addEndTimes=True)
    return ADDRESS.sub('', out.getvalue())

def written(score):
    text = GeneralObjectExporter(score).parse().decode().split('</identification>')[1]
    return ADDRESS.sub('', re.sub(' id="[^"]*"', '', text))

ours, crate = read()
ours_read = converter.parse(path.read_bytes())
print(crate, read(quarterLengthDivisors=(2,))[1])
print(m.route_converters([]))
theirs, crate = read()
print(crate)
print(shown(ours) == shown(theirs), written(ours) == written(theirs))
print(shown(ours_read) == shown(converter.parse(path.read_bytes())))
print(m.route_converters(['midi']))
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "False",
        "True False",
        "[]",
        "None",
        "True True",
        "True",
        "['midi']",
    ]


def test_install_routes_every_format_read_as_music21_reads_it():
    """Installed, `converter.parse` reads ABC, MIDI, Humdrum and MEI through
    the crate, whose scores of them are music21's to the last attribute,
    and leaves MusicXML to music21's reader."""
    pytest.importorskip("music21.stream")
    code = """
from music21 import common, converter
import music21_rs as m
m.install_into_music21()
root = common.getSourceFilePath()
for path in ('corpus/ryansMammoth/BanjoReel.abc', 'corpus/bach/bwv281.krn',
             'mei/test/test_file.mei', 'corpus/bach/bwv66.6.mxl'):
    made = converter.Converter()
    made.parseFile(root / path, forceSource=True, storePickle=False)
    print(path.rsplit('.', 1)[-1], getattr(made.subConverter, 'readByCrate', False))
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["abc True", "krn True", "mei True", "mxl False"]


def test_a_humdrum_flavour_the_crate_lacks_is_read_by_music21():
    """With the Josquin Research Project's flavour of Humdrum switched on,
    whose dots go on the note and not the tuplet, `converter.parse` reads
    with music21's reader, which knows it, and its tuplets are music21's."""
    pytest.importorskip("music21.stream")
    code = """
from music21 import converter, humdrum
import music21_rs as m
m.install_into_music21()
lines = '\\n'.join('**kern *M3/1 3.c 6d 3e'.split())
humdrum.spineParser.flavors['JRP'] = True
made = converter.Converter()
made.parseData(lines, format='humdrum')
notes = made.stream.flatten().notes
print(made.subConverter.readByCrate, [n.duration.tuplets[0].type for n in notes])
humdrum.spineParser.flavors['JRP'] = False
made = converter.Converter()
made.parseData(lines, format='humdrum')
print(made.subConverter.readByCrate)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["False ['start', None, 'stop']", "True"]


def test_route_converters_routes_its_formats_and_no_others():
    """Each format routed is music21's own subconverter class under the
    same name, reading through the crate; a format it has no reader for is
    refused."""
    pytest.importorskip("music21.stream")
    code = """
from music21 import converter, corpus
from music21.converter import subConverters
import music21_rs as m
m.install_into_music21()
print(m.route_converters(['musicxml', 'abc', 'midi', 'humdrum', 'mei']))
formats = converter.Converter.getSubConverterFormats()
print(formats['musicxml'], issubclass(formats['musicxml'], subConverters.ConverterMusicXML))
made = converter.Converter()
made.parseFile(corpus.getWork('bach/bwv66.6'), forceSource=True, storePickle=False)
print(made.subConverter.readByCrate, len(made.stream.parts), made.stream.metadata.movementName)
pitches = [p.nameWithOctave for p in made.stream.parts[0].pitches[:4]]
print(pitches)
try:
    m.route_converters(['lilypond'])
except ValueError as error:
    print(type(error).__name__)
print(m.route_converters(['abc']))
print(converter.Converter.getSubConverterFormats()['musicxml'] is subConverters.ConverterMusicXML)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "['musicxml', 'abc', 'midi', 'humdrum', 'mei']",
        "<class 'music21.converter.subConverters.ConverterMusicXML'> True",
        "True 4 bwv66.6.mxl",
        "['C#5', 'B4', 'A4', 'B4']",
        "ValueError",
        "['abc']",
        "True",
    ]


def _routed_differences(fmt, paths, classes=None, drawn=True):
    """Where the crate's read of each of `paths` differs from music21's,
    through `converter_parity`, in a fresh interpreter with the wheel
    installed: the lines naming one of `classes` where they are given, and
    passing over where things are drawn unless `drawn`."""
    code = f"""
import sys
import warnings
sys.path.insert(0, {str(pathlib.Path(__file__).parent)!r})
warnings.simplefilter('ignore')
import converter_parity
converter_parity.IGNORE_STYLE = {not drawn!r}
import music21_rs
from music21 import common
music21_rs.install_into_music21()
classes = {classes!r}
for path in {[str(path) for path in paths]!r}:
    diff, _, _ = converter_parity.differences(str(common.getSourceFilePath() / path), {fmt!r})
    for line in diff:
        if line in ('--- music21', '+++ crate'):
            continue
        if line.startswith(('+', '-')) and (
            classes is None or any(name in line for name in classes)
        ):
            print(path, line[:200])
        elif line.startswith('<'):
            print(path, line)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    return done.stdout.splitlines()


def test_routed_musicxml_keeps_layouts_text_boxes_and_staff_groups():
    """A score read through the crate keeps music21's layouts, text boxes,
    staff groups and the software its metadata names."""
    pytest.importorskip("music21.stream")
    names = ("Layout", "TextBox", "StaffGroup", "software")
    paths = ("corpus/bach/bwv69.6.xml", "corpus/demos/layoutTest.xml")
    assert _routed_differences("musicxml", paths, names) == []


def test_routed_musicxml_keeps_each_instruments_part_and_id():
    """An instrument read through the crate names its part and its own id
    as music21's reader names them."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/bach/bwv66.6.mxl", "corpus/schumann_robert/dichterliebe_no2.xml")
    names = ("Instrument", "Piano")
    assert _routed_differences("musicxml", paths, names) == []


def test_routed_musicxml_text_expressions_copy_as_music21s():
    """Words read through the crate are music21's own `TextExpression`, so a
    score holding them copies, and writes, as music21's reader's does."""
    pytest.importorskip("music21.stream")
    code = """
import copy
from music21 import converter, corpus, expressions
import music21_rs as m
m.install_into_music21()
m.route_converters(['musicxml'])
score = converter.parse(corpus.getWork('schumann_robert/dichterliebe_no2'), forceSource=True, storePickle=False)
words = score.recurse().getElementsByClass('TextExpression').first()
print(type(words) is expressions.TextExpression, words.content, words.placement)
print(len(copy.deepcopy(score).parts))
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["True Nicht schnell above", "3"]


def test_routed_musicxml_spanners_are_music21s():
    """Slurs, wedges, lines and the other spanners read through the crate
    are music21's own, complete, where its reader puts them, and write as
    its reader's do."""
    pytest.importorskip("music21.stream")
    paths = ("musicxml/lilypondTestSuite/33a-Spanners.xml",)
    names = (
        " Slur ", " Crescendo ", " Diminuendo ", " Line ", " Glissando ",
        " Ottava ", " TrillExtension ", " TremoloSpanner ", "<tremolo",
        "write failed",
    )
    assert _routed_differences("musicxml", paths, names, drawn=False) == []


def test_routed_musicxml_keeps_fermatas_and_arpeggios():
    """A fermata or an arpeggio read through the crate is music21's own,
    among the note's expressions where music21's reader puts it."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/bach/bwv66.6.mxl", "musicxml/lilypondTestSuite/32d-Arpeggio.xml")
    assert _routed_differences("musicxml", paths, ("expressions=",)) == []


def test_routed_musicxml_keeps_a_meters_symbol():
    """A meter read through the crate keeps the symbol it is drawn with."""
    pytest.importorskip("music21.stream")
    paths = ("musicxml/lilypondTestSuite/11f-TimeSignatures-SymbolMeaning.xml",)
    assert _routed_differences("musicxml", paths, ("TimeSignature", "<time")) == []


def test_routed_musicxml_keeps_an_implicit_measures_number_hidden():
    """A measure written `implicit` and read through the crate shows no
    number, as music21's reader has it."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/bach/bwv69.6.xml",)
    assert _routed_differences("musicxml", paths, (" Measure ", "<measure")) == []


def test_routed_musicxml_puts_spanners_in_their_parts():
    """A spanner read through the crate stands in the part music21's
    reader puts it in: the part it was finished in, the first staff of a
    part written on several."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/schubert/Lindenbaum.xml", "corpus/schumann_robert/dichterliebe_no2.xml")
    names = (" Slur ", " Crescendo ", " Diminuendo ", " PedalMark ", " Ottava ")
    assert _routed_differences("musicxml", paths, names, drawn=False) == []


def test_routed_musicxml_keeps_where_a_dynamic_is_placed():
    """A dynamic read through the crate says which side of the staff it is
    placed on, as the direction holding it does."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/schumann_robert/dichterliebe_no2.xml",)
    assert _routed_differences("musicxml", paths, (" Dynamic ",), drawn=False) == []


def test_routed_musicxml_keeps_what_a_no_chord_says():
    """A no-chord read through the crate keeps the words it is written
    with."""
    pytest.importorskip("music21.stream")
    paths = ("musicxml/testNC.xml",)
    assert _routed_differences("musicxml", paths, ("NoChord", "<kind")) == []


def test_routed_musicxml_keeps_a_duration_unlinked():
    """A rest written whole that lasts a bar of 3/4, read through the crate,
    is unlinked from its written value as music21's reader makes it."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/schubert/Lindenbaum.xml",)
    names = ("duration.linked=False",)
    assert _routed_differences("musicxml", paths, names, drawn=False) == []


def test_routed_musicxml_keeps_a_rest_hidden():
    """A rest written `print-object="no"` and read through the crate is
    left off the page, as music21's reader leaves it."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/schubert/Lindenbaum.xml",)
    assert _routed_differences("musicxml", paths, ("print-object",), drawn=False) == []


def test_routed_mei_puts_slurs_in_the_score_and_keeps_ids():
    """An MEI score read through the crate is music21's to the last
    attribute: its slurs stand in the score after the last measure,
    named as music21 names them, and its chords and rests keep their
    `xml:id`."""
    pytest.importorskip("music21.stream")
    assert _routed_differences("mei", ("mei/test/test_file.mei",)) == []


def test_routed_abc_keeps_endings_and_the_beams_of_rests():
    """An ABC tune read through the crate brackets its alternative endings
    with music21's `RepeatBracket`, and gives each rest of a beamed measure
    the empty beams music21's makeBeams gives it."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/ryansMammoth/BanjoReel.abc",)
    assert _routed_differences("abc", paths, ("RepeatBracket", " Rest ", "<ending")) == []


def test_routed_scores_carry_music21s_own_metadata():
    """A score read through the crate carries music21's own `Metadata`, as
    its readers make it, saying what the file says."""
    pytest.importorskip("music21.stream")
    assert _routed_differences("musicxml", ("corpus/demos/two-parts.xml",), ("Metadata",)) == []
    assert _routed_differences("abc", ("corpus/ryansMammoth/AcaciaReel.abc",), ("Metadata",)) == []


def test_routed_abc_slurs_are_left_incomplete():
    """music21's ABC reader leaves its slurs incomplete, where its MusicXML
    reader marks them complete; one read through the crate says the same."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/ryansMammoth/AbithaMugginsFavoriteReel.abc",)
    assert _routed_differences("abc", paths, ("Slur",)) == []


def test_routed_abc_slurs_stand_where_they_start():
    """music21's ABC reader puts a slur into its part where the part had
    got to when the slur opened; one read through the crate stands there
    too."""
    pytest.importorskip("music21.stream")
    paths = ("corpus/ryansMammoth/7thRegimentReel.abc",)
    assert _routed_differences("abc", paths, (" Slur ",)) == []


def test_routed_mei_notes_keep_their_ids():
    """A note read from MEI through the crate keeps its `xml:id` as its
    `id`, as music21's reader gives it."""
    pytest.importorskip("music21.stream")
    paths = ("mei/test/test_file.mei",)
    found = _routed_differences("mei", paths, (" Note ",))
    assert [line for line in found if "Slur" not in line] == []


def test_routed_midi_notes_keep_their_tick():
    """A note or chord read from MIDI through the crate says in its
    editorial at which tick it started, as music21's reader writes it."""
    pytest.importorskip("music21.stream")
    paths = ("midi/testPrimitive/test05.mid", "midi/testPrimitive/test16.mid")
    assert _routed_differences("midi", paths, ("editorial=",)) == []


def test_routed_midi_hides_the_tempo_copied_to_later_parts():
    """music21's MIDI reader copies the tempo onto every part and hides the
    copies after the first; a score read through the crate hides them
    too."""
    pytest.importorskip("music21.stream")
    paths = ("midi/testPrimitive/test02.mid", "midi/testPrimitive/test11.mid")
    assert _routed_differences("midi", paths, ("MetronomeMark",)) == []


def test_an_installed_class_hashes_and_equals_the_class_it_replaces():
    """An installed class is equal to music21's class it replaces and hashes
    as it does, so a set or dict built before installing finds it; a Python
    subclass of it is a class of its own; and looking up what a class is
    asks no class for its hash in Python, which music21 does millions of
    times in a suite."""
    pytest.importorskip("music21.stream")
    code = """
import sys
from music21 import note
original = note.Note
import music21_rs as m
m.install_into_music21()
from music21 import note
installed = note.Note
print(installed == original, original == installed, hash(installed) == hash(original))
print({original: 1}.get(installed), installed in {original})
class Mine(installed):
    pass
print(Mine == installed, Mine == original, hash(Mine) == hash(original))
calls = []
def counting(frame, event, arg):
    if event == 'call' and frame.f_code.co_name in ('__hash__', '__eq__'):
        calls.append(frame.f_code.co_name)
n = note.Note('C4')
n.classes
sys.setprofile(counting)
for _ in range(10):
    n.classes
    n.classSet
sys.setprofile(None)
print(len(calls))
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "True True True",
        "1 True",
        "False False False",
        "0",
    ]


def test_a_blocked_member_says_it_is_not_ported():
    """A member music21 has and the wheel has not ported stays absent once
    installed, and says why, so it is not taken for a typo."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
m.install_into_music21()
from music21 import roman
numeral = roman.RomanNumeral("V7")
print(hasattr(numeral, "findFigure"))
try:
    numeral.findFigure
except AttributeError as error:
    print(error)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "False",
        "'RomanNumeral' object has no attribute 'findFigure': "
        "not ported to music21-rs",
    ]


def test_a_slur_read_once_installed_joins_its_own_notes():
    """music21's measures hold their barlines among their elements, so a
    slur's notes are found past them; and the slur is one music21's
    streams hold."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
from music21 import bar, note, spanner, stream
part = stream.Part()
for number, names in enumerate([["C4", "D4", "E4", "F4"], ["G4", "A4", "B4", "C5"]]):
    measure = stream.Measure(number=number + 1)
    measure.append([note.Note(name) for name in names])
    measure.rightBarline = bar.Barline("double")
    part.append(measure)
notes = list(part.recurse().notes)
part.insert(0, spanner.Slur(notes[2], notes[5]))
written = m.to_musicxml(stream.Score([part]))
m.install_into_music21()
read = m.from_musicxml(written)
slur = read.recurse().getElementsByClass("Slur").first()
print([n.nameWithOctave for n in slur.getSpannedElements()])
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["['E4', 'A4']"]


def test_words_read_once_installed_stand_in_music21s_streams():
    """Words over the staff read after installing go into music21's own
    streams, which hold nothing that is not a `Music21Object`."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
from music21 import expressions, note, stream
measure = stream.Measure(number=1)
measure.append(note.Note("C4", quarterLength=4))
measure.insert(0, expressions.TextExpression("cresc."))
written = m.to_musicxml(stream.Score([stream.Part([measure])]))
m.install_into_music21()
read = m.from_musicxml(written)
print([t.content for t in read.recurse().getElementsByClass("TextExpression")])
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["['cresc.']"]


def test_a_flag_is_read_for_its_truth_as_music21_reads_it():
    """music21 asks `if inPlace:`, so 1, 0 and None do for True and False;
    a string is refused, `'False'` being true in Python."""
    chord = m.Chord("G4 E4 C4")
    assert chord.sortDiatonicAscending(inPlace=1) is None
    assert [p.nameWithOctave for p in chord.pitches] == ["C4", "E4", "G4"]

    pitch = m.Pitch("C4")
    moved = pitch.transpose(2, inPlace=0)
    assert (moved.nameWithOctave, pitch.nameWithOctave) == ("D4", "C4")
    assert pitch.transpose(2, inPlace=None).nameWithOctave == "D4"

    with pytest.raises(TypeError):
        pitch.transpose(2, inPlace="False")


def test_a_score_read_once_installed_keeps_its_metadata():
    """music21's `metadata` setter takes only music21's own `Metadata`, so
    one the wheel built was dropped without a word once installed."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
m.install_into_music21()
read = m.from_abc("X:1\\nT:Little Tune\\nC:Somebody\\nM:2/4\\nL:1/4\\nK:C\\nC D|E F|]\\n")
print(read.metadata.title, read.metadata.composer)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["Little Tune Somebody"]


@pytest.mark.parametrize("extra", ["RehearsalMark", "Segno", "SystemLayout"])
def test_a_slur_joins_its_notes_past_what_the_wheel_drops(extra):
    """Something the wheel has no class for, standing before a slur, is
    left out of what a reader hands back; the slur still joins its own
    notes rather than the ones a place further on."""
    music21_stream = pytest.importorskip("music21.stream")
    from music21 import expressions, layout, note, repeat, spanner
    from music21.musicxml.m21ToXml import GeneralObjectExporter

    made = {
        "RehearsalMark": lambda: expressions.RehearsalMark("A"),
        "Segno": repeat.Segno,
        "SystemLayout": lambda: layout.SystemLayout(isNew=True),
    }[extra]
    first = music21_stream.Measure(number=1)
    first.insert(0, made())
    first.append([note.Note(name) for name in ("C4", "E4", "G4", "B4")])
    second = music21_stream.Measure(number=2)
    second.append([note.Note(name) for name in ("D5", "F5", "A5", "C6")])
    part = music21_stream.Part([first, second])
    part.insert(0, spanner.Slur(first.notes[1], second.notes[1]))
    written = GeneralObjectExporter(music21_stream.Score([part])).parse().decode()

    read = m.from_musicxml(written)
    slurs = [e for e in read.recurse() if type(e).__name__ == "Slur"]
    assert [n.nameWithOctave for n in slurs[0].getSpannedElements()] == ["E4", "F5"]


def test_a_humdrum_comment_read_once_installed_is_music21s():
    """A `!!` line read once installed stands in the score as music21's
    own `GlobalComment`, where music21's reader puts it."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
m.install_into_music21()
read = m.from_humdrum("!!first\\n**kern\\n*M2/4\\n=1\\n4c\\n4d\\n==\\n*-\\n")
said = [e for e in read if type(e).__name__ == "GlobalComment"]
print([(e.comment, float(e.offset), e.priority) for e in said])
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["[('first', 0.0, -37)]"]


def test_a_key_signatures_count_and_flag_are_set_apart():
    """music21 14acfa0f2: `sharps` is always an int and `isNonTraditional`
    a flag of its own, so writing pitches over a signature leaves it
    traditional, and a flagged one still names a key and transposes."""
    two = m.KeySignature(2)
    two.alteredPitches = ["E-"]
    assert (two.sharps, two.isNonTraditional) == (2, False)
    assert repr(two) == "<music21.key.KeySignature of 2 sharps>"

    flagged = m.KeySignature(2)
    flagged.isNonTraditional = True
    flagged.alteredPitches = ["B-", "F#"]
    assert repr(flagged) == "<music21.key.KeySignature of pitches: [B-, F#]>"
    assert flagged.asKey().tonic.name == "D"
    moved = flagged.transpose("M2")
    assert (moved.sharps, moved.isNonTraditional) == (4, True)
    assert flagged != m.KeySignature(2)

    with pytest.raises(TypeError):
        m.sharpsToPitch(None)


def test_a_chords_per_note_accessors_warn_they_are_deprecated():
    """music21 2e5a51ae7 deprecated ten per-note accessors of `Chord` in
    v11, each warning once per process. Run apart, since a warning is
    spent once given."""
    code = """
import warnings
import music21_rs as m
c = m.Chord("C4 E4 G4")
p = c.pitches[0]
calls = [
    lambda: c.getColor(p), lambda: c.getNotehead(p),
    lambda: c.getNoteheadFill(p), lambda: c.getStemDirection(p),
    lambda: c.getTie(p), lambda: c.setColor("red", p),
    lambda: c.setNotehead("x", p), lambda: c.setNoteheadFill(True, p),
    lambda: c.setStemDirection("up", p), lambda: c.setTie("start", p),
]
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    for call in calls:
        call()
        call()
for warning in caught:
    print(warning.message)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    lines = done.stdout.splitlines()
    assert len(lines) == 10
    assert lines[0] == (
        "Chord.getColor was deprecated on v11 and will disappear at or after "
        "v12. read a component color via c[query].style.color"
    )
    assert lines[9] == (
        "Chord.setTie was deprecated on v11 and will disappear at or after "
        "v12. index the component and set .tie, e.g. c[query].tie = ..."
    )


def test_a_chord_is_indexed_by_int_name_or_pitch_only():
    """music21 f9f96d9a1: a chord's key is an int, a pitch name with its
    octave, or a Pitch. A Note, or anything else, is a KeyError."""
    chord = m.Chord("C#4 D-4 G4")
    assert chord[1].pitch.name == "D-"
    assert chord["g4"].pitch.name == "G"
    assert chord[m.Pitch("C#4")].pitch.name == "C#"
    for key in (m.Note("C#4"), None):
        with pytest.raises(KeyError):
            chord[key]
    with pytest.raises(KeyError):
        chord[m.Note("G4")] = "A4"
    chord[m.Pitch("G4")] = "A4"
    assert chord.pitchNames == ["C#", "D-", "A"]


def test_a_chord_symbol_in_root_position_drops_a_stored_inversion():
    """music21 c02ed8926: re-realizing a symbol whose bass is its root
    clears a stored inversion, which `inversion(None)` meant to do since
    2012 and never did."""
    symbol = m.ChordSymbol("C")
    symbol.setInversion(2, transpose=False, inPlace=True)
    symbol.addChordStepModification(m.ChordStepModification("add", 9))
    assert symbol.inversion() == 0


def test_a_length_that_is_no_number_is_refused_as_music21_refuses_it():
    """music21 71c384b69: an unlinked duration refuses a length that is not
    finite with a ValueError; a linked one fails turning it into a ratio."""
    for value, linked, raised in (
        (math.inf, False, ValueError),
        (math.nan, False, ValueError),
        (-math.inf, False, ValueError),
        (math.inf, True, OverflowError),
        (math.nan, True, ValueError),
    ):
        length = m.Duration()
        length.linked = linked
        with pytest.raises(raised):
            length.quarterLength = value


def test_an_abstract_scale_says_its_mode_as_music21_does():
    """music21 a0358751c: every abstract scale has a `mode`. A diatonic one
    names its mode, an octatonic one keeps the number it was built with,
    and the rest have none."""
    assert m.DorianScale("C4").abstract.mode == "dorian"
    assert m.OctatonicScale("C4", mode=1).abstract.mode == 1
    assert m.OctatonicScale("C4", mode=2).abstract.mode == 2
    for made in (
        m.OctatonicScale("C4"),
        m.HarmonicMinorScale("C4"),
        m.WholeToneScale("C4"),
        m.RagMarwa("C4"),
    ):
        assert made.abstract.mode is None


@pytest.mark.parametrize(
    "tonic, pitches, ranged, ninth",
    [
        ("C", "C4 D-4 E-4 F-4 G-4 G4 A4 B-4 C5", "C2 D-2 E-2 F-2 G-2 G2 A2 B-2 C3", "C4"),
        ("F#", "F#4 G4 A4 B-4 C5 D-5 E-5 F-5 F#5", "C2 D-2 E-2 F-2 F#2 G2 A2 B-2 C3", "F#4"),
        ("E-", "E-4 F-4 G-4 G4 A4 B-4 C5 D-5 E-5", "C2 D-2 E-2 F-2 G-2 G2 A2 B-2 C3", "E-4"),
    ],
)
def test_the_first_octatonic_mode_closes_on_its_octave(tonic, pitches, ranged, ninth):
    """music21's mode 1 starts with the half step and stacks its steps to
    the octave; its ranged realization starts on C whatever the tonic."""
    scale = m.OctatonicScale(tonic, mode=1)
    assert " ".join(str(p) for p in scale.pitches) == pitches
    assert " ".join(str(p) for p in scale.getPitches("C2", "C3")) == ranged
    assert str(scale.pitchFromDegree(9)) == ninth


def test_add_variant_warns_for_its_old_keyword():
    """music21 v11: `addVariant`'s old `replacementDuration` warns on every
    call, and giving it beside `replacementQuarterLength` is a TypeError.
    Both are checked before music21 is needed."""
    one = m.Stream()
    with pytest.warns(Warning, match="'replacementDuration' is deprecated"):
        with pytest.raises(TypeError, match="received both"):
            m.addVariant(
                one, 0.0, None, replacementQuarterLength=2.0, replacementDuration=1.0
            )


def test_figure_tuples_are_named_as_music21_names_them():
    """music21 v11 made a figure a `FigureTuple` (degFromRefPitch, alter,
    prefix), built by `FigureTuple.fromPitchAndReference`; `figureTupleSolo`
    is its deprecated alias."""
    made = m.FigureTuple.fromPitchAndReference(
        m.Pitch("A-3"), m.Key("C"), m.Pitch("F#2")
    )
    assert repr(made) == "FigureTuple(degFromRefPitch=3, alter=-1.0, prefix='b')"
    assert made.degFromRefPitch == 3

    first = m.figureTuples(m.Chord(["F#2", "D3"]), m.Key("C"))[0]
    assert type(first).__name__ == "PitchFigureTuple"
    assert (first.degFromRefPitch, first.prefix, first.pitch.name) == (1, "#", "F#")

    flat_six = m.FigureTuple(degFromRefPitch=6, alter=-1, prefix="")
    corrected = m.correctRNAlterationForMinor(flat_six, m.Key("c"))
    assert repr(corrected) == "FigureTuple(degFromRefPitch=6, alter=-1, prefix='b')"
    major = m.FigureTuple(2, 0.0, "")
    assert m.correctRNAlterationForMinor(major, m.Key("C")) is major


def test_figure_tuple_solo_warns_it_is_deprecated():
    code = """
import warnings
import music21_rs as m
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    made = m.figureTupleSolo(m.Pitch("A-4"), m.Key("C"), m.Pitch("C4"))
    m.figureTupleSolo(m.Pitch("A-4"), m.Key("C"), m.Pitch("C4"))
print(repr(made))
print(len(caught), caught[0].message)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    lines = done.stdout.splitlines()
    assert lines[0] == "FigureTuple(degFromRefPitch=6, alter=-1.0, prefix='b')"
    assert lines[1] == (
        "1 figureTupleSolo was deprecated on v11 and will disappear at or after "
        "v12. use FigureTuple.fromPitchAndReference() instead"
    )


def test_beat_progress_is_a_fraction_where_music21s_is():
    from fractions import Fraction

    six_eight = m.TimeSignature("6/8")
    assert six_eight.getBeatProgress(Fraction(5, 3)) == (2, Fraction(1, 6))
    assert six_eight.getBeatProgress(1.0) == (1, 1.0)


def test_meter_spans_are_fractions_where_music21s_are():
    from fractions import Fraction

    thirds = m.MeterSequence("1/12+1/12+1/12")
    assert thirds.offsetToSpan(0.4) == (Fraction(1, 3), Fraction(2, 3))
    assert isinstance(thirds.offsetToSpan(0.4)[0], Fraction)
    spans = thirds.getLevelSpan(0)
    assert spans[1] == (Fraction(1, 3), Fraction(2, 3))
    assert all(isinstance(end, Fraction) for _, end in spans[:2])
    assert spans[2][1] == 1.0


def test_clercq_temperley_text_that_is_no_song_is_refused():
    """music21 b30248a6a: the converter refuses data with no barline or no
    `S:` rule, as a `CTSongException`, rather than opening it as a file."""
    with pytest.raises(Exception, match='must contain "\\|" and "S:"') as raised:
        m.from_clercq_temperley("S: [C] I IV V I\n")
    assert type(raised.value).__name__ == "CTSongException"


def test_a_quartets_key_given_as_a_name_is_handed_back_as_a_key():
    """music21 reads `VoiceLeadingQuartet(..., key='C')` through its key
    setter, so the name comes back as the Key it names."""
    notes = [m.Note(name) for name in ("C4", "D4", "A3", "B3")]
    for given in ({"key": "C"}, {"analyticKey": "C"}):
        quartet = m.VoiceLeadingQuartet(*notes, **given)
        assert type(quartet.key).__name__ == "Key"
        assert quartet.key.tonic.name == "C"


def test_an_accidental_is_not_named_in_the_crates_own_flats():
    """The crate writes a double flat `bb`; music21's table has `b` for a
    flat and no `bb`, so the wheel refuses it as music21 does."""
    assert m.Accidental("b").name == "flat"
    for name in ("bb", "BB"):
        with pytest.raises(Exception, match="not a supported accidental type"):
            m.Accidental(name)


def test_a_duration_is_set_only_from_a_duration():
    """music21's `duration` setter reads `quarterLength` off what it is
    given and raises TypeError for anything that has none: a bare number
    is not a duration."""
    for made in (m.Note("C4"), m.Chord("C4 E4"), m.Rest()):
        with pytest.raises(TypeError, match="this must be a Duration object, not 3"):
            made.duration = 3
        made.duration = m.Duration(2.0)
        assert made.quarterLength == 2.0


def test_set_inversion_reads_its_number_through_int():
    """music21's `setInversion` reads the inversion through `int()`, so a
    numeral written as text works, and a copy says it came from it."""
    triad = m.Chord("C4 E4 G4")
    turned = triad.setInversion("1")
    assert [p.nameWithOctave for p in turned.pitches] == ["E4", "G4", "C5"]
    with pytest.raises(Exception, match="Inversion must be an integer"):
        triad.setInversion("first")


def test_a_streams_offsets_are_fractions_where_music21s_are():
    """music21 answers offsets through `opFrac`: a triplet note stands at
    `Fraction(1, 3)`, not at the float that only nearly says it."""
    from fractions import Fraction

    line = m.from_tiny_notation("4/4 trip{c8 d e} f4")
    measure = line.getElementsByClass("Measure")[0]
    notes = list(measure.notes)
    assert measure.elementOffset(notes[1]) == Fraction(1, 3)
    assert isinstance(measure.elementOffset(notes[1]), Fraction)
    assert measure.elementOffset(notes[3]) == 1.0
    assert isinstance(measure.highestOffset, float)
    loose = m.Stream()
    loose.insert(Fraction(1, 3), m.Note("C4"))
    assert isinstance(loose.lowestOffset, Fraction)
    assert isinstance(loose.highestTime, Fraction)


def _two_part_score():
    """Two parts of two measures each, a chord and a rest among them: the
    score the timespan tree tests read, which music21 reads the same."""
    upper = m.Part()
    upper.id = "upper"
    first = m.Measure(number=1)
    first.append([m.Note("G4"), m.Note("C5"), m.Note("E5", quarterLength=2)])
    second = m.Measure(number=2)
    second.append([m.Note("D5", quarterLength=2), m.Rest(), m.Note("C5")])
    upper.append([first, second])
    lower = m.Part()
    lower.id = "lower"
    third = m.Measure(number=1)
    third.append([m.Note("C4", quarterLength=2), m.Chord(["E3", "G3"]), m.Note("F3")])
    fourth = m.Measure(number=2)
    fourth.append(
        [
            m.Note("G3", quarterLength=1.5),
            m.Note("A3", quarterLength=0.5),
            m.Note("C4", quarterLength=2),
        ]
    )
    lower.append([third, fourth])
    score = m.Score()
    score.insert(0, upper)
    score.insert(0, lower)
    return score, upper, lower


def test_as_timespans_reads_every_element_as_music21_does():
    """Each element as a timespan, in music21's order, with the streams it
    stands in and its measure; the notes are the stream's own objects."""
    score, upper, lower = _two_part_score()
    tree = score.asTimespans()
    assert len(tree) == 12
    assert [repr(span) for span in tree][:4] == [
        "<PitchedTimespan (0.0 to 1.0) <music21.note.Note G>>",
        "<PitchedTimespan (0.0 to 2.0) <music21.note.Note C>>",
        "<PitchedTimespan (1.0 to 2.0) <music21.note.Note C>>",
        "<PitchedTimespan (2.0 to 3.0) <music21.chord.Chord E3 G3>>",
    ]
    assert repr(tree[9]) == "<ElementTimespan (6.0 to 7.0) <music21.note.Rest quarter>>"
    assert type(tree[9]).__name__ == "ElementTimespan"
    assert [(span.parentOffset, span.parentEndTime, span.measureNumber) for span in tree][
        5:8
    ] == [(0.0, 4.0, 1), (4.0, 8.0, 2), (4.0, 8.0, 2)]
    assert [span.part is upper for span in tree] == [
        True, False, True, False, True, False, False, True, False, True, False, True,
    ]
    first = tree[0]
    assert first.element is upper[0][0]
    assert first.parentage == (upper[0], upper, score)
    assert first.getParentageByClass((m.Measure,)) is upper[0]
    assert first.getParentageByClass((m.Score,)) is score
    assert tree[4].quarterLength == 2.0
    assert tree[0] is tree[0]
    assert tree[1:3] == [tree[1], tree[2]]
    assert tree[-1].element is upper[1][2]
    assert tree[0] in tree
    assert tree.index(tree[5]) == 5
    assert tree.source is score
    assert tree.element is score
    assert repr(tree).startswith("<TimespanTree {12} (0.0 to 8.0) ")
    assert str(tree).splitlines()[1] == "\t" + repr(tree[0])


def test_as_timespans_takes_music21s_class_list_and_flatten():
    score, upper, _ = _two_part_score()
    notes = score.asTimespans(classList=(m.Note,))
    assert len(notes) == 10
    assert [span.endTime for span in notes][-3:] == [6.0, 8.0, 8.0]
    assert score.asTimespans(classList=(m.Note, m.Rest)).maximumOverlap() == 2
    assert len(score.asTimespans(classList=(m.Chord,))) == 1
    semi = score.asTimespans(flatten="semiFlat")
    assert len(semi) == 18
    # The streams are timespans too, each its own.
    assert [(span.offset, span.endTime) for span in semi][2:6] == [
        (0.0, 4.0), (0.0, 4.0), (0.0, 8.0), (0.0, 8.0),
    ]
    assert type(semi[2]).__name__ == "PitchedTimespan"
    assert semi[2].element is upper[0]
    assert semi[4].element is upper
    assert semi[2].measureNumber == 1


def test_a_timespan_tree_answers_positions_as_music21s():
    score, _, _ = _two_part_score()
    tree = score.asTimespans()
    assert (tree.lowestPosition(), tree.highestPosition()) == (0.0, 7.0)
    assert (tree.endTime, tree.offset) == (8.0, 0.0)
    assert tree.getPositionAfter(1.0) == 2.0
    assert tree.getPositionBefore(1.0) == 0.0
    assert tree.getPositionAfter(7.0) is None
    assert tree.getPositionBefore(0.0) is None
    assert tree.elementsStartingAt(2.0) == (tree[3], tree[4])
    assert tree.elementsStoppingAt(4.0) == (tree[4], tree[5])
    assert tree.elementsOverlappingOffset(2.5) == (tree[3], tree[4])
    assert tree.allOffsets() == (0.0, 1.0, 2.0, 3.0, 4.0, 5.5, 6.0, 7.0)
    assert tree.allTimePoints()[-1] == 8.0
    assert tree.overlapTimePoints() == [1.0, 3.0, 5.5, 7.0]
    assert tree.maximumOverlap() == 2
    _, upper, lower = _two_part_score()
    assert score.asTimespans().allParts()[0].id == "upper"
    empty = m.Score().asTimespans()
    assert (empty.lowestPosition(), empty.highestPosition()) == (-math.inf, -math.inf)
    assert empty.endTime == math.inf
    assert empty.maximumOverlap() is None
    assert list(empty.iterateVerticalities()) == []
    assert list(empty.iterateVerticalitiesNwise(n=2)) == []
    assert repr(empty.getVerticalityAt(1.0)) == "<music21.tree.verticality.Verticality 1.0 {}>"


def test_a_timespan_trees_verticalities_are_music21s():
    score, _, _ = _two_part_score()
    tree = score.asTimespans()
    assert [repr(v) for v in tree.iterateVerticalities()] == [
        "<music21.tree.verticality.Verticality 0.0 {C4 G4}>",
        "<music21.tree.verticality.Verticality 1.0 {C4 C5}>",
        "<music21.tree.verticality.Verticality 2.0 {E3 G3 E5}>",
        "<music21.tree.verticality.Verticality 3.0 {F3 E5}>",
        "<music21.tree.verticality.Verticality 4.0 {G3 D5}>",
        "<music21.tree.verticality.Verticality 5.5 {A3 D5}>",
        "<music21.tree.verticality.Verticality 6.0 {C4}>",
        "<music21.tree.verticality.Verticality 7.0 {C4 C5}>",
    ]
    assert [v.offset for v in tree.iterateVerticalities(reverse=True)][:3] == [7.0, 6.0, 5.5]
    assert [
        (v.measureNumber, v.nextStartOffset, v.timeToNextEvent)
        for v in tree.iterateVerticalities()
    ][-2:] == [(2, 7.0, 1.0), (2, None, 1.0)]
    assert [repr(v.bassTimespan) for v in tree.iterateVerticalities()][2:4] == [
        "<PitchedTimespan (2.0 to 3.0) <music21.chord.Chord E3 G3>>",
        "<PitchedTimespan (3.0 to 4.0) <music21.note.Note F>>",
    ]
    assert [sorted(p.pitchClass for p in v.pitchClassSet) for v in tree.iterateVerticalities()][
        4:6
    ] == [[2, 7], [2, 9]]
    middle = tree.getVerticalityAt(2.5)
    assert middle.startTimespans == ()
    assert middle.overlapTimespans == (tree[3], tree[4])
    assert middle.stopTimespans == ()
    assert middle.startAndOverlapTimespans == (tree[3], tree[4])
    assert middle.nextVerticality.offset == 3.0
    assert middle.previousVerticality.offset == 2.0
    assert repr(middle.toChord()) == "<music21.chord.Chord E3 G3 E5>"
    assert [p.nameWithOctave for p in sorted(middle.pitchSet, key=lambda p: p.ps)] == [
        "E3", "G3", "E5",
    ]
    # The pitches are the notes' own.
    opening = tree.getVerticalityAt(0.0)
    assert opening.pitchSet == {p for span in opening.startTimespans for p in span.pitches}
    assert middle.timespanTree is tree
    assert tree.getVerticalityAtOrBefore(2.5).offset == 2.0
    assert tree.getVerticalityAtOrBefore(3.0).offset == 3.0
    assert repr(tree.getVerticalityAt(100)) == "<music21.tree.verticality.Verticality 100 {}>"


def test_verticalities_run_n_wise_and_consonance_bounded():
    score, upper, _ = _two_part_score()
    tree = score.asTimespans()
    pairs = [[v.offset for v in run] for run in tree.iterateVerticalitiesNwise(n=2, padEnd=True)]
    assert pairs[0] == [0.0, 1.0]
    assert pairs[-1] == [7.0, 8.0]
    assert len(pairs) == 8
    backwards = [[v.offset for v in run] for run in tree.iterateVerticalitiesNwise(n=3, reverse=True)]
    assert backwards[0] == [5.5, 6.0, 7.0]
    assert backwards[-1] == [0.0, 1.0, 2.0]
    assert [[v.offset for v in run] for run in tree.iterateConsonanceBoundedVerticalities()] == [
        [2.0, 3.0, 4.0],
        [4.0, 5.5, 6.0],
    ]
    run = next(iter(tree.iterateVerticalitiesNwise(n=3)))
    unwrapped = tree.unwrapVerticalities(run)
    assert [part is upper for part in unwrapped] == [True, False]
    melody = unwrapped[upper]
    assert list(melody) == [tree[0], tree[2], tree[4]]
    assert (melody.hasPassingTone, melody.hasNeighborTone, melody.hasNoMotion) == (
        True, False, False,
    )


def test_a_verticality_pairs_each_part_with_its_last_note():
    score, _, _ = _two_part_score()
    tree = score.asTimespans()
    assert tree.findNextPitchedTimespanInSameStreamByClass(tree[0]) is tree[2]
    assert tree.findPreviousPitchedTimespanInSameStreamByClass(tree[-1]) is tree[9]
    assert tree.findNextPitchedTimespanInSameStreamByClass(tree[0], classList=(m.Score,)) is tree[2]
    fourth = tree.getVerticalityAt(4.0)
    expected = [(tree[5], tree[6]), (tree[4], tree[7])]
    assert fourth.getPairedMotion() == expected
    assert fourth.getPairedMotion(includeRests=False, includeOblique=False) == expected
    assert tree.getVerticalityAt(3.0).getPairedMotion(includeOblique=False) == [
        (tree[3], tree[5])
    ]
    assert [repr(q) for q in fourth.getAllVoiceLeadingQuartets()] == [
        "<music21.voiceLeading.VoiceLeadingQuartet v1n1=F3, v1n2=G3, v2n1=E5, v2n2=D5>"
    ]
    quartet = fourth.getAllVoiceLeadingQuartets()[0]
    assert quartet.v1n1 is tree[5].element
    assert fourth.getAllVoiceLeadingQuartets(returnObjects=False, includeNoMotion=True) == [
        ((tree[5], tree[6]), (tree[4], tree[7]))
    ]
    assert tree.getVerticalityAt(2.0).getAllVoiceLeadingQuartets() == []


def test_a_verticality_makes_music21s_chord_or_rest():
    score, _, _ = _two_part_score()
    tree = score.asTimespans()
    made = tree.getVerticalityAt(4.0).makeElement()
    assert repr(made) == "<music21.chord.Chord G3 D5>"
    assert made.duration.quarterLength == 1.5
    assert repr(tree.getVerticalityAt(6.0).makeElement(1.0)) == "<music21.chord.Chord C4>"
    rest = tree.getVerticalityAt(20).makeElement(2.0)
    assert repr(rest) == "<music21.note.Rest half>"
    tied = tree.getVerticalityAt(1.0).makeElement(addTies=True)
    assert tied.notes[0].tie.type == "stop"


def test_timespans_hold_floats_and_a_measures_barline():
    """music21's timespans make every offset a float, a length between
    verticalities goes through `opFrac`, a measure's final barline is a
    timespan of its own, and a class list leaves the measures as long."""
    from fractions import Fraction

    part = m.from_tiny_notation("tinyNotation: 4/4 c4 trip{d8 e f} g4 r4 a2 r2")
    tree = part.asTimespans()
    assert len(tree) == 11
    assert repr(tree[3]) == (
        "<PitchedTimespan (1.0 to 1.3333333333333333) <music21.note.Note D>>"
    )
    assert repr(tree[-1]) == "<ElementTimespan (8.0 to 8.0) <music21.bar.Barline type=final>>"
    notes = part.asTimespans(classList=(m.Note,))
    assert [span.parentEndTime for span in notes][-1] == 8.0
    assert notes.endTime == 6.0
    triplet = notes.getVerticalityAt(1.0)
    assert triplet.timeToNextEvent == Fraction(1, 3)
    assert triplet.nextStartOffset == 1.3333333333333333


def test_as_timespans_unflattened_is_a_tree_of_trees():
    """music21's `asTimespans(flatten=False)` of a score: a tree holding
    a tree for each part, each of the part."""
    score, _, _ = _two_part_score()
    parts = list(score.asTimespans(flatten=False))
    assert [type(each).__name__ for each in parts] == ["TimespanTree"] * 2
    assert [each.source for each in parts] == list(score.parts)


def test_what_as_timespans_leaves_unported_says_so():
    loose = m.Stream([m.Note("C4"), m.Note("D4")])
    assert len(loose.asTimespans(flatten=False)) == 2
    score, _, _ = _two_part_score()
    edited = score.asTimespans()
    edited.removeTimespan(edited[0])
    with pytest.raises(NotImplementedError):
        edited.getVerticalityAt(0.0).getPairedMotion()


def test_make_element_takes_music21s_keywords():
    """`copyPitches=False` keeps the score's own pitches, and
    `addPartIdAsGroup` groups each pitch by the id of its part."""
    score, _, _ = _two_part_score()
    verticality = score.asTimespans().getVerticalityAt(0.0)
    sounding = [span.element.pitch for span in verticality.startTimespans
                if hasattr(span.element, "pitch")]
    kept = verticality.makeElement(1.0, copyPitches=False)
    assert all(any(p is own for own in sounding) for p in kept.pitches)
    grouped = verticality.makeElement(1.0, addPartIdAsGroup=True)
    assert sorted(g for n in grouped.notes for g in n.groups) == ["lower", "upper"]


def test_a_verticality_names_its_class_as_music21_does():
    """Asking a verticality for what it lacks names `Verticality`, as
    music21's AttributeError does."""
    score, _, _ = _two_part_score()
    with pytest.raises(AttributeError, match="^'Verticality' object has no attribute 'endTime'$"):
        score.asTimespans().getVerticalityAt(0.0).endTime


def test_a_humdrum_comment_read_standalone_stays_in_the_score():
    """A `!!` line read without music21 stands in the score as the
    package's `GlobalComment`, as music21's reader puts it there."""
    read = m.from_humdrum("!!first\n**kern\n*M2/4\n=1\n4c\n4d\n==\n*-\n")
    said = [e for e in read if type(e).__name__ == "GlobalComment"]
    assert [(e.comment, e.priority) for e in said] == [("first", -37)]
    assert repr(said[0]) == "<music21.humdrum.spineParser.GlobalComment 'first'>"


def test_a_global_comment_strips_its_bangs():
    """music21's `GlobalComment('!! this is a global comment')`."""
    said = m.GlobalComment("!! this is a global comment")
    assert said.comment == "this is a global comment"
    assert "GlobalComment" in said.classes

    held = m.Stream()
    held.append(said)
    assert [e.comment for e in held.flatten() if type(e).__name__ == "GlobalComment"] == [
        "this is a global comment"
    ]


def test_a_humdrum_tandem_read_standalone_stays_in_the_score():
    """An instruction the reader has no object for stands where it was
    written as a `MiscTandem`, as music21's reader keeps it."""
    read = m.from_humdrum("**kern\n*Xtandy\n*M2/4\n=1\n4c\n*foo\n4d\n==\n*-\n")
    part = read[1]
    at_start = [(e.tandem, e.priority) for e in part if type(e).__name__ == "MiscTandem"]
    assert at_start == [("**kern", 1), ("*Xtandy", 2)]

    measure = [e for e in part if type(e).__name__ == "Measure"][0]
    later = [e for e in measure if type(e).__name__ == "MiscTandem"]
    assert [(e.tandem, measure.elementOffset(e)) for e in later] == [("*foo", 1.0)]
    assert repr(later[0]) == "<music21.humdrum.spineParser.MiscTandem *foo>"


def bar_of(*elements):
    """A part of one 4/4 bar holding `elements`, to be written out."""
    bar = m.Measure()
    bar.append(m.TimeSignature("4/4"))
    bar.append(list(elements))
    part = m.Part()
    part.append(bar)
    return part


def test_a_chords_duration_edited_in_place_is_written():
    chord = m.Chord(["C4", "E4", "G4"])
    chord.duration.type = "half"
    (read,) = m.from_midi(m.to_midi(bar_of(chord, m.Rest(2.0)))).recurse().getElementsByClass(
        "Chord"
    )
    assert read.quarterLength == 2.0


def test_a_chords_volume_edited_in_place_is_played():
    chord = m.Chord(["C4", "E4", "G4"])
    chord.volume.velocity = 100
    given = m.Chord(["C4", "E4", "G4"])
    given.volume = m.Volume(velocity=100)
    for each in (chord, given):
        read = m.from_midi(m.to_midi(bar_of(each, m.Rest(3.0))))
        assert {note.volume.velocity for note in read.recurse().notes[0]} == {100}


def test_a_chords_beams_edited_in_place_are_written():
    first = m.Chord(["C4", "E4"], quarterLength=0.5)
    first.beams.append("start")
    second = m.Chord(["C4", "E4"], quarterLength=0.5)
    second.beams.append("stop")
    written = m.to_musicxml(bar_of(first, second, m.Rest(3.0)))
    assert re.findall(r"<beam number=\"1\">(\w+)</beam>", written) == ["begin", "end"]


def test_a_chords_colour_set_on_its_style_is_written():
    chord = m.Chord(["C4", "E4"])
    chord.style.color = "red"
    written = m.to_musicxml(bar_of(chord, m.Rest(3.0)))
    assert 'color="#FF0000"' in written


def test_a_pitchs_accidental_coloured_in_place_is_written():
    # music21 writes each accidental in the colour said on its style.
    note = m.Note("C#4")
    note.pitch.accidental.style.color = "red"
    chord = m.Chord(["C#4", "E4"])
    chord.pitches[0].accidental.style.color = "blue"
    pitch = m.Pitch("C#4")
    pitch.accidental.style.color = "green"
    given = m.Note(pitch)
    written = m.to_musicxml(bar_of(note, chord, given, m.Rest(1.0)))
    assert re.findall(r"<accidental color=\"(#\w+)\"", written) == [
        "#FF0000",
        "#0000FF",
        "#008000",
    ]


def test_a_pitchs_accidental_coloured_in_place_is_written_once_installed():
    pytest.importorskip("music21.stream")
    # music21's writer works on a deep copy, which keeps the style.
    code = """
import re
import music21_rs as m
m.install_into_music21()
from music21 import note, stream
from music21.musicxml.m21ToXml import GeneralObjectExporter
n = note.Note('C#4')
n.pitch.accidental.style.color = 'red'
written = GeneralObjectExporter(stream.Stream([n])).parse().decode()
print(re.findall(r'<accidental color="(#[0-9A-F]+)"', written))
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["['#FF0000']"]


def test_a_scale_follows_its_tonic_edited_in_place():
    # Each answer read off music21, whose tonic is a plain attribute.
    scale = m.MajorScale("C4")
    held = scale.tonic
    held.name = "D"
    assert scale.tonic is held
    assert scale.name == "D major"
    assert [p.nameWithOctave for p in scale.pitches] == [
        "D4", "E4", "F#4", "G4", "A4", "B4", "C#5", "D5"
    ]
    assert scale.pitchFromDegree(3).nameWithOctave == "F#4"
    assert scale.getScaleDegreeFromPitch("F#") == 3
    assert scale.getDominant().nameWithOctave == "A4"
    assert scale.getRelativeMinor().name == "B minor"
    assert scale == m.MajorScale("D4")

    scale.transpose("P5", inPlace=True)
    assert scale.tonic is held and held.nameWithOctave == "A4"
    assert scale.name == "A major"

    given = m.Pitch("A")
    minor = m.HarmonicMinorScale(given)
    given.name = "E"
    assert minor.name == "E harmonic minor"
    assert [p.name for p in minor.pitches] == ["E", "F#", "G", "A", "B", "C", "D#", "E"]


def test_a_metronome_marks_words_edited_in_place_are_its_text():
    # music21 reads `text` off `_tempoText`.
    mark = m.MetronomeMark("Allegro", 120)
    words = mark._tempoText
    words.text = "Lento"
    assert mark.text == "Lento" and mark._tempoText is words
    written = m.to_musicxml(bar_of(mark, m.Rest(4.0)))
    assert "Lento" in written and "Allegro" not in written


def test_a_metronome_marks_words_edited_in_place_once_installed():
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
m.install_into_music21()
from music21 import tempo
mark = tempo.MetronomeMark('Allegro', 120)
words = mark._tempoText
words.text = 'Lento'
print(mark.text, mark._tempoText is words)
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["Lento", "True"]


def test_a_rests_colour_set_on_its_style_is_written():
    # music21 writes `<note color="#FF0000">` around the rest.
    rest = m.Rest(1.0)
    rest.style.color = "red"
    written = m.to_musicxml(bar_of(rest, m.Rest(3.0)))
    assert re.findall(r"<note( color=\"#\w+\")?>\s*<rest", written) == [
        ' color="#FF0000"',
        "",
    ]
    (read,) = list(m.from_musicxml(written).recurse().getElementsByClass("Rest"))[:1]
    assert read.style.color == "#FF0000"


def test_a_rests_tie_reaches_the_value_and_back():
    # RomanText holds a rest over the barline with a tie, as music21 does.
    read = m.from_roman_text("Time Signature: 4/4\nm1 C: I b3 NC\nm2 b3 V\n")
    rests = list(read.recurse().getElementsByClass("Rest"))
    assert [rest.tie.type for rest in rests] == ["start", "stop"]

    first, second = m.Rest(2.0), m.Rest(2.0)
    first.tie = m.Tie("start")
    second.tie = m.Tie("start")
    second.tie.type = "stop"
    written = m.to_musicxml(bar_of(first, second))
    assert re.findall(r"<tie type=\"(\w+)\" />", written) == ["start", "stop"]


def test_an_ornaments_accidental_edited_in_place_is_written():
    # As music21 writes them, making notation: a hidden accidental is not.
    def marks(edit):
        trill = m.Trill()
        trill.accidental = m.Accidental("sharp")
        edit(trill.accidental)
        note = m.Note("C4", quarterLength=4.0)
        note.expressions.append(trill)
        written = m.to_musicxml(bar_of(note), make_notation=True)
        return re.findall(r"<accidental-mark[^>]*>(\S+)</accidental-mark>", written)

    assert marks(lambda accidental: None) == ["sharp"]
    assert marks(lambda accidental: setattr(accidental, "displayStatus", False)) == []
    assert marks(lambda accidental: accidental.set("flat")) == ["flat"]


def test_a_chords_fixed_inversion_survives_a_copy():
    chord = m.Chord(["C4", "E4", "G4"])
    chord.inversion(1, transposeOnSet=False)
    chord.editorial.comment = "read in first inversion"
    chord.storedInstrument = m.Piano()
    copied = copy.deepcopy(chord)
    assert copied.inversion() == 1 and copied.inversionName() == 6
    assert copied._overrides == {"inversion": 1}
    assert copied._overrides is not chord._overrides
    assert copied.editorial.comment == "read in first inversion"
    assert copied.storedInstrument.instrumentName == "Piano"
    assert copied.storedInstrument is not chord.storedInstrument

    chord.setInversion(None, inPlace=True)
    assert chord.inversion() == 0 and copy.deepcopy(chord).inversion() == 0


def test_a_notes_instrument_and_editorial_survive_a_copy():
    note = m.Note("C4")
    note.editorial.comment = "a passing tone"
    note.storedInstrument = m.Violin()
    copied = copy.deepcopy(note)
    assert copied.editorial.comment == "a passing tone"
    assert copied.storedInstrument.instrumentName == "Violin"
    assert copied.storedInstrument is not note.storedInstrument


def test_a_chords_edits_in_place_survive_a_pickle():
    chord = m.Chord(["C4", "E4", "G4"])
    chord.volume.velocity = 100
    chord.notes[0].pitch.name = "D"
    chord.notes[1].volume.velocity = 40
    thawed = pickle.loads(pickle.dumps(chord))
    assert thawed.volume.velocity == 100
    assert [p.nameWithOctave for p in thawed.pitches] == ["D4", "E4", "G4"]
    assert thawed.notes[1].volume.velocity == 40


def test_a_meter_rewritten_forgets_how_it_was_drawn_but_load_does_not():
    """music21's `numerator`, `denominator`, `ratioString` and `resetValues`
    all reset the meter, clearing its symbol, its note-value denominator and
    any bar length written over it; `load` alone keeps all three."""
    for rewrite in (
        lambda ts: setattr(ts, "numerator", 3),
        lambda ts: setattr(ts, "denominator", 8),
        lambda ts: setattr(ts, "ratioString", "3/4"),
        lambda ts: ts.resetValues("3/4"),
    ):
        ts = m.TimeSignature("4/4")
        ts.symbol = "common"
        ts.symbolizeDenominator = True
        ts.barDuration = m.Duration(3.0)
        rewrite(ts)
        assert (ts.symbol, ts.symbolizeDenominator) == ("", False)
        assert ts.barDuration.quarterLength == ts.numerator * 4 / ts.denominator

    ts = m.TimeSignature("cut")
    ts.symbolizeDenominator = True
    ts.barDuration = m.Duration(3.0)
    ts.load("4/4")
    assert (ts.ratioString, ts.symbol, ts.symbolizeDenominator) == ("4/4", "cut", True)
    assert ts.barDuration.quarterLength == 3.0


def test_a_pitch_moved_keeps_how_its_accidental_is_shown():
    """music21's `octave`, `step` and `microtone` setters leave the
    accidental object alone, so what was said of its display stands."""
    for move in (
        lambda p: setattr(p, "octave", 4),
        lambda p: setattr(p, "step", "A"),
        lambda p: setattr(p, "microtone", 20),
    ):
        n = m.Note("E-5")
        n.pitch.accidental.displayStatus = False
        n.pitch.accidental.displayType = "always"
        move(n.pitch)
        assert n.pitch.accidental.displayStatus is False
        assert n.pitch.accidental.displayType == "always"


def test_a_chord_added_to_sorts_by_staff_position():
    """music21's `add` sorts by `diatonicNoteNum` before `ps`, so of two
    enharmonic notes the lower letter comes first and F#3 sorts below G--3."""
    c = m.Chord(["B--3", "D4"])
    c.add("A3")
    assert [p.nameWithOctave for p in c.pitches] == ["A3", "B--3", "D4"]
    c = m.Chord(["G--3"])
    c.add("F#3")
    assert [p.nameWithOctave for p in c.pitches] == ["F#3", "G--3"]


def test_a_stream_sorts_by_the_priority_its_elements_carry():
    """music21 sorts what stands at one offset by each element's own
    `priority` before its `classSortOrder`."""
    first, second = m.GlobalComment("first"), m.GlobalComment("second")
    second.priority = -1
    s = m.Stream()
    s.insert(0, first)
    s.insert(0, second)
    assert [c.comment for c in s] == ["second", "first"]

    note = pytest.importorskip("music21.note")
    stream = pytest.importorskip("music21.stream")
    orders = []
    for made in (m.Stream(), stream.Stream()):
        notes = [note.Note(name) for name in "CDE"]
        notes[1].priority = -1
        notes[2].priority = 1
        for n in notes:
            made.insert(0, n)
        orders.append([n.name for n in made])
    assert orders[0] == orders[1] == ["D", "C", "E"]


def test_a_priority_changed_after_insertion_resorts_the_stream():
    """music21 hears of a `priority` set on an element it holds, and lists
    what stands at that offset again by it."""
    first, second = m.GlobalComment("first"), m.GlobalComment("second")
    s = m.Stream()
    s.insert(0, first)
    s.insert(0, second)
    assert [c.comment for c in s] == ["first", "second"]
    second.priority = -1
    assert [c.comment for c in s] == ["second", "first"]
    assert s.index(second) == 0


def test_an_installed_priority_changed_after_insertion_resorts_the_stream():
    """Once installed, an element's `priority` is music21's own, which tells
    its sites; the package's stream hears of it too."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
m.install_into_music21()
from music21 import note, stream
for made in (m.Stream(), stream.Stream()):
    notes = [note.Note(name) for name in 'CDE']
    for n in notes:
        made.insert(0, n)
    names = [n.name for n in made]
    notes[2].priority = -1
    print(names, [n.name for n in made])
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        "['C', 'D', 'E'] ['E', 'C', 'D']",
        "['C', 'D', 'E'] ['E', 'C', 'D']",
    ]


def test_a_stream_refuses_an_object_it_already_holds():
    """music21 puts one object in a stream once: a second `insert`,
    `append` or one given twice to the constructor is refused."""
    n = m.Note("C4")
    s = m.Stream()
    s.insert(0, n)
    message = (
        f"the object ({n!r}, id()={id(n)} is already found in this "
        f"Stream ({s!r}, id()={id(s)})"
    )
    for again in (
        lambda: s.insert(1, n),
        lambda: s.append(n),
        lambda: s.append([n]),
        lambda: s.insertAndShift(2, n),
    ):
        with pytest.raises(m.StreamException) as refused:
            again()
        assert str(refused.value) == message
    assert len(s) == 1
    with pytest.raises(m.StreamException, match="already found"):
        m.Stream([n, n])

    note = pytest.importorskip("music21.note")
    stream = pytest.importorskip("music21.stream")
    theirs = note.Note("C4")
    s = stream.Stream()
    s.insert(0, theirs)
    with pytest.raises(stream.StreamException, match="already found in this Stream"):
        s.append(theirs)


def test_a_replacement_stands_after_what_else_is_at_its_offset():
    """music21's `replace` puts the replacement in as newly inserted, so it
    is listed after what else stands at its offset."""
    orders = []
    makers = [(m.Stream, m.Note)]
    try:
        from music21 import note, stream

        makers.append((stream.Stream, note.Note))
    except ImportError:
        pass
    for made, note_class in makers:
        a, b, c = (note_class(name) for name in "CDE")
        s = made()
        s.insert(0, a)
        s.insert(0, b)
        s.replace(a, c)
        orders.append([n.name for n in s])
    assert orders[0] == ["D", "E"]
    assert all(order == orders[0] for order in orders)


def test_a_stream_hears_every_change_to_a_held_length():
    """A stream keeps its end between appends, so every way of changing
    the length of something it holds has to reach it."""
    s = m.Stream()
    n, r, c = m.Note("C4"), m.Rest(), m.Chord("C4 E4 G4")
    s.append([n, r, c])
    assert s.highestTime == 3.0
    n.quarterLength = 4
    assert s.highestTime == 4.0
    n.duration.quarterLength = 5
    assert s.highestTime == 5.0
    n.duration = m.Duration(6.0)
    assert s.highestTime == 6.0
    n.duration.type = "quarter"
    assert s.highestTime == 3.0
    r.duration.type = "whole"
    assert s.highestTime == 5.0
    r.duration.dots = 1
    assert s.highestTime == 7.0
    c.quarterLength = 8
    assert s.highestTime == 10.0
    c.duration.appendTuplet(m.Tuplet(3, 2))
    assert s.highestTime == pytest.approx(2 + 16 / 3)
    shared = c.notes[0]
    held = m.Stream()
    held.append(shared)
    c.duration.quarterLength = 2
    assert held.highestTime == 2.0
    assert s.highestTime == 7.0
    later = m.Note("D4")
    s.append(later)
    assert s.elementOffset(later) == 7.0
    later.quarterLength = 0.5
    s.append(m.Note("E4"))
    assert s.highestTime == 8.5


def test_a_chord_sorted_in_place_moves_its_note_objects_with_it():
    """The note objects a chord has handed out are reordered as its pitches
    are, so each still carries the pitch at its place."""
    c = m.Chord(["G4", "C", "E-4", "D#4", "B#3", "C4"])
    held = list(c.notes)
    c.sortDiatonicAscending(inPlace=True)
    names = ["B#3", "C", "C4", "D#4", "E-4", "G4"]
    assert [p.nameWithOctave for p in c.pitches] == names
    assert [n.pitch.nameWithOctave for n in c.notes] == names
    assert [held.index(n) for n in c.notes] == [4, 1, 5, 3, 2, 0]


def test_a_pitch_a_chord_and_a_note_share_reaches_both():
    """A note built on a pitch a chord handed out keeps that object, as
    music21's does, so an edit through it reaches the note and the chord,
    whether or not the note has handed it out since."""
    for ask in (False, True):
        c = m.Chord("C4 E4")
        p = c.pitches[0]
        n = m.Note(p)
        if ask:
            assert n.pitch is p
        p.octave = 5
        assert n.nameWithOctave == "C5"
        assert [x.nameWithOctave for x in c.pitches] == ["C5", "E4"]


def test_a_pickled_tuplet_keeps_its_written_value():
    """A dotted half in a triplet sounds a half; pickled and read back it is
    still written as the dotted half, as music21's is."""
    n = m.Note("F4", quarterLength=3.0)
    n.duration.appendTuplet(m.Tuplet(3, 2))
    for kept in (pickle.loads(pickle.dumps(n)), pickle.loads(pickle.dumps(n.duration))):
        written = kept.duration if isinstance(kept, m.Note) else kept
        assert (written.type, written.dots, written.quarterLength) == ("half", 1, 2.0)


def test_a_stored_instrument_edited_in_place_is_read():
    # music21 answers ['Piccolo'] for both, on a note and on a chord.
    for element in (m.Note("C4", quarterLength=1.0), m.Chord(["C4", "E4"], quarterLength=1.0)):
        element.storedInstrument = m.Flute()
        element.storedInstrument.instrumentName = "Piccolo"
        part = m.Part()
        part.insert(0.0, element)
        unbundled = m.unbundleInstruments(part)
        assert [e.instrumentName for e in unbundled if "Instrument" in e.classes] == [
            "Piccolo"
        ]
        parted = m.partitionByInstrument(unbundled)
        assert [p.getInstrument().instrumentName for p in parted.parts] == ["Piccolo"]


def test_a_figured_bass_scale_reads_its_scale_as_it_stands():
    # music21 reads realizerScale afresh on every call: D F# B both ways.
    assigned = m.FiguredBassScale("C", "major")
    assigned.realizerScale = m.MajorScale("D")
    assert assigned.getPitchNames("D3", "6") == ["D", "F#", "B"]
    edited = m.FiguredBassScale("C", "major")
    edited.realizerScale.tonic.name = "D"
    assert edited.getPitchNames("D3", "6") == ["D", "F#", "B"]
    # A bass the scale lacks is spelled by keySig: B-flat in F, so B D G.
    for spell in (
        lambda fbs: setattr(fbs, "keySig", m.KeySignature(-1)),
        lambda fbs: setattr(fbs.keySig, "sharps", -1),
    ):
        spelled = m.FiguredBassScale("C", "major")
        spelled.realizerScale = m.MajorScale("F")
        spell(spelled)
        assert spelled.getPitchNames("B3", "6") == ["B", "D", "G"]


def test_a_voice_leading_quartets_key_edited_in_place_is_read():
    # music21 reads the tonic the key has now: False for both.
    closing = m.VoiceLeadingQuartet("D4", "C4", "B3", "C4", m.Key("C"))
    assert closing.clausulaVera()
    closing.key.tonic.name = "D"
    assert not closing.clausulaVera()
    opening = m.VoiceLeadingQuartet("G4", "C5", "C4", "C4", m.Key("C"))
    assert opening.modalOpening()
    opening.key.tonic.name = "A"
    assert not opening.modalOpening()


def test_an_inversion_fixed_through_overrides_is_named():
    # music21 answers 64 and 'Second Inversion', and refuses 300 by name.
    chord = m.Chord("C4 E4 G4")
    chord.inversion()
    chord._overrides["inversion"] = 2
    assert (chord.inversionName(), chord.inversionText()) == (64, "Second Inversion")
    chord._overrides["inversion"] = 300
    with pytest.raises(m.ChordException, match="Not a normal inversion for a triad: 300"):
        chord.inversionName()


def test_meter_nodes_answer_music21s_shared_members():
    # MeterNode is music21's base of both spans; each facade carries its members.
    core = pytest.importorskip("music21.meter.core")
    for ours, theirs in (
        (m.MeterTerminal("3/8"), core.MeterTerminal("3/8")),
        (m.MeterSequence("3/8+2/8"), core.MeterSequence("3/8+2/8")),
    ):
        assert (ours.numerator, ours.denominator) == (theirs.numerator, theirs.denominator)
        assert ours.weight == theirs.weight
        assert ours.duration.quarterLength == theirs.duration.quarterLength
        assert ours.ratioEqual(m.MeterTerminal("5/8")) == theirs.ratioEqual(core.MeterTerminal("5/8"))
        assert str(ours.subdivideByCount(3)) == str(theirs.subdivideByCount(3))
        split = [1, ours.numerator - 1]
        assert str(ours.subdivideByList(split)) == str(theirs.subdivideByList(split))


def test_a_glissandos_slide_type_is_read_and_refused_as_music21s():
    gliss = m.Glissando(m.Note("C4"), m.Note("C5"))
    assert gliss.slideType == "chromatic"
    gliss.slideType = "Diatonic"
    assert gliss.slideType == "diatonic"
    with pytest.raises(m.SpannerException, match="not a valid value: purple"):
        gliss.slideType = "purple"
    with pytest.raises(AttributeError):
        m.Slur().slideType


def test_a_glissandos_slide_type_matches_music21s():
    spanner = pytest.importorskip("music21.spanner")
    ours, theirs = m.Glissando(), spanner.Glissando()
    for kind in ("continuous", "WHITE", "black"):
        ours.slideType = kind
        theirs.slideType = kind
        assert ours.slideType == theirs.slideType



def _played(notes):
    return [(n.nameWithOctave, float(n.quarterLength)) for n in notes]


def test_realize_ornaments_plays_each_ornament_in_turn():
    plain = m.Note("D5")
    assert m.realizeOrnaments(plain) == [plain]
    mordent = m.Note("D5")
    mordent.expressions.append(m.WholeStepMordent())
    assert _played(m.realizeOrnaments(mordent)) == [
        ("D5", 0.125), ("C5", 0.125), ("D5", 0.75)
    ]


def test_realize_ornaments_matches_music21s():
    expressions = pytest.importorskip("music21.expressions")
    note = pytest.importorskip("music21.note")
    for kinds in (("WholeStepMordent",), ("Turn",), ("Trill",), ("InvertedTurn", "Trill")):
        ours, theirs = m.Note("E4"), note.Note("E4")
        ours.quarterLength = theirs.quarterLength = 2
        for kind in kinds:
            ours.expressions.append(getattr(m, kind)())
            theirs.expressions.append(getattr(expressions, kind)())
        assert _played(m.realizeOrnaments(ours)) == _played(expressions.realizeOrnaments(theirs))


def test_make_ornamental_accidentals_matches_music21s():
    expressions = pytest.importorskip("music21.expressions")
    makeNotation = pytest.importorskip("music21.stream.makeNotation")
    note = pytest.importorskip("music21.note")
    pitch = pytest.importorskip("music21.pitch")
    ours, theirs = m.Note("E4"), note.Note("E4")
    ours.expressions.append(m.Trill())
    theirs.expressions.append(expressions.Trill())
    our_past, their_past = [m.Pitch("F#4")], [pitch.Pitch("F#4")]
    m.makeOrnamentalAccidentals(ours, pitchPast=our_past)
    makeNotation.makeOrnamentalAccidentals(theirs, pitchPast=their_past)
    shown = lambda n: [
        (p.nameWithOctave, p.accidental is not None and p.accidental.displayStatus)
        for p in n.expressions[0].ornamentalPitches
    ]
    assert shown(ours) == shown(theirs) == [("F4", True)]
    assert [p.nameWithOctave for p in our_past] == [p.nameWithOctave for p in their_past]


def _busy(make_note, names, length=0.25):
    notes = [make_note(name) for name in names]
    for n in notes:
        n.quarterLength = length
    return notes


def _ornament(found):
    if found is False:
        return False
    pitches = [p.nameWithOctave for p in getattr(found, "ornamentalPitches", ())]
    return (type(found).__name__, float(found.quarterLength),
            getattr(found, "nachschlag", False), pitches)


ORNAMENT_CASES = (
    (["G4", "A4", "G4", "A4"], None),
    (["A4", "G4", "A4", "G4"], None),
    (["G4", "A-4", "G4", "A-4"], None),
    (["G4", "A4", "G4", "A4"], "A4"),
    (["G4", "C5", "G4", "C5"], None),
    (["G4", "A4", "G4", "A4", "G4", "F4", "G4"], None),
    (["B4", "A4", "G4", "A4"], None),
    (["G4", "A4", "B4", "A4"], "A4"),
    (["G4", "A4"], None),
)


def test_ornament_recognizers_recognize_as_music21s():
    recognizer = pytest.importorskip("music21.alpha.analysis.ornamentRecognizer")
    note = pytest.importorskip("music21.note")
    duration = pytest.importorskip("music21.duration")
    for busy_names, simple_name in ORNAMENT_CASES:
        ours = _busy(m.Note, busy_names)
        theirs = _busy(note.Note, busy_names)
        our_simple = [m.Note(simple_name)] if simple_name else None
        their_simple = [note.Note(simple_name)] if simple_name else None
        for kind, keywords in (
            ("TrillRecognizer", {}),
            ("TrillRecognizer", {"checkNachschlag": True}),
            ("TurnRecognizer", {}),
        ):
            mine = getattr(m, kind)(**keywords)
            music21s = getattr(recognizer, kind)(**keywords)
            assert _ornament(mine.recognize(ours, our_simple)) == _ornament(
                music21s.recognize(theirs, their_simple)
            ), (kind, keywords, busy_names, simple_name)
        base, music21_base = m.OrnamentRecognizer(), recognizer.OrnamentRecognizer()
        assert base.calculateOrnamentNoteQl(ours, our_simple) == (
            music21_base.calculateOrnamentNoteQl(theirs, their_simple)
        )
        assert base.calculateOrnamentTotalQl(ours, our_simple) == (
            music21_base.calculateOrnamentTotalQl(theirs, their_simple)
        )
    turns, music21_turns = m.TurnRecognizer(), recognizer.TurnRecognizer()
    for name in ("M2", "m-2", "A2", "M3", "P1"):
        assert turns.isAcceptableInterval(m.Interval(name)) == (
            music21_turns.isAcceptableInterval(recognizer.interval.Interval(name))
        )
    assert m.calculateTrillNoteDuration(3, m.Duration(1.0)) == (
        recognizer.calculateTrillNoteDuration(3, duration.Duration(1.0))
    )


def test_a_turn_recognizer_reads_its_intervals_as_they_stand():
    turns = m.TurnRecognizer()
    assert turns.isAcceptableInterval(m.Interval("M2"))
    turns.acceptableIntervals = [m.Interval("M3")]
    assert not turns.isAcceptableInterval(m.Interval("M2"))
    assert turns.isAcceptableInterval(m.Interval("M3"))
    assert m.TrillRecognizer().recognize([m.Note("C4")]) is False


SCALE_RUN_LINES = (
    "4/4 a4 b c'# d' e' f'#",
    "4/4 f'#4 e' d' c'# b a g# f#",
    "4/4 c4 d e f g a b c' d' r e' f' e d c",
    "4/4 a4 b c'# a b c'# d' e' f'# g'# a'",
)


def test_find_consecutive_scale_matches_music21s():
    search = pytest.importorskip("music21.alpha.analysis.search")
    converter = pytest.importorskip("music21.converter")
    scale = pytest.importorskip("music21.scale")
    for line in SCALE_RUN_LINES:
        theirs = converter.parse("tinyNotation: " + line).flatten()
        for keywords in ({}, {"degreesRequired": 3}, {"comparisonAttribute": "pitchClass"}):
            for tonic in ("A4", "C4"):
                music21_runs = search.findConsecutiveScale(
                    theirs, scale.MajorScale(tonic), **keywords
                )
                our_runs = m.findConsecutiveScale(theirs, m.MajorScale(tonic), **keywords)
                assert [
                    (run["direction"], [(o, n.nameWithOctave) for o, n in _offsets(run["stream"])])
                    for run in our_runs
                ] == [
                    (run["direction"], [(o, n.nameWithOctave) for o, n in _offsets(run["stream"])])
                    for run in music21_runs
                ], (line, keywords, tonic)
    with pytest.raises(m.SearchModuleException, match="scale must be a concrete scale class"):
        m.findConsecutiveScale(theirs, "A major")


def _offsets(stream):
    return [(float(stream.elementOffset(n)), n) for n in stream.notes]


def test_find_consecutive_scale_hands_back_the_callers_notes():
    line = m.Stream()
    for name in ("A4", "B4", "C#5", "D5", "E5", "G4"):
        line.append(m.Note(name))
    runs = m.findConsecutiveScale(line, m.MajorScale("A4"))
    assert len(runs) == 1
    found = list(runs[0]["stream"].notes)
    assert found[0] is line.notes[0]
    assert [n.nameWithOctave for n in found] == ["A4", "B4", "C#5", "D5", "E5"]


def test_transcribe_note_grouping_matches_music21s():
    note_grouping = pytest.importorskip("music21.braille.noteGrouping")
    segment = pytest.importorskip("music21.braille.segment")
    note = pytest.importorskip("music21.note")
    for show in (True, False):
        ours = m.BrailleElementGrouping()
        for name in ("C4", "D4", "E5"):
            ours.append(m.Note(name))
        theirs = segment.BrailleElementGrouping(
            [note.Note(name) for name in ("C4", "D4", "E5")]
        )
        assert m.transcribeNoteGrouping(ours, showLeadingOctave=show) == (
            note_grouping.transcribeNoteGrouping(theirs, showLeadingOctave=show)
        )


def _run_without_music21(code, cwd, **environment):
    """Runs `code` in an interpreter that can import this package and not
    music21: no site-packages, and only the directory the package is in on
    its path."""
    package_root = pathlib.Path(m.__file__).resolve().parents[1]
    if (package_root / "music21").exists():
        pytest.skip("music21 is installed beside this package")
    # UTF-8 both ways, braille and all, whatever the console's encoding.
    env = dict(os.environ, PYTHONPATH=str(package_root), PYTHONIOENCODING="utf-8", **environment)
    return subprocess.run(
        [sys.executable, "-S", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=cwd,
        env=env,
    )


def test_provide_music21_answers_import_music21(tmp_path):
    code = """
import music21_rs
music21_rs.provide_music21()
import music21
print(music21.pitch.Pitch('C#4'))
from music21 import note, chord, stream
from music21.chord import Chord, ChordException
s = stream.Stream([note.Note('C'), chord.Chord('E4 G4')])
print(len(s), s.highestOffset, Chord('C4 E4 G4').commonName)
print(issubclass(ChordException, music21.exceptions21.Music21Exception))
print(music21.__version__ == music21_rs.__version__, music21.__music21_rs__)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "C#4",
        "2 1.0 major triad",
        "True",
        "True True",
    ]


def test_provided_abc_format_reads_tokens_and_handlers_as_music21(tmp_path):
    code = """
import copy
import music21_rs
music21_rs.provide_music21()
from music21 import abcFormat, key
from music21.abcFormat import translate
from music21.musedata import translate as museTranslate
ah = abcFormat.ABCHandler()
ah.process('X:1\\nM:6/8\\nL:1/8\\nK:G\\n(B3 A3) | G6 | B3 A3 | G6 ||')
print(len(ah), ah.tokens[5], ah.tokens[5].pitchName, ah.tokens[5].applicableSpanners)
bars = abcFormat.mergeLeadingMetaData(ah.splitByMeasure())
print(len(bars), bars[-1].rightBarToken)
an = abcFormat.ABCNote('B')
an.activeKeySignature = key.KeySignature(-3)
print(an.getPitchName('B'), copy.deepcopy(an) == an)
s = translate.abcToStreamScore(ah)
print(s.metadata.number, len(s.parts[0].getElementsByClass('Measure')))
print(museTranslate._musedataBeamToBeams(']/'))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "16 <music21.abcFormat.ABCNote 'B3'> B4 [<music21.spanner.Slur>]",
        "4 <music21.abcFormat.ABCBar '||'>",
        "('B-4', False) True",
        "1 4",
        "<music21.beam.Beams <music21.beam.Beam 1/stop>/<music21.beam.Beam 2/partial/right>>",
    ]


def test_provided_abc_part_leaves_an_open_ending_in_the_bundle(tmp_path):
    # music21's `abcToStreamPart` keeps an ending never closed in the
    # spanner bundle it is handed, for the part after.
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import abcFormat, spanner
from music21.abcFormat import translate
ah = abcFormat.ABCHandler()
ah.process('M:2/4\\nL:1/4\\nK:C\\nc d | e f |[1 g a | b c |')
bundle = spanner.SpannerBundle()
part = translate.abcToStreamPart(ah, spannerBundle=bundle)
print([(rb.number, rb.completeStatus, [m.number for m in rb.getSpannedElements()])
       for rb in bundle])
print(len(part[spanner.RepeatBracket]))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["[('1', False, [3])]", "0"]


def test_provided_rebar_keeps_the_notes_a_spanner_holds(tmp_path):
    # music21's `reBar` cuts measures in place: notes not cut stay the
    # objects the part's spanners hold.
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import stream, note, meter, spanner
from music21.abcFormat import translate
p = stream.Part()
m = stream.Measure(number=1)
m.append(meter.TimeSignature('2/4'))
notes = [note.Note(n) for n in 'C D E F'.split()]
for n in notes:
    m.append(n)
p.append(m)
p.insert(0, spanner.Slur(notes[0], notes[3]))
translate.reBar(p, inPlace=True)
slur = p[spanner.Slur].first()
held = list(p.recurse().notes)
print(len(p.getElementsByClass(stream.Measure)), [n.name for n in held],
      any(n is slur.getFirst() for n in held), any(n is slur.getLast() for n in held))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "2 ['C', 'D', 'E', 'F'] True True"


def test_provide_music21_is_switched_on_by_the_environment(tmp_path):
    code = "import music21_rs, music21; print(music21.note.Note('D'))"
    done = _run_without_music21(code, tmp_path, MUSIC21_RS_PROVIDE_MUSIC21="1")
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "<music21.note.Note D>"

    # And nothing answers for music21 unless asked.
    done = _run_without_music21(code, tmp_path)
    assert "ModuleNotFoundError: No module named 'music21'" in done.stderr


def test_provided_music21_refuses_what_it_does_not_have(tmp_path):
    code = """
import music21_rs
music21_rs.provide_music21()
import music21
for statement in ('import music21.ipython21', 'from music21.test import testRunner'):
    try:
        exec(statement)
    except ModuleNotFoundError as error:
        print(str(error).split(';')[0])
print(hasattr(music21, 'ipython21'), 'chord' in music21.__dir__())
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "music21-rs does not provide music21.ipython21",
        "music21-rs does not provide music21.test.testRunner",
        "False True",
    ]


def test_provided_music21_has_the_modules_its_suite_imports(tmp_path):
    """Each module music21's own modules import by name is there, and
    each refuses what needs hardware or a program at call time."""
    code = """
import pathlib, tempfile
import music21_rs
music21_rs.provide_music21()
from music21.metadata.primitives import Imprint
from music21.converter import museScore
from music21.audioSearch import recording, transcriber
from music21.corpus import virtual
from music21.scale.scala import scl
from music21.stream.iterator import RecursiveIterator, StreamIterator
from music21 import common, stream, note
print(Imprint(publisher='x').keywords)
# Bare program names are what MuseScore is called off macOS and Windows.
common.getPlatform = lambda: 'nix'
with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    for name in ('mscore', 'mscore3'):
        (root / name).touch()
    print(museScore.findMuseScore([root]).name)
    (root / 'a-01.png').touch()
    (root / 'a-07.png').touch()
    first = museScore.findNumberedPNGPath(root / 'a.png')
    print(first.name, museScore.findLastPNGPath(first).name, museScore.findPNGRange(first))
try:
    recording.samplesFromRecording(seconds=1)
except ModuleNotFoundError as error:
    print(error.name)
print(virtual.BachBWV1007Prelude().getUrlByExt('.krn')[0].endswith('f=kern'))
print(isinstance(scl.__path__, list))
s = stream.Stream([note.Note('C'), note.Note('D')])
walked = s.recurse()
print(type(walked).__name__, isinstance(walked, StreamIterator))
print(len(RecursiveIterator(s)))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "{'publisher': 'x'}",
        "mscore3",
        "a-01.png a-07.png (7, 2)",
        "pyaudio",
        "True",
        "True",
        "RecursiveIterator True",
        "2",
    ]


def test_a_class_on_proto_m21_object_and_dict_can_be_made():
    """music21's `editorial.Editorial` is a `ProtoM21Object` and a `dict`;
    Python refuses that where the first keeps values in a layout."""

    class Editorial(m.ProtoM21Object, dict):
        pass

    made = Editorial()
    made["ficta"] = None
    assert made == {"ficta": None} and isinstance(made, m.ProtoM21Object)


def test_a_fret_board_is_a_second_base_and_copies_and_pickles():
    import copy
    import pickle

    chord = m.ChordWithFretBoard("DM", numStrings=6, fretNotes=[m.FretNote(1, 2, 2)])
    assert isinstance(chord, m.FretBoard) and isinstance(chord, m.ChordSymbol)
    assert chord.numStrings == 6 and chord.fretNotes[0].fret == 2
    board = m.GuitarFretBoard(fretNotes=[m.FretNote(3, 2, 1)])
    # A pickle comes back as what it is, not necessarily the very class:
    # where music21 is there, as the class music21's streams hold.
    for copied in (copy.deepcopy(board), pickle.loads(pickle.dumps(board))):
        assert isinstance(copied, m.GuitarFretBoard)
        assert repr(copied) == "<music21.tablature.GuitarFretBoard 6 strings, 1 notes, 4 frets>"
    copied.displayFrets = 5
    assert board.displayFrets == 4


def test_provided_corpus_and_audio_search_carry_music21s_module_names(tmp_path):
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import audioSearch, corpus
print(audioSearch.audioChunkLength, audioSearch.recordSampleRate)
print(corpus.noCorpus() is corpus.corpora.CoreCorpus().noCorpus)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["1024 44100", "True"]


def test_a_provided_module_names_a_missing_attribute_as_python_does(tmp_path):
    """The message quotes the module and the name as Python's own does,
    which is what music21's suite reads a blocker out of."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import bar
try:
    bar.noSuchName
except AttributeError as error:
    print(str(error).split(':')[0])
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "module 'music21.bar' has no attribute 'noSuchName'"


def test_provided_music21_parses_with_the_packages_converter(tmp_path):
    corpus = pathlib.Path(__file__).resolve().parents[2] / "music21" / "music21" / "corpus"
    if not corpus.is_dir():
        pytest.skip("music21's submodule is not checked out")
    code = f"""
import music21_rs
music21_rs.provide_music21()
import music21
from music21 import corpus, exceptions21
score = music21.converter.parse({str(corpus / 'bach' / 'bwv66.6.mxl')!r})
print(type(score).__name__, len(score.parts), len(score.flatten().notes))
print(corpus.parse('bach/bwv66.6').metadata.corpusFilePath)
try:
    music21.converter.parseFile('/no/such/file.xml')
except exceptions21.Music21Exception as error:
    print(type(error).__module__, type(error).__name__)
print(issubclass(corpus.CorpusException, exceptions21.Music21Exception))
"""
    done = _run_without_music21(code, tmp_path, MUSIC21_RS_CORPUS=str(corpus))
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "Score 4 165",
        "bach/bwv66.6.mxl",
        "music21.converter ConverterFileException",
        "True",
    ]


def test_provided_music21_runs_the_packages_own_lookups(tmp_path):
    """The package asks music21's modules for what music21 keeps in them,
    such as `roman`'s cache of keys; a provided module is not music21's,
    and has to be passed over as if music21 were not there."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import key, roman
print(roman.RomanNumeral('V7', key.Key('G')).pitches)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == (
        "(<music21.pitch.Pitch D5>, <music21.pitch.Pitch F#5>, "
        "<music21.pitch.Pitch A5>, <music21.pitch.Pitch C6>)"
    )


def test_provide_music21_refuses_where_music21_is_installed():
    pytest.importorskip("music21.stream")
    code = """
import music21_rs
try:
    music21_rs.provide_music21()
except ImportError as error:
    print(str(error).split(',')[0])
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.startswith("music21 is installed")


def test_provided_music21_places_functions_where_music21_has_them(tmp_path):
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import chord, duration, instrument, meter, metadata, roman, search, stream
print(duration.quarterLengthToClosestType(0.75))
print(roman.romanNumeralFromChord(chord.Chord('G3 B3 D4'), 'C').figure)
print(chord.fromForteClass('3-11').commonName)
print(meter.bestTimeSignature is meter.base.bestTimeSignature)
print(search.noteNameSearch is search.base.noteNameSearch)
print(callable(instrument.partitionByInstrument), metadata.Contributor.__name__)
print(stream.StreamException is music21_rs.StreamException)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "('eighth', False)",
        "V",
        "minor triad",
        "True",
        "True",
        "True Contributor",
        "True",
    ]


def test_every_exported_name_has_a_music21_home_or_none(tmp_path):
    """A name the package exports is placed in a module of music21's, or
    listed as one music21 has nowhere: a new function with neither means
    `cargo run -p xtask --features python -- homes` has to be run again."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21_rs import _homes, _provide
placed = {name for names in _provide._contents().values() for name in names}
exported = {*_provide._EXPORTED, *music21_rs.__exception_names__}
print(sorted(exported - placed - set(_homes.NO_HOME)))
print(sorted(placed & set(_homes.NO_HOME)))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["[]", "[]"]


def test_pth_file_provides_music21_without_importing_the_package(tmp_path):
    """The `.pth` file the wheel puts in site-packages, read as Python
    reads one at start-up: it answers `import music21` only when the
    environment asks."""
    pth = pathlib.Path(__file__).parents[1] / "music21_rs_provide.pth"
    site_packages = tmp_path / "site-packages"
    site_packages.mkdir()
    (site_packages / pth.name).write_text(pth.read_text())
    code = f"""
import site, sys
site.addsitedir({str(site_packages)!r})
print('music21_rs' in sys.modules)
import music21
print(music21.note.Note('E'))
"""
    done = _run_without_music21(code, tmp_path, MUSIC21_RS_PROVIDE_MUSIC21="1")
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["True", "<music21.note.Note E>"]

    done = _run_without_music21(code, tmp_path)
    assert done.stdout.splitlines()[0] == "False"
    assert "No module named 'music21'" in done.stderr


def test_notes_rests_and_chords_are_music21s_general_notes():
    """The package's elements stand on its `Music21Object`, `GeneralNote`
    and `NotRest` as music21's do, so `isinstance` asks what music21 asks."""
    note, rest, chord = m.Note("C4"), m.Rest(), m.Chord("C4 E4 G4")
    for each in (note, rest, chord, m.Measure(), m.System(), m.TimeSignature("3/4")):
        assert isinstance(each, m.Music21Object)
    assert all(isinstance(each, m.GeneralNote) for each in (note, rest, chord))
    assert isinstance(note, m.NotRest) and isinstance(chord, m.NotRest)
    assert not isinstance(rest, m.NotRest)
    assert issubclass(m.PercussionChord, m.NotRest)
    assert issubclass(m.ChordSymbol, m.NotRest)
    assert not issubclass(m.Clef, m.GeneralNote)
    assert m.System().classes[:2] == ["System", "Stream"]


def test_a_python_subclass_of_general_note_is_one():
    """Code written for music21 subclasses its base classes."""

    class Mark(m.GeneralNote):
        pass

    made = Mark(groups=None)
    assert isinstance(made, m.GeneralNote) and isinstance(made, m.Music21Object)
    assert list(made.groups) == []


def test_groups_are_music21s_groups():
    """`groups` is a list of distinct names, compared ignoring case and
    order, carried by a copy and refusing a name that is not a string."""
    note = m.Note("C4")
    note.groups.append("flute")
    note.groups.append("flute")
    assert list(note.groups) == ["flute"]
    copied = copy.deepcopy(note)
    assert list(copied.groups) == ["flute"]
    assert copied.groups is not note.groups
    other = m.Rest()
    other.groups.append("FLUTE")
    assert note.groups == other.groups
    assert not note.groups == ["flute"]
    with pytest.raises(Exception, match="Only strings can be used as group names"):
        note.groups.append(5)


# Where the package's classes still stand apart from music21's: classes it
# defines with one base where music21 gives two, or with a base music21's
# class does not have. Each is (class, the other class, whether music21's
# class is a subclass of the other).
_HIERARCHY_GAPS = {
    # music21's `Key` is a `KeySignature` and a `DiatonicScale`; a pyo3 class
    # has one base, and both of these keep a value of their own, so Python
    # will not take the two as bases of one class either.
    ("music21.key.Key", "music21.scale.ConcreteScale", True),
    ("music21.key.Key", "music21.scale.DiatonicScale", True),
    ("music21.key.Key", "music21.scale.Scale", True),
    # The same for `BrailleGrandSegment`, a `BrailleSegment` and a
    # `BrailleKeyboard`, both of which keep what they have written.
    ("music21.braille.segment.BrailleGrandSegment",
     "music21.braille.text.BrailleKeyboard", True),
    # music21's tone rows are streams of notes; the package's are the
    # crate's row, with no stream half to keep the notes in.
    ("music21.serial.HistoricalTwelveToneRow", "music21.stream.Stream", True),
    ("music21.serial.HistoricalTwelveToneRow", "music21.stream.core.StreamCore", True),
    ("music21.serial.ToneRow", "music21.stream.Stream", True),
    ("music21.serial.ToneRow", "music21.stream.core.StreamCore", True),
    ("music21.serial.TwelveToneMatrix", "music21.stream.Stream", True),
    ("music21.serial.TwelveToneMatrix", "music21.stream.core.StreamCore", True),
    ("music21.serial.TwelveToneRow", "music21.stream.Stream", True),
    ("music21.serial.TwelveToneRow", "music21.stream.core.StreamCore", True),
}


# music21's classes between an element's own and `Music21Object`, with
# classes of the package's music21 builds on each.
_MIDDLE_CLASSES = {
    ("music21.chord", "ChordBase"): ["Chord", "PercussionChord", "ChordSymbol", "RomanNumeral"],
    ("music21.harmony", "Harmony"): ["ChordSymbol", "NoChord", "RomanNumeral"],
    ("music21.stream.core", "StreamCore"): ["Stream", "Measure", "Score", "PartStaff"],
    ("music21.tempo", "TempoIndication"): ["MetronomeMark", "TempoText", "MetricModulation"],
    ("music21.interval", "IntervalBase"): [
        "GenericInterval", "DiatonicInterval", "ChromaticInterval", "Interval",
    ],
    ("music21.expressions", "Expression"): [
        "Ornament", "Trill", "TextExpression", "RepeatExpression", "Coda",
    ],
    ("music21.repeat", "RepeatMark"): ["RepeatExpression", "Segno", "DaCapo", "Repeat"],
    ("music21.repeat", "RepeatExpressionMarker"): ["Coda", "Segno", "Fine"],
    ("music21.repeat", "RepeatExpressionCommand"): ["DaCapo", "AlSegno", "DalSegnoAlCoda"],
    ("music21.dynamics", "DynamicWedge"): ["Crescendo", "Diminuendo"],
    ("music21.meter.base", "TimeSignatureBase"): ["TimeSignature"],
    ("music21.note", "Unpitched"): [],
}


def test_an_unpitched_stroke_is_music21s():
    """`note.Unpitched` is displayed at a step and octave, has no pitch,
    and answers a note's notation members, as music21's examples show."""
    unp = m.Unpitched()
    assert (unp.displayStep, unp.displayOctave) == ("B", 4)
    assert repr(unp) == "<music21.note.Unpitched>"
    unp.displayStep = "G"
    with pytest.raises(AttributeError, match="pitch"):
        unp.pitch
    unp.storedInstrument = m.Woodblock()
    assert repr(unp) == "<music21.note.Unpitched 'Woodblock'>"
    other = m.Unpitched()
    assert unp != other
    other.displayStep = "G"
    other.storedInstrument = m.Woodblock()
    assert unp == other
    other.storedInstrument = m.Triangle()
    assert unp != other
    low = m.Unpitched()
    low.displayStep, low.displayOctave = "E", 4
    assert repr(low.displayPitch()) == "<music21.pitch.Pitch E4>"
    assert m.Unpitched("B2").displayName == "B2"
    assert isinstance(unp, m.NotRest) and not isinstance(unp, m.Note)
    assert unp.pitches == () and not unp.isNote and not unp.isRest
    assert unp.classes[:2] == ["Unpitched", "NotRest"]
    assert copy.deepcopy(unp) == unp and copy.deepcopy(unp) is not unp
    thawed = pickle.loads(pickle.dumps(unp))
    assert (repr(thawed), thawed.displayStep) == (repr(unp), "G")

    long = m.Unpitched(quarterLength=2)
    assert long.duration.quarterLength == 2.0
    held = m.Stream()
    held.append(long)
    held.append(m.Unpitched())
    assert held.highestTime == 3.0 and long.offset == 0.0
    assert long.activeSite is held

    chord = m.PercussionChord([m.Unpitched("D4"), m.Note("C4")])
    assert repr(chord) == "<music21.percussion.PercussionChord [unpitched[D4] C4]>"
    assert chord.pitches == (chord.notes[1].pitch,)
    assert repr(m.PercussionChord([unp])) == "<music21.percussion.PercussionChord [Woodblock]>"


def test_a_copy_says_what_it_was_derived_from():
    """An element's `derivation` names what it was copied or made from and
    how, as music21's does, and the chain runs back to the first."""
    note = m.Note("C4")
    assert repr(note.derivation) == "<Derivation of <music21.note.Note C> from None>"
    copied = copy.deepcopy(note)
    assert copied.derivation.origin is note and copied.derivation.client is copied
    assert copied.derivation.method == "__deepcopy__"
    assert m.Note("C4").transpose("M2").derivation.method == "transpose"
    chord = m.Chord("C4 E4 G4")
    assert chord.transpose(2).derivation.method == "__deepcopy__"
    assert chord.closedPosition().derivation.origin is chord

    part = m.Part()
    part.append(m.Note("C4"))
    flat = part.flatten()
    assert (flat.derivation.origin, flat.derivation.method) == (part, "flatten")
    moved = flat.transpose(2)
    assert (moved.derivation.origin, moved.derivation.method) == (flat, "transpose")
    assert list(moved.derivation.chain()) == [flat, part]
    assert moved.derivation.rootDerivation is part
    assert moved.derivation.originId == id(flat)
    assert part.makeMeasures().derivation.method == "makeMeasures"
    assert part.chordify().derivation.method == "template"
    assert copy.deepcopy(part).derivation.origin is part

    first, second = m.Stream(id="DerivedStream"), m.Stream(id="OriginalStream")
    made = m.Derivation(first)
    made.method, made.origin = "manual", second
    assert repr(made) == (
        "<Derivation of <music21.stream.Stream DerivedStream> from "
        "<music21.stream.Stream OriginalStream> via 'manual'>"
    )
    assert copy.deepcopy(made).origin is second
    del first
    gc.collect()
    assert repr(made) == "<Derivation of None from None via 'manual'>"


def test_a_shallow_copy_records_no_derivation():
    """`copy.copy` of an element says nothing of where it came from, as in
    music21, whose `__deepcopy__` alone records one."""
    made = [
        m.Note("C4"),
        m.Note("C4").transpose(2),
        m.Rest(),
        m.Chord("C4 E4 G4"),
        m.Unpitched(),
        m.TrebleClef(),
        m.Key("G"),
        m.KeySignature(2),
        m.TimeSignature("3/4"),
        m.Dynamic("p"),
        m.MetronomeMark(number=60),
        m.Stream(),
        m.Part(),
        m.Measure(),
    ]
    for element in made:
        copied = copy.copy(element)
        assert copied.derivation.origin is None, element
        assert copied.derivation.method is None, element


def test_the_context_search_follows_derivations():
    """A copy finds its contexts through what it was copied from, as
    music21's `contextSites` and `getContextByClass` do, unless asked not
    to."""
    part = m.Part()
    measure = m.Measure(number=1)
    part.insert(0, measure)
    note = m.Note("D")
    measure.insert(2.0, note)
    copied = copy.deepcopy(note)
    assert copied.getContextByClass(m.Measure) is measure
    assert copied.getContextByClass(m.Measure, followDerivation=False) is None
    assert copied.getOffsetBySite(measure) == 2.0

    score = m.Score(id="bach")
    alto = m.Part(id="Alto")
    third = m.Measure(number=3)
    score.insert(0, alto)
    alto.insert(9.0, third)
    third.insert(1.0, m.Note("E"))
    again = copy.deepcopy(third)
    again.number = 3333
    found = [(context.site, context.offset) for context in again.contextSites()]
    assert found == [(again, 0.0), (third, 0.0), (alto, 9.0), (score, 9.0)]
    assert [context.site for context in again.contextSites(followDerivation=False)] == [again]


def test_a_spanner_is_a_site_of_what_it_joins():
    """What a spanner joins stands in its `spannerStorage`, which is one of
    their sites but never their `activeSite` or a context, and each finds
    the spanners it is in through `getSpannerSites`, as in music21."""
    c, d, e = m.Note("C4"), m.Note("D4"), m.Note("E4")
    slur = m.Slur(c, d)
    assert c.getSpannerSites() == [slur]
    cresc = m.Crescendo(d, c)
    assert d.getSpannerSites() == [slur, cresc]
    dim = m.Diminuendo(c, d)
    assert d.getSpannerSites(m.Diminuendo) == [dim]
    assert d.getSpannerSites(m.DynamicWedge) == [cresc, dim]
    assert d.getSpannerSites(["Slur", "Diminuendo"]) == [slur, dim]
    assert e.getSpannerSites() == []

    storage = slur.spannerStorage
    assert repr(storage) == "<music21.stream.SpannerStorage for music21.spanner.Slur>"
    assert storage.client is slur and storage.classes[0] == "SpannerStorage"
    assert storage in c.sites and c.sites.getSitesByClass("SpannerStorage")[0] is storage
    assert c.activeSite is None

    held = m.Stream()
    held.append(c)
    held.append(d)
    held.insert(0, slur)
    assert c.activeSite is held
    assert [context.site for context in c.contextSites()] == [held]
    slur.replaceSpannedElement(d, e)
    assert d.getSpannerSites() == [cresc, dim] and e.getSpannerSites() == [slur]
    assert repr(m.SpannerStorage(client=m.Slur())) == (
        "<music21.stream.SpannerStorage for music21.spanner.Slur>"
    )


def test_music21s_middle_classes_are_the_packages():
    """The classes music21 puts between an element's class and
    `Music21Object` are the package's too, in music21's modules, so
    `isinstance(x, chord.ChordBase)` asks what music21 asks."""
    for (module, name), kinds in _MIDDLE_CLASSES.items():
        middle = getattr(m, name)
        assert (middle.__module__, middle.__name__) == (module, name)
        assert issubclass(middle, m.Music21Object) or name == "RepeatMark"
        for kind in kinds:
            assert issubclass(getattr(m, kind), middle), (kind, name)
    assert isinstance(m.Chord("C4 E4"), m.ChordBase)
    assert isinstance(m.MetronomeMark(number=60), m.TempoIndication)
    assert not issubclass(m.Fermata if hasattr(m, "Fermata") else m.Ornament, m.RepeatMark)
    assert not issubclass(m.Note, m.ChordBase)


def test_every_class_is_a_kind_of_what_music21s_is():
    """For every class with a music21 counterpart, `issubclass` against
    every other such class answers as it does between music21's two,
    apart from the gaps listed above."""
    pytest.importorskip("music21.base")
    import importlib

    pairs = {}
    for name in m.music21_rs.__all__:
        ours = getattr(m.music21_rs, name)
        if not isinstance(ours, type) or not ours.__module__.startswith("music21."):
            continue
        # Exceptions are built on whichever `Music21Exception` was there
        # first, and are checked where they are built.
        if issubclass(ours, BaseException):
            continue
        try:
            theirs = getattr(importlib.import_module(ours.__module__), ours.__name__)
        except (ImportError, AttributeError):
            continue
        if isinstance(theirs, type):
            pairs[ours] = theirs
    assert len(pairs) > 400

    def named(cls):
        return f"{cls.__module__}.{cls.__name__}"

    found = set()
    for ours, theirs in pairs.items():
        for other, their_other in pairs.items():
            # Only elements stand on `ProtoM21Object` so far; the values
            # music21 builds on it (pitches, durations, beams) do not yet.
            if other is m.ProtoM21Object and not issubclass(ours, m.Music21Object):
                continue
            expected = issubclass(theirs, their_other)
            if issubclass(ours, other) != expected:
                found.add((named(ours), named(other), expected))
    assert sorted(found - _HIERARCHY_GAPS) == [], "new gaps"
    assert sorted(_HIERARCHY_GAPS - found) == [], "these match now; drop them"


def test_provide_music21_answers_for_music21s_base_classes(tmp_path):
    """Provided, music21's base classes are the package's, so code checking
    `isinstance` against them or subclassing them runs unchanged."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import base, note, stream, chord
from music21.base import Music21Object, Groups, ElementException
n = note.Note('C4')
print(isinstance(n, note.GeneralNote), isinstance(n, note.NotRest), isinstance(n, Music21Object))
print(isinstance(note.Rest(), note.NotRest), issubclass(chord.Chord, note.NotRest))
print(isinstance(n.groups, Groups), issubclass(ElementException, base.Music21ObjectException.__base__))
class Mine(note.GeneralNote):
    pass
print(isinstance(Mine(), base.Music21Object), stream.System().classes[0])
print(issubclass(stream.Opus, stream.Stream), issubclass(stream.Voice, base.Music21Object))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True True True",
        "False True",
        "True True",
        "True System",
        "True True",
    ]


def test_an_installed_note_is_still_music21s_general_note():
    """Installed, a note is an instance of music21's own base classes and
    of the package's, and keeps music21's `groups`."""
    pytest.importorskip("music21.stream")
    code = """
import copy
import music21_rs as m
m.install_into_music21()
from music21 import base, note, chord, stream
n = note.Note('C4')
print(isinstance(n, note.GeneralNote), isinstance(n, base.Music21Object), isinstance(n, m.NotRest))
print(isinstance(chord.Chord('C E G'), note.NotRest), isinstance(note.Rest(), note.NotRest))
n.groups.append('x')
print(type(n.groups) is base.Groups, list(copy.deepcopy(n).groups))
s = stream.Stream([n, note.Rest()])
print(len(s.getElementsByClass(note.GeneralNote)))
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True True True",
        "True False",
        "True ['x']",
        "2",
    ]


def test_an_installed_class_reports_music21s_class_set():
    """Installed, a class's `classes` and `classSet` are music21's exactly:
    the wheel's own base classes are not part of what it reports."""
    pytest.importorskip("music21.stream")
    code = """
from music21 import chord, note, stream
made = {
    'Note': lambda: note.Note('C4'),
    'Rest': note.Rest,
    'Chord': lambda: chord.Chord('C E G'),
    'Stream': stream.Stream,
    'Measure': stream.Measure,
}
def described(found):
    words = sorted(member for member in found if isinstance(member, str))
    kinds = [member for member in found if not isinstance(member, str)]
    # An installed class stands for music21's; anything else is itself.
    kinds = sorted(
        id(getattr(member, '_replaces', (member,))[0]) for member in kinds
    )
    return words, kinds, len(found)
before = {name: (build().classes, described(build().classSet))
          for name, build in made.items()}
import music21_rs as m
m.install_into_music21()
from music21 import chord, note, stream
made = {
    'Note': lambda: note.Note('C4'),
    'Rest': note.Rest,
    'Chord': lambda: chord.Chord('C E G'),
    'Stream': stream.Stream,
    'Measure': stream.Measure,
}
for name, build in made.items():
    built = build()
    print(name, built.classes == before[name][0],
          described(built.classSet) == before[name][1])
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == [
        f"{name} True True" for name in ("Note", "Rest", "Chord", "Stream", "Measure")
    ]


def test_an_installed_class_is_found_by_music21s_classes():
    """Installed, a note is found by music21's `GeneralNote` and by name."""
    pytest.importorskip("music21.stream")
    code = """
import music21_rs as m
m.install_into_music21()
from music21 import base, note, stream
s = stream.Stream([note.Note('C4'), note.Rest()])
print(len(s.getElementsByClass(note.GeneralNote)),
      len(s.getElementsByClass('GeneralNote')),
      len(s.getElementsByClass(note.NotRest)),
      len(s.getElementsByClass('Note')),
      len(s.getElementsByClass(base.Music21Object)))
"""
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines() == ["2 2 1 1 2"]


def test_a_wheel_note_reports_the_wheels_own_bases():
    """Standalone, a wheel note is a kind of the wheel's own bases."""
    note = m.Note("C4")
    assert note.classes[:4] == ["Note", "NotRest", "GeneralNote", "Music21Object"]
    line = m.Stream([note, m.Rest()])
    assert len(line.getElementsByClass(m.GeneralNote)) == 2
    assert len(line.getElementsByClass(m.NotRest)) == 1
    assert len(line.getElementsByClass(m.Music21Object)) == 2


def test_provided_environment_reads_and_writes_music21s_settings(tmp_path):
    """Provided, `environment` keeps music21's preferences and writes its
    settings file in music21's layout."""
    code = """
import music21_rs
music21_rs.provide_music21()
import pathlib
from music21 import environment
e = environment.Environment('x')
print(e['autoDownload'], e['debug'], e.formatToKey('svg'))
e['musicxmlPath'] = '/a&b/MuseScore.app'
print(repr(e['musicxmlPath']), e.xmlReaderType())
try:
    e['showFormat'] = 'asdf'
except environment.EnvironmentException as error:
    print(error)
target = pathlib.Path.cwd() / 'rc.xml'
e.write(target)
text = target.read_text()
print(text.startswith('<settings encoding="utf-8">'), 'a&amp;b' in text)
e['musicxmlPath'] = None
e.read(target)
print(e['musicxmlPath'])
lcs = environment.LocalCorpusSettings(['/tmp'], name='n')
print(lcs, isinstance(lcs, list))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    # music21 keeps the path as this platform's `Path`.
    app = pathlib.Path("/a&b/MuseScore.app")
    assert done.stdout.splitlines() == [
        "ask 0 vectorPath",
        f"{app!r} Musescore",
        "asdf is not an acceptable value for preference: showFormat",
        "True True",
        str(app),
        "LocalCorpusSettings(['/tmp'], name='n') True",
    ]


def test_provided_prebase_and_element_wrapper_behave_as_music21s(tmp_path):
    """Provided, `ProtoM21Object` names a Python subclass's classes and
    shows it as music21 does, and an `ElementWrapper` sits in a stream."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import base, prebase, stream
from music21.scale.intervalNetwork import Direction
class Counter(prebase.ProtoM21Object):
    def _reprInternal(self):
        return 'no pitches'
c = Counter()
print(c.classes, repr(c), Counter in c.classSet, 'prebase.ProtoM21Object' in c.classSet)
print(issubclass(base.Music21Object, prebase.ProtoM21Object))
w = base.ElementWrapper(['a', 'b'])
s = stream.Stream()
s.insert(2, w)
w.id = 'w1'
print(repr(w), w.count('a'), w == base.ElementWrapper(['a', 'b']))
print(Direction.DESCENDING, Direction('bi'))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "('Counter', 'ProtoM21Object', 'object') <Counter no pitches> True True",
        "True",
        "<music21.base.ElementWrapper id=w1 offset=2.0 obj=\"['a', 'b']\"> 1 True",
        "Direction.DESCENDING Direction.BI",
    ]


def test_provided_style_has_music21s_text_styles(tmp_path):
    """Provided, `style` has music21's text, line and stream styles, which
    check what they are given as music21's do, and its `Enclosure`."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import style
ts = style.TextStyle()
print(ts.classes)
ts.fontStyle = 'BOLD'
ts.fontSize = '12.0'
ts.letterSpacing = 20
ts.fontFamily = 'Helvetica, sans-serif'
print(ts.fontStyle, ts.fontSize, ts.letterSpacing, ts.fontFamily)
for name, value in [('alignVertical', 'hello'), ('justify', 'hello'), ('enclosure', 4)]:
    try:
        setattr(ts, name, value)
    except style.TextFormatException as error:
        print(error)
ts.enclosure = 'Octagon'
print(repr(ts.enclosure), str(style.Enclosure.SQUARE), 'square' in style.Enclosure)
ss = style.StreamStyle()
ss.lineWidths.append(('beam', 5))
print(ss.lineWidths, style.StreamStyle().lineWidths, ss.printPartName)
print(style.TextStylePlacement().placement, style.LineStyle().lineShape)
class Holder(style.StyleMixin):
    pass
h = Holder()
print(h.hasStyleInformation, type(h.style).__name__, h.hasStyleInformation)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "('TextStyle', 'Style', 'ProtoM21Object', 'object')",
        "bold 12 20.0 ['Helvetica', 'sans-serif']",
        "Invalid vertical align: 'hello'",
        "Not a supported justification: 'hello'",
        "Not a supported enclosure: 4",
        "<Enclosure.OCTAGON> square True",
        "[('beam', 5)] [] True",
        "None None",
        "False Style True",
    ]


def test_provided_tables_answer_as_music21s(tmp_path):
    """Provided, music21's table modules -- braille signs, Humdrum
    instruments, base 40 -- answer from the crate."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21.braille import lookup
from music21.braille import objects
from music21.humdrum import instruments
from music21.musedata import base40, base12_26
print(lookup.alphabet['a'], lookup.symbols['tie'], lookup.keySignatures[0] == '')
print(lookup.binary_dots[lookup.brailleDotDict[14]], len(lookup.ascii_chars))
print(objects.BrailleSegmentDivision().classSortOrder,
      objects.BrailleOptionalSegmentDivision().classes[:3])
print(instruments.fromHumdrumInstrument('calto'))
try:
    instruments.fromHumdrumClass('nope')
except instruments.HumdrumInstrumentException as error:
    print(error)
print(base40.base40ToPitch(186), base40.pitchToBase40('F##4'), base40.base40Interval(186, 174))
print(base40.quickEnharmonicString('C'), base12_26.base26Representation['F-'])
try:
    base40.base40DeltaToInterval(77)
except base40.Base40Exception as error:
    print(error)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "⠁ ⠈⠉ True",
        "('11', '00', '00') 64",
        "-100 ('BrailleOptionalSegmentDivision', 'BrailleSegmentDivision', "
        "'BrailleTranscriptionHelper')",
        "Alto",
        "Cannot get an instrument from this Humdrum class *ICnope",
        "G5 142 <music21.interval.Interval M-3>",
        "['B#', 'D--'] 11",
        "Interval not handled by Base40 37",
    ]


def test_provided_possibility_and_omr_carry_music21s_module_names(tmp_path):
    """Provided, `figuredBass.possibility` has its `Possibility` type and
    rule lists, and `omr.correctors` the paths of the K525 scores."""
    code = """
import os
os.environ['MUSIC21_RS_CORPUS'] = os.path.join(os.getcwd(), 'corpus')
import music21_rs
music21_rs.provide_music21()
from music21.figuredBass import possibility
from music21.figuredBass.possibility import Possibility
from music21.omr import correctors
print(Possibility.__name__, possibility.DEFAULT_MAX_PITCH, possibility.POSSIBILITY_REST_PS)
print([f.__name__ for f in possibility.singlePossibilityMethods])
print(correctors.K525omrShortPath == os.path.join(os.getcwd(), 'omr', 'k525OMRshort.xml'))
print(correctors.MeasureRelationship._fields[:2])
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    # Before Python 3.12 there is no `type` alias, and `Possibility` is
    # the plain `tuple[Pitch, ...]` it stands for.
    name = "Possibility" if sys.version_info >= (3, 12) else "tuple"
    assert done.stdout.splitlines() == [
        f"{name} B5 0.0",
        "['voiceCrossing', 'isIncomplete', 'upperPartsWithinLimit', 'pitchesWithinLimit']",
        "True",
        "('flaggedMeasurePart', 'flaggedMeasureIndex')",
    ]


def test_provided_filters_pick_what_music21s_pick(tmp_path):
    """Provided, `stream.filters` has music21's filters, and an iterator
    takes them with `addFilter`."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import key, note, stream
from music21.stream import filters
s = stream.Stream()
s.insert(0, key.KeySignature(-3))
n = note.Note('C#')
s.append(n)
s.append(note.Rest())
is_n = filters.IsFilter(n)
print(is_n.derivationStr, is_n.target, is_n.numToFind)
print([el is n for el in s.iter().addFilter(is_n)])
print(list(s.iter().addFilter(filters.IsNotFilter(n))))
print(filters.ClassFilter('Note'), filters.ClassFilter('Note') == filters.ClassFilter('Note'))
print(list(s.iter().addFilter(filters.ClassNotFilter('Note'))))
n.groups.append('tuba')
print(list(s.iter().addFilter(filters.GroupFilter('tuba'))))
of = filters.OffsetFilter(0, 1)
print(of, of.zeroLengthSearch, list(s.iter().addFilter(of)))
print(list(s.iter().addFilter(filters.OffsetFilter(1))))
from music21 import base
w = base.ElementWrapper(1)
w.id = 'Mine'
print(filters.IdFilter('mine')(w), filters.StreamFilter()(n), filters.StreamFilter().classes)
try:
    filters.OffsetHierarchyFilter(0)(n)
except TypeError as error:
    print(error)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "is (<music21.note.Note C#>,) 1",
        "[True]",
        "[<music21.key.KeySignature of 3 flats>, <music21.note.Rest quarter>]",
        "<music21.stream.filters.ClassFilter Note> True",
        "[<music21.key.KeySignature of 3 flats>, <music21.note.Rest quarter>]",
        "[<music21.note.Note C#>]",
        "<music21.stream.filters.OffsetFilter 0.0-1.0> False "
        "[<music21.key.KeySignature of 3 flats>, <music21.note.Note C#>, "
        "<music21.note.Rest quarter>]",
        "[<music21.note.Rest quarter>]",
        "True True ('StreamFilter', 'ProtoM21Object', 'object')",
        "Cannot call OffsetHierarchyFilter without an iterator",
    ]


def test_provided_subconverters_read_and_write_through_the_wheel(tmp_path):
    """Provided, `converter.subConverters` has music21's classes, each
    registering music21's formats and reading through the wheel's
    converter, and its base takes a subclass of one's own."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21.converter import subConverters
abc = subConverters.ConverterABC()
print(abc.parseData('X:1\\nT:t\\nM:4/4\\nK:C\\nCDEF|'))
s = abc.stream
print(type(s).__name__, len(s.recurse().notes))
print(subConverters.ConverterMidi.registerInputExtensions,
      subConverters.ConverterMidi().getExtensionForSubformats())
print(issubclass(subConverters.ConverterMusicXML, subConverters.SubConverter))
class QM(subConverters.SubConverter):
    registerFormats = ('qm',)
    registerOutputExtensions = ('qm',)
    def __init__(self, **keywords):
        super().__init__(**keywords)
qm = QM(a=1)
print(qm.keywords, qm.getTemporaryFile().suffix)
try:
    qm.parseData('C D')
except NotImplementedError:
    print('not implemented')
try:
    subConverters.SubConverter().getExtensionForSubformats()
except subConverters.SubConverterException as error:
    print(error)
data = subConverters.ConverterVolpiano().toData(s, 'volpiano')
print(type(data).__name__)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "None",
        "Score 4",
        "('mid', 'midi') .mid",
        "True",
        "{'a': 1} .qm",
        "not implemented",
        "This subConverter cannot show or write: no output extensions are "
        "registered for it",
        "str",
    ]


def test_provided_midi_base_reads_and_writes_a_track(tmp_path):
    """Provided, `midi.base` reads a track's chunk into delta times and
    events, writes them back to the same bytes, and reads a file's header
    and tracks, as music21's does."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import midi
chunk = (b'MTrk\\x00\\x00\\x00\\x16\\x00\\xff\\x03\\x00\\x00'
         + b'\\xe0\\x00@\\x00\\x90CZ\\x88\\x00\\x80C\\x00\\x88\\x00\\xff/\\x00')
mt = midi.MidiTrack(3)
print(mt.read(chunk), len(mt), mt)
print(mt.events[3], mt.events[6])
print(mt.getBytes() == chunk)
mf = midi.MidiFile()
mf.tracks = [mt]
mf.ticksPerQuarterNote = 1024
read = midi.MidiFile()
read.readstr(mf.writestr())
print(read, read.ticksPerQuarterNote, read.tracks[0].events[-1])
pc = midi.MidiEvent(mt, type=midi.ChannelVoiceMessages.PROGRAM_CHANGE, channel=16)
print(pc.parseChannelVoiceMessage(bytes([0xCF, 71, 5])), pc, pc.getBytes())
try:
    midi.putVariableLengthNumber(-1)
except midi.MidiException as error:
    print(type(error).__module__, error)
print(issubclass(midi.MidiException, music21_rs._provide.Music21Exception))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "b'' 22 <music21.midi.MidiTrack 3 -- 10 events>",
        "<music21.midi.MidiEvent PITCH_BEND, track=3, channel=1, parameter1=0, parameter2=64> "
        "<music21.midi.DeltaTime t=1024, track=3>",
        "True",
        "<music21.midi.MidiFile 1 track> 1024 "
        "<music21.midi.MidiEvent END_OF_TRACK, track=0, data=b''>",
        "b'\\x05' <music21.midi.MidiEvent PROGRAM_CHANGE, track=3, channel=16, data=71> "
        "b'\\xcfG'",
        "music21.midi.base cannot putVariableLengthNumber() when number is negative: -1",
        "True",
    ]


def test_provided_mei_reads_a_score_through_its_steps(tmp_path):
    """Provided, `mei.MeiToM21Converter` reads a score, and each step
    calls the others through the module, so a step replaced on it is the
    one called, as music21's tests replace them."""
    code = """
import music21_rs
music21_rs.provide_music21()
from unittest import mock
from xml.etree import ElementTree as ET
from music21 import mei
from music21.mei import base
document = ('<mei xmlns="http://www.music-encoding.org/ns/mei"><music><score>'
            '<scoreDef meter.count="2" meter.unit="4"><staffGrp>'
            '<staffDef n="1" clef.shape="G" clef.line="2"/></staffGrp></scoreDef>'
            '<section><measure n="1"><staff n="1"><layer n="1">'
            '<note pname="c" oct="4" dur="4" xml:id="a"/>'
            '<note pname="e" oct="4" dur="4" xml:id="b"/>'
            '</layer></staff><slur startid="#a" endid="#b"/></measure></section>'
            '</score></music></mei>')
score = mei.MeiToM21Converter(document).run()
print([n.nameWithOctave for n in score.recurse().notes])
print(len(score.spanners))
print(base.instrument.__name__, base._accidentalFromAttr('s'))
chord = ET.fromstring('<chord xmlns="http://www.music-encoding.org/ns/mei" dur="4">'
                      '<note pname="c" oct="4"/></chord>')
with mock.patch('music21.mei.base.noteFromElement') as replaced:
    replaced.return_value = 'a note'
    with mock.patch('music21.chord.Chord') as made:
        base.chordFromElement(chord)
        print(made.call_args)
try:
    base._attrTranslator('9', 'dur', base._DUR_ATTR_DICT)
except base.MeiValueError as error:
    print(type(error).__module__, error)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "['C4', 'E4']",
        "1",
        "music21.instrument #",
        "call(notes=['a note'])",
        'music21.mei.base Unexpected value for "dur" attribute: 9',
    ]


def test_provided_midi_translate_round_trips_a_part(tmp_path):
    """Provided, `midi.translate` lays a note out as music21's events,
    reads a time signature event back, writes a stream as a `MidiFile`
    and reads that file back as a score."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import midi, note, stream
n = note.Note('C#4')
events = midi.translate.noteToMidiEvents(n, includeDeltaTime=False, channel=3)
print(events, events[0].correspondingEvent is events[1])
me = midi.MidiEvent(type=midi.MetaEvents.TIME_SIGNATURE)
me.data = midi.putNumbersAsList([3, 4])
print(midi.translate.midiEventsToTimeSignature(me))
p = stream.Part()
p.repeatAppend(note.Note('G4', quarterLength=2), 2)
mf = midi.translate.streamToMidiFile(p)
print(mf, mf.ticksPerQuarterNote)
s = midi.translate.midiFileToStream(mf)
print(len(s.flatten().notes), s.flatten().notes[0].nameWithOctave)
try:
    midi.translate.midiFileToStream(mf, quantizePost=False)
except NotImplementedError as error:
    print(error)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "[<music21.midi.MidiEvent NOTE_ON, track=None, channel=3, pitch=61, velocity=90>, "
        "<music21.midi.MidiEvent NOTE_OFF, track=None, channel=3, pitch=61, velocity=0>] True",
        "<music21.meter.TimeSignature 3/16>",
        "<music21.midi.MidiFile 2 tracks> 10080",
        "2 G4",
        "quantizePost=False is not ported to music21-rs",
    ]


def test_provided_rtobjects_tokenize_a_roman_text(tmp_path):
    """Provided, `romanText.rtObjects` reads a RomanText into music21's
    tokens: tagged lines, measures with their numbers and atoms, beats
    as floats or fractions, and keys as the wheel's."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import meter
from music21.romanText import rtObjects
rth = rtObjects.RTHandler()
rth.process('Title: Test \\n Movement: 1 \\n m1 g;: i b2.66 V/v \\n Movement: 2 \\n m1-2 = m3')
print(rth.tokens)
measure = rth.tokens[2]
print(measure.number, measure.atoms, measure.atoms[0].container is measure)
print(measure.atoms[0].getKey(), measure.atoms[2].getBeatFloatOrFrac(),
      measure.atoms[2].getOffset(meter.TimeSignature('6/8')))
print([len(h) for h in rth.splitByMovement()], rth.definesMovements())
print(rtObjects.RTMeasure('m17varC vi').variantLetter,
      rtObjects.RTMeasure('m35-36 = m29-30').getCopyTarget())
print(rtObjects.reMeasureTag.match('m3-4=m1-2').group(0))
try:
    rtObjects.RTHandler().splitAtHeader(['Title: x'])
except rtObjects.RomanTextException as error:
    print(type(error).__module__, error.args[0][:21])
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "[<music21.romanText.rtObjects.RTTagged 'Title: Test'>, "
        "<music21.romanText.rtObjects.RTTagged 'Movement: 1'>, "
        "<music21.romanText.rtObjects.RTMeasure 1>, "
        "<music21.romanText.rtObjects.RTTagged 'Movement: 2'>, "
        "<music21.romanText.rtObjects.RTMeasure 1-2>]",
        "[1] [<music21.romanText.rtObjects.RTKey 'g;:'>, "
        "<music21.romanText.rtObjects.RTChord 'i'>, "
        "<music21.romanText.rtObjects.RTBeat 'b2.66'>, "
        "<music21.romanText.rtObjects.RTChord 'V/v'>] True",
        "g minor 8/3 2.5",
        "[3, 3] True",
        "C ([29, 30], ['', ''])",
        "m3-4",
        "music21.romanText.rtObjects Cannot find the first",
    ]


def test_provided_test_copy_all_copies_each_class_a_module_defines(tmp_path):
    """Provided, `test.commonTest.testCopyAll` makes each class of the
    test's module that takes no arguments and copies it, failing the test
    where a copy fails."""
    code = """
import music21_rs
music21_rs.provide_music21()
import copy, unittest
from music21.test.commonTest import testCopyAll
class Copies:
    pass
class Refuses:
    def __deepcopy__(self, memo):
        raise ValueError('no')
class Needs:
    def __init__(self, x):
        pass
class Test(unittest.TestCase):
    def runTest(self):
        pass
case = Test()
testCopyAll(case, {'Copies': Copies, 'Needs': Needs, '_Refuses': Refuses})
print('passed')
try:
    testCopyAll(case, {'Refuses': Refuses})
except AssertionError as error:
    print(error)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["passed", "Could not deepcopy obj Refuses: no"]

def test_provided_stream_enums_are_music21s(tmp_path):
    """Provided, `stream.enums` has music21's four enums, and a staff
    layout's `staffType` is one of `StaffType`'s members."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import layout
from music21.common.enums import StrEnum
from music21.stream import enums
print(repr(enums.StaffType('cue')), enums.StaffType.OSSIA.value)
print(repr(enums.GivenElementsBehavior.APPEND), isinstance(enums.ShowNumber.NEVER, StrEnum))
print([member.value for member in enums.RecursionType], enums.ShowNumber.NEVER == 'never')
try:
    enums.StaffType('tiny')
except ValueError as error:
    print(error)
staff = layout.StaffLayout()
print(repr(staff.staffType))
staff.staffType = enums.StaffType.OSSIA
print(staff.staffType is enums.StaffType.OSSIA)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "<StaffType.CUE: 'cue'> ossia",
        "<GivenElementsBehavior.APPEND> True",
        "['elementsFirst', 'flatten', 'elementsOnly'] True",
        "'tiny' is not a valid StaffType",
        "<StaffType.REGULAR: 'regular'>",
        "True",
    ]


def test_provided_sort_tuples_compare_as_music21s(tmp_path):
    """Provided, `sorting.SortTuple` compares against bare offsets, one
    stored at the end coming after all but infinity, and every element's
    `sortTuple` is one."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import bar, note, sites, sorting, stream
st = sorting.SortTuple(0, 1.0, 0, 20, 1, 323)
print(st.shortRepr(), st < 5.0, 5.0 > st, st == 1.0, st <= 1.0, st != 1.0)
print(st.modify(atEnd=1, isNotGrace=0).shortRepr(), st.modify(offset=2.0).offset)
print(sorting.ZeroSortTupleLow)
print(st.add(st).shortRepr(), st.sub(st).shortRepr())
try:
    st.add((0, 1.0, 0, 20, 1, 323))
except sorting.SortingException as error:
    print(error)
s = stream.Stream()
n = note.Note()
s.insert(4, n)
print(type(n.sortTuple()) is sorting.SortTuple, n.sortTuple().offset)
barline = bar.Barline('double')
s.storeAtEnd(barline)
at_end = barline.sortTuple(s)
print(at_end.atEnd, at_end.classSortOrder, at_end > 999999, at_end == float('inf'))
print(n.sortTuple() < at_end, s.sortTuple().classSortOrder)
alone = note.Note()
alone.offset = 30
elsewhere = stream.Stream()
print(alone.sortTuple(elsewhere).shortRepr())
try:
    alone.sortTuple(elsewhere, raiseExceptionOnMiss=True)
except sites.SitesException:
    print('not stored')
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "1.0 <0.20.323> True True True True False",
        "End <0.20.[Grace].323> 2.0",
        "SortTuple(atEnd=0, offset=0.0, priority=-inf, classSortOrder=0, "
        "isNotGrace=1, insertIndex=0)",
        "2.0 <0.40.646> 0.0 <0.0.0>",
        "Cannot add attributes from a different class",
        "True 4.0",
        "1 -5 True True",
        "True -20",
        "30.0 <0.20.0>",
        "not stored",
    ]


def test_provided_stream_status_reports_on_its_stream(tmp_path):
    """Provided, a stream's `streamStatus` serves it, works out what it
    is not told, and is copied with what it knows to serve the copy."""
    code = """
import copy
import music21_rs
music21_rs.provide_music21()
from music21 import note, stream
from music21.stream import streamStatus
s = stream.Stream()
print(type(s.streamStatus) is streamStatus.StreamStatus, s.streamStatus.client is s)
print(s.streamStatus.haveTupletBracketsBeenMade(), s.streamStatus.tuplets)
s.append(note.Note(quarterLength=1/3))
print(s.streamStatus.haveTupletBracketsBeenMade())
s.notes[0].duration.tuplets[0].type = 'start'
print(s.streamStatus.haveTupletBracketsBeenMade(), s.streamStatus.haveAccidentalsBeenMade())
print(copy.deepcopy(s.streamStatus).client)
m = stream.Measure()
first = note.Note('D4', type='eighth')
second = note.Note('D4', type='eighth')
m.append([first, second])
print(m.streamStatus.haveBeamsBeenMade())
first.beams.append('start')
second.beams.append('stop')
print(m.streamStatus.haveBeamsBeenMade())
m.streamStatus.beams = False
copied = copy.deepcopy(m)
print(copied.streamStatus.client is copied, copied.streamStatus.beams)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True True",
        "None True",
        "False",
        "True False",
        "None",
        "False",
        "True",
        "True False",
    ]


def test_provided_base_has_split_tuple_and_class_sort_order(tmp_path):
    """Provided, `base._SplitTuple` is a tuple whose equality and hash
    take its spanners in, and `Music21Object.classSortOrder` is 20."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import base
from music21.base import _SplitTuple
first = _SplitTuple([1, 2])
second = _SplitTuple([1, 2])
print(first, first.spannerList, first == second, first == (1, 2))
print(hash(first) == hash(second), second < _SplitTuple([1, 3]))
first.spannerList.append('a spanner')
print(first == second, first.__class__)
print(base.Music21Object.classSortOrder)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "(1, 2) [] True False",
        "False True",
        "False <class 'music21.base._SplitTuple'>",
        "20",
    ]


def test_provided_offset_iterator_groups_by_offset(tmp_path):
    """Provided, `stream.iterator.OffsetIterator` hands out the elements
    standing together at each offset, filtered ones too."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import clef, note, stream
from music21.stream.iterator import OffsetIterator
s = stream.Stream()
for offset, name in ((0, 'C'), (0, 'D'), (1, 'E'), (2, 'F')):
    s.insert(offset, note.Note(name))
s.insert(2, clef.BassClef())
grouped = OffsetIterator(s)
print(list(grouped))
print(list(grouped.notes))
print(list(grouped.getElementsByClass(clef.Clef)), type(grouped.notes).__name__)
print(grouped, isinstance(grouped, stream.iterator.StreamIterator))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "[[<music21.note.Note C>, <music21.note.Note D>], [<music21.note.Note E>], "
        "[<music21.clef.BassClef>, <music21.note.Note F>]]",
        "[[<music21.note.Note C>, <music21.note.Note D>], [<music21.note.Note E>], "
        "[<music21.note.Note F>]]",
        "[[<music21.clef.BassClef>]] OffsetIterator",
        "<music21.stream.iterator.OffsetIterator for Stream> True",
    ]


def test_provided_chord_tools_names_every_chord_step(tmp_path):
    """Provided, `chord.tools.allChordSteps` keys each step to the first of
    the chord's own pitches on it, in their order."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import chord
ch = chord.Chord('C4 E4 G4 B4 C5 D5')
steps = chord.tools.allChordSteps(ch)
print(steps)
print(steps[1] is ch.pitches[0], steps[2] is ch.pitches[5])
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "{1: <music21.pitch.Pitch C4>, 3: <music21.pitch.Pitch E4>, "
        "5: <music21.pitch.Pitch G4>, 7: <music21.pitch.Pitch B4>, "
        "2: <music21.pitch.Pitch D5>}",
        "True True",
    ]


def test_provided_meter_tools_read_meters_as_music21_does(tmp_path):
    """Provided, `meter.tools` reads meters written as text, refusing what
    music21 refuses with its exceptions, and divides them in its order."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import exceptions21
from music21.meter import tools
print(tools.slashToTuple('slow 6/8'))
print(tools.slashCompoundToFraction('5/8+2/4+x'))
print(tools.slashMixedToFraction('3+2+5/8+3/4'))
for bad in ('3+2+5/8+3/4+2+1+4', '3.0/4.0'):
    try:
        tools.slashMixedToFraction(bad)
    except exceptions21.Music21Exception as error:
        print(type(error).__name__, error)
print(tools.fractionToSlashMixed(((3, 8), (2, 8), (3, 4))))
print(tools.fractionSum(((1, 13), (2, 17))), tools.fractionSum(()))
print(tools.proportionToFraction(0.83333))
print(tools.divisionOptionsAlgo(3, 128), tools.divisionOptionsPreset(5, 8))
print(tools.divisionOptionsFractionsDownward(12, 16), tools.validDenominators[-1])
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "MeterTerminalTuple(numerator=6, denominator=8, division=<MeterDivision.SLOW>)",
        "((5, 8), (2, 4))",
        "(((3, 8), (2, 8), (5, 8), (3, 4)), True)",
        "MeterException cannot match denominator to numerator in: 3+2+5/8+3/4+2+1+4",
        'TimeSignatureException Cannot create time signature from "3.0/4.0"',
        "(('3+2', 8), ('3', 4))",
        "(43, 221) (0, 1)",
        "(5, 6)",
        "(('1/128', '1/128', '1/128'), ('3/128',)) "
        "(('2/8', '2/8', '1/8'), ('2/8', '1/8', '2/8'))",
        "('6/8', '3/4') 128",
    ]


def test_a_frozen_duration_cannot_change():
    """A `FrozenDuration` refuses every write, hashes by its value, is its
    own copy, and thaws into a `Duration` that can change."""
    import copy

    fd = m.FrozenDuration(type="half", dots=2)
    assert fd.quarterLength == 3.5
    assert repr(fd) == "<music21.duration.FrozenDuration 3.5>"
    with pytest.raises(TypeError, match="This FrozenDuration instance is immutable."):
        fd.dots = 1
    with pytest.raises(TypeError, match="immutable"):
        fd.splitDotGroups(inPlace=True)
    assert fd.dots == 2
    assert copy.deepcopy(fd) is fd
    assert copy.copy(fd) is fd
    assert hash(fd) == hash(m.FrozenDuration(type="half", dots=2))
    assert len({fd, m.FrozenDuration(type="half", dots=2)}) == 1
    assert fd == m.Duration(3.5)

    thawed = fd.unfreeze()
    assert type(thawed) is m.Duration
    thawed.dots = 0
    assert (thawed.quarterLength, fd.quarterLength) == (2.0, 3.5)
    halved = m.FrozenDuration(quarterLength=1.0).augmentOrDiminish(0.5)
    assert type(halved) is m.Duration and halved.quarterLength == 0.5


def test_provided_meter_core_shares_its_terminals_and_sequences(tmp_path):
    """Provided, `meter.core` hands out one terminal per ratio and weight
    and one sequence per sequence."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import meter
quarter = meter.core.getMeterTerminal(1, 4)
print(repr(quarter), meter.core.getMeterTerminal(1, 4) is quarter,
      meter.core.getMeterTerminal(1, 4, weight=0.5) is quarter)
four = meter.core.getMeterSequence('4/4', 4)
print(repr(four), meter.core.getMeterSequence('4/4', 4) is four)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "<music21.meter.core.MeterTerminal 1/4> True False",
        "<music21.meter.core.MeterSequence {1/4+1/4+1/4+1/4}> True",
    ]


def test_a_staff_group_reads_its_symbol_and_barring():
    """A `StaffGroup` spans the parts given, takes its abbreviation as its
    name where it has none, and reads its symbol and barring as music21
    does, refusing what music21 refuses."""
    p1, p2 = m.Part(), m.Part()
    group = m.StaffGroup([p1, p2], abbreviation="Mba.", symbol="Brace")
    assert group.name == "Mba." and group.abbreviation == "Mba."
    assert group.symbol == "brace" and group.barTogether is True
    assert len(group.getSpannedElements()) == 2
    group.barTogether = "no"
    assert group.barTogether is False
    group.barTogether = "mensurstrich"
    assert group.barTogether == "Mensurstrich"
    group.barTogether = None
    assert group.barTogether == "Mensurstrich"
    group.symbol = "none"
    assert group.symbol is None
    with pytest.raises(m.StaffGroupException, match="the symbol value Wavy is not acceptable"):
        group.symbol = "Wavy"
    with pytest.raises(m.StaffGroupException, match="the bar together value maybe"):
        group.barTogether = "maybe"
    assert issubclass(m.StaffGroupException, m.SpannerException)


def test_a_staff_group_keeps_the_barring_it_was_built_with():
    """music21's constructor keeps `barTogether` unread, `None` and all."""
    assert m.StaffGroup(barTogether="yes").barTogether == "yes"
    assert m.StaffGroup(barTogether=None).barTogether is None


def test_every_music21_object_has_a_style_and_a_duration():
    """A `Music21Object` with no style or duration of its own makes music21's
    on first asking: a style of its `_styleClass`, a duration of nothing."""
    plain = m.Music21Object()
    assert not plain.hasStyleInformation
    assert type(plain.style) is m.Style and plain.hasStyleInformation
    assert plain.duration.quarterLength == 0.0
    assert plain.duration is plain.duration
    assert type(m.TextExpression("x").style).__name__ == "TextStyle"

    held = m.Duration(2.0)
    plain.duration = held
    assert plain.duration is held and held.client is plain
    with pytest.raises(TypeError, match="this must be a Duration object, not 3"):
        plain.duration = 3
    assert m.Music21Object(quarterLength=1.5).duration.quarterLength == 1.5
    # music21's `Chord` puts its own getter beside the setter it inherits.
    assert isinstance(m.ChordBase.duration, property)


def test_provided_checker_names_the_parts_breaking_a_rule(tmp_path):
    """Provided, `figuredBass.checker` names the parts breaking each rule,
    passing over resting parts, and keeps what it decides in the tables it
    shares with `figuredBass.possibility`."""
    code = """
import music21_rs
music21_rs.provide_music21()
from fractions import Fraction
from music21 import note, pitch, stream
from music21.figuredBass import checker, possibility
P = pitch.Pitch
print(checker.voiceCrossing((P('C5'), P('G5'), P('E4'))))
print(checker.parallelOctaves((P('C4'), P('G3'), P('C3')), (P('D4'), P('A3'), P('D3'))))
print(checker.hiddenFifths((P('E5'), P('C3')), (P('A5'), P('D3'))))
possibility.parallelFifthsTable.clear()
a, b = (P('B4'), P('G3'), P('C3')), (P('A4'), P('A3'), P('D3'))
print(checker.parallelFifths(a, b), list(possibility.parallelFifthsTable.values()))
rest = checker.generalNoteToPitch(note.Rest())
print(checker._isRest(rest), checker.voiceCrossing((P('C4'), rest, P('G4'))))
part = stream.Part()
for unused in range(3):
    part.append(note.Note('C3', quarterLength=Fraction(1, 3)))
part.append(note.Note('F3'))
print(sorted(checker.createOffsetMapping(part)))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "[(1, 2)]",
        "[(1, 3)]",
        "[(1, 2)]",
        "[(2, 3)] [True]",
        "True [(1, 3)]",
        "[(0.0, Fraction(1, 3)), (Fraction(1, 3), Fraction(2, 3)), "
        "(Fraction(2, 3), 1.0), (1.0, 2.0)]",
    ]


def test_provided_sites_and_duration_have_music21s_constants(tmp_path):
    """Provided, `sites.WEAKREF_ACTIVE`, a bare `Sites` and `duration`'s
    tables are there, as `music21.base` and `music21.beam` use them."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21.sites import WEAKREF_ACTIVE, Sites
from music21 import duration
print(WEAKREF_ACTIVE, len(Sites()), Sites().getSiteCount(), Sites().get())
print(duration.typeFromNumDict[8], duration.typeFromNumDict[0.5], list(duration.typeFromNumDict)[-5:])
print(duration.typeToDuration['16th'], duration.typeToDuration['zero'], duration.typeFromNumDictKeys[:3])
print(duration.ordinalTypeFromNum[3], len(duration.ordinalTypeFromNum), duration.defaultTupletNumerators)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True 1 0 [None]",
        "eighth breve [0.0, 0.5, 0.25, 0.125, 0.0625]",
        "0.25 0.0 [0.0, 0.0625, 0.125]",
        "breve 16 (3, 5, 7, 11, 13)",
    ]


def test_provided_store_at_end_keeps_any_number_and_sets_the_site(tmp_path):
    """Provided, `storeAtEnd` keeps a barline and a clef at the end, each
    with the stream as its `activeSite`, as music21's `_endElements` do."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import bar, clef, note, stream
s = stream.Stream()
s.insert(0, note.Note('C'))
s.insert(2, note.Note('F'))
r, c = bar.Repeat('end'), clef.TrebleClef()
s.storeAtEnd(r)
s.storeAtEnd(c)
print(r.activeSite is s, c.activeSite is s, s.isAtEnd(c), c in s, s.elementOffset(c))
for group in stream.iterator.OffsetIterator(s):
    print(group)
print(list(stream.iterator.OffsetIterator(s).getElementsByClass(clef.Clef)))
s.remove(c)
print(c in s, s.isAtEnd(r))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True True True True 3.0",
        "[<music21.note.Note C>]",
        "[<music21.note.Note F>]",
        "[<music21.bar.Repeat direction=end>, <music21.clef.TrebleClef>]",
        "[[<music21.clef.TrebleClef>]]",
        "False True",
    ]


def test_provided_stream_filters_answer_iterators(tmp_path):
    """Provided, a stream's `getElementsByClass`, `notes` and their kin
    answer music21's `StreamIterator`, whose `stream()` gathers them back
    with the derivation music21 gives, the end kept at the end."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import bar, note, stream
s = stream.Part()
s.insert(0, note.Note('C'))
s.append(note.Rest())
s.append(note.Note('D'))
b = bar.Barline()
s.storeAtEnd(b)
f = s.getElementsByClass(note.Note)
print(type(f).__name__, len(f), f[1].activeSite is s)
s2 = f.stream()
print(type(s2).__name__, s2.derivation.method, s2.derivation.origin is s, [e.offset for e in s2])
print(s.notesAndRests.stream().derivation.method, len(s.notes), s.getElementsNotOfClass(note.Rest).stream().derivation.method)
s4 = s.iter().getElementsByClass(bar.Barline).stream()
print(s4.isAtEnd(b))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "StreamIterator 2 True",
        "Part getElementsByClass True [0.0, 2.0]",
        "notesAndRests 2 getElementsNotOfClass",
        "True",
    ]


def test_provided_streams_pickle_with_what_they_hold(tmp_path):
    """Provided, a score pickles and reads back with its parts, measures,
    notes, barlines and what is kept at the end, each where it stood, as
    music21's freezing needs."""
    code = """
import music21_rs
music21_rs.provide_music21()
import pickle
from music21 import bar, clef, meter, note, stream
s = stream.Score(id='sc')
p = stream.Part()
m = stream.Measure(number=3)
m.append(meter.TimeSignature('3/4'))
m.append(note.Note('C', quarterLength=3))
m.rightBarline = bar.Barline('final')
m.storeAtEnd(clef.BassClef())
p.append(m)
s.insert(0, p)
s2 = pickle.loads(pickle.dumps(s))
m2 = s2.parts[0].getElementsByClass('Measure')[0]
n = m2.notes[0]
print(type(s2).__name__, s2.id, m2.number, n, n.getOffsetBySite(m2), n.measureNumber)
print(m2.rightBarline, list(m2.iter()), m2.isAtEnd(m2.iter()[-1]))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "Score sc 3 <music21.note.Note C> 0.0 3",
        "<music21.bar.Barline type=final> [<music21.meter.TimeSignature 3/4>, "
        "<music21.note.Note C>, <music21.bar.Barline type=final>, <music21.clef.BassClef>] True",
    ]


def test_provided_variant_is_music21s(tmp_path):
    """Provided, `variant.Variant` holds its reading in a
    `VariantStorage`, takes no time in the stream holding it, and is what
    `addVariant` builds."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import note, stream, variant
v = variant.Variant(name='paris')
v.repeatAppend(note.Note(), 8)
print(len(v.notes), v.highestTime, v.containedHighestTime, v.duration, v.isStream, v.groups)
s = stream.Stream()
s.append(v)
s.append(note.Note())
print(s.highestTime, list(s.iter()), v.activeSite is s)
v.replacementQuarterLength = 4.0
print(v.lengthType, type(v.containedSite).__name__, v.classSortOrder)
s2 = stream.Stream([note.Note('C'), note.Note('D')])
variant.addVariant(s2, 1.0, stream.Stream([note.Note('E')]), variantName='alt')
found = s2.getElementsByClass(variant.Variant).first()
print(found, found.groups, found.getOffsetBySite(s2))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "8 0.0 8.0 <music21.duration.Duration 0.0> False ['paris']",
        "1.0 [<music21.variant.Variant object of length 8.0>, <music21.note.Note C>] True",
        "elongation VariantStorage -22",
        "<music21.variant.Variant object of length 2.0> ['alt'] 1.0",
    ]


def test_an_installed_note_s_sort_tuple_counts_music21_s_offset():
    """Installed, a note music21's own stream holds answers `sortTuple`
    with the offset it stands at there, as music21's does."""
    pytest.importorskip("music21.stream")
    # In a process of its own, as installing cannot be undone.
    code = (
        "import music21_rs; music21_rs.install_into_music21()\n"
        "from music21 import note, stream\n"
        "s = stream.Stream()\n"
        "n = note.Note()\n"
        "s.insert(4, n)\n"
        "print(n.sortTuple().shortRepr(), n.sortTuple() > 3.0)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split()[0] == "4.0"
    assert done.stdout.split()[-1] == "True"


def test_an_installed_network_hands_out_music21_s_terminus():
    """Installed, the wheel's network names its termini with music21's own
    `Terminus`, so they equal what music21's code imported."""
    pytest.importorskip("music21.stream")
    # In a process of its own, as installing cannot be undone.
    code = (
        "import music21_rs; music21_rs.install_into_music21()\n"
        "from music21 import scale\n"
        "from music21.scale.intervalNetwork import Direction, Terminus\n"
        "net = scale.CyclicalScale('c4', ['M9']).abstract._net\n"
        "print(net.getNeighborNodeIds('c4', Terminus.LOW, 'b3') == (Terminus.LOW, Terminus.LOW))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["True"]


def test_provided_spanners_words_and_variants_pickle(tmp_path):
    """Provided, a stream holding a slur, a text expression and a variant
    pickles, and the thawed slur joins the thawed stream's own note, as
    music21's freezing needs."""
    code = """
import music21_rs
music21_rs.provide_music21()
import copy, pickle
from music21 import expressions, note, spanner, stream, variant
s = stream.Stream()
n = note.Note('D')
s.insert(0, spanner.Slur([n]))
s.insert(2, n)
s.insert(0, expressions.TextExpression('dolce'))
s.insert(0, variant.Variant([note.Note('E')], name='alt'))
for thawed in (pickle.loads(pickle.dumps(s)), copy.deepcopy(s)):
    print(thawed.spanners[0].getFirst() is thawed.notes[0], thawed.notes[0].offset)
    words = thawed.getElementsByClass(expressions.TextExpression).first()
    v = thawed.getElementsByClass(variant.Variant).first()
    print(words.content, v.groups, list(v.notes))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True 2.0",
        "dolce ['alt'] [<music21.note.Note E>]",
    ] * 2


def test_provided_streams_jsonpickle_with_what_they_hold(tmp_path):
    """Provided, jsonpickle carries what a stream holds: it takes a stream
    for a list, having `append` and `__getitem__`, and reads its state
    rather than its reduction."""
    jsonpickle = pytest.importorskip("jsonpickle")
    # The interpreter below has no site-packages; jsonpickle's own
    # directory is put on its path, and nothing else of it.
    where = pathlib.Path(jsonpickle.__file__).resolve().parents[1]
    code = f"""
import sys
sys.path.append({str(where)!r})
import music21_rs
music21_rs.provide_music21()
import jsonpickle
from music21 import note, stream
s = stream.Stream()
s.insert(1, note.Note('E'))
thawed = jsonpickle.decode(jsonpickle.encode(s, keys=True), keys=True)
print(type(thawed).__name__, list(thawed), thawed[0].offset)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["Stream [<music21.note.Note E>] 1.0"]


def test_a_copied_measure_keeps_what_it_says_of_itself():
    """A deep copy of a measure keeps its number, suffix, padding and
    barlines, as a pickle of it does; music21's freezing copies the score
    it freezes."""
    import copy

    measure = m.Measure(number=7)
    measure.numberSuffix = "a"
    measure.paddingLeft = 1.0
    measure.leftBarline = m.Barline("heavy")
    measure.append(m.Note("C"))
    copied = copy.deepcopy(measure)
    assert (copied.number, copied.numberSuffix, copied.paddingLeft) == (7, "a", 1.0)
    assert copied.leftBarline.type == "heavy"
    assert copied.leftBarline is not measure.leftBarline
    assert [n.name for n in copied.notes] == ["C"]


def test_provided_add_variant_takes_measures(tmp_path):
    """Provided, `addVariant` builds a variant of measures: the package's
    own streams, music21's not being there to build."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import note, stream, variant
s = stream.Part([stream.Measure([note.Note('C', type='whole')])])
reading = stream.Stream([stream.Measure([note.Note('D', type='whole')])])
variant.addVariant(s, 0.0, reading, variantName='alt')
v = s.getElementsByClass(variant.Variant).first()
print(v.groups, type(v._stream[0]).__name__, v._stream[0].notes[0].name)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["['alt'] Measure D"]


def test_music21s_abstract_scales_build_their_networks():
    """The subclasses of `AbstractScale` build music21's networks: the
    diatonic modes compare by network, the cyclical and octave-repeating
    ones keep their steps, and a concrete scale stands on any of them."""
    major, ionian = m.AbstractDiatonicScale("major"), m.AbstractDiatonicScale("Ionian")
    assert major == ionian and major != m.AbstractDiatonicScale("lydian")
    assert (major.type, ionian.mode, major.octaveDuplicating) == ("Abstract diatonic", "ionian", True)
    assert m.AbstractOctatonicScale() == m.AbstractOctatonicScale()
    assert [i.name for i in m.AbstractOctaveRepeatingScale(["M3"]).intervalList] == ["M3", "m6"]
    assert m.AbstractCyclicalScale(["M3"]).getDegreeMaxUnique() == 3
    assert not m.AbstractCyclicalScale(["P5"]).octaveDuplicating

    octatonic = m.OctatonicScale("C", mode=2)
    octatonic.abstract = m.AbstractOctatonicScale(mode=1)
    assert str(octatonic.pitchFromDegree(2)) == "D-4"

    blues = m.WeightedHexatonicBlues("c4")
    assert blues.type == "Weighted Hexatonic Blues"
    assert str(blues.pitchFromDegree(4)) == "F#4"
    assert str(blues.nextPitch("f4", randomGenerator=lambda: 0.75)) == "F#4"
    assert str(blues.nextPitch("f4", randomGenerator=lambda: 0.25)) == "G4"


def test_provided_noteworthy_reads_through_the_crate(tmp_path):
    """Provided, `music21.noteworthy` has music21's tables, a translator
    that reads `.nwctxt` lines through the crate and spells staff
    positions, and a converter with music21's byte readers."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import noteworthy, stream
from music21.noteworthy import binaryTranslate, constants, dictionaries, translate
print(constants.ClefNames[1], dictionaries.dictionaryBass[3], noteworthy.translate is not None)
nwt = translate.NoteworthyTranslator()
nwt.currentClef = 'BASS'
print(nwt.getStepAndOctaveFromPosition(3), nwt.getMultiplePitchesFromPositionInfo('1,b3,5^'))
s = nwt.parseList(['|AddStaff|', '|Clef|Type:Treble', '|Note|Dur:4th|Pos:0'])
print(type(s).__name__, [n.nameWithOctave for n in s.recurse().notes])
nwcc = binaryTranslate.NWCConverter()
nwcc.fileContents = b'\\x02\\x01\\xff\\x00ab\\x00'
print(nwcc.readLEShort(), nwcc.byteToSignedInt(), nwcc.readToNUL(), nwcc.readToNUL(False), nwcc.parsePosition)
nwt = translate.NoteworthyTranslator()
nwt.currentMeasure = stream.Measure()
nwt.createClef({'Type': 'Bass', 'OctaveShift': 'Octave Down'})
nwt.translateNote({'Dur': 'Half', 'Pos': '#-3^'})
print(nwt.currentClef, list(nwt.currentMeasure), nwt.currentPosition(), nwt.tiedSteps)
nwcc = binaryTranslate.NWCConverter()
nwcc.version = 201
nwcc.fileContents = b'\\x00\\x00\\x00\\x03\\x00\\x00\\x00'
clef = binaryTranslate.NWCObject(parserParent=nwcc)
clef.parse()
print(clef.type, clef.dumpMethod(clef), nwcc.parsePosition)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "Bass G True",
        "('G', 3) [<music21.pitch.Pitch E3>, <music21.pitch.Pitch G-3>, <music21.pitch.Pitch B3>]",
        "Score ['B4']",
        "258 -1 b'' b'ab' 4",
        "BASS8dw [<music21.clef.Bass8vbClef>, <music21.note.Note A#>] 2.0 "
        "{('A', 1): (<music21.stream.Measure 0 offset=0.0>, 2.0)}",
        "Clef |Clef|Type:Tenor| 7",
    ]


def test_metadata_is_shown_as_music21_shows_it():
    """music21 gives `Metadata` no repr of its own: it is shown by its
    address, whatever its title, and a score's `show('text')` lists it
    so."""
    import re

    for made in (m.Metadata(), m.Metadata(title="Jingle Bells")):
        assert re.fullmatch(r"<music21\.metadata\.Metadata object at 0x[0-9a-f]+>", repr(made))


def test_provided_noteworthy_translator_state_is_settable(tmp_path):
    """Provided, code written for music21 sets the translator's placing
    state directly, as music21's own `createStaff` does, and the
    translator goes on from what it was set to."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import note, stream
from music21.noteworthy import translate
nwt = translate.NoteworthyTranslator()
m = stream.Measure()
nwt.currentMeasure = m
nwt.translateNote({'Dur': '4th', 'Pos': '1^'})
nwt.tiedSteps = {}
nwt.openSlurs = []
nwt.translateNote({'Dur': '4th', 'Pos': '1'})
print(nwt.tiedSteps, nwt.openSlurs, [n.tie for n in m.notes])
nwt.positionMeasure = m
nwt.measurePosition = 3.0
nwt.translateRest({'Dur': '4th'})
print(nwt.positionMeasure is m, nwt.measurePosition, m.notesAndRests.last().offset)
nwt.positionMeasure = None
print(nwt.positionMeasure, nwt.currentPosition())
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "{} [] [<music21.tie.Tie start>, None]",
        "True 4.0 3.0",
        "None 4.0",
    ]


def test_provided_musicxml_exports_as_music21_does(tmp_path):
    """Provided, `musicxml.m21ToXml` writes a pitch as a whole document,
    a note alone as the `<note>` its measure writes (appending it, as
    music21's exporter does), and an empty score as music21's blank
    page; `xmlObjects` and `helpers` carry music21's names."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import musicxml, note, pitch
from music21.musicxml import helpers, m21ToXml, xmlObjects
print({'helpers', 'm21ToXml', 'partStaffExporter', 'xmlObjects'} <= set(musicxml.__all__))
out = m21ToXml.GeneralObjectExporter(pitch.Pitch('D#4')).parse().decode('utf-8')
print('<alter>1</alter>' in out, out.count('<measure '))
MEX = m21ToXml.MeasureExporter()
MEX.dump(MEX.noteToXml(note.Note('E-5', quarterLength=0.5)))
print(len(MEX.xmlRoot))
SX = m21ToXml.ScoreExporter()
print(SX.parse().find('work/work-title').text)
error = xmlObjects.MusicXMLExportException('too short')
error.partName = 'Trumpet'
error.measureNumber = '1'
print(error, issubclass(m21ToXml.MusicXMLExportException, music21_rs._provide.Music21Exception))
print(xmlObjects.booleanToYesNo(5), xmlObjects.isValidXSDID('4sad'))
print(helpers.measureNumberComesBefore('23', '23a'), m21ToXml.typeToMusicXMLType('longa'))
print([cls.__name__ for cls in m21ToXml.ScoreExporter.__mro__])
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True",
        "True 1",
        "<note>",
        "  <pitch>",
        "    <step>E</step>",
        "    <alter>-1</alter>",
        "    <octave>5</octave>",
        "  </pitch>",
        "  <duration>5040</duration>",
        "  <type>eighth</type>",
        "  <accidental>flat</accidental>",
        "</note>",
        "1",
        "This Page Intentionally Left Blank",
        "In part (Trumpet), measure (1): too short True",
        "yes False",
        "True long",
        "['ScoreExporter', 'XMLExporterBase', 'PartStaffExporterMixin', 'object']",
    ]


def test_provided_musicxml_writes_a_dynamics_style_and_a_signatures_mode(tmp_path):
    """Provided, a dynamic's style moves it as music21 writes it
    (`relative-y` beside the default place), and a key signature given a
    mode writes it, as music21's `dynamicToXml` and `keySignatureToXml`
    docstrings show."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import dynamics, key
from music21.musicxml import m21ToXml
ppp = dynamics.Dynamic('ppp')
ppp.style.relativeY = -10
MEX = m21ToXml.MeasureExporter()
print(MEX.dynamicToXml(ppp).find('direction-type/dynamics').attrib)
ks = key.KeySignature(-3)
print(getattr(ks, 'mode', None))
ks.mode = 'major'
print(MEX.keySignatureToXml(ks).find('mode').text)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "{'default-x': '-36', 'default-y': '-80', 'relative-y': '-10'}",
        "None",
        "major",
    ]


def test_provided_musicxml_writes_a_numeral_as_a_harmony(tmp_path):
    """Provided, a Roman numeral not written as its chord is a MusicXML 4
    `<harmony>` holding a `<numeral>`, which takes no time: the next one
    is moved to with a `<forward>`, as music21's
    `test_roman_musicxml_two_kinds` and `romanNumeralToXml` show."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import roman, stream
from music21.musicxml import m21ToXml
rn1 = roman.RomanNumeral('I', 'C')
rn1.duration.type = 'half'
rn2 = roman.RomanNumeral('V', 'C')
rn2.duration.type = 'half'
m = stream.Measure()
m.insert(0.0, rn1)
m.insert(2.0, rn2)
rn1.writeAsChord = False
rn2.writeAsChord = False
out = m21ToXml.GeneralObjectExporter().parse(m).decode('utf-8')
print('<numeral' in out, '<forward>' in out, '<chord' in out, '<rest' in out)
complexRn = roman.RomanNumeral('#iio65', 'e-')
complexRn.followsKeyChange = True
complexRn.writeAsChord = False
MEX = m21ToXml.MeasureExporter()
MEX.dump(MEX.romanNumeralToXml(complexRn))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True True False False",
        "<harmony>",
        "  <numeral>",
        '    <numeral-root text="#iio65">2</numeral-root>',
        '    <numeral-alter location="left">1.0</numeral-alter>',
        "    <numeral-key>",
        "      <numeral-fifths>-6</numeral-fifths>",
        "      <numeral-mode>minor</numeral-mode>",
        "    </numeral-key>",
        "  </numeral>",
        "  <kind>diminished-seventh</kind>",
        "  <inversion>1</inversion>",
        "</harmony>",
    ]


def test_provided_metadata_properties_and_exporter_steps(tmp_path):
    """Provided, `metadata.properties` holds music21's vocabulary as
    `PropertyDescription` dataclasses and its lookup tables, and the
    exporter's style, spanner and staff-group steps answer as music21's."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import dynamics, expressions, layout, spanner, stream
from music21.metadata import properties
from music21.musicxml import m21ToXml
from xml.etree.ElementTree import fromstring as EL
print(len(properties.STANDARD_PROPERTY_DESCRIPTIONS), properties.UNIQUE_NAME_TO_NAMESPACE_NAME['title'])
print(properties.MUSIC21_WORK_ID_TO_UNIQUE_NAME['date'], properties.UNIQUE_NAME_TO_VALUE_TYPE['composer'].__name__)
XB = m21ToXml.XMLExporterBase()
mx = EL('<text>hi</text>')
te = expressions.TextExpression('hi!')
te.style.fontStyle = 'bolditalic'
XB.setFont(mx, te)
XB.dump(mx)
ssp = m21ToXml.MeasureExporter._spannerStartParameters
print(ssp('Ottava', spanner.Ottava(type='8va')), ssp('DynamicWedge', dynamics.Crescendo()))
s = stream.Score()
staves = []
for name in ('a', 'b'):
    staff = stream.PartStaff(id=name)
    staff.insert(0, stream.Measure())
    staves.append(staff)
    s.insert(0, staff)
s.insert(0, layout.StaffGroup(staves))
SX = m21ToXml.ScoreExporter(s)
print(len(SX.joinableGroups()))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "131 dcterms:title",
        "dateCreated Contributor",
        '<text font-style="italic" font-weight="bold">hi</text>',
        "{'type': 'down', 'size': 8} {'type': 'crescendo', 'spread': 0}",
        "1",
    ]


def test_provided_musicxml_joins_staves_in_steps_and_writes_frames(tmp_path):
    """Provided, the part-staff mixin's steps join a piano's staves over
    ElementTree as the writer joins them, a fret board is a `<frame>`, and
    a score's `StreamStyle` is written into its `<defaults>`."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import clef, layout, meter, note, stream, tablature
from music21.musicxml import m21ToXml, partStaffExporter
from xml.etree.ElementTree import fromstring as EL
s = stream.Score()
staves = []
for c in (clef.TrebleClef(), clef.BassClef()):
    staff = stream.PartStaff()
    m = stream.Measure(number=1)
    m.append([c, meter.TimeSignature('4/4'), note.Note(type='whole')])
    staff.append(m)
    staves.append(staff)
    s.insert(0, staff)
s.insert(0, layout.StaffGroup(staves))
SX = m21ToXml.ScoreExporter(s)
SX.scorePreliminaries()
SX.parsePartlikeScore()
SX.postPartProcess()
root = SX.xmlRoot
print(len(SX.partExporterList), len(root.findall('part')), len(root.findall('part/measure/note/staff')))
print(root.find('part/measure/attributes/staves').text)
measure = EL('<measure number="3"><note><staff>1</staff></note></measure>')
try:
    partStaffExporter.addStaffTags(measure, 2, tagList=['note'])
except m21ToXml.MusicXMLExportException as error:
    print(error)
MEX = m21ToXml.MeasureExporter()
board = tablature.GuitarFretBoard(fretNotes=[tablature.FretNote(1, 2, 2), tablature.FretNote(3, 2, 1)])
frame = MEX.fretBoardToXml(board)
print(frame.find('frame-strings').text, [n.find('string').text for n in frame.findall('frame-note')])
s.style.lineWidths.append(('beam', 5.0))
print(m21ToXml.ScoreExporter(s).styleToXmlAppearance().find('line-width').text)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "1 1 2",
        "2",
        "In part (), measure (3): Attempted to create a second <staff> tag",
        "6 ['3', '1']",
        "5.0",
    ]


def test_provided_pedal_objects_and_chord_with_fret_board(tmp_path):
    """Provided, music21's pedal objects and `ChordWithFretBoard` exist, and
    the exporter writes them as music21's `pedalObjectToXml` and
    `chordWithFretBoardToXml` do."""
    code = """
import music21_rs
music21_rs.provide_music21()
from music21 import expressions, tablature
from music21.musicxml import m21ToXml
pm = expressions.PedalMark()
po = expressions.PedalBounce()
pm.addSpannedElements(po)
pm.pedalForm = expressions.PedalForm.Line
pm.pedalType = expressions.PedalType.Sustain
print(po, pm.pedalForm.value)
MEX = m21ToXml.MeasureExporter()
print(MEX.pedalObjectToXml(po).find('direction-type/pedal').attrib)
notes = [tablature.FretNote(1, 2, 2), tablature.FretNote(3, 2, 1)]
chord = tablature.ChordWithFretBoard('DM', numStrings=6, fretNotes=notes)
chord.tuning = tablature.GuitarFretBoard().tuning
print(chord, chord.getPitches()[-1])
harmony = MEX.chordWithFretBoardToXml(chord)
print(harmony.find('kind').text, harmony.find('frame/frame-strings').text)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "<music21.expressions.PedalBounce uninserted> line",
        "{'line': 'yes', 'type': 'change'}",
        "<music21.tablature.ChordWithFretBoard DM> F#4",
        "major 6",
    ]


def test_a_chord_symbol_subclass_names_its_own_module():
    """A subclass of `ChordSymbol` shows the module it lives in, as music21's
    repr does, rather than `music21.harmony`."""

    class Labelled(m.ChordSymbol):
        pass

    # music21's repr names the class by its qualified name.
    Labelled.__module__ = "music21.tablature"
    Labelled.__qualname__ = "Labelled"
    assert repr(Labelled("D")).startswith("<music21.tablature.Labelled D")


def test_provided_xmltom21_reads_one_element_at_a_time(tmp_path):
    """music21's `MeasureParser` steps read an ElementTree element each, a
    measure whole, and a part with its name in what it refuses."""
    code = """
import music21_rs
music21_rs.provide_music21()
from xml.etree.ElementTree import fromstring as EL
from music21 import clef
from music21.musicxml.xmlToM21 import (
    MeasureParser, PartParser, MusicXMLImportException,
)
mp = MeasureParser()
c = mp.xmlToClef(EL('<clef><sign>G</sign><line>2</line>'
                    '<clef-octave-change>-1</clef-octave-change></clef>'))
print(isinstance(c, clef.Treble8vbClef))
print(mp.xmlToPitch(EL('<note><pitch><step>E</step><alter>-1</alter>'
                       '<octave>4</octave></pitch></note>')))
mp = MeasureParser(EL('<measure number="12b"><note><rest/><duration>40320</duration></note></measure>'))
mp.parse()
print(mp.restAndNoteCount['rest'], mp.fullMeasureRest, mp.measureNumber, mp.numberSuffix)
mp = MeasureParser()
mp.lastClefs[1] = clef.Treble8vbClef()
r = mp.xmlToRest(EL('<note><rest><display-step>B</display-step>'
                    '<display-octave>3</display-octave></rest>'
                    '<duration>5</duration><type>eighth</type></note>'))
print(r.stepShift)
pp = PartParser(mxPart=EL('<part><measure><note><type>thirty-tooth</type></note></measure></part>'),
                mxScorePart=EL('<score-part><part-name>Elec.</part-name></score-part>'))
try:
    pp.parse()
except MusicXMLImportException as error:
    print(error)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "True",
        "E-4",
        "1 True 12 b",
        "0",
        "In part (Elec.), measure (0): found unknown MusicXML type: thirty-tooth",
    ]


def test_make_beams_in_place_beams_the_notes_held():
    """`makeBeams(inPlace=True)` beams the stream's own notes and hands
    back nothing, as music21's does."""
    measure = m.Measure()
    first = m.Note(64, quarterLength=0.25)
    second = m.Note(67, quarterLength=0.25)
    measure.append(m.TabClef())
    measure.append(m.TimeSignature("4/4"))
    measure.append(first)
    measure.append(second)
    assert measure.makeBeams(inPlace=True) is None
    assert first.stemDirection == "down"
    assert [beam.type for beam in first.beams] == ["start", "start"]
    assert [beam.type for beam in second.beams] == ["stop", "stop"]


def test_repeat_bracket_numbers_as_music21_does():
    """`spanner.RepeatBracket` keeps the endings it marks in `numberRange`
    and writes them back as music21 does."""
    measure = m.Measure()
    bracket = m.RepeatBracket(measure, number=1)
    assert bracket.number == "1"
    assert bracket.getSpannedElements() == [measure]
    bracket.number = "1-3"
    assert bracket.numberRange == [1, 2, 3]
    bracket.number = [2, 3]
    assert bracket.number == "2, 3"
    bracket.number = "1, 2, 3"
    assert bracket.number == "1-3"
    bracket.number = "1, 2, 3, 7"
    assert bracket.number == "1, 2, 3, 7"
    assert m.RepeatBracket().numberRange == [0]
    assert m.RepeatBracket().number == ""
    with pytest.raises(m.SpannerException):
        bracket.number = "x"


def test_a_chord_symbol_read_keeps_inversion_placement_and_steps():
    """A `<harmony>` read keeps where it is drawn, its added steps and
    its inversion, as music21's reader does."""
    harmony = (
        '<harmony placement="below"><root><root-step>C</root-step></root>'
        "<kind>major</kind><inversion>1</inversion>"
        "<degree><degree-value>9</degree-value><degree-alter>0</degree-alter>"
        "<degree-type>add</degree-type></degree></harmony>"
    )
    document = (
        '<score-partwise><part-list><score-part id="P1"/></part-list>'
        '<part id="P1"><measure number="1"><attributes><divisions>1</divisions>'
        "</attributes>" + harmony + "<note><pitch><step>C</step><octave>4</octave>"
        "</pitch><duration>4</duration><type>whole</type></note></measure></part>"
        "</score-partwise>"
    )
    symbol = m.from_musicxml(document).recurse().getElementsByClass(m.ChordSymbol).first()
    assert symbol.placement == "below"
    assert symbol.inversion() == 1
    assert [step.degree for step in symbol.getChordStepModifications()] == [9]


def test_a_score_read_keeps_its_staff_groups_and_system_breaks():
    """A score read keeps its `<part-group>` as a `StaffGroup` among its
    elements and each `<print new-system>` as a `SystemLayout` in its
    measure, as music21's reader does: bwv66.6 has one and eight."""
    corpus = pathlib.Path(__file__).resolve().parents[2] / "music21" / "music21" / "corpus"
    path = corpus / "bach" / "bwv66.6.mxl"
    if not path.is_file():
        pytest.skip("music21's submodule is not checked out")
    import zipfile

    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if not n.startswith("META"))
        score = m.from_musicxml(archive.read(name).decode("utf-8"))
    groups = [e for e in score.elements if type(e).__name__ == "StaffGroup"]
    assert len(groups) == 1
    assert len(groups[0].getSpannedElements()) == 4
    layouts = [e for e in score.recurse() if type(e).__name__ == "SystemLayout"]
    assert len(layouts) == 8
    assert all(layout.isNew for layout in layouts)


def test_provided_xmltom21_keeps_state_and_style_between_steps(tmp_path):
    """music21's parsers carry tuplets from one note to the next, read an
    encoding, layouts and the style attributes of any element, and keep
    a part's last measure, as music21's docstrings show."""
    code = """
import warnings
import music21_rs
music21_rs.provide_music21()
from xml.etree.ElementTree import fromstring as EL
from music21 import base, duration, expressions, metadata, meter, note, stream
from music21.musicxml.xmlToM21 import (
    MeasureParser, MusicXMLImporter, PartParser, MusicXMLWarning, XMLParserBase,
)
def tupletNote(kind):
    return EL('<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration>'
              '<type>eighth</type><time-modification><actual-notes>3</actual-notes>'
              '<normal-notes>2</normal-notes></time-modification>'
              f'<notations><tuplet type="{kind}"/></notations></note>')
MP = MeasureParser()
print([MP.xmlToTuplets(tupletNote(kind))[0].type for kind in ('start', 'stop')])
XP = XMLParserBase()
m21Obj = base.Music21Object()
XP.setStyleAttributes(EL('<a x="20.1" y="10.0" z="yes" />'), m21Obj, ('w', 'x', 'y', 'z'),
                      ('justify', 'absoluteX', 'absoluteY', 'hideObjectOnPrint'))
print(m21Obj.style.absoluteX, m21Obj.style.absoluteY, m21Obj.style.hideObjectOnPrint)
te = expressions.TextExpression('hi!')
XP.setFont(EL('<text font-family="Courier,monospaced" font-size="24" font-weight="bold" />'), te)
print(te.style.fontFamily, te.style.fontSize, te.style.fontWeight)
n = note.Note('C#4')
XP.setPrintObject(EL('<note print-object="no"/>'), n)
print(n.style.hideObjectOnPrint)
pl = MP.xmlPrintToPageLayout(EL('<print new-page="yes" page-number="5"><page-layout>'
                                '<page-height>4000</page-height></page-layout></print>'))
print(pl.isNew, pl.pageNumber, pl.pageHeight)
sl = MP.xmlPrintToSystemLayout(EL('<print new-system="yes"><system-layout>'
                                  '<system-distance>55</system-distance></system-layout></print>'))
print(sl.isNew, sl.distance)
MI = MusicXMLImporter()
md = metadata.Metadata()
MI.processEncoding(EL('<encoding><software>Finale v26.3 for Mac</software>'
                      '<supports attribute="new-page" element="print" type="yes" value="yes"/>'
                      '</encoding>'), md)
print(MI.applyFinaleWorkarounds, MI.definesExplicitSystemBreaks, MI.definesExplicitPageBreaks,
      'Finale v26.3 for Mac' in md.software)
pp = PartParser()
m = stream.Measure(number=4)
m.numberSuffix = 'b'
pp.setLastMeasureInfo(m)
print(pp.lastMeasureNumber, pp.lastNumberSuffix, pp.lastTimeSignature)
m = stream.Measure([meter.TimeSignature('6/8'), note.Note(duration=duration.Duration(3 + 3 / 480))])
pp = PartParser()
pp.lastMeasureOffset = 21.0
pp.setLastMeasureInfo(m)
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    pp.adjustTimeAttributesFromMeasure(m)
print(pp.lastMeasureOffset, [w.category is MusicXMLWarning for w in caught])
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "['start', 'stop']",
        "20.1 10 True",
        "['Courier', 'monospaced'] 24 bold",
        "True",
        "True 5 4000",
        "True 55",
        "True False True True",
        "4 b <music21.meter.TimeSignature 4/4>",
        "24.0 [True]",
    ]


def test_core_insert_and_elements_changed_are_music21s():
    """music21's readers put elements in with `coreInsert` and then call
    `coreElementsChanged`; a stream here takes both."""
    measure = m.Measure()
    note = m.Note("D4")
    measure.coreInsert(1.0, note)
    measure.coreElementsChanged()
    assert measure.elementOffset(note) == 1.0
    assert list(measure.notes) == [note]


def test_a_measures_left_barline_is_listed_where_music21_lists_it():
    """`show('text')` lists a measure's left barline at nought among what
    stands there, by its sort order, as music21 holds it."""
    measure = m.Measure()
    measure.insert(0.0, m.TextExpression("G"))
    measure.append(m.Note("A4"))
    measure.leftBarline = m.Barline("regular")
    lines = measure.recurseRepr().splitlines()
    assert lines == [
        "{0.0} <music21.expressions.TextExpression 'G'>",
        "{0.0} <music21.bar.Barline type=regular>",
        "{0.0} <music21.note.Note A>",
    ]


def test_a_noteworthy_endings_bracket_stands_where_music21_appends_it():
    """music21's NoteWorthy reader appends a `RepeatBracket` to the part
    as the ending's last measure starts; its MusicXML reader puts one at
    nought."""
    path = (
        pathlib.Path(__file__).resolve().parents[2]
        / "music21" / "music21" / "noteworthy" / "jingle_v175.nwc"
    )
    if not path.is_file():
        pytest.skip("music21's submodule is not checked out")
    from music21_rs import converter

    part = converter.parse(str(path)).parts[0]
    brackets = [e for e in part.elements if type(e).__name__ == "RepeatBracket"]
    assert [part.elementOffset(bracket) for bracket in brackets] == [28.0]
    assert [measure.number for measure in brackets[0].getSpannedElements()] == [5, 6]


def test_a_rehearsal_mark_counts_on_as_music21s_does():
    """`expressions.RehearsalMark` keeps its content as given and counts on
    in the numbering it reads in; a score read keeps its marks."""
    assert repr(m.RehearsalMark("B")) == "<music21.expressions.RehearsalMark 'B'>"
    assert m.RehearsalMark("Z").nextContent() == "AA"
    assert m.RehearsalMark("IV").nextContent() == "V"
    assert m.RehearsalMark(7).nextContent() == 8
    assert m.RehearsalMark("I", numbering="alphabetical").nextContent() == "J"
    assert m.RehearsalMark("IV", numbering="roman").nextMark().numbering == "roman"
    assert m.RehearsalMark._getNumberingFromContent("CI") == "roman"
    with pytest.raises(m.ExpressionException):
        m.RehearsalMark("A", numbering="greek")
    document = (
        '<score-partwise><part-list><score-part id="P1"/></part-list>'
        '<part id="P1"><measure number="1"><attributes><divisions>1</divisions>'
        "</attributes><direction><direction-type><rehearsal>A</rehearsal>"
        "</direction-type></direction><note><pitch><step>C</step><octave>4</octave>"
        "</pitch><duration>4</duration><type>whole</type></note></measure></part>"
        "</score-partwise>"
    )
    marks = m.from_musicxml(document).recurse().getElementsByClass(m.RehearsalMark)
    assert [mark.content for mark in marks] == ["A"]


def test_provided_xmltom21_warns_of_a_key_outside_the_percussion_map(tmp_path):
    """A `<midi-unpitched>` key outside General MIDI's map is read as a bare
    unpitched instrument with a `MusicXMLWarning`, as music21 warns."""
    code = """
import warnings
import music21_rs
music21_rs.provide_music21()
from xml.etree.ElementTree import fromstring as EL
from music21.musicxml.xmlToM21 import PartParser, MusicXMLWarning
scorePart = EL('<score-part id="P4"><part-name>Hi-Hat Rim</part-name>'
               '<score-instrument id="P4-I23"><instrument-name>Hi-Hat Rim</instrument-name>'
               '</score-instrument><midi-instrument id="P4-I23"><midi-channel>10</midi-channel>'
               '<midi-unpitched>23</midi-unpitched></midi-instrument></score-part>')
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    unp = PartParser().getDefaultInstrument(scorePart)
print([(w.category is MusicXMLWarning, str(w.message)) for w in caught])
print(type(unp).__name__, unp.percMapPitch)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "[(True, '22 does not map to a valid instrument!')]",
        "UnpitchedPercussion 22",
    ]


def test_provided_direction_types_build_spanners_between_calls(tmp_path):
    """`xmlDirectionTypeToSpanners` keeps a part's spanners from one call to
    the next, as music21's spanner bundle does: a wedge begun, then ended
    on the last note; a bracket's heights; a pedal's bounce and gaps."""
    code = """
import music21_rs
music21_rs.provide_music21()
from xml.etree.ElementTree import fromstring as EL
from music21 import note
from music21.musicxml.xmlToM21 import MeasureParser
MP = MeasureParser()
n1 = note.Note('D4')
MP.nLast = n1
print(MP.xmlDirectionTypeToSpanners(EL('<wedge type="crescendo" number="2"/>')))
print(MP.xmlDirectionTypeToSpanners(EL('<wedge type="stop" number="2"/>')), list(MP.spannerBundle))
mp = MeasureParser()
line = mp.xmlDirectionTypeToSpanners(
    EL('<bracket type="start" line-end="down" end-length="12.5" number="1"></bracket>'))[0]
mp.xmlDirectionTypeToSpanners(
    EL('<bracket type="stop" line-end="down" end-length="12.5" number="1"></bracket>'))
print(line.startHeight, line.endHeight)
MP = MeasureParser()
MP.nLast = n1
pedal = MP.xmlDirectionTypeToSpanners(EL('<pedal type="sostenuto" sign="yes" number="2"/>'), 1, 0.5)[0]
for kind, at in (('resume', 0.5), ('change', 1.0), ('discontinue', 2.0), ('resume', 3.5), ('stop', 4.0)):
    MP.xmlDirectionTypeToSpanners(EL(f'<pedal type="{kind}" line="yes" number="2"/>'), 1, at)
print(pedal.pedalForm, pedal.getFirst(), pedal.getLast() is n1)
print(MP.stream.elements)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "[<music21.dynamics.Crescendo>]",
        "[] [<music21.dynamics.Crescendo <music21.note.Note D>>]",
        "12.5 12.5",
        "symbolline <music21.expressions.PedalBounce at 1.0> True",
        "(<music21.expressions.PedalBounce at 1.0>, <music21.expressions.PedalGapStart at 2.0>,"
        " <music21.expressions.PedalGapEnd at 3.5>)",
    ]


def test_provided_xmltom21_reads_notation_spanners_keys_voices_and_credits(tmp_path):
    """The rest of music21's per-element steps: slurs and tremolos kept
    between notes, a key's octaves and steps, a measure's voices, credits
    and rights, bends and harmonics, and styles drawn as music21's."""
    code = """
import music21_rs
music21_rs.provide_music21()
from xml.etree.ElementTree import fromstring as EL
from music21 import base, expressions, key, note, spanner
from music21.musicxml.xmlToM21 import MeasureParser, MusicXMLImporter, XMLParserBase
MP = MeasureParser()
n1, n2 = note.Note('C4'), note.Note('D4')
MP.xmlNotationsToSpanners(EL('<notations><slur type="start" number="1"/></notations>'), n1)
slur = MP.xmlOneSpanner(EL('<slur type="stop" number="1"/>'), n2, spanner.Slur)
print(slur, slur.completeStatus, len(MP.spannerBundle))
print(MP.xmlToTremolo(EL('<tremolo type="start">2</tremolo>'), n1))
ks = key.KeySignature(-4)
MP.mxKeyOctaves(EL('<key><fifths>-4</fifths><key-octave number="1">3</key-octave></key>'), ks)
print(ks.alteredPitches[0])
print(MP.nonTraditionalKeySignature(EL('<key><key-step>G</key-step><key-alter>1</key-alter>'
                                       '<key-accidental>sharp</key-accidental></key>')))
MP = MeasureParser()
MP.mxMeasure = EL('<measure><note><voice>1</voice></note><forward><voice>2</voice></forward></measure>')
MP.updateVoiceInformation()
print(sorted(MP.voiceIndices), MP.useVoices, len(MP.stream))
MI = MusicXMLImporter()
print(repr(MI.creatorToContributor(EL('<creator type="composer">Beethoven, Ludwig van</creator>'))))
print(repr(MI.rightsToCopyright(EL('<rights type="owner">CC-SA-BY</rights>'))))
print(repr(MI.xmlCreditToTextBox(EL('<credit><credit-words/></credit>'))))
a = MP.xmlTechnicalToArticulation(EL('<bend><bend-alter>-1</bend-alter><with-bar>dip</with-bar></bend>'))
print(a.withBar, MP.xmlTechnicalToArticulation(EL('<harmonic><sounding-pitch/></harmonic>')).pitchType)
a = MP.xmlToArticulation(EL('<doit dash-length="2" line-shape="curved"/>'))
print(a.style.dashLength, a.style.lineShape)
try:
    base.Music21Object().style.justify
except AttributeError as error:
    print(error)
lyric = note.Lyric()
MP.xmlToLyric(EL('<lyric color="red"><text>word</text></lyric>'), lyric)
print(lyric.style.color)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "<music21.spanner.Slur <music21.note.Note C><music21.note.Note D>> True 1",
        "<music21.expressions.TremoloSpanner <music21.note.Note C>>",
        "B-3",
        "<music21.key.KeySignature of pitches: [G#]>",
        "['1', '2'] True 2",
        "<music21.metadata.primitives.Contributor composer:Beethoven, Ludwig van>",
        "<music21.metadata.primitives.Copyright CC-SA-BY>",
        "<music21.text.TextBox ''>",
        "dip sounding",
        "2 curved",
        "'Style' object has no attribute 'justify'",
        "red",
    ]


def test_provided_style_attributes_take_their_names_in_camel_case(tmp_path):
    """Given no music21 names, `setStyleAttributes` and
    `_setAttributeFromTagText` write each MusicXML name in camel case."""
    code = """
import music21_rs
music21_rs.provide_music21()
from xml.etree.ElementTree import fromstring as EL
from music21 import expressions, pitch
from music21.musicxml import xmlToM21
te = expressions.TextExpression('hi')
xmlToM21.XMLParserBase().setStyleAttributes(EL('<words font-size="9"/>'), te, ('font-size',))
acc = pitch.Accidental()
xmlToM21._setAttributeFromTagText(acc, EL('<accidental><alter>-2</alter></accidental>'), 'alter',
                                  transform=float)
print(te.style.fontSize, acc.alter)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["9 -2.0"]


def test_a_pickle_names_the_thawing_function_by_the_package():
    """A pickle names `_thawed` by the package, `music21_rs`, which every
    build has, not by the extension module inside the wheel: one written by
    the wheel is read back where the crate is linked in under that name."""
    import pickle

    s = m.Stream()
    s.append(m.Note("C4"))
    data = pickle.dumps(s)
    assert b"music21_rs.music21_rs" not in data
    assert pickle.loads(data)[0].nameWithOctave == "C4"


def test_a_note_read_keeps_its_fermata():
    """A `<fermata>` read stays on the package's note as a `Fermata` with
    its type and shape, beside the note's ornaments."""
    document = (
        '<score-partwise><part-list><score-part id="P1"/></part-list>'
        '<part id="P1"><measure><attributes><divisions>1</divisions></attributes>'
        "<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration>"
        '<type>quarter</type><notations><fermata type="upright">angled</fermata>'
        "<ornaments><turn/></ornaments></notations></note></measure></part></score-partwise>"
    )
    held = m.from_musicxml(document).recurse().notes.first().expressions
    assert [type(e).__name__ for e in held] == ["Fermata", "Turn"]
    assert (held[0].type, held[0].shape) == ("upright", "angled")


def test_an_element_answers_its_id_as_music21s_does():
    """Every element has music21's `id`: the one given, or else a number
    of its own."""
    interval = m.Interval("M2")
    assert isinstance(interval.id, int)
    interval.id = "x"
    assert interval.id == "x"
    note = m.Note("C4")
    note.id = "n2"
    assert note.id == "n2"


def test_provided_xmltom21_reads_meters_modulations_details_and_graces(tmp_path):
    """The last of music21's per-element docstrings: a meter of no
    numbers, a metric modulation, staff details, a transposition's id,
    a grace, a level-only comment, unpitched notes in one chord, and a
    rest of several measures filled one rest at a time."""
    code = """
import music21_rs
music21_rs.provide_music21()
from xml.etree.ElementTree import fromstring as EL
from music21 import duration, note, spanner
from music21.musicxml.xmlToM21 import MeasureParser, PartParser, XMLParserBase
MP = MeasureParser()
print(MP.xmlToTimeSignature(EL('<time><senza-misura>0</senza-misura></time>')))
print(MP.xmlToTempoIndication(EL('<metronome><beat-unit>half</beat-unit><beat-unit>quarter</beat-unit></metronome>')))
stl = MP.xmlStaffLayoutFromStaffDetails(EL('<details number="2" print-object="no"><staff-lines>4</staff-lines></details>'))
print(stl.staffLines, stl.staffNumber, stl.hidden)
print(MP.xmlTransposeToInterval(EL('<transpose id="x"><diatonic>-1</diatonic><chromatic>-2</chromatic></transpose>')).id)
c = duration.Duration()
MP.divisions = 10080
print(MP.xmlToDuration(EL('<note><duration>7560</duration><type>eighth</type><dot/></note>'), c), c)
grace = MP.xmlGraceToGrace(EL('<grace slash="no"/>'), note.Note('C4'))
print(grace.duration.slash)
n = note.Note('C#4')
XMLParserBase().setEditorial(EL('<note><level reference="no">ed</level></note>'), n)
print(n.hasEditorialInformation, len(n.editorial.comments), n.editorial.comments[0].levelInformation)
a = EL('<note><unpitched><display-step>A</display-step><display-octave>3</display-octave></unpitched><duration>1</duration><type>quarter</type></note>')
b = EL('<note><chord/><unpitched><display-step>B</display-step><display-octave>3</display-octave></unpitched><duration>1</duration><type>quarter</type></note>')
print(MP.xmlToChord([a, b]))
pp = PartParser()
pp.activeMultiMeasureRestSpanner = spanner.MultiMeasureRest()
pp.multiMeasureRestsToCapture = 2
pp.applyMultiMeasureRest(note.Rest(type='whole'))
pp.applyMultiMeasureRest(note.Rest(type='whole'))
print(pp.activeMultiMeasureRestSpanner, list(pp.stream))
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "<music21.meter.SenzaMisuraTimeSignature 0>",
        "<music21.tempo.MetricModulation <music21.tempo.MetronomeMark Half=None>"
        "=<music21.tempo.MetronomeMark Quarter=None>>",
        "4 2 True",
        "x",
        "None <music21.duration.Duration 0.75>",
        "False",
        "True 1 ed",
        "<music21.percussion.PercussionChord [unpitched[A3] unpitched[B3]]>",
        "None [<music21.spanner.MultiMeasureRest 2 measures>]",
    ]


def test_a_stream_is_indexed_by_a_class():
    """A class, or several, finds those elements all through the stream, as
    music21's `s[note.Note]` does."""
    s = m.Stream()
    s.append(m.Note("C4"))
    s.append(m.Rest())
    voice = m.Voice()
    voice.insert(0.0, m.Note("D4"))
    s.insert(2.0, voice)
    assert [n.name for n in s[m.Note]] == ["C", "D"]
    assert len(s[m.Note, m.Rest]) == 3


def test_provided_graph_works_out_its_data_without_matplotlib(tmp_path):
    """Colours, ticks and the choice of plot are the crate's; a graph that
    would draw refuses, as music21's does, without matplotlib."""
    # Where the wheel is installed, matplotlib may sit beside it; hide it.
    code = """
import sys
sys.modules['matplotlib'] = None
import music21_rs
music21_rs.provide_music21()
from music21 import graph
print(graph.utilities.getColor('Steel Blue'), graph.utilities.getColor([0.5, 0.5, 0.5]))
print(graph.findPlot.getPlotsToMake('scatter', 'pc', 'offset'))
ax = graph.axis.DynamicsAxis()
ax.minValue, ax.maxValue = 3, 4
print(ax.ticks())
try:
    graph.primitives.Graph()
except graph.utilities.GraphException as error:
    print(error)
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "#4682b4 #808080",
        "[<class 'music21.graph.plot.ScatterPitchClassOffset'>]",
        "[(3, '$ppp$'), (4, '$pp$')]",
        "could not find matplotlib, graphing is not allowed",
    ]


def test_provided_graph_plots_a_stream_with_matplotlib(tmp_path):
    """A histogram's data, read off a stream, and its figure drawn."""
    pytest.importorskip("matplotlib")
    code = """
import importlib.util
if importlib.util.find_spec('music21') is not None:
    print('skip')
    raise SystemExit
import music21_rs
music21_rs.provide_music21()
import matplotlib
matplotlib.use('Agg')
from music21 import graph, note, stream
s = stream.Stream([note.Note('C4'), note.Note('E4'), note.Note('C4')])
plot = graph.plot.HistogramPitchSpace(s, doneAction=None)
plot.run()
print(plot.data)
print(plot.axis['x']['ticks'])
print(type(plot.figure).__name__)
"""
    package_root = pathlib.Path(m.__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(package_root), PYTHONIOENCODING="utf-8")
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=tmp_path,
        env=env,
    )
    assert done.returncode == 0, done.stderr
    if done.stdout.strip() == "skip":
        pytest.skip("music21 is installed beside this package")
    assert done.stdout.splitlines() == [
        "[(1, 2, {}), (2, 1, {})]",
        "([1, 2], ['C4', 'E'])",
        "Figure",
    ]


def test_provided_music21_keeps_its_cache_apart(tmp_path):
    """Provided, music21's temporary files, its parsed-score pickles among
    them, go in a directory of the package's own, so music21 itself never
    reads a pickle the package wrote under the same name."""
    code = """
import tempfile, pathlib
import music21_rs
music21_rs.provide_music21()
from music21 import environment
root = pathlib.Path(environment.Environment().getRootTempDir())
print(root.name, root.parent == pathlib.Path(tempfile.gettempdir()) / 'music21')
"""
    done = _run_without_music21(code, tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["music21-rs", "True"]


def test_an_installed_wheel_reads_music21s_own_cached_scores(tmp_path):
    """A score music21 itself parsed and cached reads back whole once the
    wheel is installed: its notes keep their lyrics and pitches. music21
    pickles its own state as a plain dictionary, which has to reach the
    installed classes' properties."""
    pytest.importorskip("music21.stream")
    count = (
        "import tempfile, sys\n"
        f"tempfile.tempdir = {str(tmp_path)!r}\n"
        "import music21_rs\n"
        "if sys.argv[1] == 'install':\n"
        "    music21_rs.install_into_music21()\n"
        "from music21 import corpus\n"
        "s = corpus.parse('handel/rinaldo/lascia_chio_pianga')\n"
        "notes = list(s.recurse().notes)\n"
        "print(len([n for n in notes if n.lyrics]), notes[0].pitches[0].nameWithOctave)\n"
    )
    plain = subprocess.run([sys.executable, "-c", count, "plain"], capture_output=True, text=True)
    assert plain.returncode == 0, plain.stderr
    installed = subprocess.run([sys.executable, "-c", count, "install"], capture_output=True, text=True)
    assert installed.returncode == 0, installed.stderr
    assert installed.stdout.split() == plain.stdout.split()


# How to build each class, and the arguments of one that is not its equal.
# Equality on values is the crate's decision (DECISIONS.md), and music21's.
VALUE_EQUAL = [
    ("Barline", ("double",), ("final",)),
    ("Duration", (1.5,), (1.0,)),
    ("DurationTuple", ("quarter", 0, 1.0), ("half", 0, 2.0)),
    ("Dynamic", ("f",), ("p",)),
    ("Fermata", (), None),
    ("Interval", ("P5",), ("P4",)),
    ("Key", ("C",), ("G",)),
    ("MetronomeMark", (None, 60), (None, 90)),
    ("Mordent", (), None),
    ("Note", ("C4",), ("C#4",)),
    ("PageLayout", (), None),
    ("Pitch", ("C4",), ("C#4",)),
    ("RehearsalMark", ("A",), ("B",)),
    ("Repeat", ("start",), ("end",)),
    ("ScoreLayout", (), None),
    ("SenzaMisuraTimeSignature", ("0",), ()),
    ("StaffLayout", (), None),
    ("SystemLayout", (), None),
    ("TempoText", ("adagio",), ("allegro",)),
    ("TextBox", ("a",), ("b",)),
    ("TextExpression", ("a",), ("b",)),
    ("TimeSignature", ("3/4",), ("4/4",)),
    ("Trill", (), None),
]


@pytest.mark.parametrize("name, given, other", VALUE_EQUAL, ids=lambda value: str(value))
def test_objects_of_one_value_are_equal(name, given, other):
    made = getattr(m, name)
    assert made(*given) == made(*given)
    assert len({made(*given)}) == 1
    if other is not None:
        assert made(*given) != made(*other)


def test_equality_keeps_classes_and_lengths_apart():
    assert m.Trill() != m.Mordent()
    assert m.Dynamic("f") != "f"

    long = m.Fermata()
    long.duration = m.Duration(2.0)
    assert long != m.Fermata()

    in_six = m.TimeSignature("slow 6/8")
    assert in_six != m.TimeSignature("6/8")


def test_what_music21_hashes_is_hashed():
    for name in ("GlobalComment", "IndexedLyric", "Metadata", "MiscTandem", "RichMetadata"):
        assert getattr(m, name).__hash__ is not None, name


def test_an_immutable_value_hashes_as_its_equal():
    quarter = ("quarter", 0, 1.0)
    assert len({m.DurationTuple(*quarter), m.DurationTuple(*quarter)}) == 1


def test_editorials_are_equal_by_what_they_hold():
    assert m.Editorial() == m.Editorial()
    assert m.Editorial(colour="red") != m.Editorial()


def test_only_lilypond_writes_an_opus_to_one_file():
    writes = m.converter.writesUnifiedOpusFiles
    assert writes("lily") and writes("lily.png")
    assert not writes("musicxml") and not writes(None)
    with pytest.raises(m.converter.ConverterException, match="no converter available for format: jpeg"):
        writes("jpeg")
