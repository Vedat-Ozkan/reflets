import asyncio
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from live_read import strip
from reflets import server

REFERENCE = (Path(__file__).parent.parent / "research/encoding-tokens/chopin.n1.txt").read_text().strip()
IDEA_COLOUR = re.search(r'ideaColor: "(#[0-9a-f]{6})"', (Path(__file__).parent.parent / "plugin/reflets-bridge.qml").read_text())[1]
IDEA = """N1 div=4 ts=12/8 ks=3f
m5 len=24
1.1: 6 G5~ ) 6 G5 gAb5 4 Bb5 2 Ab5 6 G5
m6 len=24
1.1: 2 F5 Eb5 D5 gC5 gD5 10 Eb5 8 r
1.2: 12 r 12 Bb4"""
LATER = """N1 div=4 ts=12/8 ks=3f
m10 len=24
1.2: 24 Eb4"""
GROUPS = {
    "tuplets with a rest inside": ("N1x div=48\nm10 len=288\n1.2: 3:2{ 16 r D4 E4 } 48 F4 3:2{ 32 G4 16 r } 144 r", "1.2: 3:2{ 8 r D4 E4 } 24 F4 3:2{ 16 G4 8 r }"),
    "nested tuplets": ("N1x div=144\nm10 len=864\n1.2: 3:2{ 96 C4 D4 3:2{ 32 E4 F4 G4 } }", "1.2: 3:2{ 48 C4 D4 3:2{ 16 E4 F4 G4 } }"),
    "grace chords": ("N1x div=48\nm10 len=288\n1.2: gC4+E4 48 G4 gD4 gF4+A4 B4", "1.2: gC4+E4 8 G4 gD4 gF4+A4 B4"),
    "decorations": (
        "N1x div=4\nm10 len=24\n1.2: [stacc]{ 2 C4 D4 E4 } F4[acc,fermata] gG4[appog] A4:paren+C5'2[arp] B4[trem16] 4 r[fermata] 8 r",
        "1.2: [stacc]{ 4 C4 D4 E4 } F4[acc,fermata] gG4[appog] A4:paren+C5'2[arp] B4[trem16] [fermata]@24",
    ),
    "references": ("N1x div=48\nm10 len=288\n1.2: 48 C4 D4 E4 F4 G4 A4\nm11 len=288\n1.2 = m10", "1.2 = m10"),
}
RECAST = """N1x div=3 ts=12/8 ks=3f
m1 len=12 ts=4/4
1.1: q40 3 G5~ 3:2{ 1 G5 F5 G5 } 3 F5 3:2{ 2 Eb5 1 Bb4 }
2.1: 3:2{ 1 Eb2 G3+Eb4 Bb3+Eb4+G4 } 3:2{ Eb3 Ab3+D4 Cb4+D4+Ab4 } 3:2{ Eb2 G3+Eb4 Bb3+Eb4+G4 } 3:2{ D2 G3+Eb4 Bb3+Eb4+G4 }
m2 len=18 ts=12/8
1.1: q60@0"""
MARKS = {
    "marks with notes": ("N1x div=4\nm5 len=24\n1.1: !f \"Eb\" x\"dolce\" 6 G5 ) q50 Ab5 !p 12 Bb5", "5", ['x"dolce"', "!f", '"Eb"', "q50", "!p"]),
    "a marks-only line": ("N1x div=4\nm10 len=24\n2.1: s\"marks only\"@4 clef=treble@12", "10", ['s"marks only"', "clef=treble"]),
}
failures = []
start = ""


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


async def refused(coro) -> str:
    try:
        await coro
    except ToolError as error:
        return str(error)
    return ""


async def unchanged(name: str) -> None:
    text = await server.read_score("all")
    check(name + ", score equals the reference", strip(text.strip()) == REFERENCE)
    check(name + ", marks and lines as at the start", text == start)


def colours(folder: Path, bars: set[str]) -> dict[tuple[str, str], set[str]]:
    found = {}
    for measure in ET.parse(max(folder.glob("*.musicxml"))).getroot().iter("measure"):
        if measure.get("number") not in bars:
            continue
        for note in measure.iter("note"):
            for element in note.iter():
                if element.tag == "stem" or element.tag == "beam" and element.text == "begin" or element.tag == "tied" and element.get("type") != "stop":
                    found.setdefault((note.findtext("staff", "1"), element.tag), set()).add(element.get("color", "").lower())
    return found


def coloured_in(folder: Path, bars: set[str]) -> list[str]:
    measures = ET.parse(max(folder.glob("*.musicxml"))).getroot().iter("measure")
    return [element.tag for measure in measures if measure.get("number") in bars for element in measure.iter() if element.get("color")]


def proposal(result: str) -> str:
    return re.search(r"proposal id: (p\d+)", result).group(1)


async def main() -> None:
    global start
    await server.identified()
    folder = server.checkpoint_folder(await server.load_info())
    saved = set(folder.glob("*"))
    start = await server.read_score("all")
    await unchanged("start")
    error = await refused(server.propose(IDEA, "test"))
    check("propose over notes without replace is refused", "replace=True" in error, error)

    first = await server.propose(IDEA, "test", replace=True)
    check("propose writes and reads back", "Read-back matched" in first and "3 grace notes" in first, first)
    bars = await server.read_score("5-6")
    check("bars 5-6 hold the idea", "3 G5~ ) G5 gAb5 2 Bb5 1 Ab5 3 G5" in bars and "!p" in bars and 'x"cresc."' in bars and "1.2: 6 r Bb4" in bars, bars)
    await server.checkpoint("colours")
    painted = colours(folder, {"5", "6"})
    check("the idea's stems, beams and ties are in its colour, the other staff's are not",
          all(painted.get(("1", tag)) == {IDEA_COLOUR} for tag in ("stem", "beam", "tied")) and painted.get(("2", "stem")) == {""}, str(painted))
    check("discard", "Discarded" in await server.discard(proposal(first)))
    await unchanged("after discard")

    older = proposal(await server.propose(IDEA, "older", replace=True))
    newer = proposal(await server.propose(LATER, "newer"))
    error = await refused(server.discard(older))
    check("discard of an idea that is not the last undo step is refused and redone", "redone" in error, error)
    check("the older idea is still there", await server.read_score("5-6") == bars)
    check("the newer idea is still there", "1.2: 48 Eb4" in await server.read_score("10"))
    await server.discard(newer)
    await server.discard(older)
    await unchanged("after both discards")

    kept = proposal(await server.propose(IDEA, "kept", replace=True))
    check("keep", "black" in await server.keep(kept))
    left = coloured_in(folder, {"5", "6"})
    check("after keep nothing in bars 5-6 is coloured", not left, str(left))
    error = await refused(server.discard(kept))
    check("discard after keep is refused", "no open proposal" in error, error)
    await server.request("undo")
    await server.request("undo")
    await unchanged("after undoing keep and the idea")

    for name, (idea, expected) in GROUPS.items():
        written = proposal(await server.propose(idea, name))
        bars = await server.read_score("10-11")
        check(f"{name} read back as written", expected in bars, bars)
        await server.discard(written)
    await unchanged("after the tuplets, grace chords and references")
    sung = proposal(await server.propose('N1x div=48\nm10 len=288\n1.2: 48 C4 D4 E4 F4 G4 A4\n1.2 L1: Hel- lo _ "my dear" * end', "lyrics"))
    bars = await server.read_score("10")
    check("lyrics read back as written", '1.2 L1: Hel- lo _ "my dear" * end' in bars, bars)
    result = await server.propose("N1x div=48\nm10 len=288\n1.2: 72 C4 24 D4 48 E4 F4 G4 A4", "lyrics kept", replace=True)
    bars = await server.read_score("10")
    check("a new rhythm keeps each syllable at its moment", '1.2 L1: Hel- * * "my dear" * end' in bars, bars)
    check("a syllable left without a note is named", "lo at 48" in result, result)
    await server.discard(proposal(result))
    await server.discard(sung)
    await unchanged("after the lyrics")
    tie = proposal(await server.propose("N1x div=48\nm10 len=288\n1.2: 240 C4 48 F4~\nm11 len=288\n1.2: 48 F4 240 r", "tie", replace=True))
    result = await server.propose("N1x div=48\nm11 len=288\n1.2: 96 F4 192 r", "tie kept", replace=True)
    bars = await server.read_score("10")
    check("a tie from the bar before is kept when the bar is rewritten alone", "F4~" in bars and "was cut" not in result, f"{bars}\n{result}")
    await server.discard(proposal(result))
    result = await server.propose("N1x div=48\nm11 len=288\n1.2: 96 G4 192 r", "tie cut", replace=True)
    check("a tie from the bar before that cannot stay is named", "bar(s) 10 was cut" in result, result)
    await server.discard(proposal(result))
    await server.discard(tie)
    await unchanged("after the ties")
    notes_before = strip(await server.read_score("10"))
    written = proposal(await server.propose("N1x div=4\nm10 len=24 ts=6/4", "same length meter"))
    text = await server.read_score("10-11")
    check("a meter of the same length is written", re.search(r"^m10 len=\d+ ts=6/4", text, re.M) and re.search(r"^m11 len=\d+(?!\d| ts=)", text, re.M), text)
    await server.discard(written)
    check("the notes are as before the meter change", strip(await server.read_score("10")) == notes_before)
    error = await refused(server.propose("N1x div=4\nm10 len=16 ts=4/4", "longer meter"))
    check("a meter of another length over notes is refused", "re-bar" in error, error)
    await unchanged("after the meters")
    written = proposal(await server.propose("N1x div=4\nm10 len=24 ks=2s", "key change"))
    text = await server.read_score("10-11")
    check("a key change is written from its bar on", re.search(r"^m10 len=\d+ ks=2s", text, re.M) and re.search(r"^m11 len=\d+(?!\d| ks=)", text, re.M), text)
    await server.discard(written)
    error = await refused(server.propose("N1x div=4\nm10 len=24 -ks=3f", "no key change"))
    check("removing a key change the bar does not have is refused", "removes nothing" in error, error)
    await unchanged("after the keys")
    result = await server.propose(RECAST, "recast", replace=True, recast=True)
    text = await server.read_score("0-2")
    check("12/8 recast as 4/4 bar for bar", "Read-back matched" in result and re.search(r"^m1 len=\d+ ts=4/4", text, re.M) and re.search(r"^m2 len=\d+ ts=12/8", text, re.M), f"{result}\n{text}")
    check("the recast keeps fingering, staccatos and pedal lines", "G5'5~" in text and "Eb2[stacc]" in text and text.count("ped(") >= 4, text)
    await server.discard(proposal(result))
    await unchanged("after the recast")
    error = await refused(server.propose("N1x div=48\nm11 len=288\n1.2 = m10", "bad"))
    check("a reference to a bar outside the idea is refused", "written out earlier" in error, error)
    error = await refused(server.propose("N1x div=48\nm10 len=288\n1.2: <( 288 r", "unclosed"))
    check("a line with no closer in the idea is refused", "has no closer" in error, error)
    error = await refused(server.propose("N1x div=48\nm10 len=288\n1.2: 288 r <)@96", "stray"))
    check("a closer with no line to close is refused", "closes no line" in error, error)
    written = proposal(await server.propose(IDEA.replace("G5~ ) ", "G5~ "), "dropped", replace=True))
    bars = await server.read_score("5")
    check("leaving out the end of a slur from bar 4 keeps it", "G5~ ) G5" in bars, bars)
    await server.discard(written)
    written = proposal(await server.propose("N1x div=48\nm10 len=288\n1.2: ( 48 C4 (2 D4 ) E4 )2 F4 96 G4", "crossing slurs"))
    bars = await server.read_score("10")
    check("crossing slurs read back numbered", "1.2: (2 8 C4 ( D4 )2 E4 ) F4 16 G4" in bars, bars)
    await server.discard(written)

    written = proposal(await server.propose("N1x div=4\nm5 len=24\n1.1: 24 G5", "a new rhythm", replace=True))
    bar = next(line for line in (await server.read_score("5")).splitlines() if line.startswith("1.1:"))
    check("a new rhythm keeps the bar's marks once and ends the slur on its note", bar.count("!p") == 1 and "G5 )" in bar, bar)
    await server.discard(written)
    written = proposal(await server.propose("N1x div=4\nm5 len=24\n1.1: -!p", "remove p"))
    bar = next(line for line in (await server.read_score("5")).splitlines() if line.startswith("1.1:"))
    check("a minus removes a mark", "!p" not in bar, bar)
    await server.discard(written)
    notes_before = strip(await server.read_score("10"))
    for name, (idea, bar, tokens) in MARKS.items():
        written = proposal(await server.propose(idea, name, replace=True))
        text = await server.read_score(bar)
        check(f"{name} read back as written", all(token in text for token in tokens), text)
        if bar == "10":
            check("a marks-only line leaves the notes", strip(text) == notes_before, text)
        await server.discard(written)
    await unchanged("after the marks")
    error = await refused(server.propose("N1x div=4\nm5 len=24\n2.1: q60 24 Eb2", "bad", replace=True))
    check("a tempo outside 1.1 is refused", "system mark" in error, error)

    tick = (await server.load_info()).ticks[5]
    earlier = proposal(await server.propose(LATER, "before a failed write"))
    error = await refused(server.request(f"write {tick} {tick + 2880} rollback\nv 0 {tick}\nd 3/2\nn {tick} 67:15\n~ 0 {tick} 99"))
    check("a failing write reports write-failed", "write-failed" in error, error)
    error = await refused(server.request(f"write {tick} {tick + 2880} rollback\ny 0 {tick} DYNAMIC 10 fff"))
    check("a write failing before any change reports write-failed", "write-failed" in error, error)
    check("a failed write leaves no undo step, so the idea before it discards", "Discarded" in await server.discard(earlier))
    await unchanged("after the failed write")

    count = len((await server.load_info()).measures)
    last = (await server.load_info()).measures[-1].number
    written = proposal(await server.propose(f"N1x div=4\nm{last + 2} len=24\n1.1: 12 C5 E5", "past the end"))
    grown = await server.load_info()
    line = next(line for line in (await server.read_score(str(last + 2))).splitlines() if line.startswith("1.1:"))
    check("an idea past the last bar appends the bars it needs", len(grown.measures) == count + 2 and line.split()[-2:] == ["C5", "E5"], line)
    await server.discard(written)
    check("discarding it removes the appended bars", len((await server.load_info()).measures) == count)
    await unchanged("after the appended bars")
    for path in set(folder.glob("*")) - saved:
        path.unlink()
    sys.exit(1 if failures else 0)


asyncio.run(main())
