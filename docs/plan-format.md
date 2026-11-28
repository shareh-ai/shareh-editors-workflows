# The job folder and the edit plan

Every agent reads this file first. It is the contract between agents and scripts.

## Rules that never bend

1. **Agents never touch Premiere or the timeline file.** An agent's only output is the file it is told to write.
2. **All times are seconds on the first cut**, as in `timeline.json` and `comments.json`. Never adjust a time for cuts made by another edit; a script does that.
3. **Use only assets listed in `assets.json`**, by their `id`. Never invent an asset or a path. If the right asset is not there, say so; do not substitute a near miss silently.
4. **Never guess.** If a comment can be read two ways, or you are not sure the edit is what the lead meant, either mark the edit `"confidence": "check"` with the doubt in the edit's `note`, or leave the comment for the editor.
5. Every comment must be accounted for. Nothing is silently dropped.

## Files in the job folder

| File | Written by | Holds |
|---|---|---|
| `comments.json` | comment-intake agent | the lead's comments |
| `timeline.json` | script, from the first cut's XML | the first cut: tracks, clips, source files, times |
| `transcript.json` | script | what is said, with word times |
| `assets.json` | script | every usable asset: `id`, `kind`, `path`, `name`, `use_when` |
| `inputs.md` | workflow | what the editor said at the start (names, titles, special notes) |
| `plan.json` | triage agent, then script | comment statuses and all edits |
| `lanes/<lane>.json` | one lane agent each | that lane's edits |
| `build.json`, `build-result.json`, `result-timeline.json` | scripts | what was written into the new timeline, and the new timeline read back |
| `<video name> - Claude.xml` | script | the new timeline the editor imports in Premiere |
| `review.json` | reviewer agent | verdict per comment |
| `report.md` | script | what the editor reads |

## comments.json

A list of:

```json
{"id": "c1", "time_s": 134.0, "end_s": null, "text": "lower third: Dr. Ahmed",
 "author": "Lead", "replies": ["with his title please"], "has_drawing": false, "done": false}
```

`end_s` is set only for a comment on a range. Replies belong to their parent comment and can change what it asks for.

## plan.json

```json
{
  "entries": [ ...edits... ],
  "comments": {
    "c1": {"status": "planned", "note": "", "lanes": ["graphics"]},
    "c4": {"status": "unclear", "note": "which board picture?", "lanes": []}
  }
}
```

Comment `status`:

- `planned`: one or more lanes will make edits for it. `lanes` says which.
- `asset_missing`: clear what is wanted, but the asset is not in `assets.json`. `note` names what is missing.
- `unclear`: cannot tell what the lead wants. `note` is the question to ask the editor.
- `human_only`: needs an editor's taste or custom work (new VFX, 3D, "make this pop", a judgement about a grade). `note` says why.

## An edit (one entry)

```json
{"id": "g1", "comment_id": "c1", "lane": "graphics", "op": "place_mogrt",
 "start_s": 134.0, "end_s": 139.0, "asset_id": "mogrt/lower-third.mogrt",
 "params": {"text": {"Name": "Dr. Ahmed"}}, "confidence": "sure"}
```

- `id`: unique in the whole plan. Start it with your lane's letter: `k` cuts, `g` graphics, `s` sound, `l` colour.
- `confidence`: `sure`, or `check` when the editor should look at it.
- All nine fields are always present. Use `null` for an empty `end_s` or `asset_id`, `{}` for empty `params`.
- `note` is optional: one or two short sentences for the editor. Always add it when `confidence` is `check`, saying exactly what to look at and why you were unsure. Leave it out when there is nothing to say; do not use it to explain an edit that is simply right.

| Lane | op | start_s / end_s | asset | params |
|---|---|---|---|---|
| cuts | `remove_range` | the part to cut out; the gap closes. Both required | none | `{}` |
| cuts | `trim` | same as `remove_range`, for shaving a clip's start or end | none | `{}` |
| cuts | `switch_camera` | the stretch to show from another camera | none | `{"camera": "<track id or camera name from timeline.json>"}` |
| graphics | `place_board` | one board state, from its first word to the next state | none (pictures name their asset) | a text board: `{"layout": "tree\|definition\|list", ...}` (see below); or a picture board: `{"pictures": [{"asset_id", "x", "y", "w", "tint"?}], "lines": [{"from": [x, y], "to": [x, y], "colour"?}], "texts": [{"style": "label\|box\|heading\|lines\|rich", "text", "x", "y", "anchor"?}], "boxes"?: [{"x0", "y0", "x1", "y1"}], "beam"?: {"from", "to"}, "strokes"?: [{"kind": "line\|arrow", "points": [[x, y], ...], "head"?: true}]}`, drawn on the house board; a picture may carry `"frame": "white"`. Positions are fractions of the frame. A layout may also carry any of the picture board's lists |
| graphics | `place_title` | when it shows, entrance and exit included | none | `{"style": "banner", "text": ...}` (a newline for two lines; "←" draws the blue relation arrow) or `{"style": "tags", "items": [...], "slots"?: ["right", "left", "middle"]}` (at most three; the first always right), drawn in the house style over the presenter or over B-roll, never over a board. Banners and tags share the bottom of the frame: only one title is up at a time |
| graphics | `place_mogrt` | when it appears and disappears | kind `mogrt` | `{"text": {"<field name>": "<value>"}}` |
| graphics | `place_image` | when it appears and disappears | kind `image` | `{}` |
| graphics | `place_shot` | where it starts; `end_s` null uses the shot's full length | kind `shot` | `{}`, or `{"source_in_s": 120.5}` to start that far into the shot's file (one moment of a long animation) |
| sound | `place_sound` | where it starts; `end_s` null plays it whole | kind `sound` | `{}` or `{"gain_db": -6}` |
| sound | `set_gain` | the stretch to make louder or quieter | none | `{"gain_db": -6}` |
| colour | `apply_lut` | the stretch to grade | kind `lut` | `{}` |

### Text boards

`place_board` params with a `layout` describe a text board as the finished lessons build it; each state lists what is up so far, and the round keeps every element in its place from one state to the next.

| layout | params | what it draws |
|---|---|---|
| `tree` | `"heading"`, `"heading_colour"?` (`green` default, `lime`, `gold`), `"slots"`: 2 or 3 (how many branches the finished tree has), `"branches": [{"text", "keys"?, "colour"?: "term\|lime", "line_colours"?: ["term", "term"], "picture"?: "<asset id>", "picture_w"?: 0.17}]` | the heading at the top centre with a white hand-drawn underline, a white arrow down to each branch; the first branch at the right. A branch's first line in its colour (orange-gold `term` by default) and the lines under it white; with `keys`, only those words coloured. A picture under the branch |
| `definition` | `"heading"`, `"heading_colour"?` (`lime` default), `"lines": [...]` (up to 4, or 3 with a relation), `"keys"?: [...]`, `"key_colour"?: "green"`, `"relation"?: {"from", "to", "circle"?: true}` | the heading with its underline, white sentences with the key words in green, then the relation: an orange-gold term, a white hand-drawn arrow, a lime term, circled |
| `list` | `"heading"`, `"heading_colour"?` (`green` default), `"items": [...]` (up to 6), `"keys"?: [...]` | the heading right-aligned with its underline, the items right-aligned in orange-gold, one under the other |

Colours: headings green #6AFB03, lime #E7FC01 or gold #FACC6A; terms and list lines orange-gold #FAB452; key words green #18F118; body, arrows and underlines white.

## Checking your work

After writing your file, run the check your instructions name and fix every line it prints. An unchecked file is not finished.
