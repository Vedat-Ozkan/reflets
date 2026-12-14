# Reflets

See [CHANGELOG.md](CHANGELOG.md) for what changed in each release, and [PRIVACY.md](PRIVACY.md) for what leaves your computer.

A composing companion for MuseScore Studio, served over MCP. You talk to Claude (or another MCP host) about the score you have open, and it can write ideas into it for you to hear, then keep or discard.

What it does:

- Reads the open score: notes, marks, lyrics, repeats, meter and key changes.
- Writes ideas into the score in violet, as one undo step, and checks them by reading them back. You keep them (the notes turn black) or discard them. Claude can suggest accompaniments and harmonizations as ideas you audition.
- Saves checkpoints of the whole score and restores chosen bars from them.
- Runs chorale-style part-writing checks, and engraves bars to an image.
- Optional and experimental: harmony analysis, and humming a line into the score.

Reflets connects locally to a MuseScore plugin. The plugin listens on all network interfaces on one port between 8731 and 8740. See [connection privacy](PRIVACY.md#the-connection-to-musescore) before enabling it.

## Beta

Reflets is in beta. The first beta targets MuseScore Studio 4.7.5 on Windows with the server on Windows or WSL2. The bridge was tested live on Windows with MuseScore Studio 4.7.5. **Use a disposable copy with a unique filename.** A same-named copy in another folder can share proposals and checkpoints with the original.

## Known limits

- `discard` is refused, with nothing undone, if the idea's bars changed since it was written, or if another change came after it in MuseScore's undo history. Claude then says what you can do instead.
- The part-writing checks are chorale-style only: two to four voices of single notes moving mostly together. Chords and other textures are not checked.
- Glissandos cannot be written.
- Humming is experimental.
- The harmony analysis needs a separately installed model, and its labels are right only about half the time.
- Reflets stores an identity in each score it records something for (a proposal or a checkpoint). Save the score after Reflets has worked on it, or that identity is lost, and its checkpoints are no longer listed (their files stay on disk). Renaming the file or saving a new score for the first time has the same effect. See [Working on a copy](#working-on-a-copy).
- Reflets is not on PyPI: it cannot be published there while it depends on its engine directly from GitHub. Install it from GitHub as below.

## Requirements

- MuseScore Studio 4.7 or later, from [musescore.org](https://musescore.org/)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Git](https://git-scm.com/downloads). uv fetches Python and the engine ([sheet-music-analysis](https://github.com/Vedat-Ozkan/sheet-music-analysis), from GitHub).
- An MCP host, such as Claude Desktop, and editing its JSON config file.
- With the server in WSL2 and MuseScore on Windows: WSL2's mirrored networking, as the server connects to `127.0.0.1`.
- Optional, for the harmony draft in `analyze`: the AnalysisGNN model. It is not part of the install: it runs in its own Python environment with PyTorch, set up from a clone of [sheet-music-analysis](https://github.com/Vedat-Ozkan/sheet-music-analysis) as its README's "Draft model" section says (`.venv-agnn` and `artifacts/models/model.ckpt`). Name the two in the server's `env`, as absolute paths: `ANALYSISGNN_PYTHON` the environment's Python (`.venv-agnn/bin/python`, on Windows `.venv-agnn\Scripts\python.exe`) and `ANALYSISGNN_CHECKPOINT` the checkpoint. Without them `analyze` gives the notes table only, and says so.
- Optional, for `hum` (humming a line into the score): a microphone, and the `hum` extra, which adds SwiftF0, ONNX Runtime and sounddevice (about 40 MB). On Linux and WSL it also needs PortAudio packages. See [Humming](#humming) below.

## Install

1. Put the plugin in MuseScore's plugin folder:

   ```
   uvx --python 3.12 --from git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1 reflets install-plugin
   ```

   It copies `reflets-bridge.qml` to `Documents/MuseScore4/Plugins/reflets-bridge/` (from WSL, the Windows user's Documents folder). If MuseScore's plugin folder is elsewhere, set `REFLETS_TOKEN_FILE` to `reflets-token.txt` in that folder, here and in the server's `env`. Run this line again after every Reflets update, then restart MuseScore.
2. In MuseScore, enable Reflets Bridge under Home > Plugins.
3. Add the server to your MCP host.
   - Claude Desktop: in Claude, open Settings > Developer > Edit Config, which shows `claude_desktop_config.json`. Open that file in a text editor, paste the entry below for your system, and save it. If the file already has an `"mcpServers"` section, put the `"reflets"` entry inside it instead. Then quit Claude completely and reopen it.

     On Windows, copy this and replace `YOURNAME`, all three times, with the name of your user folder under `C:\Users`. It uses the full path of `uvx.exe` from the default uv install, and the two `UV_` lines are needed: Claude Desktop from the Microsoft Store redirects its programs' writes to `AppData`, which breaks uv's Python install there. Keep the double backslashes.

     ```json
     {
       "mcpServers": {
         "reflets": {
           "command": "C:\\Users\\YOURNAME\\.local\\bin\\uvx.exe",
           "args": ["--python", "3.12", "--from", "git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1", "reflets"],
           "env": {
             "UV_PYTHON_INSTALL_DIR": "C:\\Users\\YOURNAME\\.local\\share\\uv\\python",
             "UV_TOOL_DIR": "C:\\Users\\YOURNAME\\.local\\share\\uv\\tools"
           }
         }
       }
     }
     ```

     On macOS and Linux:

     ```json
     {
       "mcpServers": {
         "reflets": {
           "command": "uvx",
           "args": ["--python", "3.12", "--from", "git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1", "reflets"]
         }
       }
     }
     ```

   - Claude Code:

     ```
     claude mcp add reflets -- uvx --python 3.12 --from git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1 reflets
     ```

   - Codex:

     ```
     codex mcp add reflets -- uvx --python 3.12 --from git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1 reflets
     ```

     The first start installs Reflets, which can take longer than Codex's 10-second start limit. Add `startup_timeout_sec = 120` under `[mcp_servers.reflets]` in `~/.codex/config.toml`.

To work on Reflets itself, clone this repository, run `uv sync`, copy `.mcp.json.example` to `.mcp.json` with the path to the clone, and start Claude Code in it.

## First session

1. Open a score in MuseScore.
2. Run Plugins > Reflets Bridge. A violet pill at the top of MuseScore's window says "Reflets listening".
3. Ask Claude for an idea for some bars, for example "write a countermelody for the flute in bars 5 to 8". It appears in the score in violet.
4. Press Play in MuseScore to hear it.
5. Tell Claude to keep it (the notes turn black) or discard it (the bars go back as they were). Right after an idea is written, Ctrl+Z in MuseScore also removes it.

## Working on a copy

Reflets tells scores apart by an identity stored in the score together with the score's file name. A copy saved under another file name (Save As, or a copy in Explorer with a new name) is a new score to Reflets, whether it is open alone or beside the original: it shows none of the original's open ideas or checkpoints, cannot keep, discard or restore them, and gets its own identity before Reflets first writes to it.

Limits:

- A copy with the **same file name** in another folder cannot be told from the original. Opened alone, it shares the original's open ideas and checkpoints; opened beside the original, Reflets refuses to change either until one is closed. Give every copy its own file name.
- Saving a new score for the first time, or renaming the file, also counts as a new score: ideas proposed before that cannot be kept or discarded by Reflets afterwards (Ctrl+Z in MuseScore still removes them), and earlier checkpoints are no longer listed. Save and name the score before asking for ideas.
- The identity is stored in the score, and MuseScore stores it only when you save. A checkpoint saved on a score with no other changes does not make MuseScore ask to save on close: save the score yourself, or the checkpoint is no longer listed for it.

## Humming

Humming is experimental. It needs the `hum` extra. Install Reflets with it by using `reflets[hum] @ git+…` in place of the plain `git+…` reference:

- Claude Desktop: in the entry above, replace `"git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1"` with `"reflets[hum] @ git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1"`, one entry with its spaces, inside one pair of quotes. The `"args"` line then reads as below; a comma after its `]` stays where it was. Save, then quit Claude completely and reopen it.

  ```
  "args": ["--python", "3.12", "--from", "reflets[hum] @ git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1", "reflets"]
  ```

- Claude Code (remove the plain one first with `claude mcp remove reflets` if you added it):

  ```
  claude mcp add reflets -- uvx --python 3.12 --from 'reflets[hum] @ git+https://github.com/Vedat-Ozkan/reflets@v0.6.0b1' reflets
  ```

  In Windows Command Prompt, use double quotes around `reflets[hum] @ git+…` in place of the single ones.

On Linux and WSL, also `sudo apt install libportaudio2 libasound2-plugins pulseaudio-utils` and an `~/.asoundrc` with `pcm.!default { type pulse }` and `ctl.!default { type pulse }`, so the default device reaches WSLg's microphone and speakers.

Reflets keeps no audio from `hum` unless you set `REFLETS_HUM_SAVE` to a folder; then each take is saved there.

## Use

1. Open a score in MuseScore and run Plugins > Reflets Bridge once per session. It keeps running until MuseScore quits. A small violet pill at the top middle of MuseScore's window says "Reflets listening" when it starts (or, when it cannot start, why: it needs MuseScore 4.7 or later from musescore.org, could not save its key file, or found no free port), and for a few seconds after each thing Reflets does (connected, wrote an idea, kept it, undo). It shows only over MuseScore: if you are in another app, it waits until you switch back. After each idea is written, MuseScore scrolls to it and selects it, so Play starts just before it.
2. Ask Claude about the score, or to let you hum a line ("let me hum a melody into the flute from bar 9"). Reflets plays a bar of count-in clicks, then records you for the bars asked while the click goes on, and writes what you hummed as a violet idea. Speakers work best: each take then measures the delay between click and microphone from its own clicks. On headphones the delay is found from where your notes start; if notes still land late or early, ask Claude to calibrate humming (after a bar of count-in clicks, you say "ta" on each of 8 clicks).
   With scores open in several MuseScore windows, run the bridge in each; Claude works on the window you used last, so click into a window to work on its score.
3. Every `keep` and `checkpoint` saves the whole score as a MusicXML file in the plugin folder's `checkpoints`. They are never deleted for you; see [PRIVACY.md](PRIVACY.md).

## Humming test

Only for testers who were given a tester code. It sends recordings of your humming to the developer, so it is off unless you turn it on.

1. Install with the `hum` extra (see [Humming](#humming)).
2. Add `REFLETS_HUM_TEST` set to `1` to the server's environment, then restart your MCP host. In Claude Desktop on Windows, the `"env"` section gets one more line (add a comma after the line before it):

   ```
   "REFLETS_HUM_TEST": "1"
   ```

   In Claude Code: `claude mcp add reflets -e REFLETS_HUM_TEST=1 -- uvx …` with the rest of the `hum` line above.
3. Open a new empty 4/4 score and tell Claude "let's do the humming test". It takes about ten minutes: Reflets plays eight short tunes one at a time and you hum each back along with the click. At the end Claude asks for your code and whether you agree to send the recordings. Nothing is sent unless you say yes.

**Consent and what is sent.** For each tune, the recording of your humming and what Reflets heard and wrote from it (the notes, tempo, key and the staff's instrument), with your tester code. Not your name, your score, or the name of your microphone or headphones.

**Retention.** The recordings are stored in the developer's Cloudflare storage until the developer downloads them, which deletes them there; the developer then keeps the downloaded copies to improve humming, with no set end date. Your computer also keeps a copy, in `hum-test` in the plugin folder.

**Deletion.** To have yours deleted, contact the person who supplied your tester code privately and give them the code. Never post it in a public issue.

## Docs

- `docs/spec-core.md`: design of the plugin, server, wire protocols and tools
- `docs/plan-2026-10-14.md`: planning and research summary
- `research/`: research reports and spike results

## Licence

MIT, see `LICENSE`.
