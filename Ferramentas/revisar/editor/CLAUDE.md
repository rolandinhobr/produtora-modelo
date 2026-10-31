# Super Parallax — working on the tool itself

Using the tool from a project? Read `GUIA.md` instead.

- This repo is the tool only. Nothing about a particular video, channel, person or scene goes in here:
  not in code, examples, tests or docs. Project integrations (a script that writes a project's
  board.json, a project's crops and scenes) live in the project and call the CLI.
- Three tiers, keep them apart: **tool** (here: any video), **channel** (a look, captions, voice, taste
  rules reused across one channel's episodes), **episode** (scenes, crops, script, assets).
- User data lives outside the repo: each board is a folder in the project (`board.json` by the agent,
  `state.json` / `BOARD.md` / `ratings.json` / `.cache/` by the tool). Tool state (registry, server log)
  is in `.state/` inside the tool's folder, or in `$SUPER_PARALLAX_HOME`.
- Python 3.9+ standard library, vanilla ES modules in `web/`, no build step, no CDN. The one optional
  extra is Pillow: thumbnails (macOS `sips` is the fallback) and the layer inspector's pixel work, which needs it.
  ffmpeg (a program, not a package) makes the editor's waveforms and thumbnails when it's installed. Keep it that way.
- Every change to a board's state goes through `Board.apply(op)` in `super_parallax/board/store.py`
  (directory lock → load → op → atomic write → regenerate BOARD.md and ratings.json). The page and the
  CLI are both clients of those ops. A new feature is a new op or field, plus a digest line, plus UI.
- The digest (`super_parallax/board/digest.py`) is the product for agents: one pass, no images, only
  what needs a decision. Untouched items are counted, not listed. Change it deliberately.
- Design bar: calm dark UI, the pictures are the protagonists, and every reaction is one click with
  an immediate, satisfying response. The human is sky blue (`--you`) and the agent clay (`--claude`), as
  in Gradient Review. Test at narrow widths too (the Claude app's browser pane is about 700 px).
- After changing Python, bump `__version__` in `super_parallax/__init__.py`: `open` restarts a running
  server whose version differs.
- Tests: `python3 -m unittest discover tests`.
- Test the UI without touching a live board: copy the board folder to a scratch dir and run an isolated
  server, e.g. `SUPER_PARALLAX_PORT=4751 SUPER_PARALLAX_HOME=/tmp/sp-test super-parallax board open copy/ --no-browser`
  (own port, own registry). Run `super-parallax stop` with the same env when done.
