# Issues to open at launch

## macOS and Linux are untested

Labels: `known-limit`, `help wanted`, `platform`

The beta targets Windows with MuseScore Studio 4.7.5. Live testing on macOS and Linux is pending. If you try it, say what worked and what did not, with the text `score_info` gives.

## Reflets cannot be installed from PyPI

Labels: `known-limit`, `packaging`

Reflets depends on its engine, `sheet-music-analysis`, directly from GitHub, and PyPI does not accept such a dependency. Install from GitHub as the README says. Fixing this needs the engine published as a package.

## Live MuseScore tests still require a manual run

Labels: `known-limit`, `testing`

CI exercises the JavaScript token and export helpers and uses a test server for the Python bridge. The live scripts still need a running MuseScore instance to check the plugin APIs and undo behavior.

## The bridge listens on all network interfaces

Labels: `known-limit`, `security`

The plugin listens on a port from 8731 to 8740 on every interface, because MuseScore's WebSocket API has no way to choose one. A per-session token guards it, and the connection is not encrypted. Denying MuseScore in the firewall is fine for local use. See `PRIVACY.md`.

## Checkpoints are never pruned

Labels: `known-limit`, `enhancement`

Every `keep` and `checkpoint` saves the whole score as MusicXML in the plugin folder's `checkpoints/`, under Documents, which is often cloud-synced. Nothing removes old ones. For now, delete them by hand.

## Glissandos cannot be written

Labels: `known-limit`, `enhancement`

`propose` cannot write a glissando, a note with one cannot be rewritten unless the idea removes it, and `restore` leaves the checkpoint's glissandos out (they stay in the checkpoint's file).

## Discard is refused after later edits

Labels: `known-limit`

`discard` uses MuseScore's undo history. If the idea's bars changed, or another change came after the idea, it refuses and undoes nothing, so your later work is not lost. You can keep the idea, ask for the bars to be rewritten, or undo back to the idea yourself and then discard.
