# Privacy

What leaves your computer, and what stays on it.

## What leaves your computer

- **What you ask about.** Reflets gives your MCP host what its tools return: notes, titles, composer, part names, rendered images, file paths (which can hold your user name), and for humming the notes heard and sometimes the names of your microphone and speakers. The host sends this to its AI provider (Anthropic, OpenAI and so on) under that provider's terms and your settings there.
- **The humming test upload.** This is the only thing Reflets itself sends. It happens only if you turn the test on and agree (see below).

Installing and updating downloads Reflets and its libraries from GitHub and the Python package index. The optional AnalysisGNN model is a separate program you install yourself.

## What stays on your computer

Most of it is in the plugin folder, `Documents/MuseScore4/Plugins/reflets-bridge/` (or the folder of `REFLETS_TOKEN_FILE`). Documents is often synced to the cloud by OneDrive or iCloud; if yours is, these files are synced too.

- `checkpoints/`: every `keep` and `checkpoint` writes **the whole score** as MusicXML, with a `.json` file of its notes beside it. They are never deleted for you. To delete them, delete the score's folder in `checkpoints/`, or all of `checkpoints/`. Deleted files may remain in your sync service's recycle bin.
- `proposals-v1.json`: the ideas not yet kept or discarded, with the notes of their bars. Reflets leaves unreadable files in place. Back up and move a damaged file to start a fresh list.
- `reflets-token.txt` (and `reflets-token-<port>.txt`) and `reflets-secret.txt`: the keys that guard the connection to MuseScore.
- `hum-latency.json`: the delay measured by humming calibration, by microphone and speaker name.
- `hum-test/`: the humming test's recordings and details, kept after sending too (in `hum-test/sent/`). Delete the folder when you like.

Also:

- `render` leaves PNG images of bars in a `reflets` folder in your system's temporary folder.
- Reflets stores an identity in the score file itself (the metadata `refletsId`, and `refletsName`, the score's file name at the time), saved when you save the score. It goes wherever you send the score.

## The connection to MuseScore

The bridge plugin listens on **all network interfaces**, on a port from 8731 to 8740, from when you run it until MuseScore quits. MuseScore gives plugins no way to listen on this computer only. A token made for each session guards it: without it, the plugin reads and changes nothing. The connection is not encrypted. The plugin writes score exports only inside its own folder.

Your firewall may ask about MuseScore. Keep inbound network access blocked on public and private networks. The server connects over `127.0.0.1` on this computer. If that connection fails, stop the bridge and report the problem before changing firewall permissions. A firewall rule you allowed earlier stays until you remove it.

## Humming

Plain `hum` records from your microphone and keeps no audio on disk, unless you set `REFLETS_HUM_SAVE` to a folder. Then each take is saved there, the recording and its details, and nothing is sent.

## Humming test

The test is for testers with a tester code. It is off unless the server's environment has `REFLETS_HUM_TEST=1`, and nothing is sent unless you say you agree after hearing what is sent.

- **What is sent:** for each tune, the recording of your humming and what Reflets heard and wrote from it (the notes, tempo, key and the staff's instrument), with your tester code. Also the take's settings and timing figures and the Reflets version. Not your name, your score, or the name of your microphone or headphones. A recording holds your voice and whatever else the microphone picks up.
- **Where:** to a Cloudflare Worker that stores it in the developer's Cloudflare R2 storage. As with any web service, Cloudflare sees your IP address.
- **How long:** it stays there until the developer downloads it, which deletes it there. The developer then keeps the downloaded copies to improve humming, with no set end date.
- **Deletion:** contact the person who supplied your tester code privately and give them the code. Never post it in a public issue.
