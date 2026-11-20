# How the pipeline drives Premiere

Date: 2026-11-20. Status: decided from documentation only. Nothing here has been run in Premiere, because Premiere is not installed on the development machine. The first run on an editor's laptop is the real test.

## What the research found

Sources are Adobe's developer documentation and Adobe staff answers on the developer forums, read on 2026-11-20.

| Capability | Modern route (UXP panel, Premiere 25.6 and later) | Older route (ExtendScript) |
|---|---|---|
| Read the sequence: tracks, clips, source files, times | Yes | Yes |
| Remove a range and close the gap, trim a clip edge | Yes, but there is no "razor": cutting inside a clip means trimming and re-placing | Yes; a freeze was reported in 26.x |
| Place a video, still or sound on a track at a time | Yes | Yes |
| Place a MOGRT | Yes, from 25.6 | Yes |
| Set a MOGRT's text | **Only from Premiere 27.0**, single-style text | Yes, for MOGRTs made in After Effects only |
| Arabic text in a MOGRT | Not confirmed on either route | Not confirmed |
| Apply a LUT | **No confirmed way** | Community workaround, reported broken |
| Change clip volume | Yes (Volume effect; "Clip Gain" is not reachable) | Partly |
| Save as a new project, export a preview | Yes | Yes |
| Switch camera angle on a multicam clip | **Not possible** (detect only) | Not possible |
| Start a script from outside Premiere | Only through an installed panel that connects to a local server we run | Command-line flag exists but is unreliable |

Other facts that matter:

- Premiere's scripting changed in incompatible ways in 26.3 and 27.0. The tested version must be written down, and the panel must report the version it is running in.
- The older route is not scheduled for removal before December 2029.
- frame.io exports comments as CSV or plain text. The CSV's columns are not documented, which is why an agent reads the export and a script checks the result.

## Decision

1. **One route: a UXP panel**, installed once in Premiere on each laptop. It connects to a small local server that the pipeline starts. The pipeline sends it a list of actions; the panel performs them on a copy of the project and reports back per action.
2. **The plan is compiled before it is sent.** A script turns `plan.json` into an ordered action list: cuts first, from the end of the video backwards, then everything else with its time shifted to account for the cuts. Agents always write times as they are on the first cut.
3. **What the panel cannot do is never guessed.** It goes to the report under "Left for you" with the exact asset and time:
   - LUTs, until a way is proven on a real machine
   - camera switching on multicam clips
   - MOGRT text on Premiere older than 27.0: the MOGRT is placed at the right time and the report gives the text to type
4. **The first laptop session starts with a self-test.** The panel tries each capability on a throwaway copy and writes down what worked. That replaces guessing with a result from the editors' real setup.

## Consequences for the design

- The design's goal "every edit stays editable, on its own track" holds: placements go on new tracks above the existing ones, one group per lane.
- "Colour" is the weakest lane. If LUTs cannot be applied by script, the fallback is a pre-graded adjustment layer kept in the asset library and placed like any other clip.
- Camera switching depends on how the first cut is built. If each camera is its own track, switching is ordinary clip editing and can be automated. If the first cut uses multicam clips, it cannot.

## Still unknown, needed from the team

- The Premiere version on the editors' laptops. Below 25.6 this decision does not hold. Between 25.6 and 26.x, MOGRT text is manual unless a second, older-style panel is added.
- Whether the first cut keeps cameras on separate tracks or uses multicam clips.
- Whether the team's MOGRTs were made in After Effects or in Premiere.
