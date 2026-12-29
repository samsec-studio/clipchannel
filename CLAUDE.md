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

## Locked look
Colour and editing presets in `tools/style.py` are locked (user, 2026-12-29). No trainer, profiler or checker may change them or the colour tables; `role_model_trainer.py` only reports pacing. Change them only when the user asks.
The frame is always filled edge to edge (no blurred bars). Invented in-between frames (`minterpolate`) are only for still close-ups in `cinematic_drama`.

## Captions for wasted_meme
Deadpan group-chat voice: 8-11 words, all lowercase, one emoji at the end, no filler. No subtitles unless the plan says `"force_subtitles": true`. One punch on the peak; needs a 1080p source.
Watch the frames first, then write the caption yourself: three drafts, pick the sharpest, check it with `caption_linter.py`. The built-in drafts are only a fallback.

## Apps and branding
Only Doomroast (streamer_hype, wasted_meme, top5), Lumacue (football_aura, cinematic_drama) and NEARR (couples_meme): `config/promo_comments.json`. Offers keep the "#ad" mark. Watermark and loop fade: `config/branding.json`. Auto-posting stays off until the user says otherwise.

## Other people's videos
Reddit, TikTok and YouTube finds are for research. Download one for posting only when the owner said yes (`reddit_scout.py --get URL --permission "..."`). Reddit refuses anonymous programs: use its app login or the user's own cookies (`credentials/reddit_cookies.txt`, else Chrome), and keep the program's honest User-Agent; do not disguise requests as a browser. Instagram and Reddit logins are picked by `ytdlp()` in `tools/common.py`.
