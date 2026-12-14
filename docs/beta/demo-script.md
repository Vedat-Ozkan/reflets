# Demo video script (3-4 minutes)

Piece: the Minuet in G from the Notebook for Anna Magdalena Bach (Christian Petzold, BWV Anh. 114), public domain. Use an edition you made or one marked public domain or CC0.

## Before recording

- Save a copy of the score under a new file name, with its own title (File > Score properties). Record on the copy.
- Reflets installed, Claude Desktop set up, other chats and private file names off screen. File paths in replies can show your user name.
- Rehearse once. What Claude writes differs from take to take.
- Between a proposal and a `discard`, change nothing in MuseScore. Playing is fine.

## Script

| Time | On screen | Say (voice-over) | Type to Claude |
| --- | --- | --- | --- |
| 0:00 | The score open in MuseScore | "Reflets connects MuseScore to Claude. It is a beta." | |
| 0:15 | Plugins > Reflets Bridge; the violet pill "Reflets listening" | "Run the bridge once per session." | |
| 0:30 | Claude Desktop; `score_info` result | "Claude can see the open score." | "What score do I have open?" |
| 0:50 | `checkpoint` result | "First, a checkpoint: the whole score, saved under a name." | "Save a checkpoint called original." |
| 1:05 | Violet notes appear | "Ask for an idea. It lands in violet, as one undo step." | "Write a new bass line for bars 1 to 8, as an idea." (Say yes if asked to replace notes.) |
| 1:30 | Press Play | "Listen." | |
| 1:45 | Notes go back | "Not this one." | "Discard it." |
| 2:00 | New violet notes; Play | "Try again." | "Try a calmer one, in quarter and half notes." |
| 2:30 | Notes turn black | "Keep it. Keep also saves a checkpoint." | "Keep it." |
| 2:45 | Checkpoint list | "Both checkpoints are listed." | "Which checkpoints are there?" |
| 3:00 | Bar 1 back to the original, in violet; Play | "Any bar can come back from a checkpoint." | "Restore bar 1 from the checkpoint called original." |
| 3:20 | Bar 1 turns black | "It is an idea like any other: keep it or discard it." | "Keep it." |
| 3:30 | Save the score | "Save the score when you are done." | |

## Optional segment: part-writing check (30 seconds)

Open `tests/data/bwv66.6.musicxml` (a Bach chorale) as an import, run the bridge in that window and click into it.

- Say: "For chorale-style writing, Reflets runs part-writing checks."
- Type: "Check the voice leading of bars 1 to 4 and show them." Show the reply and the image.
- Say: "These are what a strict teacher would mark, not verdicts on the music."

Do not promise a finding before rehearsing: the bars may have none.
