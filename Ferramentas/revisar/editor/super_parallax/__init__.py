"""Super Parallax: a toolkit for agents that make 2.5D documentary animations with a human director.

Modules so far:

    board   a casting board: the agent pins vetted candidate images, the director reacts to each
            (love / like / dislike / veto; untouched = usable), presses Send, and the agent gets a
            compact digest back.
    stage   the 2.5D engine (stage/stage.js, frame.html, lib/) and its headless-Chrome renderer
            (stage/render.mjs): `super-parallax stage still|video|describe|init`.
    layers  the layer inspector: what a camera move does to a scene's layers (a sheet of every layer
            alone, fill the camera shows, holes, doubled content, upscaling), from the project's own
            scene description (see PLAN.md, adapter.py).
    candidates  a scene's variants rendered as stills (plus close-ups), side by side in Gradient
            Review for the director's pick: first fix, then render.
    edit    the editor view: a project's cut as tracks; the director moves, nudges, trims, fades,
            mutes and switches off clips, sets track volumes, reframes shots and hides layers
            (edits.json, by clip id), the project's plan and mix re-run by themselves, and the agent
            reads a digest (`edit inbox`). Stale shots render themselves. `edit export` hands the cut
            to Premiere (FCP7 XML + media); `edit share` uploads it to a drive and prints a link.

A board is a folder:

    candidates/
        board.json      written by the agent: title, sections, items (file, licence, source, ...)
        state.json      written by the tool: ratings, notes, rounds          schema "super-parallax/board/1"
        BOARD.md        agent-readable digest, regenerated on every change
        ratings.json    the same ratings for scripts (rated items + untouched ids)
        .cache/         thumbnails and browser-friendly copies
"""

__version__ = "0.9.13"
APP = "editor"
DEFAULT_PORT = 4760


def state_dir():
    """Registry + server log. $SUPER_PARALLAX_HOME, else `.state/` inside the tool's own folder
    (nothing lands in the home folder; move the tool and its state moves with it)."""
    import os
    from pathlib import Path
    env = os.environ.get("SUPER_PARALLAX_HOME")
    return Path(env).expanduser() if env else Path(__file__).resolve().parent.parent / ".state"
