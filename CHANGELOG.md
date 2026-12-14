# Changelog

## v0.6.0b1 (2026-12-14)

The first beta. Plugin 0.26.0, protocol 25: run `install-plugin` again and restart MuseScore.

- Ideas show in violet, coloured whole, and `keep` turns them black on the kept bars.
- `discard` refuses, with nothing undone, when the idea's bars changed since or another change came after it in MuseScore's undo history, and says what to do instead.
- `score_info` lists the open ideas, and leaves out any undone in MuseScore.
- A write that the plugin answered with an error after it may have landed stays recorded and is checked on the next call.
- Plainer setup and messages: Claude Desktop config for Windows, and the status pill says why the bridge cannot start.
- Each score now has its own Reflets identity, stored in the score, in place of matching by title. It is added only when Reflets records a proposal or a checkpoint. Save the score afterwards. MuseScore does not count the identity as a change, so `checkpoint` reminds you to save.
- The identity remembers the score's file name. A copy saved under another file name, opened alone or beside the original, sees none of the original's ideas or checkpoints, and gets its own identity before Reflets first writes to it. Two open windows with the same identity and file name (a copy in another folder) are refused until one is closed.
- Checkpoints are kept by score identity, so a retitled score keeps them. Each records its score's identity, and one of another score is not restored.
- A damaged `proposals-v1.json`, or one with a record of the wrong shape, is reported and left untouched. A damaged checkpoint is listed as unreadable, and `restore` refuses it; checkpoint files not named `NNN name.json` are ignored.
- When the Documents folder cannot be found, Reflets says so and asks for `REFLETS_TOKEN_FILE`.
- The plugin exports scores only into its own folder.
- `install-plugin` writes a secret, `reflets-secret.txt`, that the plugin uses to make each session's token. Without it the plugin does not start, so copying the plugin file by hand is no longer enough; `score_info`'s checklist names a missing secret.
- The humming test is opt-in (`REFLETS_HUM_TEST=1`), and sends nothing unless you agree.

## v0.5.3 (2026-11-13)

- A write whose answer never came is recorded first, then settled by reading its bars back on the next call.
- The humming test no longer uploads the device name.
- The plugin's hello names the installed version.

## v0.5.2 (2026-11-06)

- A change whose answer never came is not sent again.
- Calibration beats the last take's delay.
- A failed details upload is sent again.

## v0.5.1 (2026-11-05)

- Bars are found by position.
- A repeated bar number reads as `mNb`, `mNc`.

## v0.5.0 (2026-10-31)

- `hum`: hum a line into a staff, with rests, repeated notes, slides and a tempo mark when the take's tempo differs from the score's.
- The delay between click and mic is found from where the hummed notes start.
- Pitches more than a quarter of a semitone out of key are snapped to the key.
- A humming test for testers: Claude walks them through the tunes and uploads the takes.
- A voice written twice is refused, as are zero durations, values under a 128th and reversed bar ranges.

## v0.4.0 (2026-10-24)

- Several MuseScore windows can each run the bridge (plugin 0.25.0); each tool call uses the window active last.
- `discard` and `keep` close a proposal that is no longer in the score and say so.
- Setup for Codex added to the README.

## v0.3.3 (2026-10-23)

- `score_info` lists the open score's checkpoints.
- `restore` takes a checkpoint and bars again, because Claude Desktop's permission check refused listing through it.

## v0.3.2 (2026-10-23)

- Ten tools: the connection checklist moved into `score_info`, and the checkpoint list into `restore`.
- The harmony model is used only when `ANALYSISGNN_PYTHON` and `ANALYSISGNN_CHECKPOINT` name existing files.
- The status toast is drawn inside MuseScore's window and moves with it (plugin 0.24.6).

## v0.3.1 (2026-10-23)

- One-command install: `reflets install-plugin` copies the plugin to MuseScore's plugin folder.
- Native Windows finds the Documents folder through PowerShell.
- The connection checklist names unset model variables.

## Before v0.3.1 (2026-10-18 to 2026-10-22)

- Reads the open score as N1x: notes, marks, decorations, lines, lyrics, repeats and bar fields.
- `propose`, `keep` and `discard` write ideas into the score in one undo step, checked by reading them back.
- Ideas keep the score's marks, decorations, lines and lyrics, and can change meter, key and repeats.
- `check`, `analyze` and `render` give part-writing faults, a harmony draft and an engraved PNG.
- `checkpoint` and `restore` save the whole score and write chosen bars back.
- A status toast shows what Reflets did.
