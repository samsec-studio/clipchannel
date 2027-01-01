# Plan format

Times are seconds in the **original stream**. `offset` is where a downloaded part starts in that stream (`vod_miner.py --slices` fills in `source` and `offset`).

## Normal clip
```json
{
  "source_url": "https://www.youtube.com/watch?v=...",   "or": "\"source\": \"source/video.mp4\" for a local file",
  "out": "output/clip1.mp4",
  "style": "hype",
  "page": "yourpagename",
  "hook": "HE ASKED A\\NPRINCIPAL FOR WHAT",
  "text_behind_subject": true,
  "hook_cold_open": {"start": 101.2, "dur": 1.5, "freeze": 0.4, "text": "WAIT FOR IT"},
  "climax_time": 102.3,
  "segments": [
    {"start": 80, "end": 92, "focus": "auto", "tension": 0.5},
    {"start": 95, "end": 110, "transition": "whip", "tension": 0.9}
  ],
  "speed_ramp": [{"start": 96, "end": 100, "speed": 1.3}, {"start": 102, "end": 103.5, "speed": 0.8}],
  "punch": [84.0, 102.3],
  "shake": [84.0],
  "hype_words": {"help": "red", "pee": "green"},
  "colors": {"ronaldo": "red", "speed": "yellow"},
  "flashes": [{"t": 84.0, "color": "red"}],
  "labels": [{"t": 103, "dur": 1.5, "text": "BEST GLAZE", "color": "cyan"}],
  "stickers": [{"t": 103, "dur": 1.5, "emoji": "👑", "follow": true, "x": 0.3}],
  "music": "auto",
  "music_cutout": true,
  "sfx": [{"t": 103, "sound": "ding", "db": -11}],
  "fix": {"wrng": "wrong"}
}
```
Only `segments` and a source are required.

| Setting | What it does |
|---|---|
| `focus` | `auto` follows whoever is talking; `left`, `right`, `fit` (middle of the picture; the frame is always filled) or a number 0-1 |
| `transition` | `zoom`, `whip`, `vblur`, `flash`, `glitch`, `cut` |
| `climax_time` | the music's bass drop lands here, with a riser 0.8 s before, bass on it and a shake |
| `hook_cold_open` | shows the climax first, ends in a black, white and red freeze frame |
| `music_cutout` | `true` = silence at the climax with a tape stop, then the beat slams back. Or `{"t": 90, "sound": "sub_drop"}` |
| `punch`, `shake` | zoom in; six-frame impact shake (`"punch": "auto"` picks sentence starts) |
| `flashes` | `"auto"` = every coloured word. Never closer than 0.5 s, because fast flashing is unsafe for some viewers |
| `tension` | 0-1, how strongly the dark edges pulse |
| `beat_snap`, `auto_sfx`, `sharpen`, `captions`, `vignette` | on by default; set `false` to turn off |

Cuts, punches, shakes and flashes move to the nearest beat when one is within 0.18 s. Cuts never land inside a word.

## Top 5 (`ranking_plan.json`)
```json
{
  "hook_title": "TOP 5 SPEED IN KOREA 💀",
  "music": "auto",
  "out": "output/top5.mp4",
  "cta_text": "👇 WHICH WAS FUNNIEST?",
  "segments": [
    {"rank": 5, "rank_label": "MOVIE ACTING FAIL", "source_url": "https://...",
     "parts": [[12505.2, 12509.0, 1.25], [12511.8, 12513.9], [12526.6, 12527.7], [12529.3, 12535.3]],
     "hype_words": {"redo": "red"}, "punch": [12529.4], "shake": [12529.4], "tension": 0.5},
    {"rank": 1, "rank_label": "BATHROOM EMERGENCY", "source_url": "https://...", "climax_time": 15485.6,
     "parts": [[15452.0, 15454.6, 1.15], [15477.8, 15487.0], [15488.5, 15490.3, 0.85]]}
  ]
}
```
- Every rank is a small story of 9-13 s: setup, punchline, reaction. `parts` leaves out the dead air; the third number is the speed. `start_time` and `end_time` still work for one piece.
- Starts and ends never cut a spoken word; they are moved to the nearest gap.
- The header stays on top all the time. Labels: 2-4 words. Places not shown yet are `???`.
- `cta_text` works in normal clips too: a glass badge in the last 3 seconds, after the climax. `cta_y` moves it (default 1190).
- `face_bias` (default 0.12) keeps faces to the right of the leaderboard.

## Quality
- Parts are downloaded in 1080p or 1440p, 60 frames. `"height": 1080` saves data. Output is always 1440x2560, 60 frames; positions in a plan are fractions of the frame, so nothing changes in a plan.
- `--seconds 8` renders only the first 8 seconds. No small copy is made: check the real file.

## Presets, story rules and checks
- `"preset"`: `streamer_hype`, `football_aura` or `cinematic_drama` (pace, shake, music level, colour). `--style NAME` on the command line does the same.
- Story gate (`"gate"`): `strict` (default) rebuilds or refuses a story that is not setup 3-4 s, punchline 3-5 s, reaction 1-1.5 s, or that cuts a sentence. Clips over 15 s only get their starts and ends checked. `edges` checks only those, `warn` never stops, `off` for silent scenes.
- `"exposures": [t]` a 0.12 s white burst, `"mute": true` silences a segment, `"smooth": true` smooths slow motion, only in `cinematic_drama` and only on a still close-up.
- `"hud"`: `auto` (default) finds stream boxes such as a weather or counter box, keeps the crop clear of them and zooms to 111%; `true` forces the zoom, `false` turns it off.

## wasted_meme
```json
{"style": "wasted_meme", "caption": "bro celebrated first and asked if it counted after 💀",
 "source": "temp/slices/x.mp4", "offset": 7154,
 "segments": [{"start": 7159.1, "end": 7164.6}, {"start": 7166.0, "end": 7169.2}],
 "punch": 7168.3, "sfx": [{"t": 7168.55, "sound": "vine_boom"}], "out": "output/meme.mp4"}
```
8-18 seconds, 1080p source or better. A white bar only as tall as the caption, a hairline, then the clip with a 110% crop on the speaker and one 1.08x punch at `"punch"`.
Caption: 4-7 words, written for this scene, no label before it, lowercase or a normal sentence, never in capitals, at most one emoji and only at the end, no filler (`caption_linter.py`).
Quiet before the action (up to 0.4 s) and the tail of the shot before are trimmed, and the clip ends 0.3 s after the punch; `"auto_trim": false` keeps your times.
Word captions come by themselves where English is really spoken; `"force_subtitles"` true or false decides it by hand. `"flash_first": false` leaves out the 0.75 s of the punch at the start. Streamer clips on Doomroast are told in three acts (`"acts"`, see CLAUDE.md); `"acts": false` gives the older look with a line at the top. `"keep_whole": true` shows another person's post uncropped, so their mark stays.

## Extra keys
- `"reaction_pip": true` — a small card with the coming reaction for the first 1.4 s (only when the climax is after 4 s).
- `"debate_tag": "Argue in the comments 👇"` — a pill in the last 2 seconds.
- `"style": "wasted_trilogy", "clips": [three wasted_meme plans]` — three captioned clips back to back.
- `python global_twin.py plans/x.json --lang es|pt` — a translated copy (it first lists the texts for you to fill in).
