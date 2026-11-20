# How the result gets into Premiere

Date: 2026-11-20. Decided by Adel: the pipeline does not operate Premiere.

## Decision

The pipeline reads the first cut from a Final Cut Pro XML timeline file and writes a new one. The editor imports that file in Premiere (File > Import), where it arrives as a new sequence. This is the same route the existing first-cut step uses.

An earlier attempt drove Premiere through a panel installed inside it. That was dropped: it was not what was asked for, it needed installing on every laptop, and Premiere 27 gives scripts no way to cut inside a clip.

## What the timeline file carries

| Edit | In the new timeline |
|---|---|
| Cuts, including inside a clip, with the gap closed | Made for real, on every track, video and audio kept in step |
| Board pictures and other images | Placed on a new track above the editor's own |
| Finished VFX and 3D shots | Placed on a new track (picture only) |
| Sound effects and music, with a volume | Placed on a new audio track |
| Motion graphics templates (MOGRTs) | A marker at the moment, naming the template and its text |
| Looks (LUTs) | A marker over the stretch, naming the LUT |
| Camera switches, volume changes on existing clips | A marker saying what to do |

Markers exist because this file format has no way to describe a MOGRT or a Lumetri look. The editor sees the marker on the timeline exactly where the item goes.

## Not yet checked in Premiere

Everything above is tested on the XML itself: 19 tests on reading and writing, and an end-to-end run. None of it has been imported into Premiere, which is not installed on the development machine. To confirm on an editor's laptop, on the first real job:

1. The new file imports without an error dialog.
2. The cuts are where the report says, and picture and sound stay in sync after them.
3. Placed images, shots and sounds link to their files (no "media offline").
4. Sounds play in both channels, at the volume asked for.
5. Markers appear on the sequence with their text, including Arabic.
6. The timeline file the first-cut step produces reads correctly. The reader was written against the standard format; a real sample from that step has not been seen yet.

## Known limits

- A cut through a transition stops the job, and nothing is written. The first cut is meant to have none.
- A shot's own sound is not placed, only its picture.
- Per-video shots must be in the asset library under `videos/<video name>/`.
