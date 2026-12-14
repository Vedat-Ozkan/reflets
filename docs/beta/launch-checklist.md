# Beta launch checklist (v0.6.0b1)

See the [detailed handoff](handoff.md) for the current evidence, remaining risks, live test fixtures and publication sequence.

In order. Each item says how to check it.

## Blockers

- [ ] Confirm each research tester has a private way to contact their code issuer for deletion.
- [ ] **Lock file.** Run `uv lock`. Check: `uv run --locked pytest` starts without asking for a lock update.
- [ ] **Full offline suite.** `uv run --locked pytest`, then `uv run --locked --extra hum pytest`. Check: no failures.
- [ ] **CI.** Push the branch. Check: both Ubuntu and Windows jobs are green. The Windows job has never run.
- [x] **Install the build.** `uv run reflets install-plugin`, restart MuseScore, run the bridge. Check: `score_info` says bridge 0.26.0, and `reflets-secret.txt` is in the plugin folder.
- [x] **Live tests** on **disposable scores only** against that build, each with `uv run python tests/<file>`. Check: every line says PASS. Done 2026-12-14 on the owner's own Windows account (not a disposable one), results in handoff section 4.
  - [x] `live_write.py`, with the nocturne open.
  - [x] `live_roundtrip.py`, with a disposable test score open.
  - [x] `live_proposals.py`, with a disposable test score open.
  - [x] `live_restore.py`, with `tests/data/numbering.musicxml` opened as an import.
  - [x] `live_windows.py`, with two windows holding different scores, the bridge run in each.
  - [x] `live_identity.py`, set up as the file asks.
- [ ] **Version.** `pyproject.toml` says `0.6.0b1`. Check: the file, and `git grep -n "@v0.5"` finds no line in `README.md`.
- [ ] **Changelog.** Date the `v0.6.0b1` heading. Check: it no longer says "unreleased".
- [ ] **Merge and tag.** Merge to `main`, then tag `v0.6.0b1` (not `v0.6.0-beta.1`) and push the tag. Check: `git ls-remote --tags origin v0.6.0b1` shows it.
- [ ] **README pins.** Every pin says `@v0.6.0b1`. Check: `git grep -c "@v0.6.0b1" README.md` gives 8 (lines with a pin).
- [ ] **Clean install.** On a new Windows account with no Git credentials, install uv and Git, run the README's `install-plugin` line and add the Claude Desktop entry. Check: the download asks for no login (which also shows the engine repository is public), and `score_info` answers in Claude Desktop.

## Nice to have

- [ ] Record the demo video (`docs/beta/demo-script.md`) and put its link in the forum post. Check: the link plays in a private browser window.
- [ ] Deny MuseScore in the Windows firewall and use Reflets. Check: `score_info` still connects. `PRIVACY.md` says this works.
- [ ] Send one humming test take with a real code. Check: `eval/hum_pull.py` downloads it, and the bucket is then empty.
- [ ] Open the issues in `docs/beta/issues.md`. Check: they show on GitHub.
- [ ] Check the bug form. Check: "New issue" on GitHub offers it.
- [ ] Post `docs/beta/forum-post.md`. Check: every link in the post opens.

## After launch, watch

- [ ] Install failures: uv, Git, the JSON config, Python downloads in Claude Desktop from the Microsoft Store.
- [ ] Connection failures: ask for the `score_info` text.
- [ ] Refusals testers did not expect: `discard`, two copies of one score.
- [ ] Reports of a score changed or damaged. Treat these first.
- [ ] Reports from macOS or Linux, which are untested.
- [ ] Humming test uploads and deletion requests.
- [ ] Number of testers against the 10-20 asked for.
