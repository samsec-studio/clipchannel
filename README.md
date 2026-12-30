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
    .venv\Scripts\python tools\make_clip.py plans\meme_takraw.json        (one meme on black, fast)
    .venv\Scripts\python qa_check.py [output\CLIP.mp4]                      (quality scorecard; no name = every video; also runs after every render)
    .venv\Scripts\python train_eval.py                                      (three test videos with scorecards in output\train\)
    .venv\Scripts\python analyze_reference.py                               (measures videos you put in reference_clips\<style>\)
    .venv\Scripts\python role_model_trainer.py                              (reports the pacing of config\role_models.json; changes no setting; downloads only with --yes)
    .venv\Scripts\python visual_emotion_miner.py video.mp4 --render         (scenes with little talking)
    .venv\Scripts\python mood_matcher.py                                    (which music suits which style)
    .venv\Scripts\python reddit_scout.py [--category couples_meme]          (Pullpush public archive, months behind; live numbers need Reddit's app login)
    .venv\Scripts\python cover_maker.py output\CLIP.mp4                    (grid cover CLIP_cover.jpg; also made after every render)
    .venv\Scripts\python learn_winners.py [--dry-run]                       (weekly: views of your published Shorts -> weights in config\sources.json)
    .venv\Scripts\python tools\promo.py                                     (tracked App Store links for your bios)
    .venv\Scripts\python caption_linter.py --from "post title"              (three caption drafts)
    .venv\Scripts\python fetch_vault.py [--yes] [--only lumacue]          (fills the Cloudflare vault for the daily batch; steps in CLOUDFLARE_SETUP.md)
    .venv\Scripts\python tools\reference_learner.py lumacue clip.mp4     (learns pace, length and framing from a 10/10 clip; only numbers are kept)
    .venv\Scripts\python tools\vault.py status                              (what waits, what is approved, what is posted)
    .venv\Scripts\python tools\slowed.py [SOUND.mp3]                       (a slowed + reverb version of a sound you have)
    .venv\Scripts\python analytics_brain.py --dry-run                      (what worked on Instagram; advice only)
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
