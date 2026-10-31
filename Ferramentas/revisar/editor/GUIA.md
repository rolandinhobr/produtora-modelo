
# Editor

A project-independent toolkit for agents making 2.5D parallax documentaries with a human director.
Modules so far: **the casting board**, **the stage** (the 2.5D engine and its renderer), **the layer inspector**,
**candidates**, **the editor view** and **the export for Premiere and Resolve**. The plan for the rest is in the repo's PLAN.md. Nothing about a particular video belongs in the tool; your
project's own scripts write the board and read the results.

## The casting board

You pin vetted candidate images on a board, grouped by the moment of the video they're for. The
director scrolls it and reacts to each image:

| reaction | meaning for you |
|---|---|
| **love** | use it, and give it room |
| **like** | good; prefer it over untouched |
| *untouched* | usable, no opinion (the default) |
| **dislike** | avoid when there's a choice |
| **veto** | never use it (except in rare, explained cases) |

They may add a one-line note to any image. Then they press **Send**, and `wait` prints the round.

### Workflow

1. **Gather and vet first.** Only images whose licence you checked go on a board. Every item needs
   `file`, `license` and `source` (the page where the licence can be checked); `open` refuses the
   board otherwise. Look at each image yourself: titles on Wikimedia Commons can be wrong.
2. **Write `<board>/board.json`.** A board is a folder. Start from a manifest if you have one:
   ```bash
   editor board init path/to/board --from manifest.jsonl   # or a folder of images
   ```
   The importer maps common field names (slug/id, file/path, title, artist/author, date,
   license/licence, source/page/url), cleans Commons residue ("File:", "date QS:…", museum
   suffixes), and keeps the last row for a repeated file. Then group items into sections (a script in
   your project is best, so you can rebuild it). Format: `reference/board-format.md`.
3. **Open it and wait**, with the wait in the background:
   ```bash
   editor board open path/to/board      # prints the URL; also opens the browser (--no-browser)
   editor board wait path/to/board      # run_in_background; returns when they press Send
   ```
   Give the director the URL. If you work in the Claude desktop app, you can also show it in the
   browser pane.
4. **Read the digest `wait` prints**, act on it, and keep the board: ratings persist. Add images
   later by editing board.json (the page reloads by itself; new images get a "New" chip).

### What you get back

```
# Board “Harbour film · images” · round 1, sent 2026-05-02 19:02 by Alex
folder: /…/boards/harbour-images/
message with it: “Loved the storm paintings”
48 images: love 6 · like 9 · dislike 5 · veto 4 · untouched 24
untouched = usable, no opinion · dislike = avoid when there's a choice · veto = never use

## The storm (4)
love      storm_turner
like      storm_print_1790
veto      storm_photo_2004 “too modern”
untouched 1
## all untouched: The fort (2) · Skies (12)
```

- Only reactions are listed; untouched images are counted, since they need no decision, and sections
  with no reactions share one last line.
- In round 2 and later, a changed item carries `(was …)`, and `cleared` lists un-reacted ones.
- More, only when you need it:
  - `editor board show BOARD [--all] [--round N]`: the digest (also in `BOARD.md`).
  - `editor board usable BOARD [--section S] [--json]`: usable items per section, best first.
  - `<board>/ratings.json`: every rated item with its file, licence and source, plus the untouched ids.

### Rules of thumb

- Group by narration moment, and quote the line in `line`: the director judges an image for its moment.
- Write `why` in one short sentence ("the only painting of the attack itself"). It shows under the
  picture, and it's how the director learns what you were thinking.
- Use `tags` for facts that change the decision, such as "in the cut", "reference only" or "colonial".
- Small scans are flagged automatically (long edge under `min_px`). For 4K work set `"min_px": 3840` on the board,
  and see "Every image must hold 4K" below.
- Don't re-ask about vetoed images. If a vetoed one seems unavoidable, say why and ask.

## The stage: scenes in code, rendered in headless Chrome

A scene is an ES module in the project's scenes folder. It describes layers on planes at depth z, one camera, and
everything as a function of t, so render(t) is deterministic. The engine lives in the tool:

- `/sp/stage.js`: `track` (keyframes), `ease`, `W`, `H` (the 1920×1080 frame);
- `/sp/lib/fx.js`: firelight `flicker`, `glow`, `sparks`, `snow`, `blizzard`, `snowstorm`, `monotone` curves, `rng`;
- `/sp/lib/kb.js`: Ken Burns for flat artworks;
- `/sp/lib/reveal.js`: a paint reveal.

```js
import { track } from '/sp/stage.js';
export default {
  duration: 12, background: '#000',
  camera: track([[0, { x: 0, y: 0, dolly: 0 }], [12, { x: 180, y: -40, dolly: 0.1 }]]),
  layers: [
    { src: '../layers/sky.webp', z: 12, box: [0, 0, 1920, 1080] },     // where it sits in the frame at rest
    { src: '../layers/town.webp', z: 3, box: [-60, 300, 2040, 780] },
  ],
};
```

```bash
editor stage init                                    # "stage" in superparallax.json, and a first scene
editor stage still SCENE --t 2,8 [--scale 2] [--query Q] --out DIR    # --scale 2 = a 4K still
editor stage video SCENE --from 0 --to 12 [--speed 0.9] [--scale 2] --out F.mp4
editor stage describe SCENE                          # what the layer inspector reads
editor stage probe SCENE --scale 2                   # memory and time of a 4K render, before starting it
```

`superparallax.json` says where scenes and the project's stylesheets are:
`"stage": {"scenes": "scenes", "css": ["assets/fonts.css"]}`. With that, the layer inspector, candidates and the
editor's live scene use the built-in renderer, so no `describe` or `still` command is needed. The editor's
overrides work on every scene: `frame=t:s,x,y;…` (framing) and `hide=a,b` (layers off) in the scene query. Put
the channel's look (captions, type) in the project or channel, never in the tool. Renders keep their temporary
files in `<project>/.superparallax/tmp`.

A layer the scene draws itself (`draw: (ctx, t, cam, img) => …`, e.g. a ground plane in perspective) and that paints
its `src` image returns `{ affine: [a, b, c, d, e, f] }`: the image's own px → frame px where it drew it, CSS
matrix order, its largest scale for a perspective draw. That is how the 4K check sees its resolution.
`paintReveal` already does. Size such draws from `img.width`, never from the size the image had when the scene
was written, so a bigger file drops in.

## Renders must never freeze the person's computer

The director works on the same machine while you render. The tool guards it, and you still check before starting:

```bash
sysctl -n vm.loadavg; memory_pressure | tail -1; sysctl vm.swapusage
editor stage probe SCENE --scale 2 [--query Q]     # a new or changed scene, before any long render
```

- **Render slots.** Every heavy job takes slots from one machine-wide pool: `stage video` (so the project's
  assembler, the editor's auto-render and the export's renders), `stage probe` and `upscale`. A 1080p video takes
  one slot, a 4K video four, an upscale all of them. The pool has one slot per 4 GB of memory, at most half the
  cores: 4 on a 16 GB Mac, so one 4K video or four 1080p videos at a time. Others wait their turn
  (`SUPER_PARALLAX_RENDER_SLOTS` overrides the pool). Slots come back however a job ends.
- **The watchdog.** Every video and probe pauses while the system's memory pressure is high, and stops (exit 75, no
  partial file) when pressure turns critical or stays high for 90 s, when headless Chrome grows past its budget
  (`--budget MB`; default 6000 at 4K and 3000 at 1080p, since past that it is a leak), or when whatever started it
  dies. Chrome runs on a pipe, so it never outlives its render, and its profile is deleted either way. Everything
  runs under `nice`.
- **Probe before a long render.** `stage probe` renders three short stretches (start, middle, end) at the final
  scale and reads Chrome's footprint, GPU memory included, every few frames. It reports the peak, the growth per
  frame and the time the whole scene will take, and exits 3 on a leak. A healthy 4K scene peaks near 1.5 GB, or
  near 4 GB with very large layers, and stays flat. Growth frame after frame means the scene allocates every frame:
  a canvas resized each frame, or a filter or shadow on hundreds of separate draws (the paint reveal once took
  Chrome to 12 GB that way). Paint unfiltered and filter once; keep canvases at a fixed size.
- **Every other heavy or new job runs guarded:** `editor guard [--budget MB] -- CMD …` (a script that makes
  sound or images, an ffmpeg graph, anything run for the first time). It takes a slot, runs under nice, watches the
  job's physical footprint (not RSS) and stops it (exit 75) as soon as it passes its budget (default 3000 MB) or
  pressure turns critical. It waits for calm before starting a job (a browser paused while loading its page times
  out); while pressure is high it pauses a running job, but stops one holding more than half its
  budget at once (a paused job keeps its memory) and lets one under 400 MB run on; `--slots 0` keeps a small job
  from queueing behind renders. When the person says go ahead anyway, `--ride-high` runs through high pressure
  (critical pressure and the budget still stop it). A headless-Chrome render paused for minutes dies on resume
  (the browser's protocol times out): render frame sequences that can resume from a frame number. A 4K x264 encode at `-preset slow` holds 5 GB: use `-preset medium -threads 2
  -x264-params rc-lookahead=10` (about 1 GB), and encode a 4K picture alone, then mux the sound (`-shortest` with
  audio made ffmpeg 7.1 climb to 2.6 GB). A new numpy script once broadcast an (n,) by an (n, 1) array into an n × n
  one (190 GB) and crashed the person's session: try new numerical code on a short input first, and never run it
  unguarded.
- **Measure with footprints, not RSS.** `ps` misses GPU memory. Use `top -l 1 -stats mem,command` (Activity
  Monitor's Memory).
- **When the director says the computer is slow, stop the job first, then talk.** The apps they work in already use
  most of a 16 GB Mac. If memory pressure is high before you start, wait, or tell them.

## Every image must hold 4K

Assume the film is delivered in 4K (3840×2160) unless the project says otherwise. Every picture is then judged at
4K: a layer that the camera, a dolly, a lens push or a framing shows larger than its own pixels goes soft, and that
is never acceptable when a bigger file could have been found. This is your responsibility, every time an image goes
into a scene, and again whenever a move or a framing changes.

1. **Always take the biggest file the source offers.** That means the museum's full-resolution or TIFF download,
   Wikimedia Commons' original (not a thumbnail), the IIIF image at `full/max`, or the Library of Congress's
   largest. Note in the image's manifest where the full file came from. `editor fetch` does all of that:

   ```bash
   editor fetch SOURCE --out assets/pd --name slug    # → slug.<ext> + a line in assets/pd/manifest.jsonl
   editor fetch SOURCE --info                         # what it offers (size, licence), without downloading
   editor fetch --add FILE --page URL --license L     # a file downloaded in a browser
   ```

   - **SOURCE** can be a Commons file page, a `File:` name or an upload link (a thumbnail link still gets the
     original); a IIIF manifest, info.json or image service (Gallica's `ark:` links too, Paris Musées, Wellcome,
     many museums); a Met object page; or a direct image link.
   - **The manifest line** records the slug, file, title, artist, date, licence, credit, page, source URL, pixel
     size and source.
   - **Files under 3840 px on their long edge are flagged.** Compare sources with `--info` before choosing one.
   - **The Library of Congress now answers scripts with a browser check.** Never try to get around it: download its
     largest file (the TIFF) in a browser, or ask the director to, then record it with `--add`.
   - **Gallica's terms allow free non-commercial reuse only.** Commercial reuse needs the BnF's licence; the tool
     notes this.
2. **Know what each layer needs.** On screen at its largest, at 4K (`editor layers SCENE` reports the
   largest scale per layer at 1080p and 4K, and flags **upscaled**). Up to 1.0× at 4K is fine; above it is a defect
   to fix. For a whole cut, run `editor resolution` (every shot of the timeline, with the cut's queries):

   - **below HD**: soft even in a 1080p picture. Critical: fix it at once.
   - **HD only**: holds 1080p, soft at 4K. Fix it before delivery.
   - **holds**.
   - **blurred**: the scene blurs it by at least one of its own pixels, so its pixels don't show.

   It prints the width each layer needs, and writes `.superparallax/resolution/RESOLUTION.md`. The export reads the
   last check: it warns about every layer below HD, and its README lists the AI upscales. A layer drawn by code
   from an image counts only if its draw returns `{ affine }` (see the stage), and the check lists it otherwise.
3. **Use judgment about size.** A background that never moves closer doesn't need a 12,000 px scan that slows every
   render. Keep the full file in the library, and make a working copy sized to what the shot needs at 4K, with a
   little margin. Never the other way round: a zoom that loses resolution is not acceptable.
4. **If no file is big enough, say so in the conversation with the director.** Give the scene, the layer, the pixels
   needed and the pixels available, and propose ways out:
   - a different image;
   - less zoom, or a framing that shows it smaller;
   - a careful upscale (say that it is one, and check it for invented detail). `editor upscale IMG --width W
     --model M --out F` runs Upscayl's engine (4× models, alpha kept). Compare the models on a crop of the layer
     before choosing, at the scale the shot needs, against plain resizing. `high-fidelity-4x` keeps paintings'
     brushwork; `remacri-4x` suits photographic or generated images and etchings; `ultrasharp-4x` invents outlines.
     Keep the layer as cut, and upscale from it, so a recut can be upscaled again. Each upscale is noted in
     `upscaled.json` beside the image (commit it). The resolution check, the inspector and the export's README then
     list it as an AI upscale, so it is never mistaken for an original;
   - keeping it soft where softness is intended (a hazy far plane, a blurred backdrop);
   - dropping the image.

   Never leave it for the director to discover in a render.

## The layer inspector

When a scene is cut into layers and has a camera move, look at what the move does **before** the director sees a
render:

```bash
editor layers SCENE [--query "a=1"] [--samples 25]      # from the project root
editor layers SCENE --review                            # also open the sheet for the director's marks
```

The project plugs in once with `superparallax.json` (a `describe` command that writes a scene description; see
PLAN.md). The command prints the digest (also `LAYERS.md`) and writes `.superparallax/layers/<scene>/sheet.jpg`. The
sheet shows every layer alone on a grid (A1, B2 …): darker where the camera never looks, magenta where it shows
**fill** (what sat behind a front layer as painted). The digest has one row per layer (share on screen, fill shown,
largest scale at 1080p and 4K) and flags:

- **holes**: frame pixels with no layer, so the background shows;
- **doubled**: a back layer still holds what a front layer shows, and the move uncovers it as a ghost;
- **almost never on screen**: depth that was lost, or an object nobody sees;
- **upscaled**: a layer drawn larger than its pixels. At 4K this is a defect: find a bigger file or tell the
  director (see "Every image must hold 4K").

Look at the sheet yourself (Read it) before acting. Magenta is where you must check that the fill looks painted.
When the director should judge the cut, use `--review`: their marks come back in each layer's own fractions, and
a note can name grid cells ("mid C4–D5 belongs in the front layer"). Layers drawn by code count as cover but have
no layer-space maps. Markup counts as cover only if it's opaque.

## Candidates: first fix, then render

When a shot has a defect or an open choice (a haze strength, a crop, which asset, mirrored or not), don't render
the cut to test it. Make the choice a query parameter of the scene, then:

```bash
editor candidates SCENE --t 8 --vary haze=0,0.1,0.2,0.3 [--query soft=0.8] [--crop x0,y0,x1,y1]
editor candidates SCENE --t 3,8 --variant "now=" --variant "mirrored=balloon=flip" --ask "Which way round?"
```

Each variant is rendered through the project's `still` command at the camera's real framing. `--crop` adds a
close-up of each (where the defect is). The stills open side by side in Gradient Review's compare view, with one
answer button per variant. You get the pick through `gradient-review inbox`, plus any marks on a panel. Make the
variants genuinely different (about five). Check them yourself (Read the grid) before the director does. The
folder keeps `candidates.json` with each label's query.

## The editor view: the director edits rhythm, you keep the code

Once a project has a cut with narration, music and effects, give the director the editor. It shows the cut as
tracks (picture, narration, music, effects, markers) with thumbnails and waveforms, and plays it two ways:

- **Your edit:** the picture assembled from each shot's render at its new place (dissolves included), and the live
  scene where a render no longer fits. The sound is the project's own mix of their edit; it renders in the background
  after each change, and a quick browser mix plays until it lands.
- **Last render:** the proxy video, exactly as rendered.

The director can:

- drag or nudge a clip (it snaps to cuts, sentences and markers), or a shot's edge (its cut);
- trim a sound's edges, drag its fade handles, change its volume, mute it;
- set a whole track's volume or mute it (click the track's name);
- switch a shot off, **reframe** it on the live scene (scale and position, keyframed), or **switch one of its layers
  off**;
- look at a shot's layer sheet;
- when the plan sets `split` and `picture_order` (PLAN.md, "Timeline flags"): **split** a clip at the playhead (S, or
  the button; ⇧S splits every clip the playhead crosses, on all tracks, to take out or move a stretch in sync), **drop
  a shot between two others** by dragging it by the middle (a marker shows the cut; the gap it leaves closes, the
  rest ripples; also between the two halves of a split shot) and **remove** a shot closing the gap (Delete).
  Undo (⌘Z) works for all three.

You never update the page: it reads files.

**How a project plugs in (once).** Your plan script, the one that places sentences on the music and computes cuts and
effects, must:

1. give every clip a **stable id** (`nar.04`, `mus.theme`, `sfx.door.2`, `shot.harbour`);
2. read `edits.json` and apply each clip's edit **where the clip is placed**: `dt` added to its time (so a
   sentence's slide carries the cuts and effects anchored to its words), `gain_db` added, `mute` → left out of the
   mix, `disable` → the shot dropped (the shot before it runs on), `trim_in`/`trim_out` (timeline seconds off the
   head/tail; a head trim moves `at` and `from` together, so the sound stays put), `fade_in`/`fade_out` replaced,
   `query` merged into a shot's scene query; `src` (with `src_from`) replaces an audio clip's file with the
   alternative the director chose, played from `src_from` for the same length; and `tracks` (a track's `gain_db` added to its bus, `mute`);
   To support cut-shaping, the plan also reads `split` (a list of media times: the clip becomes parts `id~1`, `id~2`,
   each with its own edits, the parent's passing to them), `after` (a shot goes right after another; `"^"`: first) and
   `remove` (the shot goes, the gap closes), and sets `split: true` and `picture_order: true` on the timeline. Edits
   for a clip that was split still name the parent's id. See PLAN.md for the inheritance and the flags;
3. write `timeline.json` (editor/timeline/1, see PLAN.md) with the clips **as placed**, edits included,
   muted and switched-off ones flagged.

Name both files in `superparallax.json`: `"timeline": "edit/part1/timeline.json"` and
`"plan": "python3 sound/plan.py"`. After every edit the server re-runs the plan by itself (well under a second,
no tokens), and the page redraws from the new timeline. That is how a ripple becomes visible.

To give the director more, the plan writes and the adapter names (all optional; formats in PLAN.md, phase 3b):

- picture clips with `src` (the shot's render), `xf` (the dissolve into it), `scene_rate`, and `stale` (why the
  render no longer matches: compare with what your assembler rendered). The page assembles the cut from them;
- `"mix": "… --out {out}"`: your mixer, run after the plan, for the exact sound of their edit;
- `"stage": "engine/frame.html?scene={scene}&{query}"`: your frame page (with `window.renderAt(t)`), for the live
  scene and framing. The engine reads `frame=t:s,x,y;…` (scale about the centre, offset in frame px, keyframed in
  scene time) and `hide=a,b` (layers left out) from the query;
- `"render": {"src": "… --only {shots}", "2160p": "… --only {shots} --scale 2"}`: your shot renderer (it renders
  only the named shots and records what it rendered, so the plan's `stale` clears). With it, **stale shots render
  themselves**: 20 s after the edits settle (`render_delay`), the server renders them at `src`, re-runs the plan,
  and the page plays the new renders. Set `"auto_render": false` to turn it off. The export renders the version it
  packages (e.g. 2160p) the same way;
- `"levels"` and `"bounce"` for the export (below).

Every command the tool runs gets `TMPDIR=<project>/.superparallax/tmp`, so headless Chrome's profiles and other
temporary files stay off the system disk.

```bash
editor edit open                 # the page (the timeline from superparallax.json); tell the director
editor edit inbox                # when they paste "I sent my edits…": the digest; marks it read
editor edit show                 # every edit in force now
```

The digest lists each changed clip ("nar.04 “By 1890 the harbour…”: moved +0.42 s (now at 1:01.56)", "shot.market:
framing 120% +40,-10 px at 0.00 s, hid layer(s) veil", "track music: whole track volume -2.0 dB") and the shots to
render again. The edits are already in force: the plan has applied them. Your part is to look at the consequences
(overlaps, a cut that moved), render the stale shots and the mix again. Don't wait for the director: they may come
back hours later.

## Export for Premiere and Resolve

When the cut goes to another editor, export it for the program they edit in. Ask which one when it isn't said:
the two packages differ.

```bash
editor edit export                      # → premiere/ next to the timeline: <title>.xml, README.txt, media/
editor edit export --for resolve        # → resolve/: the same, panned for Resolve, plus resolve_names.py
editor edit export --version src        # the shots' default renders instead of the largest (e.g. 2160p)
editor edit export --path-prefix /Users/ana/Jobs/part1   # paths as they will be on the editor's machine
editor edit export a.json b.json --out DIR   # parallel cuts of one piece: one XML each, media/ shared
editor edit share [--for resolve]       # export, upload to the drive, print a link to send
```

**A cut assembled by a script** (no plan, no edits) gets the same package if the script writes a timeline next to
each render: every shot and part from its source with the frame the render entered it on, blacks as `black` clips
(gaps), cards and titles as stills (titles on an `overlay` track, V2 and up, alpha kept), fades as `fade_in`/`fade_out`
(Opacity keyframes), dissolves as `xf`, what the NLE can't rebuild (varispeed, another frame rate) rendered by the
script, the sound as tracks (each sound where the mix placed it when the mix writes them out, else its stems at the
gain that sums to the mix), and `reference` with the mix and the render (`video`), switched off. Format in PLAN.md
("Cuts assembled by a script"). Check the package against the render before sending it: the XML's duration, the
shots' order, the gaps and dissolves on the right frames, every file inside `media/`.

**Sending it as a link (`edit share`).** It exports, mirrors the folder to `<remote>/<title>` with rclone, and makes
a link anyone with it can open. The remote comes from `--to gdrive:Folder` or `"share": "gdrive:Folder"` in
superparallax.json. rclone talks to the drive directly: no sync client, nothing on the system disk. Sharing again
uploads only what changed and keeps the same link. macOS's junk never travels: the `._x` files macOS writes beside
every file on an exFAT drive, `.DS_Store` and the like are deleted from the package, kept out of the upload and
deleted from the drive, and the drive is listed afterwards to prove it. Setup, once per drive account (the person
signs in in their own browser; never type their credentials):

```bash
rclone config create gdrive drive scope=drive.file     # drive.file: rclone sees only what it uploaded
```

Relay the link to the director with one line on what's in it. LEIA-ME.txt is the README in Portuguese.

The XML is Final Cut Pro 7 XML, which Premiere imports with the most fidelity: File › Import. Its OTIO import keeps
only cuts and markers. What it holds:

- **Picture:** the shots on V1 with their dissolves. Out-of-date shots are rendered first when the project has
  `render` (`--no-render` to skip; they're then marked).
- **Sound:** narration, music and effects as the real source clips, with their in and out points (sub-frame, in
  Premiere's ticks). Volume is Audio Levels keyframes, taken from the mixer's own curves when the adapter has
  `levels` (volume, fades, automation, ducking, track and loudness gain). Clips with processing an NLE can't rebuild
  (reverse, varispeed, ramps, filters, pan) are bounced through the adapter's `bounce`.
- **Reference:** the approved mix and its stems, plus the mix of this edit, on tracks switched off.
- **Markers:** the timeline's, plus RENDER AGAIN on stale shots.

Media is collected into one folder, with all audio as 48 kHz stereo WAV, so one Link Media relinks it all.
Render stale shots before exporting: the export warns, and marks them. Re-exporting only copies what changed, and
it removes files the new XML no longer uses.

Premiere's conventions, all checked on Premiere 2026 by importing a real cut:
- stereo clips sit on exploded track pairs, and Premiere joins them back into stereo tracks;
- keyframe `when` counts frames from the start of the media, not from the clip's in point;
- `pproTicksIn` carries the sub-frame in point.

### For DaVinci Resolve (`--for resolve`)

In Resolve: File › Import › Timeline… (from a script, `MediaPool.ImportTimelineFromFile`). Checked on Resolve Studio
21.1 by importing a test cut with dissolves, stereo narration with a different tone on each side, left-only music
with fades and automation, a bounced effect, a muted clip, markers and a reference mix, rendering it and measuring
each tone in each channel: every one came out on its own side, within 0.01 dB of the edit.

How Resolve reads the XML, and what the Resolve package does about it:
- **Picture:** V1 with its dissolves and the fade to black. Resolve shows each cut at the middle of its dissolve,
  where Premiere shows it at the start, but every frame of every shot lands where it does in Premiere.
- **Volume:** every keyframe arrives with its value: fades, automation and track gain sound as in the edit.
- **Stereo:** Resolve doesn't join the exploded pairs. Each stereo clip becomes two mono tracks, left channel on the
  odd track and right on the even one, and played centred the stereo image collapses and the level shifts by up to
  3 dB. So the Resolve package gives each clip an Audio Pan filter (−1 on the left track, +1 on the right; a filter
  of its own beside Audio Levels, the way Resolve writes it). The Premiere package has no pan filter: Premiere joins
  the pairs, and might read it as a balance on the stereo clip.
- **Names and colours:** Resolve reads neither track names nor clip names or colours from FCP7 XML, not even from
  its own export. `resolve_names.py`, in the package, names the tracks (`narration L`, `narration R`…) and the
  clips, and colours them, once the timeline is imported. With Resolve on this machine, run its contents through
  the DaVinci Resolve connector (`run_script`; the sandbox can't read files, so pass the file's text). Elsewhere,
  the editor runs it in Resolve's console, as the README says. It pans the clips too, so running it twice is safe.
  `export.json` keeps the same layout (`layout`).
- **Muted clips and the reference** come in switched off; markers come in (blue).
- **Sub-frame in points round to the frame:** Resolve ignores `pproTicksIn`, so a sound can land up to half a frame
  from where Premiere puts it to the sample. Only an FCPXML export could carry that; there is none yet.

When testing in Resolve from a script, render the whole timeline and tell the sounds apart by frequency: switching
tracks off with `SetTrackEnable` didn't reliably take effect in the renders.

## Commands

```
editor board init DIR --from MANIFEST|IMAGE_DIR [--title T] [--force]
editor board check BOARD            validate, probe sizes, make thumbnails
editor board open BOARD [--wait] [--no-browser] [--app Safari]
editor board wait BOARD [--timeout S] [--all]
editor board show BOARD [--all | --round N | --json]
editor board usable BOARD [--section S] [--json]
editor board forget BOARD
editor layers SCENE|DESCRIPTION.json [--query Q] [--samples N] [--review] [--out DIR]
editor resolution [TIMELINE] [--samples N] [--deliver WIDTH]
editor fetch SOURCE [--out DIR] [--name SLUG] [--manifest FILE] [--canvas N] [--info]
editor fetch --add FILE --page URL [--license L] [--title T] [--artist A] [--date D] [--credit C]
editor upscale IMAGE --width W [--model high-fidelity-4x|remacri-4x|ultrasharp-4x] [--out FILE]
editor candidates SCENE --t T[,T…] (--vary K=a,b … | --variant L=Q …) [--query Q] [--crop x0,y0,x1,y1]
editor edit open [TIMELINE] | edit inbox [DIR] [--peek] | edit show [TIMELINE] | edit check [TIMELINE]
editor edit export [TIMELINE…] [--for premiere|resolve] [--out DIR] [--version best|src|LABEL] [--in-place]
                   [--path-prefix P] [--no-render]
editor edit share [TIMELINE…] [--for premiere|resolve] [--to REMOTE:FOLDER] [--no-export] [--no-render]
editor list | serve | stop
```

The server listens on 127.0.0.1:4750 (`SUPER_PARALLAX_PORT`) and stops itself after 6 idle hours.
The page calls the human `SUPER_PARALLAX_REVIEWER` (default: the first word of git's user.name) and
the agent `SUPER_PARALLAX_AGENT` (default Claude).
