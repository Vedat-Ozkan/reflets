# Forum post draft (musescore.org)

**Title:** Reflets – open-source MuseScore bridge for Claude/Codex (beta testers wanted)

---

**You need:** MuseScore Studio 4.7 or later from musescore.org, [uv](https://docs.astral.sh/uv/getting-started/installation/), [Git](https://git-scm.com/downloads), an AI app that supports MCP (the steps below use Claude Desktop on Windows), and you must be comfortable editing a JSON config file.

The first beta targets Windows with MuseScore Studio 4.7.5.

I am looking for 10–20 Windows users to try Reflets, a free, open-source (MIT) bridge between MuseScore and an AI assistant. You keep working in MuseScore and talk to the assistant about the score you have open.

Your AI provider may charge for usage. I especially want to know whether you could install Reflets without help and whether you kept any of the musical ideas.

**What it does**

- Reads the open score.
- Writes ideas into it in violet, as one undo step. You press Play, then keep or discard. Claude can suggest accompaniments and harmonizations as ideas you audition.
- Saves checkpoints of the whole score and restores chosen bars.
- Runs chorale-style part-writing checks.
- Optional and experimental: harmony analysis (a separate model to install), and humming a line into the score (a microphone and an extra install).

**Known limits**

- **Keep a backup and give your test copy a unique filename before opening it.** A copy with the same filename in a different folder can share suggestions and checkpoints with the original.
- Discard is refused, with nothing undone, if you edited the idea's bars or changed anything else afterwards. It tells you what you can do instead.
- The part-writing checks are for two to four single-note voices, not chords.
- Glissandos cannot be written.
- Press Ctrl+S after saving a checkpoint, even if MuseScore shows no unsaved changes. Otherwise the score may lose its link to the checkpoint.
- Not on PyPI; it installs from GitHub.

**Install (Claude Desktop on Windows):** follow [the README](https://github.com/Vedat-Ozkan/reflets/blob/v0.6.0b1/README.md#install).

**Privacy:** what you ask about goes to your AI provider (Anthropic, for Claude) under their terms. Reflets itself sends nothing, unless you turn on the humming test and agree. Keep and checkpoint save full copies of your score under Documents. While MuseScore runs, the bridge listens on your network, guarded by a token; you can block it in your firewall. Details: [PRIVACY.md](https://github.com/Vedat-Ozkan/reflets/blob/v0.6.0b1/PRIVACY.md). For deletion requests, contact the person who gave you the tester code privately.

**Bugs:** please report them in [GitHub issues](https://github.com/Vedat-Ozkan/reflets/issues). If something fails, ask the assistant for "score info" and remove names, paths, titles and unpublished music before sharing the output. Do not attach private scores.

Reflets is not made or endorsed by MuseScore, Anthropic or OpenAI.
