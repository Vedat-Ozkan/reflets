from __future__ import annotations

import asyncio
import itertools
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import uuid
from dataclasses import asdict, dataclass
from dataclasses import fields as dataclass_fields
from datetime import datetime
from fractions import Fraction
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Awaitable, Callable

from engine import annotate, draft, notes, part_writing, reduce
from engine.annotate import AnnotationError
from engine.annotations import AnnotationList
from engine.render import ScoreError
from engine.score import PositionError, ScoreIndex
from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from reflets import n1x
from reflets.restore import bare_idea, body, marks, target_idea, writable
from reflets.bridge import NOT_RUNNING, PROTO, Bridge, BridgeError, Bridges, NoAnswer, NoDocuments, Refused, chosen, token_file
from reflets.score import END, SCORE_ID, ScoreInfo, appended, bar_labels, bar_start, bars_past_end, build_index, key_at, key_fifths, key_name, parse_info, retimed, unword
from reflets.write import (
    IdeaError,
    add_lines,
    cells,
    compile_idea,
    idea_range,
    meter_reach,
    meter_span,
    occupied,
    parsed,
    recast_view,
    verify,
    verify_bars,
)

if TYPE_CHECKING:
    from reflets.hum import Key

WHOLE_SCORE_TOKENS = 6000
IDEA_COLOUR = "violet"
FIRST_BARS = 16

mcp = MCPServer(
    "reflets",
    title="Reflets",
    instructions=(
        "Reflets connects you to the score open in the user's MuseScore Studio. Call score_info first, then "
        "read_score for the notes. Notes come in N1x: a header line, then the title, composer and one 'P' line per "
        "part; each bar starts 'mN len=' (N as MuseScore numbers it; a later bar with the same number, after a bar "
        "left out of the count or where the numbering restarts, is mNb, then mNc) with fields where they apply: ts= and ks= at a meter or key change, "
        "rep=start|end|both and x= (times played), volta=, bar= (a bar line the user set), break=, jump=, mark=. "
        "Then one 'staff.voice:' line per voice per bar, a bare number "
        "sets the duration in div units per quarter note, '+' joins a chord, 'r' is a rest, a leading 'g' marks "
        "a grace note, a trailing '~' a tie. Pitches are sounding pitches with their spelling (Eb4, not D#4). "
        "Marks stand before the note or rest they fall on, or after one with @ and their offset from the bar start "
        "in div units when they fall inside it: !mf dynamic, \"G7\" chord symbol, x\"…\" expression, s\"…\" staff "
        "text, S\"…\" system text, q60 or q60\"Andante\" tempo in quarter notes per minute, R\"A\" rehearsal mark, "
        "fb\"6/4\" figured bass, pt\"pizz.\" playing technique, clef=bass. Decorations follow their note, rest "
        "or chord in brackets, G5[stacc,acc], Eb4+G4[arp], 24 r[fermata], B3[staff+1] cross-staff; one note's own "
        "in a chord takes a colon, C4:head=x+E4; fingering follows the pitch, C4'1. Braces group notes: "
        "3:2{ 4 C5 D5 E5 } is a tuplet, three notes in the time of two; the numbers inside are the time each note "
        "really takes, in div units, with the ratio already applied, so at div=12 that is an eighth-note triplet "
        "filling one quarter: do not scale them again. [stacc]{ … } gives "
        "every note inside the decoration; a duration number carries across braces. "
        "Lines open just before the note they start on and close just after the note they end with, or with @, "
        "possibly in a later bar: ( ) slur, <( <) and >( >) hairpins, cresc( and dim( lines, ped( pedal, 8va( 8vb( "
        "15ma( octave lines (pitches stay sounding), tr( trill line, line\"…\"( text line, tempo\"rit.\"( tempo change; "
        "a number after the parenthesis pairs two ends that would otherwise pair with another line's, (2 … )2. "
        "A 'staff.voice Ln:' line under a voice line gives verse n's lyrics, one syllable per note, graces and rests "
        "skipped: a trailing '-' continues the word, '_' holds the syllable over the note, '*' marks a note without one. "
        "'m9 = m1' means bar 9 is bar 1 again, every line and field; '2.1 = m1' means this voice line is bar 1's. "
        "check lists part-writing faults such as parallel fifths in chorale-style bars, analyze drafts the harmony, "
        "render shows bars as an image, with check's findings drawn on it if asked; hum records the user humming a line into a staff. checkpoint saves the whole score "
        "under a name, to come back to later; keep saves one too; restore writes chosen bars back as a checkpoint has them. "
        "To try an idea, write it in the same form with propose; it lands in the score in colour as one undo step. "
        "The user listens in MuseScore, then you call keep or discard as they decide. When score_info lists open ideas, "
        "ask the user whether to keep or discard each before moving on. After propose or hum, tell the user in plain "
        "words what was written where, to press Play in MuseScore, then to say keep or discard; give tuning, delay or "
        "timing figures only when they matter. Before you say which note "
        "sounds where, find the bar and count through its voice line from the start of the bar; answers given "
        "at a glance are often wrong."
    ),
)
bridge = Bridges()


class Unchanged(ToolError):
    pass


class Unanswered(ToolError):
    pass


class Reported(ToolError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Proposal:
    label: str
    start_tick: int
    end_tick: int
    tracks: list[int]
    bars: str
    pre: list[str]
    post: list[str] | None
    pre_end: int
    title: str
    steps: int = 1
    score: str = ""


render_numbers = itertools.count(1)
written_checks: dict[str, Callable[[list[str]], Awaitable[tuple[str | None, list[int]]]]] = {}


def read_only(title: str) -> ToolAnnotations:
    return ToolAnnotations(title=title, read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


async def windows() -> list[tuple[Bridge, ScoreInfo]]:
    found = []
    for window in bridge.found():
        try:
            _, lines = await window.request("info")
        except BridgeError:
            continue
        found.append((window, parse_info(lines)))
    return found


async def load_info() -> ScoreInfo:
    try:
        _, lines = await bridge.request("info")
    except BridgeError as error:
        raise ToolError(str(error)) from None
    return parse_info(lines)


@mcp.tool(
    title="Score info",
    description=(
        "Use this first: whether MuseScore is connected, and the open score's title, parts with their staves, "
        "bar count, meter, key and pickup, its checkpoints by number, name and time, with their files, and its open ideas "
        "(proposals not yet kept or discarded) by id, label and bars. When MuseScore is not reachable it says why, with a checklist of the plugin "
        "file, its token file, the harmony model, the port and the bridge's answer, each passed or failed with what "
        "to do: tell the user what it says."
    ),
    annotations=read_only("Score info"),
    meta={"anthropic/alwaysLoad": True},
    structured_output=False,
)
async def score_info() -> str:
    try:
        _, lines = await bridge.request("info")
    except NoDocuments as error:
        return str(error)
    except BridgeError as error:
        return f"{error}\n\n{await diagnose()}" if bridge.socket is None else str(error)
    info = parse_info(lines)
    hello = bridge.hello
    parts = "; ".join(
        f"P{n} {name} (staff {staves[0]})" if len(staves) == 1 else f"P{n} {name} (staves {staves[0]}-{staves[-1]})"
        for n, (name, staves) in enumerate(info.parts, 1)
    )
    first, last = info.measures[0].number, info.measures[-1].number
    changes = f", key changes at {len(info.keys) - 1} bars" if len(info.keys) > 1 else ""
    others = [f'"{other.title}"' for window, other in await windows() if window is not bridge.current] if len(bridge.found()) > 1 else []
    elsewhere = (
        f"\nAlso open in other MuseScore windows: {', '.join(others)}. Tools act on the window the user used last; to work "
        "on another score, the user clicks into its window." if others else ""
    )
    try:
        ideas = await listed_proposals(info)
    except ToolError as error:
        ideas = f"\n{error}"
    listed = f"{listed_checkpoints(info)}{ideas}{elsewhere}"
    return (
        f"MuseScore {mscore_version(hello)}, "
        f"Reflets bridge {hello.get('plugin', '?').split('/')[-1]}, connected.\n"
        f'"{info.title}": {len(info.parts)} part(s): {parts}. Bars {first}-{last} '
        f"({'with' if first == 0 else 'no'} pickup), meter {info.measures[0].meter}, key {info.key}{changes}.\n"
        f"{listed}"
    )


@mcp.tool(
    title="Read the score",
    description=(
        "Use this to see the notes of the score open in MuseScore, as N1x text (see the server instructions). "
        'bars is "all" or a range like "5-12", numbered as MuseScore shows them, a pickup being bar 0 and a later bar '
        'with the same number taking its letter, as in "3b-4". '
        f"A long score read as \"all\" returns the first {FIRST_BARS} bars and says how many there are; "
        "then read further ranges as needed."
    ),
    annotations=read_only("Read the score"),
    meta={"anthropic/alwaysLoad": True},
    structured_output=False,
)
async def read_score(bars: str = "all") -> str:
    info, index, start, end, whole = await read_bars(bars)
    labels = info.labels
    try:
        text = n1x.encode(info, index, start, end)
        if whole and len(text) / 3.5 > WHOLE_SCORE_TOKENS:
            cut = min(len(labels) - 1, start + FIRST_BARS - 1)
            text = n1x.encode(info, index, start, cut) + (
                f"\n(The score has bars {labels[0]}-{labels[-1]}; this is bars {labels[start]}-{labels[cut]}. "
                "Call read_score with a range for more.)"
            )
    except (notes.NotesError, PositionError) as error:
        raise ToolError(f"Could not encode bars {labels[start]}-{labels[end]}: {error}") from None
    return text


@mcp.tool(
    title="Check the voice leading",
    description=(
        "Use this to check bars against the classroom part-writing rules: parallel and direct fifths and octaves, "
        "voice crossing and overlap, spacing, range, a doubled or unresolved leading tone, an unresolved seventh. "
        'bars is a range like "5-12" or "all". The result is a beat-by-beat table of the notes sounding, then each '
        "finding with its bars, beats and voices (staff.voice). The rules apply to two to four voices of single "
        "notes moving mostly together, as in a chorale; for other textures the result says they do not apply. "
        "Findings are what a strict teacher would mark, not verdicts on the music."
    ),
    annotations=read_only("Check the voice leading"),
    meta={"anthropic/alwaysLoad": True},
    structured_output=False,
)
async def check(bars: str = "all") -> str:
    info, index, start, end, _ = await read_bars(bars)
    first, last = info.numbers[start], info.numbers[end]
    table = await asyncio.to_thread(reduce.as_text, index, first, last)
    if not part_writing.applies(index):
        return table + (
            f"\n\nThe voice-leading rules do not apply to bars {first}-{last}: they need two to four voices of single "
            "notes, no chords, on at most four staves, with at least 60% of their notes starting together."
        )
    findings = await asyncio.to_thread(part_writing.check, index)
    lines = [f"\n\nVoice-leading check of bars {first}-{last} (classroom rules, not verdicts on the music):"]
    for number, finding in enumerate(findings, 1):
        where = " to ".join(f"m{bar} b{beat:g}" for bar, beat in zip(finding.bars, finding.beats))
        voices = " and ".join(f"{staff}.{layer}" for staff, layer in finding.voices)
        lines.append(f"{number}. {where}, {voices}, {finding.rule.replace('_', ' ')}: {finding.why}")
    return table + "\n".join(lines if findings else lines + ["No rule broken."])


@mcp.tool(
    title="Analyze the harmony",
    description=(
        "Use this for a draft harmonic analysis of bars: a beat-by-beat table of the notes sounding, then chords "
        "with key, Roman numeral and the model's confidence, cadences, phrase ends, pedal points and possible "
        'non-chord tones. bars is a range like "5-12" or "all". The model reads the whole score for context. '
        "Its labels are right only about half the time: check each against the notes before you rely on it."
    ),
    annotations=read_only("Analyze the harmony"),
    structured_output=False,
)
async def analyze(bars: str = "all") -> str:
    info, index, start, end, _ = await read_bars(bars, whole_score=True)
    first, last = info.numbers[start], info.numbers[end]
    table = reduce.as_text(index, first, last)
    missing = missing_model()
    if missing:
        return table + f"\n\nNo harmony draft: the optional AnalysisGNN model is not installed ({missing}). Analyse from the table."
    try:
        result = await asyncio.to_thread(draft.draft, index)
    except draft.DraftError as error:
        return table + f"\n\nNo harmony draft: {error}. Analyse from the table."
    return table + "\n\n" + draft.as_text(result, first, last)


def missing_model() -> str:
    paths = [os.environ.get(name) for name in ("ANALYSISGNN_PYTHON", "ANALYSISGNN_CHECKPOINT")]
    if not all(paths):
        return "ANALYSISGNN_PYTHON and ANALYSISGNN_CHECKPOINT are not set"
    gone = [path for path in paths if not Path(path).exists()]
    return f"nothing at {' or '.join(gone)}" if gone else ""


async def read_bars(bars: str, whole_score: bool = False) -> tuple[ScoreInfo, ScoreIndex, int, int, bool]:
    info = await load_info()
    labels = info.labels
    if bars.strip().lower() == "all":
        first, last, whole = labels[0], labels[-1], True
    elif match := re.fullmatch(r"\s*(\d+[b-z]?)\s*(?:-\s*(\d+[b-z]?)\s*)?", bars):
        first, last, whole = match[1], match[2] or match[1], False
    else:
        raise ToolError(f'bars must be "all" or a range like "5-12", not {bars!r}')
    for label in (first, last):
        if label not in labels:
            raise ToolError(f"Bar {label} does not exist; the score has bars {labels[0]} to {labels[-1]}")
    start, end = labels.index(first), labels.index(last)
    if start > end:
        raise ToolError(f'bars runs from the earlier bar to the later one, as in "{last}-{first}"')
    start_tick = info.ticks[0 if whole_score or start == 1 and info.numbers[0] == 0 else start]
    end_tick = bar_start(info, len(labels) if whole_score else end + 1)
    try:
        _, lines = await bridge.request(f"read {start_tick} {end_tick}")
    except BridgeError as error:
        raise ToolError(str(error)) from None
    return info, build_index(info, lines, int(bridge.hello["division"])), start, end, whole


@mcp.tool(
    title="Render bars",
    description=(
        'Use this to see bars engraved: bars is a range like "5-12", at most 32 bars. With check=True the '
        "voice-leading findings are drawn on the notes in red, numbered as listed in the result. The result shows "
        "the bars as they are in MuseScore now, unsaved changes and ideas included, as an image, and gives the path "
        "of its PNG file."
    ),
    annotations=read_only("Render bars"),
    structured_output=False,
)
async def render(bars: str, check: bool = False) -> list[str | Image]:
    info, index, start, end, _ = await read_bars(bars)
    first, last = info.numbers[start], info.numbers[end]
    found = await asyncio.to_thread(part_writing.as_text, index) if check else ""
    marks, spots = drawings(found)
    export = token_file().parent / f"reflets-export-{uuid.uuid4().hex}.musicxml"
    try:
        await bridge.request(f"export {windows_path(export)}")
        score = export.read_bytes()
    except BridgeError as error:
        raise ToolError(str(error)) from None
    finally:
        export.unlink(missing_ok=True)
    try:
        engraving = await asyncio.to_thread(annotate.render, score, AnnotationList(annotations=marks), (first, last))
    except (PositionError, AnnotationError, ScoreError) as error:
        raise ToolError(f"Could not render bars {first}-{last}: {error}") from None
    folder = Path(tempfile.gettempdir()) / "reflets"
    folder.mkdir(exist_ok=True)
    paths = []
    for page in range(1, engraving.page_count + 1):
        paths.append(folder / f"bars-{first}-{last}-{next(render_numbers)}.png")
        paths[-1].write_bytes(await asyncio.to_thread(engraving.png, page))
    text = "Bars {}-{}: {}".format(first, last, ", ".join(str(path) for path in paths))
    if check and not found:
        text += "\nThe voice-leading rules do not apply to these bars, so nothing is drawn."
    elif check:
        text += f"\n{sum(not spot.startswith(' ') for spot in spots)} numbered spot(s) drawn:\n" + "\n".join(spots) if spots else "\nNo rule broken."
    return [text, *(Image(path=path) for path in paths)]


def drawings(report: str) -> tuple[list[dict], list[str]]:
    marks, spots, number = [], [], 0
    for line in report.splitlines():
        spot = re.match(r"(\d+)\. m(\d+) b([\d.]+), callout at", line)
        draw = re.match(r'   draw (\w+) (\{[^}]*\})(?: -> (\{[^}]*\}))?(?: label "([^"]*)")?(?: direction "(\w+)")?$', line)
        if spot:
            number = int(spot[1])
            marks.append({"type": "callout", "at": {"measure": int(spot[2]), "beat": float(spot[3])}, "number": number})
            spots.append(line.split(", callout at")[0])
        elif draw:
            marks.append({
                "type": "voice_leading", "kind": draw[1], "from_note": json.loads(draw[2]),
                "to_note": json.loads(draw[3]) if draw[3] else None, "label": draw[4] or "",
                "direction": draw[5], "callout": number,
            })
        elif number and line.startswith("   "):
            spots.append(line)
    return marks, spots


def windows_path(path: Path) -> str:
    found = re.fullmatch(r"/mnt/([a-z])/(.*)", path.as_posix())
    return f"{found[1].upper()}:/{found[2]}" if found else str(path)


async def request(line: str) -> list[str]:
    try:
        _, lines = await bridge.request(line)
    except NoAnswer as error:
        raise Unanswered(str(error)) from None
    except Refused as error:
        raise Reported(error.code, str(error)) from None
    except BridgeError as error:
        raise ToolError(str(error)) from None
    return lines


def writes(title: str, destructive: bool) -> ToolAnnotations:
    return ToolAnnotations(title=title, read_only_hint=False, destructive_hint=destructive, idempotent_hint=False, open_world_hint=False)


@mcp.tool(
    title="Propose an idea",
    description=(
        "Use this to write an idea into the open score so the user can hear it. idea is N1x in the form "
        "read_score returns: the header line, then for each bar to write its 'mN len=' line (len as in the score; "
        "ks= changes the concert key from that bar on, on every staff (notes keep their pitches); ts= changes the meter from that bar on, and when it changes the bar's length "
        "(3/4 to 4/4, but not 4/4 to 2/2 or 3/4 to 6/8) only alone on a bar line, over bars with no notes, or with recast=True; other bar fields as marks: one the bar has stays when left out, "
        "one written is set, e.g. 'm8 len=4 rep=end x=3 jump=dc-al-fine', and a minus removes one, e.g. '-break=line'; "
        "-volta= removes the whole volta) and one 'staff.voice:' line per voice to write; a bar line alone changes only its fields. Each voice line replaces that voice's notes and rests in that bar; voices "
        "and bars you leave out are untouched; a line of rests only (e.g. '1.2: 288 r') empties a voice. "
        "Silence at the end of a voice line is filled with rests. The score's marks and decorations stay as they are: "
        "a mark the bar and voice already have, written anywhere in the line, is left where it is, and others are "
        "added; a new note at the moment of an old one keeps its articulations and other decorations, and fingering, "
        "parentheses, noteheads and let ring on a note of the same pitch. Remove something only when the user asks, "
        "with a minus: '-!p', '-\"Dm7\"', '-[fermata]@96', 'D5[-stacc]', 'C4:-paren'; move a mark by removing it and "
        "writing it where it goes. A line with marks only (e.g. '1.1: !f -!p@96') leaves the notes. A new mark needs a "
        "note or rest starting at its moment in some voice; tempo, rehearsal marks and system text go in 1.1, clefs in "
        "voice 1 of their staff. A note with a glissando cannot be rewritten unless the idea removes it ([-gliss]). Tuplets, grace "
        "chords, decorations, decoration groups, fingering and references to bars written out earlier in the idea "
        "('m9 = m1', '2.1 = m1') can be written; glissandos cannot. A tie may run into the bar after the idea when "
        "that bar's voice starts with the same pitch; a tie from the bar before stays when the bar still starts with "
        "that pitch, and the result says when one was cut. Lines (slurs, hairpins, pedal, …) stay as they are too: a line "
        "end the bar and voice already have refers to that line, wherever it is written, and a slur over rewritten notes "
        "is hung on the notes sounding at its old start and end. A new line needs both ends in the idea; a later bar may "
        "carry just its closer ('1.1: )@96'). Remove a line with a minus on either end ('-ped('); move an end by removing "
        "it and writing the new one ('-ped) ped)@96'). "
        "Lyrics stay too: when the notes change, each syllable stays on the note starting at its moment, or else on the "
        "note sounding there; one left without a note is named in the result. A lyric line ('1.1 L1: Twin- kle _ *') "
        "under a voice line sets that verse in the bar, one syllable per note as read_score shows it, with '_' holding the "
        "syllable before and '*' a note without one; an empty one ('1.1 L1:') removes the verse there. To change only "
        "the lyrics, write the voice line empty ('1.1:') with the lyric line under it. "
        "An idea may go past the last bar: the bars it needs are appended in the same undo step. "
        "replace=True is needed when a voice you write already has "
        "notes there. recast=True, only when the user asks to recast music in a meter of another length (4/4 triplets as "
        "12/8, say), rewrites bars in a new meter bar for bar: the idea's first bar has the new ts=, and it writes each "
        "bar to recast, every voice that has notes or rests there, in the new meter; the bar after it keeps its meter. "
        "Marks, lines and lyrics move to the same place in the beat, on the nearest note or rest. The tempo stays in "
        "quarter notes, so to keep the beat write the new tempo too (q120 in 4/4 is q180 in 12/8) and the old one after. "
        "The idea is written in colour as one undo step and read back; the result gives a proposal id "
        "for keep or discard."
    ),
    annotations=writes("Propose an idea", destructive=True),
    meta={"anthropic/alwaysLoad": True},
    structured_output=False,
)
async def propose(idea: str, label: str = "idea", replace: bool = False, recast: bool = False) -> str:
    return await write_idea(idea, label, replace, recast)


async def write_idea(text: str, label: str, replace: bool, recast: bool = False, drawn: list[str] = ()) -> str:
    info = await load_info()
    return await settled(info, lambda: idea_written(info, text, label, replace, recast, drawn))


async def idea_written(info: ScoreInfo, text: str, label: str, replace: bool, recast: bool, drawn: list[str]) -> str:
    division = int(bridge.hello["division"])
    staves = max(staff for _, part_staves in info.parts for staff in part_staves)
    labels = info.labels
    try:
        idea = parsed(text)
        past = bars_past_end(info.numbers, {bar.label for bar in idea.bars}) if not recast else 0
        if past > 0:
            closing = info.bars[-1].user_barline_type if info.bars[-1].user_barline_type not in n1x.REPEAT_BARLINES else None
            info = appended(info, past, division, closing)
            labels = info.labels
        start_tick, end_tick = idea_range(idea, info)
        original = pre = await request(f"read {start_tick} {end_tick}")
        if past > 0:
            pre = pre + [f"R {info.ticks[p]} {staff * 4} {info.lengths[p] / 4}" for p in range(len(info.ticks) - past, len(info.ticks)) if info.ticks[p] >= start_tick for staff in range(staves)]
        view = recast_view(idea, info, pre, division) if recast else None
        if view:
            reach = meter_reach(info, view.positions[-1])
            span = (view.after, info.ticks[reach] if reach < len(info.ticks) else END - view.delta)
            info, pre = view.info, view.pre
        else:
            span = meter_span(idea, info)
        later = await request(f"read {span[0]} {span[1]}") if span else []
        plan = compile_idea(idea, info, division, staves, pre, later, view.positions if view else range(0), drawn)
        add_lines(plan, pre, info)
    except IdeaError as error:
        raise ToolError(str(error)) from None
    if not plan.ops:
        raise Unchanged("The idea changes nothing in the score, so nothing was written.")
    if view:
        plan.ops[0:0] = view.ops
        plan.meters = dict.fromkeys(view.positions, view.meter)
    if past > 0:
        plan.ops[0:0] = [f"m {past}"] + ([] if info.bars[-past - 1].repeat_end else [f"b {info.ticks[-past - 1]} bar 1"]) + ([f"b {info.ticks[-1]} bar {closing}"] if closing else [])
    taken = occupied(plan, cells(pre, info))
    if taken and not replace:
        where = ", ".join(f"bar {labels[p]} {t // 4 + 1}.{t % 4 + 1}" for p, t in taken)
        raise ToolError(f"These voices already have notes: {where}. Ask the user, then call again with replace=True.")
    label = " ".join(label.split()) or "idea"

    async def landed(post: list[str]) -> tuple[str | None, list[int]]:
        mismatch, cut = verify(plan, pre, post, info, division) if not plan.rebar else (None, [])
        if not mismatch and span and not plan.rebar:
            shift = view.delta if view else 0
            again = await request(f"read {span[0] + shift} {span[1] + shift}")
            if beyond(shifted(later, shift), plan.end_tick) != beyond(again, plan.end_tick):
                mismatch = "the bars after the idea, up to the next meter change, changed with the meter"
        if not mismatch and any(op.startswith("b ") or " VOLTA " in op for op in plan.ops):
            mismatch = verify_bars(plan, info, await load_info())
        return mismatch, cut

    positions = sorted(plan.expected_bars)
    bars = f"bars {labels[positions[0]]}-{labels[positions[-1]]}" if len(positions) > 1 else f"bar {labels[positions[0]]}"
    tracks = sorted({t for _, t in plan.cells})
    score_id = await identified()
    proposal_id = opened(Proposal(label, plan.start_tick, plan.end_tick, tracks, bars, original, None, end_tick, info.title, score=score_id))
    written_checks[proposal_id] = landed
    try:
        reply = await request(f"write {plan.start_tick} {plan.end_tick} {label}\n" + "\n".join(plan.ops))
    except Unanswered:
        raise Unanswered(
            f"MuseScore did not answer the write of {bars}, so it may or may not have landed; it was not sent again. It is "
            f"recorded as {proposal_id}: the next propose, hum, restore, keep or discard on this score reads the bars and says which happened."
        ) from None
    except Reported as error:
        if error.code == "write-failed":
            dropped(proposal_id)
            raise
        raise Unanswered(
            f"MuseScore reported an error for the write of {bars} after it may have changed them ({error}); it was not sent again. It is "
            f"recorded as {proposal_id}: the next propose, hum, restore, keep or discard on this score reads the bars and says which happened."
        ) from None
    except ToolError:
        dropped(proposal_id)
        raise
    mismatch, cut = await landed(reply)
    if mismatch:
        await request("undo")
        after = await request(f"read {start_tick} {end_tick}")
        dropped(proposal_id)
        state = "The write was undone." if sorted(after) == sorted(original) else "Undoing it did not restore the bars; ask the user to check them."
        raise ToolError(f"The idea did not land as written ({mismatch}). {state}")
    answered(proposal_id, reply)
    counts = ", ".join(f"{n} {what if n > 1 else what[:-1]}" for what, n in plan.counts.items() if n)
    voices = ", ".join(f"{t // 4 + 1}.{t % 4 + 1}" for t in tracks)
    cut = sorted(set(cut) | plan.cut_ties)
    note = f" The tie into or out of bar(s) {', '.join(labels[position] for position in cut)} was cut, as the idea replaced its note." if cut else ""
    if past > 0:
        added = f"Bar {labels[-1]} was" if past == 1 else f"Bars {labels[-past]}-{labels[-1]} were"
        note += f" {added} added at the end of the score; discard removes {'it' if past == 1 else 'them'} again."
    if plan.dropped:
        note += f" These syllables had no note left and were removed: {'; '.join(plan.dropped)}."
    if plan.dropped_marks:
        note += f" These fermatas lost their note and were removed, as the note or rest sounding at their moment has its own or none sounds there: {'; '.join(plan.dropped_marks)}."
    if plan.moved_marks:
        note += f" These fermatas lost their note and moved onto the note or rest sounding at their moment: {'; '.join(plan.moved_marks)}."
    return (
        f'Written: {bars}, voices {voices}, {counts}, as one undo step "Reflets: {label}". Read-back matched.{note}\n'
        f"The new notes are {IDEA_COLOUR}. The user listens with Play in MuseScore; then keep(\"{proposal_id}\") turns them "
        f"black, or discard(\"{proposal_id}\") removes them.\nproposal id: {proposal_id}"
    )


def moved(lines: list[str], then: ScoreInfo, now: ScoreInfo, start: int, end: int) -> list[str]:
    result, labels, then_labels = [], now.labels, then.labels
    for position in range(start, end + 1):
        then_position = then_labels.index(labels[position])
        start, end = then.ticks[then_position], then.ticks[then_position] + then.lengths[then_position] * int(bridge.hello["division"])
        bar = [line for line in lines if line.startswith("C ") and start <= int(line.split(" ")[1]) < end]
        result += shifted(bar, now.ticks[position] - start)
    return result


def shifted(lines: list[str], delta: int) -> list[str]:
    result = []
    for line in lines:
        words = line.split(" ")
        words[1] = str(int(words[1]) + delta)
        if words[0] == "N":
            words[2] = retimed(words[2], lambda end: end + delta)
        result.append(" ".join(words))
    return result


def beyond(lines: list[str], tick: int) -> list[str]:
    return sorted(line for line in lines if int(line.split(" ")[1]) >= tick)


def belongs(p: Proposal, info: ScoreInfo) -> bool:
    return bool(info.id) and p.score == info.id


async def listed_proposals(info: ScoreInfo) -> str:
    found = [(proposal_id, p) for proposal_id, p in open_proposals().items() if belongs(p, info)]
    found = [(proposal_id, p) for proposal_id, p in found if p.post is None or sorted(await request(f"read {p.start_tick} {p.end_tick}")) == sorted(p.post)]
    if not found:
        return ""
    ideas = "; ".join(
        f'{proposal_id} "{p.label}", {p.bars}'
        + (" (MuseScore did not answer its write; the next propose, hum, restore, keep or discard on this score settles it)" if p.post is None else "")
        for proposal_id, p in found
    )
    return f'\nOpen ideas in "{info.title}", not yet kept or discarded: {ideas}.'


def proposals_file() -> Path:
    return token_file().parent / "proposals-v1.json"


def stored() -> dict:
    path = proposals_file()
    if not path.exists():
        return {"next": 1, "open": {}}
    try:
        data = json.loads(path.read_text())
        if (isinstance(data, dict) and type(data.get("next")) is int and data["next"] > 0 and isinstance(data.get("open"), dict)
                and all(re.fullmatch(r"p\d+", key) and valid_record(record) for key, record in data["open"].items())):
            return data
    except (ValueError, OSError):
        pass
    raise ToolError(
        f"Reflets cannot read {path}. The file was left unchanged. Check its permissions and format. "
        "To start a new list, back up and move this file first. Previous ideas will no longer be tracked."
    )


def valid_record(record: object) -> bool:
    def lines(value: object) -> bool:
        return isinstance(value, list) and all(isinstance(line, str) for line in value)

    if not isinstance(record, dict) or record.keys() != {f.name for f in dataclass_fields(Proposal)}:
        return False
    ints = [record[key] for key in ("start_tick", "end_tick", "pre_end", "steps")] + (record["tracks"] if isinstance(record["tracks"], list) else [None])
    return (
        all(type(value) is int for value in ints)
        and all(isinstance(record[key], str) for key in ("label", "bars", "title"))
        and lines(record["pre"]) and (record["post"] is None or lines(record["post"]))
        and isinstance(record["score"], str) and SCORE_ID.fullmatch(record["score"]) is not None
    )


def open_proposals() -> dict[str, Proposal]:
    return {proposal_id: Proposal(**record) for proposal_id, record in stored()["open"].items()}


def saved_atomically(path: Path, text: str) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=f"{path.name}.", suffix=".tmp", delete=False) as file:
        file.write(text)
    os.replace(file.name, path)


def opened(proposal: Proposal) -> str:
    if not valid_record(asdict(proposal)):
        raise ToolError("Reflets could not record this idea, as the score has no valid identity. Nothing was written.")
    data = stored()
    proposal_id = f"p{data['next']}"
    data["next"] += 1
    data["open"][proposal_id] = asdict(proposal)
    saved_atomically(proposals_file(), json.dumps(data))
    return proposal_id


def closed(proposal_id: str) -> Proposal:
    data = stored()
    proposal = Proposal(**data["open"].pop(proposal_id))
    saved_atomically(proposals_file(), json.dumps(data))
    return proposal


def answered(proposal_id: str, post: list[str]) -> None:
    data = stored()
    data["open"][proposal_id]["post"] = post
    saved_atomically(proposals_file(), json.dumps(data))
    written_checks.pop(proposal_id, None)


def dropped(proposal_id: str) -> None:
    closed(proposal_id)
    written_checks.pop(proposal_id, None)


async def unchanged(p: Proposal) -> bool:
    return sorted(await request(f"read {p.start_tick} {p.pre_end}")) == sorted(p.pre)


async def reconciled(info: ScoreInfo) -> str:
    notes = []
    unanswered = [(proposal_id, p) for proposal_id, p in open_proposals().items() if p.post is None and belongs(p, info)]
    for proposal_id, p in unanswered:
        before = await unchanged(p)
        now = await request(f"read {p.start_tick} {p.end_tick}")
        check = written_checks.get(proposal_id)
        as_written = check is not None and not (await check(now))[0]
        if as_written and not before:
            answered(proposal_id, now)
            notes.append(f"{proposal_id}, whose write MuseScore did not answer, did land in {p.bars}: it is open, for keep or discard.")
            continue
        dropped(proposal_id)
        if before and not as_written:
            notes.append(f"{proposal_id} never reached the score (MuseScore did not answer its write): {p.bars} are as they were, nothing of it is left.")
            continue
        state = (
            f"read the same as before {proposal_id} and as {proposal_id} writes them, so whether it landed in {IDEA_COLOUR} cannot be told" if before
            else f"match neither how they were before {proposal_id} nor how {proposal_id} writes them"
            + ("" if check else " (the server restarted since, so how it writes them is not known here)")
        )
        raise ToolError(
            f"MuseScore did not answer the write of {proposal_id}, and {p.bars} now {state}. Reflets leaves them as they are and has "
            f"closed {proposal_id}; ask the user to look at {p.bars} (Edit > Undo removes the idea if it is the last step). Nothing else was done."
        )
    return "".join(note + "\n" for note in notes)


async def settled(info: ScoreInfo, act: Callable[[], Awaitable[str]]) -> str:
    await unique(info.id)
    note = await reconciled(info)
    try:
        return note + await act()
    except ToolError as error:
        if not note:
            raise
        raise type(error)(note + str(error)) from None


def find(proposal_id: str) -> Proposal:
    found = open_proposals()
    if proposal_id not in found:
        open_ids = ", ".join(found) or "none"
        raise ToolError(f"There is no open proposal {proposal_id!r} (open: {open_ids}).")
    return found[proposal_id]


def fields(words: list[str]) -> dict[str, str]:
    return dict(word.split("=", 1) for word in words if "=" in word)


async def identified() -> str:
    try:
        words, _ = await bridge.request("identify")
    except BridgeError as error:
        raise ToolError(str(error)) from None
    found = {key: unword(value) for key, value in fields(words).items()}
    score_id = found.get("id", "")
    if SCORE_ID.fullmatch(score_id) is None or found.get("name") != found.get("file"):
        raise ToolError("MuseScore did not give this score a valid Reflets identity, so nothing was recorded or written.")
    await unique(score_id)
    return score_id


async def unique(score_id: str) -> None:
    if not score_id or len(bridge.found()) < 2:
        return
    same = [info for _, info in await windows() if info.id == score_id]
    if len(same) > 1:
        raise ToolError(
            f'{len(same)} MuseScore windows hold copies of "{same[0].title}" saved under the same file name, so Reflets cannot '
            "tell their ideas and checkpoints apart. Ask the user to close all but one of them, or save the copy under "
            "another file name, then try again. Nothing was done."
        )


async def holding(proposal_id: str) -> ScoreInfo:
    p = find(proposal_id)
    await unique(p.score)
    holding = [window for window, info in await windows() if belongs(p, info)] if len(bridge.found()) > 1 else []
    if holding:
        chosen.set(holding[0])
    info = await load_info()
    if not belongs(p, info):
        elsewhere = f', but "{info.title}" is open in MuseScore' if p.title != info.title else ", a score not open in MuseScore now"
        raise ToolError(f'{proposal_id} was written in "{p.title}"{elsewhere}. Nothing was done.')
    return info


async def gone(proposal_id: str, p: Proposal) -> str:
    if not await unchanged(p):
        return ""
    closed(proposal_id)
    return (
        f"{proposal_id} is no longer in the score: {p.bars} are as they were before it, undone in MuseScore or the "
        "score reopened. It is closed now; nothing changed."
    )


@mcp.tool(
    title="Discard an idea",
    description=(
        "Use this when the user does not want a proposed idea: it undoes the proposal, restoring the bars. "
        "Refused, with nothing undone, if the user has edited those bars since or made another change after the idea: "
        "undoing in MuseScore would then take back their later changes too, so the result says what to offer them."
    ),
    annotations=writes("Discard an idea", destructive=True),
    structured_output=False,
)
async def discard(proposal_id: str) -> str:
    return await settled(await holding(proposal_id), lambda: discarded(proposal_id))


async def discarded(proposal_id: str) -> str:
    p = find(proposal_id)
    span = f"read {p.start_tick} {p.end_tick}"
    if sorted(await request(span)) != sorted(p.post):
        if left := await gone(proposal_id, p):
            return left
        raise ToolError(
            f"{p.bars.capitalize()} changed since {proposal_id} was written, so undoing would remove the user's edit. "
            f"Nothing was undone and {proposal_id} stays open. Ctrl+Z in MuseScore would take back the user's later edits "
            f"first, one per press, before the idea. Offer the user: keep(\"{proposal_id}\") for the bars as they are now, "
            f"rewriting {p.bars} with propose as they want them, or undoing back through their edits to the idea in "
            f"MuseScore, then discard(\"{proposal_id}\") to close it."
        )
    try:
        for _ in range(p.steps):
            await request("undo")
    except Unanswered:
        raise Unanswered(
            f"MuseScore did not answer the undo of {proposal_id}, so it may or may not have happened; it was not sent again. "
            f'{proposal_id} stays open: call discard("{proposal_id}") again, which reads {p.bars} first and finishes or says what it finds.'
        ) from None
    if not await unchanged(p):
        try:
            for _ in range(p.steps):
                await request("redo")
        except Unanswered:
            raise Unanswered(
                f"The last step in MuseScore's undo history was not {proposal_id}, and MuseScore did not answer the redo that puts it "
                "back. Ask the user to check the score: Edit > Redo brings back their last edit if it is missing. "
                f"{proposal_id} stays open."
            ) from None
        restored = sorted(await request(span)) == sorted(p.post)
        raise ToolError(
            f"The last step in MuseScore's undo history was not {proposal_id}"
            + (", so it was redone and nothing changed." if restored else ", and redoing it did not restore the bars; ask the user to check them.")
            + f" {proposal_id} stays open. Undoing in MuseScore would take back the later steps first, edits elsewhere in the "
            f"score included, before the idea. Offer the user: rewriting {p.bars} with propose as they want them, or "
            f"undoing back through those later steps to the idea in MuseScore, then discard(\"{proposal_id}\") to close it."
        )
    closed(proposal_id)
    return f"Discarded {proposal_id}: the score is back as it was in {p.bars}."


@mcp.tool(
    title="Keep an idea",
    description=f"Use this when the user keeps a proposed idea: its notes turn from {IDEA_COLOUR} to black.",
    annotations=writes("Keep an idea", destructive=False),
    structured_output=False,
)
async def keep(proposal_id: str) -> str:
    return await settled(await holding(proposal_id), lambda: kept(proposal_id))


async def kept(proposal_id: str) -> str:
    p = find(proposal_id)
    if left := await gone(proposal_id, p):
        raise ToolError(left)
    tracks = ",".join(map(str, p.tracks))
    try:
        await request(f"color {p.start_tick} {p.end_tick} {tracks} #000000 keep {p.label}")
    except Unanswered:
        raise Unanswered(
            f"MuseScore did not answer the keep of {proposal_id}, so its notes may still be {IDEA_COLOUR}; it was not sent again. "
            f'{proposal_id} stays open: call keep("{proposal_id}") again; a second keep is harmless.'
        ) from None
    except ToolError as error:
        raise ToolError(f"MuseScore could not turn the notes of {proposal_id} black ({error}); nothing changed and {proposal_id} stays open.") from None
    closed(proposal_id)
    try:
        saved = await save_checkpoint(f"keep {p.label}")
    except (ToolError, OSError) as error:
        saved = f"No checkpoint was saved: {error}"
    return f'Kept {proposal_id}: the notes in {p.bars} are black now (one undo step, "Reflets: keep {p.label}").\n{saved}'


LONGEST_TAKE = 40
ALIGNED_CHANGE = 0.01
CALIBRATION_CLICKS = 8
CALIBRATION_COUNT_IN = 4
TEST_TONIC = 60
TEST_FOLDER = "hum-test"
last_delays: dict[str, float] = {}
last_keys: dict[str, Key] = {}
HUM_SETUP = (
    "Humming needs Reflets installed with its hum extra. Tell the user to follow the Humming section of the Reflets README "
    "(https://github.com/Vedat-Ozkan/reflets#humming): it gives the line for Claude Code and the entry for Claude Desktop's "
    "config; after the change, in Claude Code /mcp reconnects reflets, and Claude Desktop is quit completely and reopened."
) + (
    " On Linux and WSL, they also run sudo apt install libportaudio2 libasound2-plugins pulseaudio-utils and put "
    "pcm.!default { type pulse } and ctl.!default { type pulse } in ~/.asoundrc." if sys.platform.startswith("linux") else ""
)
HUM_TEST_OFF = (
    "The humming test is opt-in and is off, so nothing was recorded. A tester who was given a tester code turns it on "
    "by adding REFLETS_HUM_TEST=1 to the env of the Reflets server in their Claude config, then restarting it (in "
    "Claude Code, /mcp, then reconnect reflets; in Claude Desktop, quit Claude completely and reopen it). To hum into "
    "the score, call hum without test."
)


def hum_test_on() -> bool:
    return os.environ.get("REFLETS_HUM_TEST") == "1"


NO_RECORDING = "Recording failed: {}. Check that the microphone and speakers or headphones are connected and that no other app holds them."


def silent(device: str) -> str:
    microphone = device.split(" / ", 1)[0]
    text = (f'No humming was heard after the count-in. The input device was "{microphone}": ask the user to check that it '
            "is the microphone they hum into and that it is not muted, then try again.")
    if os.name == "nt":
        text += (" On Windows, desktop apps also need microphone access: Settings > Privacy & security > Microphone, "
                 "with \"Let desktop apps access your microphone\" on.")
    return text


def mscore_version(hello: dict[str, str]) -> str:
    version = hello.get("mscore", "0").rjust(5, "0")
    return f"{int(version[:-4])}.{int(version[-4:-2])}.{int(version[-2:])}"


def tempo_at(info: ScoreInfo, position: int) -> float | None:
    for at, bar in reversed(list(enumerate(info.bars[: position + 1]))):
        tempos = [mark for mark in bar.marks if mark.kind == "Tempo" and (at < position or mark.onset == 0)]
        if tempos:
            return float(max(tempos, key=lambda mark: mark.onset).value) * 60
    return None


@mcp.tool(
    title="Hum a line",
    description=(
        "Use this when the user wants to hum, sing or 'da' a melody, bass line or rhythm into the score. It plays one "
        "bar of count-in clicks (beat 1 higher) through the computer's speakers or headphones, then records the "
        "microphone for `bars` bars while the click goes on, turns the humming into notes on the click's grid, and "
        f"writes them as a proposal like propose does: {IDEA_COLOUR}, one undo step, then keep or discard. Before calling, tell "
        "the user to get ready: hum after the count-in, along with the click, giving each note its own push; any "
        "syllable or plain humming works, 'da' helps repeated notes. The call blocks while they hum. "
        "start_bar is where the first downbeat lands; staff is the staff number as in read_score's voice lines "
        "(the flute's staff, say); bars past the end are appended. tempo defaults to the score's tempo at start_bar, "
        "else 90, in quarter notes per minute; the meter is the score's. grid=2 snaps to eighths (best for most "
        "tunes), grid=4 to sixteenths. The notes go to the instrument's middle register; octave=1 or -1 moves "
        "them. kind='rhythm' writes only the rhythm, on one pitch. If the score has no notes and its key is C, the "
        "key heard is written as the key signature; if the score has notes in another key, the humming is moved "
        "to that key, as most people hum in a key of their own. replace=True as for propose. calibrate=True "
        "measures the delay between click and microphone instead: a bar of count-in, then 8 clicks, the user says 'ta' on each of the 8. On speakers "
        "each take measures the delay from its own clicks; on headphones it is found from where the hummed notes "
        "start, so calibrate only if the notes still land late or early. test is set by the humming test (hum_test): it plays that tune first and saves the take for the developer."
    ),
    annotations=writes("Hum a line", destructive=True),
    structured_output=False,
)
async def hum(
    start_bar: int = 1, staff: int = 1, bars: int = 4, tempo: float | None = None, grid: int = 2, octave: int = 0,
    kind: str = "line", replace: bool = False, calibrate: bool = False, test: str | None = None,
) -> str:
    if test is not None and not hum_test_on():
        raise ToolError(HUM_TEST_OFF)
    try:
        from reflets import audio, hum as humming
        import sounddevice  # noqa: F401
    except (ImportError, OSError):
        raise ToolError(HUM_SETUP) from None
    if tempo is not None and not 20 <= tempo <= 300:
        raise ToolError("tempo is 20 to 300 quarter notes per minute.")
    folder = token_file().parent
    if calibrate:
        click = 60 / (tempo or 90)
        play, starts = audio.click_track(click, CALIBRATION_COUNT_IN, CALIBRATION_COUNT_IN + CALIBRATION_CLICKS)
        try:
            take = await asyncio.to_thread(audio.record, play, starts)
        except Exception as error:
            raise ToolError(NO_RECORDING.format(error)) from None
        found = humming.calibration(take.audio, [start / audio.RATE for start in starts[CALIBRATION_COUNT_IN:]])
        if found is None:
            raise ToolError("Not enough 'ta's were heard on the clicks to measure the delay. Ask the user to try again, louder, one 'ta' on each of the 8 clicks after the count-in.")
        audio.store_latency(folder, take.device, found)
        last_delays.pop(take.device, None)
        return (f"Calibrated: takes on this device will now line up with the click. The microphone hears the user "
                f"{1000 * found:.0f} ms after each click on {take.device}.")
    tune = None
    if test is not None:
        from reflets.hum_tunes import TUNES

        if test not in TUNES:
            raise ToolError(f"test is one of {', '.join(TUNES)}.")
        tune = TUNES[test]
        grid, bars, kind = tune.grid, tune.bars, "line"
    if grid not in (2, 4) or kind not in ("line", "rhythm") or not 1 <= bars <= 32:
        raise ToolError("grid is 2 or 4, kind is 'line' or 'rhythm', bars is 1 to 32.")
    info, index, *_ = await read_bars("all")
    numbers = info.numbers
    if start_bar not in numbers and start_bar != numbers[-1] + 1:
        raise ToolError(f"Bar {start_bar} does not exist; the score has bars {numbers[0]} to {numbers[-1]}.")
    parts = [(instrument, staves) for (_, staves), instrument in zip(info.parts, info.instrument_ids)]
    owner = next(((instrument, staves) for instrument, staves in parts if staff in staves), None)
    if owner is None:
        raise ToolError(f"Staff {staff} does not exist; the score has staves 1 to {max(s for _, staves in parts for s in staves)}.")
    first = numbers.index(start_bar) if start_bar in numbers else len(numbers)
    position = min(first, len(numbers) - 1)
    covered = info.measures[position:position + bars]
    if any(measure.meter != info.measures[position].meter for measure in covered):
        raise ToolError("The meter changes inside those bars; hum fewer bars, up to the change.")
    labels = bar_labels(numbers + list(range(numbers[-1] + 1, numbers[-1] + 1 + bars)))
    taken = [labels[first + n] for n, measure in enumerate(info.measures[first:first + bars]) if any(
        event.pitch and event.staff == staff and event.layer == 1 for event in measure.events)]
    if taken and not replace:
        raise ToolError(f"Staff {staff} already has notes in bar(s) {', '.join(map(str, taken))}. Ask the user, then call again with replace=True, before they hum.")
    await unique(info.id)
    numerator, denominator = (int(x) for x in info.measures[position].meter.split("/"))
    marked = tempo_at(info, first)
    tempo = tempo or marked or 90
    click = 60 / tempo * 4 / denominator
    bar_quarters = Fraction(4 * numerator, denominator)
    if (bar_quarters * grid).denominator != 1:
        raise ToolError(f"A {info.measures[position].meter} bar is not a whole number of {'eighths' if grid == 2 else 'sixteenths'}"
                        + ("; use grid=4." if grid == 2 and (bar_quarters * 4).denominator == 1 else "; this meter cannot be hummed yet."))
    if tune and info.measures[position].meter != "{}/{}".format(*tune.meter):
        raise ToolError(f"{test} is in {'{}/{}'.format(*tune.meter)}; hum it where the score is in that meter, or in a new score.")
    if (bars + 1) * numerator * click > LONGEST_TAKE:
        raise ToolError(f"That take would last over {LONGEST_TAKE} seconds; hum fewer bars at a time.")
    play, starts = audio.click_track(click, numerator, (bars + 1) * numerator)
    try:
        if tune:
            await asyncio.to_thread(audio.play, audio.melody_track(tune.notes, TEST_TONIC, 15 / tempo))
        take = await asyncio.to_thread(audio.record, play, starts)
    except Exception as error:
        raise ToolError(NO_RECORDING.format(error)) from None
    heard = audio.echo(take, numerator)
    calibrated = audio.stored_latency(folder, take.device)
    last = last_delays.get(take.device)
    if heard is not None:
        latency, timing = heard, "measured from the click this take"
    elif last is not None:
        latency, timing = last, "found in the last take"
    elif calibrated is not None:
        latency, timing = calibrated, "calibrated earlier"
    else:
        latency, timing = take.gap, "the driver's estimate, uncalibrated"
    reach = 0 if heard is not None else humming.DELAY_RANGE
    meter = info.measures[position].meter
    result = await asyncio.to_thread(humming.hummed, take.audio, starts, tempo, meter, bars, grid, latency, reach, last_keys.get(take.device))
    if not result or not result.notes:
        raise ToolError(silent(take.device))
    last_delays[take.device], last_keys[take.device] = result.latency, result.key
    guess, source = latency, timing
    step_name = "eighth" if grid == 2 else "sixteenth"
    if result.as_given is not None:
        steps = round(abs(result.latency - result.given) * tempo * grid / 60)
        direction = "earlier" if result.latency > result.given else "later"
        latency, timing = result.latency, f"from where the notes start, {timing} {1000 * guess:.0f} ms"
        moved = (f"The notes were placed {steps} {step_name}{'s' if steps > 1 else ''} {direction} than that delay puts them, "
                 "as more of them then start on beats. If the line is meant to sit off the beat, discard this and propose "
                 "the reading at the delay as given:")
    elif abs(result.latency - latency) > ALIGNED_CHANGE:
        latency, timing = result.latency, f"found from where the notes start, {timing} {1000 * latency:.0f} ms"
    score_has_notes = any(event.pitch for measure in index.measures for event in measure.events)
    signature = key_fifths(key_at(info, info.ticks[position]))
    pitches = [note.pitch for note in result.notes]
    to_key, set_key = 0, None
    if score_has_notes:
        to_key = humming.moved_to(result.key, signature)
        fifths = signature
    else:
        fifths = result.key.fifths if signature == 0 else signature
        if kind == "rhythm" and signature == 0:
            fifths = 0
        elif signature == 0 and fifths != 0:
            set_key = fifths
        elif signature != 0:
            to_key = humming.moved_to(result.key, signature)
    instrument, staves = owner
    target = humming.centre(instrument, staves.index(staff), len(staves))
    shift = to_key + humming.placed_octave([p + to_key for p in pitches], target) + 12 * octave
    division = 48
    tempo_marks = []
    if marked is None or abs(marked - tempo) > 0.5:
        old = [mark for mark in info.bars[position].marks if mark.kind == "Tempo" and mark.onset == 0] if start_bar in numbers else []
        tempo_marks = ["-" + n1x.mark_token(mark) for mark in old] + [f"q{tempo:g}"]

    def idea_of(notes: list[humming.Placed]) -> str:
        for note in notes:
            note.pitch = humming.tonic_near(target, result.key.tonic + to_key) + 12 * octave if kind == "rhythm" else note.pitch + shift
        lines = humming.voice_lines(notes, [int(bar_quarters * grid)] * bars, division // grid, fifths)
        idea = [f"N1x div={division} ts={meter}"]
        for n, line in enumerate(lines):
            header = f"m{labels[first + n]} len={int(bar_quarters * division)}" + (f" ks={key_name(set_key)}" if n == 0 and set_key is not None else "")
            if n == 0 and tempo_marks and staff == 1:
                line = " ".join(tempo_marks + [line])
            idea += [header, f"{staff}.1: {line}"]
            if n == 0 and tempo_marks and staff != 1:
                idea.append("1.1: " + " ".join(tempo_marks))
        return "\n".join(idea)

    idea = idea_of(result.notes)
    saving = folder / TEST_FOLDER if tune else os.environ.get("REFLETS_HUM_SAVE")
    if saving:
        audio.save(Path(saving), take, {
            "tempo": tempo, "meter": meter, "bars": bars, "grid": grid, "latency": guess, "timing": source,
            "reach": reach, "found": result.latency, "start_bar": start_bar, "staff": staff, "instrument": instrument, "kind": kind,
            "key": result.key.name, "idea": idea, "reflets": version("reflets"), **({"tune": test} if tune else {}),
        })
    written = await write_idea(idea, "hummed", replace)
    heard_key = result.key.name + (" (or close to another key; check by ear)" if result.key.margin < 0.05 else "")
    report = [
        f"Heard {len(result.notes)} notes in {heard_key}, the singer {100 * result.tuning:+.0f} cents off concert pitch; "
        f"tempo {tempo:g}, {step_name} grid, delay {1000 * latency:.0f} ms ({timing}).",
    ]
    if to_key:
        report.append(f"Moved {abs(to_key)} semitone{'s' if abs(to_key) > 1 else ''} {'up' if to_key > 0 else 'down'} into the score's key.")
    if set_key is not None:
        report.append("The key signature was set from the humming, from the first bar of the take on.")
    if tempo_marks:
        report.append(f"The tempo mark was set to {tempo:g}, from bar {start_bar} on.")
    if timing.startswith("the driver"):
        report.append("If the notes land late or early, the user is probably on headphones: run hum with calibrate=True once.")
    if result.as_given is not None:
        written += f"\n{moved}\n{idea_of(result.as_given)}"
    return " ".join(report) + "\n" + written


TAKES_URL = "https://reflets-takes.awenda.workers.dev"
TAKE_TYPES = {".wav": "audio/wav", ".json": "application/json"}


def send_take(path: Path, code: str) -> None:
    from urllib.request import Request, urlopen

    url = os.environ.get("REFLETS_TAKES_URL", TAKES_URL)
    body = path.read_bytes()
    if path.suffix == ".json":
        details = json.loads(body)
        details.pop("device", None)
        body = json.dumps(details, indent=1).encode()
    with urlopen(Request(f"{url}/takes/{path.name}", body, method="PUT", headers={
        "Authorization": f"Bearer {code}", "Content-Type": TAKE_TYPES[path.suffix], "User-Agent": f"reflets/{version('reflets')}",
    }), timeout=30):
        pass


async def hum_test(send: bool = False, code: str = "", agree: bool = False) -> str:
    from urllib.error import HTTPError

    from reflets.hum_tunes import TEST, TUNES

    folder = token_file().parent / TEST_FOLDER
    if not send:
        tunes = "\n".join(f"{n}. {name}: {TUNES[name].bars} bars" for n, name in enumerate(TEST, 1))
        return (
            "The humming test, about ten minutes. Tell the user what it is: Reflets plays each tune once, then one bar "
            "of clicks, then they hum it back along with the click, on 'da'; at the end, with their agreement, the "
            "recordings and what the tool wrote are sent to the developer, and nothing else. Tell them what is sent: for "
            "each tune, the recording of their humming and what Reflets heard and wrote from it (the notes, tempo, key and "
            "the staff's instrument), with their tester code; not their name, their score, or the name of their "
            "microphone or headphones. The recordings are stored in the developer's Cloudflare storage until the "
            "developer downloads them, which deletes them there; the developer then keeps the downloaded copies to "
            "improve humming, with no set end date. To have theirs deleted, they ask the person who gave them their "
            "tester code, and tell them the code. If they do not agree, nothing is sent and the recordings stay on their "
            f"computer, in {windows_path(folder)}. They need a new score in "
            "4/4, any instrument, open in MuseScore, and headphones or speakers as they would normally use.\n"
            "For each tune, in order: before the call, tell the user that they will hear the tune, then one bar of "
            "clicks, and then they hum it back along with the click; the call returns once they have hummed. Then call "
            "hum(test=<tune>, start_bar=<the bar after the score's last>), let them listen to the notes it wrote, then "
            "discard them. If a "
            "take went wrong (they started late, forgot the tune), they may hum it once more. Do not fix or explain "
            "wrong notes: the test is how the tool hears them.\n"
            f"{tunes}\n"
            "Then tell them again what is sent, ask for their tester code and whether they agree to send the recordings, "
            "and only after they said yes in their own words call hum_test(send=True, code=<code>, agree=True). If they "
            "say no or do not answer, do not call it."
        )
    if not agree:
        raise ToolError(
            "Nothing was sent. Tell the user what is sent (each tune's recording and what Reflets wrote from it, with "
            "their tester code), ask whether they agree, and call again with agree=True only after they said yes in "
            "their own words."
        )
    if not code.strip():
        raise ToolError("Ask the user for the tester code they were given.")
    unsent = [path for path in sorted(folder.glob("*")) if path.suffix in TAKE_TYPES] if folder.exists() else []
    takes = {path.stem for path in unsent}
    if not takes:
        raise ToolError("No test takes to send; hum the tunes first.")
    sent = folder / "sent"
    sent.mkdir(exist_ok=True)
    try:
        for path in unsent:
            await asyncio.to_thread(send_take, path, code.strip())
            path.rename(sent / path.name)
    except HTTPError as error:
        raise ToolError(f"Sending stopped: {error.read().decode(errors='replace')}. The takes not sent yet stay.") from None
    except OSError as error:
        raise ToolError(f"Sending stopped: {error}. The takes not sent yet stay; call again to send them.") from None
    return f"Sent {len(takes)} takes. Thank the user: they go to the developer only."


if hum_test_on():
    mcp.tool(
        title="Take the humming test",
        description=(
            "Use this when the user wants to take the humming test, which sends the developer recordings of them humming "
            "a few short tunes so the humming tool gets better. Call it with no arguments first: it returns the steps to "
            "follow. When every tune is hummed, tell the user what is sent and ask; only after they said yes in their own "
            "words, call it with send=True, the tester code they were given and agree=True."
        ),
        annotations=ToolAnnotations(title="Take the humming test", read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True),
        structured_output=False,
    )(hum_test)


def checkpoint_folder(info: ScoreInfo) -> Path | None:
    if not info.id:
        return None
    root = token_file().parent / "checkpoints"
    found = sorted(path for path in root.glob(f"* {info.id}") if path.is_dir()) if root.exists() else []
    return found[0] if found else root / f"{file_name(info.title) or 'untitled'} {info.id}"


def file_name(text: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", " ".join(text.split())).strip(" .")[:80]


def checkpoint_number(path: Path) -> int | None:
    found = re.fullmatch(r"(\d{3,})(?: .*)?", path.stem)
    return int(found[1]) if found else None


def numbered_checkpoints(info: ScoreInfo) -> list[tuple[int, Path]]:
    folder = checkpoint_folder(info)
    found = [(checkpoint_number(path), path) for path in folder.glob("*.json")] if folder and folder.is_dir() else []
    return sorted((number, path) for number, path in found if number is not None)


def checkpoint_data(path: Path, score_id: str) -> dict | None:
    try:
        data = json.loads(path.read_text())
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict) or not score_id or data.get("score") != score_id:
        return None
    texts = all(isinstance(data.get(key), str) for key in ("name", "saved"))
    lines = all(isinstance(data.get(key), list) and all(isinstance(line, str) for line in data[key]) for key in ("info", "read"))
    return data if texts and lines else None


async def save_checkpoint(name: str) -> str:
    score_id = await identified()
    info_lines = await request("info")
    info = parse_info(info_lines)
    if info.id != score_id:
        raise ToolError("The score open in MuseScore changed while the checkpoint was being saved. Nothing was saved.")
    folder = checkpoint_folder(info)
    folder.mkdir(parents=True, exist_ok=True)
    number = 1 + max((number for number, _ in numbered_checkpoints(info)), default=0)
    stem = f"{number:03d} {file_name(name)}".rstrip()
    score = folder / f"{stem}.musicxml"
    await request(f"export {windows_path(score)}")
    lines = await request(f"read {info.ticks[0]} {END}")
    saved = datetime.now().strftime("%Y-%m-%d %H:%M")
    saved_atomically(folder / f"{stem}.json", json.dumps({"name": name, "saved": saved, "score": score_id, "info": info_lines, "read": lines}))
    return f'Checkpoint {number} "{name}" saved: {windows_path(score)}'


@mcp.tool(
    title="Save a checkpoint",
    description=(
        "Use this when the user wants to mark the score as it is now, to come back to it later. It saves the whole "
        "score, unsaved changes and open ideas included, as a MusicXML file the user can open in MuseScore, under a "
        "name. keep saves one too, named after the idea kept."
    ),
    annotations=writes("Save a checkpoint", destructive=False),
    structured_output=False,
)
async def checkpoint(name: str) -> str:
    return (await save_checkpoint(" ".join(name.split()) or "checkpoint")) + (
        "\nReflets finds checkpoints by an id it keeps in the score, and MuseScore stores that id only when the score is "
        "saved. Tell the user to save the score in MuseScore (File > Save), or this checkpoint is no longer listed for it "
        "once it is closed.")


def listed_checkpoints(info: ScoreInfo) -> str:
    found = numbered_checkpoints(info)
    if not found:
        return f'No checkpoints for "{info.title}" yet.'
    lines = [f'Checkpoints for "{info.title}":']
    for number, path in found:
        saved = checkpoint_data(path, info.id)
        if saved is None:
            lines.append(f"{number}. unreadable, skipped: {windows_path(path)} cannot be read as this score's checkpoint.")
            continue
        lines.append(f'{number}. "{saved["name"]}", {saved["saved"]}: {windows_path(path.with_suffix(".musicxml"))}')
    return "\n".join(lines)


@mcp.tool(
    title="Restore bars from a checkpoint",
    description=(
        "Use this when the user wants bars back as they were at a checkpoint: it writes them as the checkpoint has "
        'them, notes, marks, decorations, lines and lyrics, as a proposal. checkpoint is its number, which score_info '
        'lists; bars is a range like "5-12" or "all", named as read_score names the bars ("3b-4"). '
        "Bars outside it keep the user's later edits. Refused when a bar's length changed since; then the user can "
        "open the checkpoint's file."
    ),
    annotations=writes("Restore bars from a checkpoint", destructive=True),
    structured_output=False,
)
async def restore(checkpoint: int, bars: str) -> str:
    info, index, start, end, _ = await read_bars(bars, whole_score=True)
    return await settled(info, lambda: restored(checkpoint, info, index, start, end))


async def restored(checkpoint: int, info: ScoreInfo, index: ScoreIndex, start: int, end: int) -> str:
    found = [path for number, path in numbered_checkpoints(info) if number == checkpoint]
    if not found:
        raise ToolError(f"There is no checkpoint {checkpoint}. " + listed_checkpoints(info))
    if len(found) > 1:
        raise ToolError(f"Checkpoint {checkpoint} has {len(found)} files, so Reflets cannot tell which to restore. Nothing was written. "
                        + listed_checkpoints(info))
    saved = checkpoint_data(found[0], info.id)
    if saved is None:
        raise ToolError(
            f"Checkpoint {checkpoint} cannot be restored: its file {windows_path(found[0])} cannot be read as this score's checkpoint. Nothing was "
            f"written. The user can still open {windows_path(found[0].with_suffix('.musicxml'))} in MuseScore."
        )
    then_info = parse_info(saved["info"])
    labels, then_labels = info.labels, then_info.labels
    first, last = labels[start], labels[end]
    for position in range(start, end + 1):
        if labels[position] not in then_labels or then_info.lengths[then_labels.index(labels[position])] != info.lengths[position]:
            raise ToolError(
                f"Bar {labels[position]} is not the same length as in checkpoint {checkpoint}, so it cannot be restored in place. "
                f"The user can open {windows_path(found[0].with_suffix('.musicxml'))}."
            )
    then_index = build_index(then_info, saved["read"], int(bridge.hello["division"]))
    try:
        now, then = n1x.encode(info, index, start, end), n1x.encode(then_info, then_index, then_labels.index(first), then_labels.index(last))
    except (notes.NotesError, PositionError) as error:
        raise ToolError(f"Could not encode bars {first}-{last}: {error}") from None
    if body(now) == body(then):
        return f'Bars {first}-{last} are as in checkpoint {checkpoint} "{saved["name"]}" already.'
    label = f"restore {checkpoint}"
    try:
        cleared = re.search(r"proposal id: (p\d+)", await propose(bare_idea(body(now), now.splitlines()[0], marks(writable(then), then.splitlines()[0])), label, replace=True))[1]
    except Unchanged:
        cleared = None
    try:
        result = await write_idea(target_idea(body(now), writable(then), then.splitlines()[0]), label, True, drawn=moved(saved["read"], then_info, info, start, end))
    except Unanswered as error:
        first_step = f" {cleared}, its first step (the bars cleared of their details), is open." if cleared else ""
        raise Unanswered(f"Restoring bars {first}-{last}: {error}{first_step}") from None
    except ToolError as error:
        if cleared:
            await discard(cleared)
        raise ToolError(f"Bars {first}-{last} could not be restored, and nothing changed: {error}") from None
    proposal_id = re.search(r"proposal id: (p\d+)", result)[1]
    if cleared:
        a, b = closed(cleared), closed(proposal_id)
        proposal_id = opened(Proposal(label, b.start_tick, b.end_tick, sorted(set(a.tracks) | set(b.tracks)), b.bars, a.pre, b.post, a.pre_end, b.title, 2, b.score))
    note = result.split("Read-back matched.", 1)[1].split("\n", 1)[0]
    if body(then) != writable(then):
        note += " Glissandos cannot be written, so the checkpoint's are left out; they are in its file."
    where = f"bar {first}" if first == last else f"bars {first}-{last}"
    return (
        f'Restored {where} from checkpoint {checkpoint} "{saved["name"]}" ({saved["saved"]}), in {"two undo steps" if cleared else "one undo step"} '
        f'"Reflets: {label}". Read-back matched.{note}\nThe restored notes are {IDEA_COLOUR}. The user listens with Play in '
        f'MuseScore; then keep("{proposal_id}") turns them black, or discard("{proposal_id}") takes the bars back as '
        f"they were before.\nproposal id: {proposal_id}"
    )


async def diagnose() -> str:
    checks = []

    def check(ok: bool, text: str) -> None:
        checks.append(("PASS " if ok else "FAIL ") + text)

    plugin = token_file().parent / "reflets-bridge.qml"
    where = "set REFLETS_TOKEN_FILE to reflets-token.txt in MuseScore's plugin folder if the folder is elsewhere"
    install = (f"Run the install-plugin line from the Reflets README again (uvx --python 3.12 --from "
               f"git+https://github.com/Vedat-Ozkan/reflets@v{version('reflets')} reflets install-plugin), then restart MuseScore")
    if plugin.exists():
        found = re.search(r"property int proto: (\d+)", plugin.read_text())
        proto = int(found[1]) if found else 0
        check(proto == PROTO, f"Plugin file {plugin}, protocol {proto}" + (
            "." if proto == PROTO else f"; this server speaks {PROTO}. Install the plugin file that came with this server and restart MuseScore."
        ))
    else:
        check(False, f"No plugin file at {plugin}. {install}, or {where}.")
    secret = plugin.with_name("reflets-secret.txt")
    valid = secret.is_file() and re.fullmatch(rb"[0-9a-f]{64}", secret.read_bytes().strip()) is not None
    check(valid, f"Secret file {secret}." if valid else f"No valid secret file at {secret}, so the bridge does not start. {install}.")
    token = token_file()
    check(token.exists(), f"Token file {token}." if token.exists() else f"No token file at {token}: run Plugins > Reflets Bridge, or {where}.")
    missing = missing_model()
    checks.append(f"NOTE No AnalysisGNN model ({missing}): analyze gives the notes table without a harmony draft. The model "
                  "is optional: set it up as sheet-music-analysis's README says (Draft model), then name its Python and checkpoint "
                  "with ANALYSISGNN_PYTHON and ANALYSISGNN_CHECKPOINT in the server's env." if missing else
                  f"PASS AnalysisGNN model {os.environ['ANALYSISGNN_CHECKPOINT']}.")
    first = bridge.first
    if not await first.listening(5):
        check(False, f"Nothing listens on {first.url}: run Plugins > Reflets Bridge in MuseScore Studio 4.7. "
              "If MuseScore shows \"Reflets needs MuseScore 4.7 or later from musescore.org\", this MuseScore build has no "
              "WebSocket API and cannot run Reflets.")
        return "\n".join(checks)
    check(True, f"Something listens on {first.url}.")
    try:
        _, lines = await first.request("info")
    except BridgeError as error:
        if str(error).startswith(NOT_RUNNING):
            check(False, "What listens on the port does not answer as the Reflets bridge. Another plugin that uses "
                  "the WebSocket server may have been run after the bridge: restart MuseScore and run only Plugins > Reflets Bridge.")
        else:
            check(False, str(error))
        return "\n".join(checks)
    check(True, f"Bridge {first.hello.get('plugin', '?')} answers on protocol {first.hello.get('proto')}.")
    check(True, f"MuseScore {mscore_version(first.hello)}.")
    check(True, f'Score open: "{parse_info(lines).title}".')
    return "\n".join(checks)


def install_plugin() -> None:
    here = Path(__file__).parent
    plugin = next(path for path in (here / "reflets-bridge.qml", here.parent / "plugin" / "reflets-bridge.qml") if path.exists())
    folder = token_file().parent
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    secret = folder / "reflets-secret.txt"
    if secret.is_symlink():
        raise ValueError(f"Cannot install with a symbolic link at {secret}")
    if not secret.exists() or not re.fullmatch(rb"[0-9a-f]{64}", secret.read_bytes().strip()):
        saved_atomically(secret, secrets.token_hex(32))
    elif os.name == "posix" and secret.stat().st_mode & 0o077:
        secret.chmod(0o600)
    shutil.copyfile(plugin, folder / plugin.name)
    print(f"Copied the Reflets Bridge plugin to {folder}. In MuseScore, enable Reflets Bridge under Home > Plugins, "
          "then open a score and run Plugins > Reflets Bridge.")


def main() -> None:
    if sys.argv[1:] == ["install-plugin"]:
        install_plugin()
    else:
        mcp.run("stdio")


if __name__ == "__main__":
    main()
