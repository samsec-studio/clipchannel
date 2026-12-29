# Clip Channel

Free clipping setup. Everything runs on this laptop: no subscription and no AI key.

## Making clips
- **From a long YouTube stream:** ask Claude Code "Find the best moments in URL". Only captions and details are downloaded first; you choose, then only those parts are fetched.
- **From a file:** put it in `source/` and ask for clips.
- **Top 5 videos:** ask for a "Top 5" from a stream.
- Finished videos go to `output/`. Watch them before you post.

## By hand
    .venv\Scripts\python vod_miner.py "URL"
    .venv\Scripts\python vod_miner.py --slices plans\CLIP.json
    .venv\Scripts\python tools\make_clip.py plans\CLIP.json --seconds 8
    .venv\Scripts\python scout_viral.py --niche football
    .venv\Scripts\python viral_radar.py --words "sepak takraw"
    .venv\Scripts\python auto_ranker.py --niche streamers
    .venv\Scripts\python youtube_scheduler.py check
Plans are explained in `PLAN_FORMAT.md`.

## Sound licences
All free for commercial use, no credit needed. Sounds are in `assets/audio/`, names in `library.json`.
- Most effects: CC0, https://github.com/levyxdev/sfx
- `sub_drop`, `riser_1s`, `whoosh_fast`, `glitch_hit`, `record_stop`: made here by `tools/generate_core_sfx.py`
- `insistent_dread.ogg`: CC0, https://opengameart.org/content/insistent-background-loop
- `tension_distress.mp3`: CC0, https://opengameart.org/content/tension-and-distress
- `dark_pulse.mp3`, `urgent.mp3`: CC0, https://opengameart.org/content/dark-sci-fi-audio-pack

## Good to know
- Close Blender while making clips. Both need the whole processor.
- Delete long videos from `source/` when their clips are done.
- HyperFrames (`npx hyperframes`) is installed for animated graphics. The clip tool does not need it.

## Fonts
Montserrat Black and Archivo Black (SIL Open Font License), Noto Color Emoji (SIL Open Font License). Licences are in `assets/fonts/`.
