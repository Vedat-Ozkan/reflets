import asyncio
import re
import sys
import uuid

from mcp.server.mcpserver.exceptions import ToolError

from reflets import server
from reflets.bridge import Refused, chosen

failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


async def call(coro):
    return await asyncio.create_task(coro)


def within(window, coro_factory):
    async def run():
        chosen.set(window)
        return await coro_factory()

    return call(run())


async def refused_export(path) -> str:
    try:
        await server.bridge.request(f"export {server.windows_path(path)}")
    except Refused as error:
        return error.code
    return "written"


async def identity() -> None:
    first = await call(server.identified())
    again = await call(server.identified())
    check("identify gives a 24-hex id and keeps it", re.fullmatch(r"[0-9a-f]{24}", first) and again == first, f"{first} {again}")
    info = await call(server.load_info())
    check("info carries the id", info.id == first, info.id)


async def raw_id(window) -> tuple[str, bool]:
    _, lines = await window.request("info")
    words = next((line.split(" ")[1:] for line in lines if line.startswith("I ")), ["", "", "-"])
    return words[0], words[1] == words[2]


async def exports() -> None:
    folder = server.token_file().parent
    prefix = f"reflets-{uuid.uuid4().hex}"
    for name, path in (
        ("a path outside the plugin folder", folder.parent / f"{prefix}-outside.musicxml"),
        ("a path with ..", folder / ".." / f"{prefix}-escape.musicxml"),
        ("a file that is not MusicXML", folder / f"{prefix}-export.mscz"),
    ):
        code = await call(refused_export(path))
        check(f"export to {name} is refused", code == "export-refused" and not path.exists(), code)
        path.unlink(missing_ok=True)
    inside = folder / f"{prefix}-export-identity.musicxml"
    code = await call(refused_export(inside))
    check("export inside the plugin folder is written", code == "written" and inside.exists(), code)
    inside.unlink(missing_ok=True)


async def copies() -> None:
    windows = [window for window, _ in await call(server.windows())]
    raw = {window: await call(raw_id(window)) for window in windows}
    ids = [score_id for score_id, _ in raw.values()]
    shared = next((score_id for score_id in ids if score_id and ids.count(score_id) == 2), None)
    pair = [window for window in windows if raw[window][0] == shared]
    if shared is None or sorted(raw[window][1] for window in pair) != [False, True]:
        print("SKIP the copy case: open a saved score Reflets has worked on, copy its file in Explorer to another name, "
              "open the copy in a second MuseScore window and run Plugins > Reflets Bridge there too")
        return
    original, copy = (pair[0], pair[1]) if raw[pair[0]][1] else (pair[1], pair[0])
    check("the copy has no identity until it is written to", (await within(copy, server.load_info)).id == "")
    info = await within(original, server.load_info)
    bar, length = info.measures[1].number, int(info.lengths[1] * 4)
    start = await within(original, lambda: server.read_score(str(bar)))
    try:
        written = re.search(r"proposal id: (p\d+)", await within(original, lambda: server.propose(f"N1x div=4\nm{bar} len={length}\n1.2: {length} C5", "copy test")))[1]
    except ToolError as error:
        check("propose in the original works beside its copy", False, str(error))
        return
    listed = await within(copy, server.score_info)
    check("the copy does not list the original's idea", written not in listed, listed)
    result = await within(copy, lambda: server.discard(written))
    check("discard from the copy's window reaches the original", f"Discarded {written}" in result
          and await within(original, lambda: server.read_score(str(bar))) == start, result)
    copy_id = await within(copy, server.identified)
    check("the copy gets its own id when Reflets records something for it", copy_id != shared
          and (await within(original, server.load_info)).id == shared, copy_id)


async def main() -> None:
    await identity()
    await exports()
    await copies()
    sys.exit(1 if failures else 0)


asyncio.run(main())
