# Reflets 0.6.0b1 release handoff

Pre-release snapshot from 2026-12-14. Branch and publication status below refer to the original handoff. **Ready for live acceptance testing. Hold the forum announcement and public release.** The first beta targets MuseScore Studio 4.7.5 on Windows with the MCP server on Windows or WSL2. The goal is 10–20 volunteer testers. No existing users need migration support.

**Start here.** Preserve the current working tree, review the identity and network risks below, then test the actual plugin in a disposable Windows profile. A passing Python suite cannot establish that the QML works in MuseScore.

## 1. Recover and preserve the candidate

- Local branch `beta-readiness` started at `a6c5290e3e46a221ec73e6d7db341d973ce4498c` on `origin/main`. The implementation and this document are **uncommitted** at handoff. Local `main` was behind. Checking out the base commit alone loses the candidate.
- Run `git status --short --branch`, `git diff --stat`, `git diff --check` and `git ls-files --others --exclude-standard`. Review new files separately. Include the issue form, privacy notice, beta docs, test fixture, installer tests, identity tests and JavaScript tests in the candidate commit. Never stage user scores, tokens, recordings, local MCP settings or worker reports.
- No branch push, PR, tag, GitHub prerelease, forum post or live plugin installation was performed. The README references a planned tag. Use the local checkout until that tag exists. Verify remote state again before release.
- Read [CLAUDE.md](../../CLAUDE.md), [the specification](../spec-core.md) including decision 55, [README](../../README.md), [changelog](../../CHANGELOG.md) and [privacy notice](../../PRIVACY.md). Keep cited spec lines stable.

### Evidence already collected

| Check | Local result on the candidate |
|---|---|
| Python 3.12 default install | 78 passed, 2 skipped |
| Python 3.12 with hum | 91 passed |
| JavaScript helpers in Node | 3 passed with simulated Qt, FileIO and score objects |
| Packaging | Lock updated, sdist and wheel built, wheel installed into an empty environment, CLI copied byte-identical QML to a temporary folder |
| Static checks | Python compilation and Git whitespace check passed |
| Still unverified | Windows CI, native Windows and WSL onboarding, tagged Git install, real microphone, firewall behavior, macOS and native Linux integration |

Counts are separate runs with overlapping coverage. The live MuseScore run of 2026-12-14 is in section 4, Live results.

**Test isolation incident.** An offline captured-score test reached the Windows plugin folder and renamed the existing development `proposals.json` while handling an incompatible record. The original file was immediately moved back without overwriting anything and its size verified. No content hash was taken beforehand. Leave that file alone. [conftest.py](../../tests/conftest.py) now redirects offline tests to temporary storage. New proposal data uses `proposals-v1.json`. Unreadable records stay in place and block edits. Keep the regression tests. Live scripts run outside pytest and do not get this protection.

## 2. Outstanding engineering decisions

### A. Score identity and undo safety — release gate

Read [plugin](../../plugin/reflets-bridge.qml) functions `identify` and `info`, [score parsing](../../reflets/score.py), [server](../../reflets/server.py) functions `identified`, `unique`, `holding`, `stored`, `checkpoint_data` and `discarded`, and [identity tests](../../tests/test_identity.py).

Reflets stores a 24-hex ID and the file name in score metadata. A renamed copy receives its own ID on first write. No proposal matches by title. Renaming or first saving a previously untitled score can disconnect earlier history. Two simultaneous windows with the same ID and file name should refuse changes.

**Accepted for the limited beta with a unique-filename requirement.** a copy in another directory with the same file name, opened alone, can inherit the original's proposals and checkpoints. Reproduce with two disposable files. Investigate whether 4.7.5 exposes a reliable document path or per-document identifier in the supported plugin API. Do not assume it does. If it does, test path normalization, Save As, unsaved documents, renames and reopening. If it does not, evaluate an explicit way to establish a separate identity for a copy before using history. Never fall back to title. If ambiguity remains, get an explicit decision on accepting the limitation for a restricted beta, require unique filenames in the invitation and keep general availability on hold. A warning alone does not resolve the risk.

Verify that `setMetaTag` persists after save, close and reopen and whether it prompts the user to save. Check the effect on undo and modified state. Verify read-only inspection leaves a fresh score untouched. If the first save loses history, document and demonstrate saving under the final filename before the first proposal. Verify that the ID returned by the plugin is the one subsequently read.

Also test manual edits inside and outside a proposed range, native Undo/Redo, stale proposals after restart, and interruption between write and reply. Confirm no duplicate writes, lost edits or unrelated changes. Discard can refuse if later edits interfere. Review the wording in the README, issue drafts and changelog against actual refusal and recovery behavior. Checkpoints are MusicXML exports plus metadata. Keep independent native score backups.

### B. Bridge and privacy — release gate

- The plugin listens on all network interfaces on one port in 8731–8740. Reflets connects over loopback. The socket is unencrypted. Token authentication and the MusicXML export restriction do not establish network isolation.
- In a disposable Windows profile, verify local operation with inbound network access blocked, including the WSL2 case. Record Windows network profile, firewall settings and verdict. Do not weaken a user's existing firewall. If the privacy instructions fail, correct them before distribution.
- Confirm an absent or malformed secret prevents startup, reinstall repairs it, and a valid secret survives reinstall. Inspect actual permissions on secret and session token files on Windows and WSL. Review cloud-synced Documents risks. Confirm plugin folder selection works with spaces and non-ASCII names. Check export containment with actual Qt path handling, including linked directories. Restrict further if needed.
- Check the default MCP tool list excludes research uploads. Confirm ordinary humming saves no recordings by default. Test refusal without agreement with synthetic data and a mock endpoint. The assistant supplies `agree=True`. That flag alone cannot prove human consent. Before inviting research participants, verify the consent process, private contact through the tester-code issuer, retention and deletion procedure. Keep research disabled if unresolved. Do not send real audio or touch production storage during ordinary acceptance testing.
- Review bug reports for private paths, music, titles, usernames, device names, credentials and tester codes. Request redacted output only.

## 3. Reproduce the local checks

Run from the checkout in Bash with Python 3.12, uv, Git, Node and the platform's audio runtime. Localhost sockets must work. Use separate environments because the optional audio packages can remain installed across runs.

```bash
set -eu
work=$(mktemp -d)
export REFLETS_TOKEN_FILE="$work/plugin/reflets-token.txt"
unset REFLETS_HUM_SAVE REFLETS_HUM_TEST REFLETS_TAKES_URL
uv lock --check
export UV_PROJECT_ENVIRONMENT="$work/base"
uv sync --locked --python 3.12
uv run --locked pytest -q -rs
export UV_PROJECT_ENVIRONMENT="$work/hum"
uv sync --locked --python 3.12 --extra hum
uv run --locked --extra hum pytest -q -rs
node tests/bridge_helpers.test.cjs
git diff --check
uv build --out-dir "$work/dist"
uv venv --python 3.12 "$work/wheel"
uv pip install --python "$work/wheel/bin/python" "$work"/dist/*.whl
"$work/wheel/bin/reflets" install-plugin
cmp plugin/reflets-bridge.qml "$work/plugin/reflets-bridge.qml"
```

Use a **fresh shell** for live testing. The temporary token path above deliberately cannot reach MuseScore. Review every failure and skip. Recheck the built archives for unexpected files. Windows CI runs the base suite, Ubuntu adds humming. Confirm both jobs run and pass on the exact candidate SHA. Add Windows audio coverage when feasible. Fix CI failures before tagging.

## 4. Live MuseScore runbook

Use a clean Windows test account or isolated VM. Keep personal scores closed. Copy inputs to a scratch directory and save backups outside it. Some scripts rewrite every measure and remove their own checkpoints. Never point them at irreplaceable work. Start with one MuseScore window. Disable other MCP clients during automated runs. Confirm the server and plugin use the same test folder.

1. In the disposable account run `uv sync --locked --python 3.12` and `uv run --locked reflets install-plugin` from the checkout. If using a custom plugin folder, set `REFLETS_TOKEN_FILE` to the absolute token path for installation and server, and configure MuseScore to load that folder.
2. Restart MuseScore, enable Reflets Bridge in Home → Plugins, open a disposable score and run Plugins → Reflets Bridge. Check the status indicator, `score_info`, bridge 0.26.0 and protocol 25. Save the test score under its final unique name before writes.
3. Run each script separately with `uv run --locked python tests/live_doctor.py`, substituting the file below. Change fixtures between runs. Check console lines as well as exit status. Capture redacted evidence for each case. A required case reporting SKIP remains open.

| Script | Setup and expected evidence |
|---|---|
| `live_doctor.py` | Running plugin. Check missing plugin, secret, token, protocol and connection diagnostics. |
| `live_write.py` | Locate the intended nocturne fixture described in CLAUDE.md. It is not listed at the top level of tests/data. Confirm the expected score before running. Verify violet notes and marks, keep and discard. |
| `live_roundtrip.py` | Disposable scores with tuplets, ties, lyrics and multiple voices. Compare before and after, including unrelated staves. |
| `live_proposals.py`, `live_checkpoint.py` | Saved scratch score. Verify restart persistence, undo, proposal ownership, export and checkpoint listing. |
| `live_restore.py` | Import a copy of `tests/data/numbering.musicxml`. Check repeated bar labels, restore, keep and discard. |
| `live_windows.py` | Two distinct scores in separate windows with both bridges running. Verify focus and proposal routing. |
| `live_identity.py` | Follow the special setup below. Verify metadata persistence, copy separation and refused export paths. |
| `live_recast.py`, `live_lines.py`, `live_fermata.py` | Import `recast.musicxml` for the first two, `bwv66.6.musicxml` for the last. Check meter, hairpins and fermatas. |
| `live_read.py`, `live_check.py`, `live_render.py` | Use the fixture matrix in CLAUDE.md, including the planted part-writing errors, chorale and non-chorale case. Check rendered images visually. |
| `live_analyze.py`, `live_hum.py` | Verify useful fallback without the optional model. Separately test installations advertised as working. Review script options before using a microphone or saved takes. |

**Identity setup matters.** Create a multi-bar score with voice 2 free in bar 2. Record a checkpoint and save. Copy the saved file under a different filename in Explorer. Open the copy in a second window and run the bridge there. Focus the original immediately before starting `live_identity.py`. The script requests an identity for the active score first, so starting on the copy can invalidate the setup. Require the copy case to actually run. Then repeat manually with a renamed copy opened alone and with identical filenames in different directories. Verify that a request for an original proposal by ID can route to its original window without changing the copy.

### Live results, 2026-12-14

Run by Claude through computer use on the owner's own Windows account (MuseScore Studio 4.7.5, server in WSL2 from the uncommitted `beta-readiness` tree on `a6c5290`), not a disposable one; the owner chose to keep bridge 0.26.0 installed, 0.25.1 is backed up in `out/beta/live/`. Every score was a copy in `Documents/MuseScore4/Scores/reflets/beta-live/`. Logs are in `out/beta/live/` (git-ignored). `ANALYSISGNN_PYTHON` and `ANALYSISGNN_CHECKPOINT` were set for the doctor run.

| Script | Score | Result |
|---|---|---|
| plugin started without `reflets-secret.txt` | nocturne | refused, toast "missing or invalid secret. Run reflets install-plugin again"; started after `install-plugin` |
| `live_doctor.py` | nocturne | 9 PASS (with the model unset, the running-bridge line FAILs only on the expected model NOTE) |
| `live_write.py` | nocturne | 70 PASS |
| `live_roundtrip.py` | nocturne (38 bars), groups (tuplets), lyrics | PASS each |
| `live_proposals.py` | nocturne | 8 PASS |
| `live_checkpoint.py` | nocturne | 7 PASS |
| `live_restore.py` | numbering import | 8 PASS, 1 SKIP (the fixture sets no stem direction or beam mode) |
| `live_recast.py`, `live_lines.py` | recast import | 9 PASS, 2 PASS |
| `live_fermata.py` | bwv66.6 import | 9 PASS |
| `live_check.py` | bwv66.6, part_writing_motion, marks (rules do not apply) | 2, 3, 1 PASS |
| `live_render.py` | bwv66.6, part_writing_motion, groups (rules do not apply) | 6 PASS each; PNG of bwv66.6 bars 0-7 checked by eye (fermatas, three findings circled on MuseScore's numbers). On marks (4 bars) the script stops on its own `render("1-5")`: a limit of the script, not of Reflets |
| `live_analyze.py` | bwv66.6, groups | 3 PASS each |
| `live_read.py` | bar-fields, marks, system-marks, decorations, groups, lines, lyrics, repeats, keys | PASS on every fixture |
| `live_windows.py` | groups copy + nocturne, two windows | 6 PASS |
| `live_identity.py` | saved score with a checkpoint + Explorer-style copy under another name, two windows | 10 PASS, copy case ran |
| `live_hum.py` (`--extra hum`, saved takes, no microphone) | groups copy | 64 PASS, 2 FAIL: takes `20261028-193731` and `20261029-231528` (Twinkle) each give one note outside C major. `reflets/hum.py` is unchanged on this branch, so this is existing transcription accuracy, not a regression |

Manual matrix on a disposable saved score, with hand edits made in MuseScore:

- Read, render and analyze leave a saved score unmodified (no `*` on its tab).
- A hand edit in another bar after `propose`: `discard` refuses, the idea stays open, both bars unchanged. After Ctrl+Z of the hand edit, `discard` works and the bar is back as before.
- A hand edit inside the idea's bar: `discard` refuses with nothing undone; `keep` keeps the bar as the user left it and saves a checkpoint.
- Undoing a kept idea's keep in MuseScore (Ctrl+Z) turns its notes violet again while `score_info` lists no open idea: cosmetic, nothing lost.

Findings for section 2A:

- **The id does not mark the score modified.** After `identify`, `checkpoint` or `propose` the tab shows no `*`, and MuseScore closes or quits without asking to save, so the id is lost unless the user saves for another reason. This happened here: the id `live_windows.py` stamped was dropped at quit, leaving that checkpoint folder orphaned. After Ctrl+S the `.mscz` holds `refletsId` and `refletsName`, and the id read back is the one written.
- **Same file name in another folder, opened alone, shares history (reproduced).** `beta-live/elsewhere/identity-original.mscz`, a copy of the saved original, lists the original's checkpoint 1 as its own, and its `keep` saved checkpoint 2 into the original's folder. This is the open release gate in 2A.
- Ctrl+Q quits every MuseScore window, not only the focused one.
- **Marking the score changed (spike, `spikes/metatag/`).** In 4.7.5 `setMetaTag`, even inside `startCmd`/`endCmd`, adds no undo step and leaves the score unmodified, and the plugin API shows no modified flag (the score's properties hold none). Setting one element's colour to another value and back inside the same command does add an undo step (named as the command) and marks the score modified, so MuseScore asks to save on close; Ctrl+Z of that step makes the score unmodified again while the id stays set in memory. The score object also has an `eid`, which a file copy would carry too, so it does not tell copies apart.
- **Decided 2026-12-14 by the owner: warn, no extra undo step.** `checkpoint` now ends with a reminder to save the score in MuseScore (spec decision 55, README "Working on a copy"); `live_checkpoint.py` checks it, 8 PASS.

Stop on unexpected writes, missing edits, metadata loss, crashes or exposure of private information. Preserve only sanitized logs, the candidate SHA and disposable repro inputs. Reproduce, add a regression, fix and rerun affected checks.

## 5. Publish in order

1. Review [launch checklist](launch-checklist.md) alongside this handoff. Record the exact tested OS, MuseScore build, server environment, MCP host and limitations. Replace pending-test statements only with observed results. Align the [forum draft](forum-post.md), README, privacy notice and release notes. Confirm the optional humming extra, experimental analysis model, chorale limits, possible provider charges and data flow are clear.
2. Review and commit the intended changes locally. With publication authorization, push the branch, open a PR and verify the [workflow](../../.github/workflows/tests.yml). Date the changelog on release day. Confirm the tested merge SHA. Verify package `0.6.0b1`, eight README lines pinned to `@v0.6.0b1`, plugin 0.26.0 and protocol 25. The reinstall diagnostic constructs the tag from the package version. Do not use `v0.6.0-beta.1`.
3. On an approved clean release checkout, verify no conflicting tag exists. Use the reviewed merge SHA in place of `REVIEWED_SHA`. The following commands publish externally. Do not run them as part of testing.

```bash
git tag -a v0.6.0b1 REVIEWED_SHA -m "Reflets 0.6.0 Beta 1"
git push origin refs/tags/v0.6.0b1
git ls-remote --tags origin 'refs/tags/v0.6.0b1*'
```

4. Before announcing, use a fresh Windows account without cached GitHub credentials or uv packages. Follow the tagged README exactly. Verify the public engine dependency resolves, the generated reinstall command works, and Claude Desktop starts after restarting. Check the Microsoft Store paths, first-start delays, installation in redirected Documents and uninstall. Repeat with Codex or Claude Code and WSL2 if claiming support. Exercise reading, proposal, playback, discard, keep and reopening. Test the hum extra separately. If a published tag fails, fix forward with a new beta version instead of moving the tag.
5. Prepare a reviewed release notes file covering prerequisites, install link, changes, known limits, privacy, recovery and bug reporting. Publish as a **prerelease** only after the tagged install passes and publication is authorized.

```bash
gh release create v0.6.0b1 --verify-tag --prerelease --title "Reflets 0.6.0 Beta 1" --notes-file docs/beta/release-notes.md
```

6. Record the [demo](demo-script.md) on an original or cleared score. Use actual playback. Hide private windows and paths. Show a suggestion, discard before other edits, then keep an alternative. Label humming optional. Check the video and release links signed out. Review [issue drafts](issues.md), confirm the [bug form](../../.github/ISSUE_TEMPLATE/bug.yml) works and remove obsolete issue claims.
7. With permission to post, review current pinned guidance in the [MuseScore Plugins forum](https://musescore.org/en/forum), then use the draft to recruit 10–20 testers. Avoid the team Announcements category. Hold wider promotion until the first group reports successful installs and safe edits.

## 6. After release and rollback

Track install attempts, independent completions, composing sessions, repeat use, refusal reports and platform versions. Initial targets are ten independent installs, five completed sessions, three returning testers and zero confirmed unintended score changes. Treat these as planning targets. Investigate every report of lost work immediately.

If editing or privacy fails, pause recruitment, warn testers through approved channels and mark the affected release unsafe. Advise quitting MuseScore to stop the listener, disabling the plugin and MCP entry, and preserving native backups and local history. Avoid overwriting originals or promising full recovery from MusicXML. Reproduce with synthetic material. Publish a corrected prerelease only after repeating affected tests. Track research deletion requests privately.

Later work includes native Windows installation improvements, macOS and Linux live validation, reducing manual MCP configuration, stronger network isolation and evaluating PyPI once the engine's direct Git dependency is resolved. These can follow the first limited beta if unsupported features remain clearly identified.

### Acceptance record to fill in

| Evidence | Result, date, operator and link to redacted logs |
|---|---|
| Candidate SHA, branch and working tree | Pending |
| Repeat offline checks, package and CI | Pending |
| Live edit, undo and recovery matrix | Passed 2026-12-14 on the owner's account (Claude via computer use), section 4 Live results; interruption between write and reply not tried live |
| Copy isolation and residual risk decision | Renamed copy separated (live_identity 10 PASS); same name in another folder shares history (reproduced 2026-12-14); id not saved unless the user saves. Decision pending |
| Firewall, credentials and privacy review | Pending |
| Clean tagged Windows installation and removal | Pending |
| Optional features tested or explicitly excluded | Pending |
| Release approval, tag and GitHub URL | Pending |
| Demo, forum approval and post URL | Pending |
| First tester feedback and next release decision | Pending |
