# Clip Channel: how to work here

Free, local tools only. No paid services, no AI keys, no heavy packages. Ask before installing anything. Read PLAN_FORMAT.md before writing a plan.

## From a long stream
1. `.venv\Scripts\python vod_miner.py "URL"` reads captions, chapters, replay heatmap and comments (a few MB) and writes `temp/candidates.json`.
2. Read `temp/candidates.json`. Pick moments by the text, not just the score: a clear setup, one surprise, a reaction. Show the user the list before downloading.
3. Write plans to `plans/`, then `vod_miner.py --slices plans/x.json` fetches only those parts, renders and deletes them.

## From a local file
1. `tools\transcribe.py source\x.mp4`, then `tools\extract_signals.py source\x.mp4`.
2. Read both `work/x.txt` and `work/x.signals.json`. The best moments have a signal and a funny line close together. `laugh?` is a hint, not proof.
3. Write the plan, then `tools\make_clip.py plans\x.json` (`--seconds 8` for a quick look, `--preview` for an extra small copy).

## Editing rules
- Only the streamer's own voice. No voiceover.
- Strongest moment in the first 2 seconds. Cut dead air. End right after the laugh.
- One climax per clip. No sound effect on top of a punchline.
- YouTube captions make mistakes: check names and swear words, and correct them with `fix`.
- Leave out words that sound like slurs, copyrighted songs and match footage.
- Look at frames of every finished clip before giving it to the user.

## Research
1. `scout_viral.py --niche football|streamers|mixed` shows which moments are going viral (numbers only).
2. `viral_radar.py` finds them in the streamer's own stream. If the post has no useful caption, look at its cover and pass the words: `viral_radar.py --words "sepak takraw"`.
3. Cut the moment from the original stream. Do not download other people's edits to repost them, and do not hide or crop out their watermarks. No match footage.

## Automatic mode
`auto_ranker.py` does everything alone (`--dry-run` shows the picks first). Its choices come from word scores, so a plan written by hand after reading the transcript is better. Setup: `GITHUB_CLOUD_SETUP.md`. Offers and comments: `config/promo_comments.json`; offers always carry the "#ad" mark. Never print or commit anything from `credentials/`.

## Captions for wasted_meme
Watch the frames first, then write the caption yourself: three drafts (pov, bro, remix of a real comment), pick the sharpest, check it with `caption_linter.py`. The built-in drafts are only a fallback.

## Other people's videos
Reddit, TikTok and YouTube finds are for research. Download one for posting only when the owner said yes (`reddit_scout.py --get URL --permission "..."`). Reddit refuses programs without its app login: do not disguise requests as a browser.
