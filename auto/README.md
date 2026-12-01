# Nightly trial reels for Instagram @itjure

A scheduled Claude task runs every night and keeps the next days filled with **ten Instagram trial reels per day**, scheduled through Metricool (brand id `7987244`, timezone Europe/Zagreb):

| Slot (Zagreb) | What |
|---|---|
| 08:30, 10:00, 11:30, 13:00, 14:30, 16:00, 21:00 | website reels from `auto/web/` (concept sites, two formats: "Koju bi ti kliknuo?" and "Pošalji WEB") |
| 18:00, 19:00, 20:00 | the owner's own reels with 100K+ views from `auto/talk/`, most viewed first, then from the top again |

Every time a reel is used it gets a new cut (framing, colour, grain, first/last frames, new export) so it is not the same file twice. Nothing is retimed and no text or design is changed.

## Files

- `pool.json` – the two ordered lists, captions, cover frames, slot times. Order matters.
- `state.json` – where the rotation is (`web_next`, `talk_next`) and the last day that is fully scheduled.
- `log.md` – one line per scheduled day.
- `daily.py` – the driver. Needs only python3, git and ffmpeg.
- `web/`, `talk/` – the source videos. `talk/` holds the owner's published reels as fetched from his account.

## What a run does

```
python3 auto/daily.py next             # which dates still need their ten reels (keeps today+3 days filled)
python3 auto/daily.py build DATE       # makes the ten files, pushes them to the throwaway branch `auto-upload`,
                                       # checks the public addresses and prints `date:` / `info:` for each post
#   -> the session creates each post with the Metricool createScheduledPost tool (blogId 7987244)
python3 auto/daily.py commit DATE      # records the day in state.json/log.md, pushes, empties `auto-upload`
```

`build DATE --have 08:30,10:00` skips slots that already have a post (use it after a run that stopped half way).
`commit DATE --keep` leaves the uploaded files in place (use it if Metricool still shows a raw.githubusercontent.com address for a post instead of its own copy).

## Rules

- The repository must stay **public**: Metricool fetches the videos from `raw.githubusercontent.com`. If it is private, `build` stops with an error – report it, do not change the setting.
- The reel `DT8NgodCGYL` is excluded by the owner and must never be added.
- To pause the posting, pause the scheduled task; posts that are already in the Metricool planner stay there until removed in Metricool.
- To add reels: put the file in `web/` or `talk/` and add its entry at the **end** of the list in `pool.json`.
