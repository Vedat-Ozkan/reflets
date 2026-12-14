import asyncio
import contextlib
import json
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import websockets
from mcp.server.mcpserver.exceptions import ToolError

from reflets import bridge as bridge_module
from reflets import server
from reflets.bridge import NO_DOCUMENTS, PROTO
from test_bridge_answers import CHORALE, SOPRANO_IDEA, Score, with_bar_3_soprano_in_bar_2

TITLE = "bwv66.6.musicxml"
CHANGED = with_bar_3_soprano_in_bar_2(CHORALE["read"])
CLOSE = "close all but one of them"


def opened(tmp_path, monkeypatch, scores, scene):
    async def main():
        async with contextlib.AsyncExitStack() as stack:
            ports = []
            for score in scores:
                listening = await stack.enter_async_context(websockets.serve(score, "127.0.0.1", 0))
                ports.append(listening.sockets[0].getsockname()[1])
            (tmp_path / "reflets-token.txt").write_text("secret")
            for port in ports[1:]:
                (tmp_path / f"reflets-token-{port}.txt").write_text("secret")
            monkeypatch.setenv("REFLETS_TOKEN_FILE", str(tmp_path / "reflets-token.txt"))
            monkeypatch.setenv("REFLETS_PORT", str(ports[0]))
            return await scene()

    return asyncio.run(main())


async def call(tool):
    return await asyncio.create_task(tool)


def use(*scores):
    for active, score in enumerate(scores, 1):
        score.active = active


def folders(tmp_path):
    return sorted(path.name for path in (tmp_path / "checkpoints").iterdir())


def test_two_scores_with_the_same_title_keep_their_own_proposals_and_checkpoints(tmp_path, monkeypatch):
    first, second = Score(CHORALE["read"], file="first"), Score(CHORALE["read"], file="second")
    first.writes = [(CHANGED, True)]

    async def scene():
        use(second, first)
        await call(server.propose(SOPRANO_IDEA, "soprano", replace=True))
        use(first, second)
        seen_in_second = await call(server.score_info())
        await call(server.checkpoint("second's mark"))
        use(second, first)
        seen_in_first = await call(server.score_info())
        use(first, second)
        kept = await call(server.keep("p1"))
        return seen_in_second, seen_in_first, kept

    seen_in_second, seen_in_first, kept = opened(tmp_path, monkeypatch, [first, second], scene)
    assert first.id and second.id and first.id != second.id
    assert "p1" not in seen_in_second and f'No checkpoints for "{TITLE}" yet.' in seen_in_second
    assert 'p1 "soprano"' in seen_in_first and "second's mark" not in seen_in_first
    assert kept.startswith("Kept p1") and "color" in first.verbs and "color" not in second.verbs
    assert folders(tmp_path) == sorted([f"{TITLE} {first.id}", f"{TITLE} {second.id}"])
    assert [path.name for path in (tmp_path / "checkpoints" / f"{TITLE} {second.id}").glob("*.json")] == ["001 second's mark.json"]
    assert [path.name for path in (tmp_path / "checkpoints" / f"{TITLE} {first.id}").glob("*.json")] == ["001 keep soprano.json"]


def record(score_id, **changes):
    return {"label": "soprano", "start_tick": 2400, "end_tick": 4320, "tracks": [0], "bars": "bar 2", "pre": [], "post": [],
            "pre_end": 4320, "title": TITLE, "steps": 1, "score": score_id, **changes}


def test_a_copy_open_beside_its_original_does_not_see_or_reach_its_proposals(tmp_path, monkeypatch):
    original = Score(CHORALE["read"], "c" * 24, "chorale", "chorale")
    copy = Score(CHORALE["read"], "c" * 24, "chorale", "chorale copy")
    original.writes = [(CHANGED, True)]

    async def scene():
        use(copy, original)
        await call(server.propose(SOPRANO_IDEA, "soprano", replace=True))
        use(original, copy)
        in_copy = await call(server.score_info())
        return in_copy, await call(server.discard("p1"))

    in_copy, discarded = opened(tmp_path, monkeypatch, [original, copy], scene)
    assert original.id == "c" * 24 and "identify" not in copy.verbs
    assert server.stored()["open"] == {} and "p1" not in in_copy
    assert discarded.startswith("Discarded p1") and "undo" in original.verbs and "undo" not in copy.verbs


def test_a_renamed_copy_open_alone_neither_lists_nor_acts_on_its_originals_state_and_gets_its_own_id_to_write(tmp_path, monkeypatch):
    copy = Score(CHORALE["read"], "c" * 24, "chorale", "chorale copy")
    copy.writes = [(CHANGED, True)]
    (tmp_path / "proposals-v1.json").write_text(json.dumps({"next": 2, "open": {"p1": record("c" * 24)}}))
    folder = tmp_path / "checkpoints" / f"{TITLE} {'c' * 24}"
    folder.mkdir(parents=True)
    (folder / "001 before.json").write_text(json.dumps({"name": "before", "saved": "2026-12-01 10:00", "score": "c" * 24,
                                                       "info": [], "read": CHORALE["read"]}))

    async def scene():
        listed = await server.score_info()
        refusals = []
        for tool in (lambda: server.keep("p1"), lambda: server.discard("p1"), lambda: server.restore(1, "1")):
            with pytest.raises(ToolError) as refused:
                await tool()
            refusals.append(str(refused.value))
        return listed, refusals, await server.propose(SOPRANO_IDEA, "soprano", replace=True)

    listed, refusals, proposed = opened(tmp_path, monkeypatch, [copy], scene)
    assert "p1" not in listed and "before" not in listed and f'No checkpoints for "{TITLE}" yet.' in listed
    assert "Nothing was done" in refusals[0] and "Nothing was done" in refusals[1] and "There is no checkpoint 1" in refusals[2]
    assert copy.id != "c" * 24 and copy.name == "chorale copy" and copy.verbs.count("write") == 1
    assert "proposal id: p2" in proposed and server.stored()["open"]["p2"]["score"] == copy.id
    assert not {"color", "undo", "export"} & set(copy.verbs)


def test_two_windows_with_the_same_id_and_file_name_are_refused(tmp_path, monkeypatch):
    scores = [Score(CHORALE["read"], "d" * 24, "chorale", "chorale") for _ in range(2)]
    (tmp_path / "proposals-v1.json").write_text(json.dumps({"next": 2, "open": {"p1": record("d" * 24)}}))
    tools = [
        lambda: server.propose(SOPRANO_IDEA, replace=True), lambda: server.checkpoint("mark"), lambda: server.restore(1, "1"),
        lambda: server.keep("p1"), lambda: server.discard("p1"),
    ]

    async def scene():
        refusals = []
        for tool in tools:
            with pytest.raises(ToolError) as refused:
                await call(tool())
            refusals.append(str(refused.value))
        return refusals

    refusals = opened(tmp_path, monkeypatch, scores, scene)
    assert all(CLOSE in refusal and "Nothing was done" in refusal for refusal in refusals)
    for score in scores:
        assert score.id == "d" * 24 and not {"write", "color", "undo", "redo", "export"} & set(score.verbs)
    assert list(server.stored()["open"]) == ["p1"] and not (tmp_path / "checkpoints").exists()


def test_reading_a_score_with_no_id_leaves_it_as_it_is(tmp_path, monkeypatch):
    score = Score(CHORALE["read"])

    async def scene():
        return await server.score_info(), await server.read_score("1-2")

    opened(tmp_path, monkeypatch, [score], scene)
    assert score.id == "" and "identify" not in score.verbs


def test_a_score_without_an_id_matches_no_proposal_even_with_the_same_title(tmp_path, monkeypatch):
    score = Score(CHANGED)
    (tmp_path / "proposals-v1.json").write_text(json.dumps({"next": 2, "open": {"p1": record("f" * 24, post=CHANGED)}}))

    async def scene():
        listed = await server.score_info()
        with pytest.raises(ToolError) as refused:
            await server.discard("p1")
        return listed, str(refused.value)

    listed, refused = opened(tmp_path, monkeypatch, [score], scene)
    assert "p1" not in listed and "Nothing was done" in refused
    assert score.id == "" and not {"identify", "undo"} & set(score.verbs) and list(server.stored()["open"]) == ["p1"]


@pytest.mark.parametrize("bad", [
    {"p1": {k: v for k, v in record("f" * 24).items() if k != "score"}},
    {"p1": record("")},
    {"p1": record("F" * 24)},
    {"p1": record("f" * 24, tracks=["0"])},
    {"p1": record("f" * 24, post="C 0")},
    {"p1": record("f" * 24, pre=[1])},
    {"p1": record("f" * 24, steps=True)},
    {"p1": record("f" * 24, extra=1)},
    {"p1": [record("f" * 24)]},
    {"one": record("f" * 24)},
])
def test_a_proposals_file_with_a_record_of_the_wrong_shape_is_preserved(tmp_path, monkeypatch, bad):
    score = Score(CHANGED, "f" * 24, "bwv66.6")
    (tmp_path / "proposals-v1.json").write_text(json.dumps({"next": 2, "open": bad}))

    async def scene():
        listed = await server.score_info()
        with pytest.raises(ToolError) as refused:
            await server.keep("p1")
        return listed, str(refused.value)

    listed, refused = opened(tmp_path, monkeypatch, [score], scene)
    assert "left unchanged" in listed and "left unchanged" in refused
    assert json.loads((tmp_path / "proposals-v1.json").read_text())["open"] == bad
    assert "color" not in score.verbs


def test_checkpoint_files_with_other_names_or_another_scores_id_are_not_used(tmp_path, monkeypatch):
    score = Score(CHORALE["read"], "e" * 24, "bwv66.6")
    folder = tmp_path / "checkpoints" / f"{TITLE} {'e' * 24}"
    folder.mkdir(parents=True)
    for name in ("notes.json", "1 short.json", "12x.json"):
        (folder / name).write_text("{}")
    (folder / "002 theirs.json").write_text(json.dumps({"name": "theirs", "saved": "2026-12-01 10:00", "score": "a" * 24,
                                                       "info": [], "read": CHORALE["read"]}))

    async def scene():
        listed = await server.score_info()
        with pytest.raises(ToolError) as refused:
            await server.restore(2, "1")
        return listed, str(refused.value), await server.checkpoint("mine")

    listed, refused, saved = opened(tmp_path, monkeypatch, [score], scene)
    assert listed.count("\n2. unreadable, skipped") == 1 and "notes" not in listed and "short" not in listed
    assert refused.startswith("Checkpoint 2 cannot be restored") and "write" not in score.verbs
    assert saved.startswith('Checkpoint 3 "mine" saved')
    assert json.loads((folder / "003 mine.json").read_text())["score"] == "e" * 24


def test_an_unreadable_proposals_file_is_preserved_and_reported(tmp_path, monkeypatch):
    (tmp_path / "proposals-v1.json").write_text('{"next": 3, "open": {"p1": ')

    async def scene():
        return await server.score_info(), await server.score_info()

    first, second = opened(tmp_path, monkeypatch, [Score(CHORALE["read"])], scene)
    assert (tmp_path / "proposals-v1.json").read_text() == '{"next": 3, "open": {"p1": '
    assert "left unchanged" in first and "left unchanged" in second and "connected" in second


def test_an_unreadable_checkpoint_is_listed_as_such_and_not_restored(tmp_path, monkeypatch):
    score = Score(CHORALE["read"], "e" * 24, "bwv66.6")
    folder = tmp_path / "checkpoints" / f"{TITLE} {'e' * 24}"
    folder.mkdir(parents=True)
    (folder / "001 before.json").write_text("{")

    async def scene():
        listed = await server.score_info()
        with pytest.raises(ToolError) as refused:
            await server.restore(1, "1")
        return listed, str(refused.value)

    listed, refused = opened(tmp_path, monkeypatch, [score], scene)
    assert f"1. unreadable, skipped: {folder / '001 before.json'} cannot be read as this score's checkpoint." in listed
    assert refused.startswith(f"Checkpoint 1 cannot be restored: its file {folder / '001 before.json'} cannot be read as this score's checkpoint.")
    assert "write" not in score.verbs


@pytest.mark.parametrize("answer", [
    lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, stdout="\n"),
    lambda *args, **kwargs: (_ for _ in ()).throw(FileNotFoundError("powershell.exe")),
])
def test_without_a_documents_folder_score_info_says_to_set_the_token_file(monkeypatch, answer):
    monkeypatch.delenv("REFLETS_TOKEN_FILE", raising=False)
    monkeypatch.setattr(bridge_module.platform, "uname", lambda: SimpleNamespace(release="6.6.0-microsoft-standard-WSL2"))
    monkeypatch.setattr(bridge_module.subprocess, "run", answer)
    bridge_module.documents.cache_clear()
    try:
        assert asyncio.run(server.score_info()) == NO_DOCUMENTS
    finally:
        bridge_module.documents.cache_clear()


@pytest.mark.skipif(os.environ.get("REFLETS_HUM_TEST") == "1", reason="the humming test is turned on here")
def test_the_humming_test_is_off_unless_turned_on(monkeypatch):
    assert "hum_test" not in [tool.name for tool in asyncio.run(server.mcp.list_tools())]
    with pytest.raises(ToolError, match="opt-in"):
        asyncio.run(server.hum(test="twinkle"))


def test_takes_are_not_sent_without_the_users_agreement(tmp_path, monkeypatch):
    monkeypatch.setenv("REFLETS_TOKEN_FILE", str(tmp_path / "reflets-token.txt"))
    with pytest.raises(ToolError, match="Nothing was sent"):
        asyncio.run(server.hum_test(send=True, code="tester"))


def test_the_plugin_file_speaks_the_servers_protocol():
    text = (Path(__file__).parent.parent / "plugin" / "reflets-bridge.qml").read_text()
    assert int(re.search(r"property int proto: (\d+)", text)[1]) == PROTO == 25
    assert re.search(r'^    version: "([^"]+)"', text, re.M)[1] == "0.26.0"


def test_fresh_store_does_not_touch_development_data(tmp_path):
    previous = tmp_path / "proposals.json"
    previous.write_text("development data")
    assert server.stored() == {"next": 1, "open": {}}
    assert previous.read_text() == "development data"
    assert not server.proposals_file().exists()
