# Reflets 0.6.0 Beta 1

Try an accompaniment or a different ending directly in MuseScore Studio. Reflets writes your AI assistant’s suggestions in violet so you can play them before deciding what to keep.

**Start with a backup and a disposable copy saved under a unique filename.** A copy with the same filename in another folder can share the original’s suggestions and checkpoints. Press Ctrl+S after creating a checkpoint or keeping an idea, even if MuseScore shows no unsaved changes. Without saving, the score can lose its link to the history.

## Getting started

This limited beta targets Windows with MuseScore Studio 4.7.5. You need Git, uv and an MCP client such as Claude Desktop or Codex. Your AI provider may charge for use and receive score information. Read the [privacy notice](https://github.com/Vedat-Ozkan/reflets/blob/v0.6.0b1/PRIVACY.md) before enabling the bridge. It listens on all network interfaces and uses an unencrypted connection.

Follow the [installation instructions](https://github.com/Vedat-Ozkan/reflets/blob/v0.6.0b1/README.md#install) to install bridge 0.26.0 and the matching server. Ask the assistant to read the score, suggest a short passage, and discard it before making other edits.

## Limits and feedback

- Discard can refuse after other edits. Keep your native score backup.
- Part-writing checks cover two to four single-note voices. Harmonic analysis needs a separate experimental model.
- Humming requires an optional installation and can produce wrong notes. Two saved test recordings each produced one out-of-key note.
- To stop the bridge, save your work and quit MuseScore. Disable the plugin and remove the Reflets entry in your MCP client before restarting if you want to leave the beta.

[Report issues](https://github.com/Vedat-Ozkan/reflets/issues) with your OS, MuseScore version, AI client and reproduction steps. Remove names, file paths, credentials and private music before sharing logs.
