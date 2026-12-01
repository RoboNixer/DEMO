# Trial reels for Instagram @itjure – nightly job

A scheduled Claude task runs every night and keeps the next days filled with Instagram **trial reels**, scheduled through Metricool (brand id `7987244`, timezone Europe/Zagreb).

## The plan (since 1 Dec 2026)

Metricool is on the Free plan, which publishes at most **20 posts per calendar month**. The plan is therefore five reels a week:

| Day | Time (Zagreb) | What |
|---|---|---|
| Thursday | 19:00 | website reel |
| Friday | 19:00 | one of the owner's own reels |
| Saturday | 19:00 | website reel |
| Sunday | 10:00 and 19:00 | website reel, then one of the owner's own reels |

Only the first 20 slots of a month are used; the rest of that month stays empty. The plan and the cap are in `pool.json` (`plan`, `month_cap`). If the Metricool plan is upgraded, change those two values.

Website reels come from `auto/web/` (concept sites, two formats: "Koju bi ti kliknuo?" and "Pošalji WEB"); own reels from `auto/talk/` (the owner's reels with 100K+ views, most viewed first, then from the top again). Every time a reel is used it gets a new cut (framing, colour, grain, first/last frames, new export) so it is not the same file twice. Nothing is retimed and no text or design is changed.

## Files

- `pool.json` – the weekly plan, the monthly cap, the two ordered lists, captions, cover frames. Order matters.
- `state.json` – where the rotation is (`web_next`, `talk_next`), the last date handled, `month_base` (posts already published in a month outside the plan) and `prefilled` (slots that already hold a post made by hand before the job took over; the job leaves them alone).
- `log.md` – one line per day the job scheduled.
- `daily.py` – the driver. Needs only python3, git and ffmpeg.
- `web/`, `talk/` – the source videos. `talk/` holds the owner's published reels as fetched from his account.

## What a run does

```
python3 auto/daily.py next             # which dates within today+3 days still have an empty slot
python3 auto/daily.py build DATE       # makes the files, pushes them to the throwaway branch `auto-upload`,
                                       # checks the public addresses and prints `date:` / `info:` for each post
#   -> the session creates each post with the Metricool createScheduledPost tool (blogId 7987244)
python3 auto/daily.py commit DATE      # records the day in state.json/log.md, pushes, empties `auto-upload`
```

`build DATE --have 19:00` skips slots that already have a post (use it after a run that stopped half way).
`commit DATE --keep` leaves the uploaded files in place (use it if Metricool still shows a raw.githubusercontent.com address for a post instead of its own copy).

## Rules

- The repository must stay **public**: Metricool fetches the videos from `raw.githubusercontent.com`. If it is private, `build` stops with an error – report it, do not change the setting.
- The reel `DT8NgodCGYL` is excluded by the owner and must never be added.
- To pause the posting, pause the scheduled task; posts that are already in the Metricool planner stay there until removed in Metricool.
- To add reels: put the file in `web/` or `talk/` and add its entry at the **end** of the list in `pool.json`.
