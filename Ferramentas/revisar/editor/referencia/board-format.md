# board.json

A board is a folder. You write `board.json`; the tool writes everything else there.

```json
{
  "title": "Harbour film · candidate images",
  "about": "Shown at the top, from you: what the images are for and what to look out for.",
  "min_px": 1920,
  "sections": [
    {
      "id": "harbour",
      "title": "The harbour",
      "line": "the narration line these images are for",
      "note": "optional, shown under the line",
      "items": [
        {
          "id": "harbour_1782",
          "file": "../../assets/harbour_1782.jpg",
          "title": "View of the harbour",
          "artist": "J. Smith",
          "date": "1782",
          "license": "Public domain",
          "source": "https://commons.wikimedia.org/wiki/File:…",
          "why": "the only view from the sea",
          "tags": ["in the cut"]
        }
      ]
    }
  ],
  "items": []
}
```

| field | required | notes |
|---|---|---|
| `title` | no | defaults to the folder name |
| `about` | no | plain text; line breaks are kept |
| `min_px` | no | a long edge below this gets a "small scan" chip (default 1920) |
| `sections[].id` | no | defaults to a slug of the title; must be unique |
| `sections[].title` / `line` / `note` | no | the line is shown in quotes, in a serif italic |
| `items` (top level) | no | items outside any section, shown last under "Other" |
| `item.id` | no | defaults to the file name; letters, digits, `_ . -`; unique across the board (give an image placed twice two ids) |
| `item.file` | **yes** | relative to the board folder, or absolute; jpg, png, webp, gif, tif, bmp, heic, avif |
| `item.license` | **yes** | `licence` is accepted too |
| `item.source` | **yes** | the page where the licence can be checked (a URL becomes a link) |
| `item.title`, `artist`, `date` | no | shown under the picture |
| `item.why` | no | your one-line reason, shown under the picture in your colour |
| `item.tags` | no | short facts shown as chips |

`open` and `check` list every problem at once and refuse the board until they're fixed. The page
shows the same list while board.json is broken, and reloads by itself once it's fixed.

## Files the tool writes

| file | what |
|---|---|
| `state.json` | reactions, notes and rounds (schema `editor/board/1`); change it only through the page or the CLI |
| `BOARD.md` | the digest, always current |
| `ratings.json` | for scripts: `rated` (id → rating, note, section, file, licence, source), `untouched` (ids), `last_round`, `unsent_changes` |
| `.cache/` | thumbnails (at most 960×1600) and browser-friendly copies of TIFFs and very large files |
| `.waiting` | present while an agent is inside `wait` (the page shows "Claude is waiting") |
