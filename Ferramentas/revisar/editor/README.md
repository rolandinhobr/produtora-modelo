# Super Parallax

Tools for AI agents that make 2.5D documentary animations (public-domain paintings cut into depth
layers, moved by a virtual camera) together with a human director. The aim is less code and fewer
detours for every new video: things learned once stay learned.

```bash
./install.sh                     # links `super-parallax` onto PATH and the skill into ~/.claude and ~/.codex
super-parallax board open path/to/board
```

Optional, each for one command: [rclone](https://rclone.org) for `edit share`, and Upscayl's engine for `upscale`
([upscayl-bin](https://github.com/upscayl/upscayl-ncnn/releases) on the PATH, with the models from
[upscayl/resources/models](https://github.com/upscayl/upscayl/tree/main/resources/models) in a `models` folder beside
the binary's folder). Keep both off the system disk and link them onto the PATH.

## The casting board (v0.1)

The agent pins the candidate images it found and vetted (licence checked), grouped by the moment of
the video they're for. The director scrolls the board and clicks a picture to react:

- **Love** (1)
- **Like** (2)
- **Dislike** (3)
- **Veto** (4): never use it.
- Leaving it untouched means usable, no opinion.

An optional one-line note can go with any reaction. **Send** hands the round to the agent, which gets a
compact digest: only the reactions, grouped by section, with changes marked in later rounds.

More on the page:

- **Keys:** `←`/`→` move, `Space` enlarges, `0` clears.
- **Full view:** shows the picture's real pixels, its licence and its source.
- **Toolbar:** filters by reaction and switches between 3 and 4 columns.

How an agent uses it: [skill/SKILL.md](skill/SKILL.md) and [board.json](skill/reference/board-format.md).

## The layer inspector (v0.2)

`super-parallax layers SCENE` shows what a camera move does to a scene's layers. It draws every layer alone on a
labelled grid, darker where the camera never looks and magenta where it uncovers fill. It also flags holes, doubled
content, layers that are almost never on screen, and upscaling at 1080p and 4K. `--review` opens the sheet in
Gradient Review, so the director can mark layers directly. A project plugs in with `superparallax.json`; see
[PLAN.md](PLAN.md). Uses Pillow.

## Candidates (v0.3)

`super-parallax candidates SCENE --t 8 --vary key=a,b,c [--crop …]` renders each variant of a scene through the
project's `still` command, plus a close-up if asked. It opens them side by side in Gradient Review with one answer
button per variant: first fix, then render.

## The editor view (v0.4)

`super-parallax edit open` shows the cut as tracks: the last render, thumbnails, waveforms, and a preview mixed in the
browser. The director can drag, nudge, mute, change the volume of, or switch off any clip. Their edits go to
`edits.json` by clip id. The server then re-runs the project's plan, which applies them where each clip is placed, so
a slid sentence carries its cuts and effects. `super-parallax edit inbox` gives the agent a digest. A project plugs in
through its plan script; see PLAN.md and the skill.

## The editor view, 0.5: an edit you can watch, and Premiere

- **The picture follows the edit.** The cut is assembled from each shot's render, with its dissolves. Where a moved
  cut leaves a render out of date, the live scene plays instead, from the project's own frame page.
- **The sound is exact.** The project's mixer renders the edit in the background, in about 15 s; a quick browser mix
  plays until then. A change that only touches the picture keeps the mix it has.
- **More edits:** trims and fade handles on sounds, a whole track's volume or mute, a shot's framing (scale and
  position, keyframed) and switching a shot's layers off.
- **Export:** `super-parallax edit export` writes one folder for another editor. It holds an FCP7 XML sequence for
  Premiere Pro (or Resolve) with every source clip, its in and out points, the dissolves, volume keyframes from the
  project's mixer (ducking included) and markers, plus the media. Checked by importing into Premiere Pro 2026.
  `--for resolve` makes the package for DaVinci Resolve: stereo pairs panned to their sides, and a script that
  names and colours the tracks and clips. Checked by importing into Resolve 21.1 and measuring the render.

## 0.6: shots that render themselves, and a link for the editor

- **Stale shots render themselves.** After the director's edits settle, the server renders the out-of-date shots
  with the project's `render` command, then re-runs the plan; the editor plays the new renders.
- **`super-parallax edit share`** exports, mirrors the folder to Google Drive (or any rclone remote) and prints a
  link to send. Nothing goes through the system disk.

## 0.7: the stage

The 2.5D engine the first film was made with now lives here: `stage/stage.js` (layers on planes at depth z, one
camera, a lens, a loupe, code-drawn layers, grain and vignette), `frame.html`, the scene helpers in `stage/lib/`, and
`render.mjs`, which renders stills, videos and scene descriptions through headless Chrome.
`super-parallax stage still|video|describe|init` drives it. A project's scenes import `/sp/stage.js`. Renders through
it were checked pixel for pixel against the film's own engine.

## 0.8: the 4K check of a whole cut, and a careful upscale

- **`super-parallax resolution`** runs the layer inspector over every shot of the cut and sorts every image layer
  against the delivered size (4K unless the project says otherwise): **below HD** (soft even at 1080p: fix now),
  **HD only** (fix before delivery), **holds**, and **blurred** (the scene blurs it, so its pixels don't show). It
  gives the width each layer needs. Code-drawn layers that paint an image are measured too: their draw returns
  where it put the image.
- **`super-parallax upscale`** is a careful AI upscale for when no bigger file exists: Upscayl's engine with a 4×
  model, alpha kept, scaled to the width asked for.
- **Packages carry no macOS junk:** the export and the share delete `._x` files and `.DS_Store`, and the share proves
  the drive is clean.

## 0.9: renders that can't freeze the computer

- **Render slots:** one machine-wide pool shared by every heavy job (a 4K video takes four slots of four on a 16 GB
  Mac, a 1080p one one, an upscale all), so jobs queue instead of piling up.
- **A watchdog** in every video render: it pauses on memory pressure, and stops cleanly on critical pressure, on a
  leak (headless Chrome past its budget) or when its parent dies. Chrome can't outlive it.
- **`stage probe`:** a scene's memory per frame and render time at the final scale, before a long render.
- **`guard` (0.9.4, 0.9.5):** any other heavy or new job (a script, an ffmpeg graph) runs with a slot, under nice,
  and is stopped within a quarter second of passing its memory budget (its physical footprint, read from the kernel:
  RSS misses compressed pages) or of critical pressure. Under high pressure a small job pauses; one holding more than
  half its budget stops, since a paused job keeps its memory. One wrong numpy broadcast asked for 190 GB and crashed the director's session; that can't happen again.
- **`fetch`:** the biggest file a source offers (Commons originals, IIIF at full size including Gallica and Paris
  Musées, the Met's open access, direct links), with its licence and size in a manifest, and a flag when it can't
  fill a 4K frame. `--add` records a file downloaded by hand, such as the Library of Congress's, whose browser check
  the tool never gets around.
- **Upscales on record:** `upscale` notes each one in `upscaled.json` beside the image; the resolution check, the
  inspector and the export's README name them, and the export warns about anything below HD.

## Roadmap

The current plan, with the formats a project plugs in through, is in [PLAN.md](PLAN.md): the layer inspector,
candidates and the editor view come next.


What a first documentary taught, and what is worth lifting into the tool next. Each step should come
from working code that a real video needed:

- **Sources.** Fetchers for Wikimedia Commons, The Met, Rijksmuseum and the Library of Congress, with
  back-off for rate limits and a licence manifest for every file. The board then reads the manifest.
- **Library.** Reactions that outlive a board: images keyed by source, carrying their licence, every
  director reaction, and any layers already cut. A vetoed image stays vetoed on the next video.
- **Layers.** Masks (Apple Vision on macOS, GrabCut with guided-filter edges), filling what a front
  layer hides, trimming paper margins from prints, and softening generated patches so they sit in a
  painting.
- **Stage.** A deterministic HTML/CSS 2.5D renderer:
  - depth layers with a camera and dolly;
  - a lens zoom for pushing into a detail;
  - screen-space overlays;
  - Ken Burns moves for flat shots;
  - rendering through headless Chrome, in parallel chunks.
- **Time in words.** Scenes and cuts anchored to narration words (TTS word boundaries, or an aligner
  for a recorded voice), so a new voice take re-times the whole film.
- **Cut.** An edit list of slots (scene, anchor word, length, crossfade) assembled with ffmpeg, plus
  review copies and a Gradient Review context with segments that point at scene files.
- **Checks.** Warn about the mistakes that cost time:
  - a layer blown up beyond its native resolution;
  - a hole that the parallax reveals;
  - a crop that only looked right because something sat behind it;
  - a caption without contrast.
