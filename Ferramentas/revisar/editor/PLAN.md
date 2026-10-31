# Super Parallax · the plan

What we're building next, why, and how the pieces fit together. Agents: read this before working on the tool.
Written 2026-10-03, after the first documentary made with it. Update the status lines as modules land.

## The rule above all others

**The agent is the main user.** Super Parallax exists so that an agent can make 2.5D documentary animations
from public-domain paintings, together with a human director, with less code and fewer detours each time. A human
who wants a general editor already has Resolve or Premiere. So:

1. **The project's text files are the only source of truth.** The agent writes scenes, plans and scripts. The tool
   reads what the project produces and never takes ownership of it.
2. **What the director sees costs no tokens.** Views refresh from files on disk. The agent never has to "update the
   UI" by hand.
3. **The director's choices come back as a short digest,** like the casting board's and Gradient Review's: only what
   changed, in the project's own terms (layer, clip, scene file, time).
4. **The director never waits on the agent, and the agent never waits on the director.** Rounds are saved on disk
   and read when the director says they've sent them. See Gradient Review's `inbox`.
5. **Project-independent.** Nothing about a particular video goes in this repo. A project plugs in through a small
   adapter (below).

## Where the time went on the first film (and so what to build)

1. **Layer cuts** cost the most. Seams didn't follow edges in the painting, figures sat in two layers, layers were
   aligned at a camera position the shot never reached, a re-cut collapsed the depth, and fills the camera
   uncovered went unnoticed. The director asked to "see the different images that compose this scene", then
   marked screenshots by hand. → **the layer inspector.**
2. **Fixing defects by re-rendering whole cuts.** The director's rule: "first we fix it, then we render", and
   "show me five candidate solutions". → **candidates.**
3. **Rhythm and choices,** such as sliding the narration, moving an effect or dropping a shot, could only be
   given as notes. → **the editor view.**

## Modules

| module | what | status |
|---|---|---|
| **board** | casting board: the director loves/likes/dislikes/vetoes candidate images | v0.1, done |
| **layers** | layer inspector: every layer alone on a grid, what the camera reveals, holes, doubled content, upscaling; opens in Gradient Review for marks | v0.2, done |
| **candidates** | render a scene's variants at the camera's real framing (plus close-ups), side by side for a pick | v0.3, done |
| **edit** | editor view: the cut as tracks (picture, narration, music, effects, markers), playable; the director moves, nudges, mutes and switches off clips, the plan re-runs by itself, and the agent gets a digest | v0.4, done (v1) |
| **edit 0.5** | the picture follows the edit; the exact mix in the background; trims, fades, track volume; the live stage; framing and hidden layers; export to Premiere (FCP7 XML) | v0.5, done (phase 3b); import checked in Premiere 2026 |
| **edit 0.6** | stale shots render themselves; `edit share` uploads the export to a drive (rclone) and prints a link; LEIA-ME in Portuguese; temporary files off the system disk | v0.6, done |
| **stage** | the deterministic HTML/CSS 2.5D engine (`stage/stage.js`, `frame.html`, `lib/`) and its headless-Chrome renderer (`render.mjs`: still, video, describe), lifted from the first film; `super-parallax stage …` | v0.7, done (renders checked identical to the film's own engine) |
| **resolution, upscale** | the 4K check of a whole cut (below HD, HD only, holds, blurred; code-drawn layers included) and a careful AI upscale (Upscayl's engine, alpha kept); no macOS junk in packages | v0.8, done |
| **safe renders** | render slots (one pool for every heavy job), a watchdog in every render (memory pressure, a leak budget, a parent that died), Chrome on a pipe, `stage probe` | v0.9, done |
| **sources** | `fetch`: Commons, IIIF (Gallica, Paris Musées, Wellcome…), the Met, direct links, `--add` for by-hand downloads; always the biggest file, licence and size in a manifest, a 4K flag | v0.9, done |
| **scripted cuts** | the export of a cut a script assembled: blacks as gaps, stills, overlay tracks (titles), fades as Opacity keyframes, the render as a reference, sounds padded to their frame, parallel cuts in one folder | v0.9.13, done (checked against a render frame by frame; not yet opened in an NLE) |
| library, checks | fetchers with licence manifests; reactions that outlive a board; automatic checks | later |
| time in words, sound | aligner, music analysis, SFX search, the mixer | parked |

## How a project plugs in: the adapter

A project describes itself in `superparallax.json` at its root. Every key is optional; each module says what it needs.

```json
{
  "frame": [1920, 1080],
  "describe": "node engine/describe.mjs {scene} --query {query} --samples {samples} --out {out}",
  "still": "node engine/still.mjs {scene} --t {t} --query {query} --out {outdir}",
  "timeline": "edit/timeline.json",
  "plan": "python3 sound/plan.py"
}
```

- `describe` writes a **scene description** (below) for one scene, sampled at `{samples}` times through the shot,
  so the layer inspector needs no knowledge of the project's engine.
- `still` renders one frame and prints the path of the PNG it wrote.
- `timeline` is the editor view's file (below). The project's own plan script writes it every time it runs.
- `plan` re-runs that script. The editor's server runs it after each of the director's edits, so the timeline it
  shows always has the plan's own consequences (ripples, overlaps).

Placeholders are filled in with shell-quoted values. Commands run from the project root.

### Scene description (`super-parallax/scene/1`)

Written by the project's engine; read by `layers`.

```json
{
  "schema": "super-parallax/scene/1",
  "scene": "harbour", "query": "", "frame": [1920, 1080], "duration": 12.0, "fps": 24,
  "times": [0, 0.5, 1.0],
  "layers": [
    {"name": "sky", "kind": "image", "src": "/abs/layers/sky.png", "size": [3000, 1600], "z": 12,
     "affine": [[a, b, c, d, e, f], …]},
    {"name": "ground", "kind": "draw", "src": "/abs/layers/ground.png",
     "alpha": ["data:image/png;base64,…", …]}
  ]
}
```

- Layers are listed back to front.
- `affine[i]` maps the layer's own pixels to frame pixels at `times[i]`: x' = a·x + c·y + e, y' = b·x + d·y + f
  (the CSS `matrix()` convention).
- A layer drawn by code (`kind: "draw"`) can instead give its frame-space alpha at each time, as small PNGs.
  Without either, a layer is shown but not analysed.
- Optional per layer:
  - `opacity`: one value per time;
  - `screen: true`: fixed to the screen (titles, overlays);
  - `animated: true`: the scene moves it on its own;
  - `masked: true`: shaped by a CSS mask, so its alpha is approximate;
  - `approx`: its affine is approximate, and why (`"rotated in the scene"`, `"its css.transform is 3D"`; older
    descriptions say `true`). A layer's own 2D `css.transform` (a mirror, a skew) is exact, in its affine;
  - `role: "plate" | "object"`. Plates are pieces of one painting and share its box at rest; that is also the
    default guess.
  - Code-drawn layers can add `rest_alpha` (their alpha at rest) to take part in the fill check.
  - Markup layers (`kind: "html"`) can give `rects` (one box per time) and `opaque: true` to count as cover.
- Top level: `background`, the colour that shows through holes.

### Timeline (`super-parallax/timeline/1`)

Written by the project's plan script; read by `edit`. Every clip has a **stable id** chosen by the project (e.g.
`sfx.door`), so the director's changes survive the agent recomputing everything. Clips are written **as placed,
with the director's edits applied**; `muted` and `disabled` flag what the edits silenced. Audio clips may carry the
mixer's own fields (`fade_in`, `fade_out`, `env` as [[t, dB]] on the timeline, `rate`, `reverse`, `pan`, `duck`,
`lowpass`, `highpass`); tracks may carry `gain_db` and `duck`; the top level may carry `duck` settings. The preview
mix uses them.

```json
{
  "schema": "super-parallax/timeline/1",
  "title": "Part 1 · v11", "fps": 24, "length": 142.06,
  "proxy": "renders/part1_v11.mp4",
  "tracks": [
    {"id": "picture", "kind": "picture", "clips": [
      {"id": "shot.harbour", "start": 53.9, "end": 72.8, "label": "The harbour", "scene": "harbour",
       "thumb": "renders/thumbs/harbour.jpg", "anchor": "word:the harbour"}]},
    {"id": "narration", "kind": "audio", "clips": [
      {"id": "nar.04", "src": "audio/take1.wav", "from": 26.4, "to": 33.1, "at": 34.0, "gain_db": 0,
       "label": "By 1890…"}]},
    {"id": "music", "kind": "audio", "clips": []},
    {"id": "sfx", "kind": "audio", "clips": []},
    {"id": "markers", "kind": "markers", "items": [{"t": 26.55, "label": "hit"}]}
  ]
}
```

### The director's edits (`edits.json`, next to the timeline)

Written only by the editor view. The project's plan script applies these edits after its own computation, by
clip id:

```json
{"schema": "super-parallax/edits/1",
 "clips": {"sfx.door": {"dt": 0.40, "gain_db": -3.0},
           "sfx.gulls": {"mute": true},
           "nar.04": {"dt": -0.25},
           "shot.market": {"disable": true}},
 "rounds": [{"n": 1, "sent": "…", "message": "…", "read": null}]}
```

- `dt` is an offset added to wherever the project placed the clip, so the clip keeps its relation to its anchor
  (word, bar) when the plan changes.
- `trim_in` and `trim_out` (seconds of timeline, from the clip's start and end) shorten an audio clip. The sound
  stays where it was: a head trim moves `at` later and `from` on by the same amount (× `rate`; for a reversed clip
  it shortens `to`). Negative values lengthen the clip, as far as the source allows.
- `fade_in` and `fade_out` replace the clip's fades (seconds).
- `query` (picture clips): keys merged into the shot's scene query. An empty value removes a key.
- `tracks: {"music": {"gain_db": -2, "mute": true}}`: a whole track's volume (added to the track's `gain_db`) or
  silence.
- `split` (a list of times in the clip's own media: a picture clip's render, a sound's file), `after` and `remove`
  reshape the cut. They are for projects whose plan writes the flags `split` and `picture_order` (see below):
  - `split` cuts a clip into parts with the stable ids `<id>~1`, `<id>~2`, … Each part takes edits of its own, and a
    part can be split again (`<id>~2~1`). The split clip's own id keeps taking edits, and its parts inherit them:
    `dt` (a picture: only the first part, since it moves the cut before the shot), `trim_in` and `fade_in` for the
    first part, `trim_out` and `fade_out` for the last, volume, mute, `disable`, `remove` and `query` for all.
    A part's media range is fixed by the split times, so trimming or moving other parts never changes it.
  - `after: "<id>"` takes a picture clip out of its place and puts it right after another (`"^"`: at the start).
    The gap closes and the following shots move up. Naming a split clip's own id means after its last part. A move
    that names a clip that does not exist is not applied and is reported (the page and the digest).
  - `remove: true` takes a picture clip out and closes the gap (unlike `disable`, where the shot before it runs
    on). Sounds that lie wholly inside the removed shot come back `muted` and `removed`.
- An edit whose clip no longer exists is reported, never applied silently. A split clip's id still counts as existing
  (`known_ids`: the timeline's clips and the ids they were split from).

### Timeline flags for the cut-shaping edits (all optional, written by the plan)

- `picture_trim: true`: the edges of a shot trim the shot itself (the plan ripples the rest; the clip carries
  `room_head` and `room_tail`, the seconds of render left to lengthen it either way); without it, a shot's edge moves a
  cut.
- `split: true`: the page offers *Split at the playhead* (S) and *Split every track* (⇧S).
- `picture_order: true`: dragging a shot by the middle drops it between two others (`after`), Delete removes it
  (`remove`). Every picture clip carries `seq`, its place in the order the plan used (also the switched-off and
  removed ones: `removed: true`, which the page does not draw), and the page asks for a shot's thumbnail from its own
  render (`/thumb?p=<render>&t=<time>`) instead of the proxy at its new time.
- Parts keep what the page needs: the same `src` as their parent, their own `src_from` (a part's start in the
  render), `label` (the parent's plus " · parte 2.1"). Sound parts get a few milliseconds of fade at the cut.
- What hangs on a shot (`_ancora` sounds, markers) follows the part that holds its start. Long beds are the plan's
  call: the project this was made for keeps them where they would be without the reorder.

### What 0.5 adds to the timeline (all optional)

- **Picture clip:**
  - `src`, the shot's render, plus `src_from` (its time at the clip's start; default 0);
  - `versions: {"2160p": path}`, other renders of the same shot, for export;
  - `xf`, a dissolve of that many seconds into the clip, starting at its start (the shot before it has `xf`
    seconds of picture past the cut);
  - `scene_from` and `scene_rate`, for the live stage: scene time = scene_from + (t − start) × scene_rate;
  - `stale`, a sentence saying why the render no longer matches (moved cut, new query).
- **Audio clip:** the mixer's `ramp` ([[t, rate]]) and `lowpass_env` ([[t, Hz]]).
- **Track:** `muted`.
- **Top level:**
  - `frame: [w, h]`;
  - `fade_in` and `fade_out`: from and to black, in seconds;
  - `reference: {"label", "mix", "stems": {name: path}, "gain_db"}`. `gain_db` is the gain the mixer applied after
    every clip's own (loudness normalization), so a rebuild of the mix sounds like it.

### Cuts assembled by a script (0.9.13, all optional)

A project whose cut is assembled by a script (shots from their sources, blacks, cards, a title over the picture) can
write a timeline only for the export, next to each render, without a plan or edits. What the export then reads:

- **Picture clip:**
  - `black: true` (no `src`): a gap; the shot before it ends where it starts, and the NLE shows black;
  - `src` may be a still (png, jpeg, tiff): it lasts as long as its clip;
  - `fade_in`, `fade_out`: from and to black, in seconds, as Opacity keyframes (a renderer's fade: 0 on the first
    frame of a fade in, 1/n on the last frame of a fade out of n frames);
  - a part the NLE can't rebuild (varispeed, another frame rate) is a file rendered by the script, with `src_from: 0`.
- **Track of kind `overlay`** (titles, images over the picture), on V2 and up: clips with `src`, `start`, `end`
  (seconds, they may fall between frames), `src_from`, `fade_in`, `fade_out`, the image's alpha kept. For the editor
  page, give them `at`, `from` and `to` too.
- **Top level:** `reference.video`, the rendered video, switched off on the top track; `reference.from`, where the
  timeline's 0 is in the reference mix and stems (a part of a longer cut).
- **Audio clip** whose `from` is the head of its file and whose `at` falls between frames: the export copies it with
  silence ahead up to the frame before (`media/pad_<id>.wav`), so its attack isn't cut.
- **Several timelines, one folder:** `edit export A.json B.json --out DIR` (parallel cuts of one piece): one XML each,
  `media/` shared, `export.json`'s `package` and the README list them all. A re-export never removes a file another
  XML of the folder uses.

### Adapter keys for the editor

- `mix`: `"… mix.py plan.json --out {out}"`. Renders `{out}.wav` from the plan the last `plan` run wrote.
- `bounce`: `"… mix.py plan.json --bounce {outdir}"`. Writes `{outdir}/<clip id>.wav` for every clip whose
  processing an NLE can't rebuild (reverse, rate, ramp, filters, filter sweep, pan), processed, at unity gain, with
  no fades.
- `levels`: `"… mix.py plan.json --levels {out}"`. Writes `{out}` as JSON:
  `{"gain_db": master, "clips": {id: [[t, dB], …]}}`. Each list is the gain the mixer applies to that clip over the
  timeline: its own volume, fades, automation, ducking, track and master gain.
- `render`: `{"src": "… --only {shots}", "2160p": "…"}` (or one command for `src`). Renders the named shots (scene
  names, comma-separated) and records what it rendered, so the plan's `stale` clears. The server runs it by itself
  for stale shots once edits settle (`render_delay`, default 20 s; `"auto_render": false` turns it off). The export
  runs it for the version it packages. The picture clip's `versions_stale: {"2160p": why}` says which other
  versions are out of date.
- `share`: an rclone destination (`"gdrive:Infinitamente"`) for `edit share`.
- `stage`: `{"scenes": "scenes", "css": ["assets/fonts.css"]}`, for the tool's own engine. The tool's renderer then
  stands in for `describe` and `still`, and the editor's live scene is `/sp/frame.html` loading the project's
  scene. The older form, `"engine/frame.html?scene={scene}&{query}"` (a project's own frame page), still works. The page must define
  `window.renderAt(t)` (returning a promise) and set `window.__ready`.

## Phases

### 1. Layer inspector (`super-parallax layers`)

- `super-parallax layers SCENE [--query Q] [--samples N] [--review]` runs the adapter's `describe` (or reads a
  description file) and writes, in `<project>/.superparallax/layers/<scene>/`:
  - `sheet.jpg`: every layer alone, back to front, on a neutral checker with a labelled grid (A1, B2 …), its name,
    depth and size. Tinted where the camera never looks; outlined where the move uncovers what the first frame hid
    (the fills to check).
  - `LAYERS.md`: the digest. One line per layer (size, depth, share ever on screen, pixels uncovered after the
    first frame, largest on-screen scale), then warnings:
    - **holes:** frame pixels no layer covers, with when and where;
    - **doubled content:** the same picture in two layers at the first frame, which slides apart into ghosts;
    - **upscaled:** a layer drawn larger than its native resolution, at 1080p and at 4K;
    - **flattened:** a layer that is almost never visible.
  - `context.json` for Gradient Review: one panel per layer, so the director's marks come back as "panel 'mid' at
    grid C4".
- `--review` opens the sheet in Gradient Review.
- Pixel work uses Pillow (the one optional dependency), at a reduced working size.
- **Done when:** a real multi-layer scene with a camera move and a code-drawn layer gives a sheet the director can
  mark, and the digest flags a hole or a doubled figure that is planted on purpose in a test.

### 2. Candidates (`super-parallax candidates`)

- `super-parallax candidates SCENE --t 8.0 --vary key=a,b,c [--vary k2=…] [--query base] [--crop x0,y0,x1,y1]
  [--ask "…"]` renders each variant through the adapter's `still`, adds a close-up crop when asked, and opens them
  side by side with `gradient-review compare` (one answer button per variant).
- **Done when:** five variants of a real scene come back as one labelled grid with a pick.

### 3. Editor view (`super-parallax edit`)

- `super-parallax edit open [TIMELINE]` serves a page with:
  - the proxy video, and a track for each of picture, narration, music, effects and markers;
  - clip labels, waveforms and thumbnails;
  - a shot can be expanded into its depth layers (from the layer inspector).
- The director can:
  - drag a clip in time;
  - trim it, change its volume, or mute it;
  - slide a narration sentence (the cuts tied to its words move with it);
  - switch a shot off.
- Playback has two modes:
  - **Rendered:** the proxy video with its own sound, exact.
  - **Preview:** the proxy picture with a mix made in the browser from the clips, so moved effects and narration
    are heard at once. It is approximate: no ducking unless the timeline gives gain curves.
- **Send** writes a round to `edits.json`. `super-parallax edit inbox` prints the digest, for example: "moved
  sfx.door +0.40 s · muted sfx.gulls · nar.04 −0.25 s · shot.market off".
- **Done when:** a real cut's timeline opens and plays, and three kinds of edits come back as a digest. The project's
  plan script then applies them and a re-render shows them.
### 3b. Editor 0.5: an edit you can watch, and a handoff to Premiere

Written 2026-10-04, after the director's first look at v1. Order of work:

1. **The picture follows the edit.** Picture clips name their rendered shot (`src`), so the page assembles the cut
   from the shots, with their dissolves. A moved cut shows at once. Where a shot's render no longer fits
   (`stale`), the page says so and plays the **live stage** instead (below).
2. **Exact sound after every edit.** The adapter's `mix` command renders the project's own mix in the background
   after the plan, about 15 s. Until it lands, the page plays the approximate browser mix. Ducking, ramps and
   filter sweeps are then exactly what the render will be.
3. **Trims, fades and track volume.** Drag a clip's edges (`trim_in`, `trim_out`), drag its fade handles
   (`fade_in`, `fade_out`), and set a whole track's volume or mute it (`tracks` in edits.json).
4. **Live stage.** The adapter's `stage` names the project's frame page. The tool serves the project's files to the
   page, which shows the scene at the playhead in an iframe (`renderAt(t)`). It is used for stale shots and while
   framing.
5. **Shot overrides: framing and layers.** A shot's edit can carry `query`, which is merged into its scene query:
   - framing as `frame=t:s,x,y;…` (scale about the centre, then an offset in frame px, keyframed in scene time);
   - `hide=a,b` to switch layers off ("delete an image").

   The engine reads both. The page drags the frame on the live stage and lists the layers with eye toggles.
6. **Export for Premiere** (`super-parallax edit export`): a folder another editor can open.
   - **Format: Final Cut Pro 7 XML (xmeml),** Premiere's richest import. It carries clips, dissolves, volume and
     keyframes. Premiere's OTIO import (25.6+) carries only cuts and markers.
   - **Picture:** the rendered shots on V1 with their dissolves.
   - **Sound:**
     - narration, music and effects as the real source clips, with their in and out points;
     - volume, fades, automation and ducking as Audio Levels keyframes, taken from the mixer's own curves
       (adapter `levels`), or else from the timeline's fields;
     - clips with processing an NLE can't rebuild (reverse, varispeed, filters, pan) bounced to new files.
   - **Reference:** the approved mix and stems on muted tracks.
   - **Media:** collected and converted into the folder (all audio as 48 kHz stereo WAV), so it relinks on another
     machine.
   - **Also:** a README, and markers for scenes and stale shots.
7. Later:
   - swap a layer's image for a casting-board candidate;
   - OTIO for Resolve;
   - the export as a Premiere project, rather than XML;
   - a warning when framing reveals a layer's edge.

## Not now

- Editing effects, transitions, curves or compositing in the editor. Those stay as notes in Gradient Review.
- A general-purpose NLE.
- Time in words and the sound pipeline (parked). The editor only reads the plan the project already writes.
