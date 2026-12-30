# Clip Channel: how to work here

Free tools only. No paid services, no heavy packages. An AI key is optional (see "AI brain"); everything works without one. Ask before installing anything. Read PLAN_FORMAT.md before writing a plan.

## From a long stream
1. `.venv\Scripts\python vod_miner.py "URL"` reads captions, chapters, replay heatmap and comments (a few MB) and writes `temp/candidates.json`.
2. Read `temp/candidates.json`. Pick moments by the text, not just the score: a clear setup, one surprise, a reaction. Show the user the list before downloading.
3. Write plans to `plans/`, then `vod_miner.py --slices plans/x.json` fetches only those parts, renders and deletes them.

## From a local file
1. `tools\transcribe.py source\x.mp4`, then `tools\extract_signals.py source\x.mp4`.
2. Read both `work/x.txt` and `work/x.signals.json`. The best moments have a signal and a funny line close together. `laugh?` is a hint, not proof.
3. Write the plan, then `tools\make_clip.py plans\x.json` (`--seconds 8` for a quick look).

## Editing rules
- Only the streamer's own voice. No voiceover.
- Strongest moment in the first 2 seconds. Cut dead air. End right after the laugh.
- One climax per clip. No sound effect on top of a punchline.
- YouTube captions make mistakes: check names and swear words, and correct them with `fix`.
- Leave out words that sound like slurs.
- Look at frames of every finished clip before giving it to the user.

## Research
1. `scout_viral.py --niche football|streamers|mixed` shows which moments are going viral (numbers only).
2. `viral_radar.py` finds them in the streamer's own stream. If the post has no useful caption, look at its cover and pass the words: `viral_radar.py --words "sepak takraw"`.
3. Cut the moment from the original stream. Do not download other people's edits to repost them, and do not hide or crop out their watermarks.

## Automatic mode
`auto_ranker.py` does everything alone (`--dry-run` shows the picks first). Its choices come from word scores, so a plan written by hand after reading the transcript is better. Setup: `GITHUB_CLOUD_SETUP.md`. Offers and comments: `config/promo_comments.json`; offers always carry the "#ad" mark. Never print or commit anything from `credentials/`.

## Locked look
Colour and editing presets in `tools/style.py` are locked (user, 2026-12-29). No trainer, profiler or checker may change them or the colour tables; `role_model_trainer.py` only reports pacing. Change them only when the user asks.
The frame is always filled edge to edge (no blurred bars). Invented in-between frames (`minterpolate`) are only for still close-ups in `cinematic_drama` and slow motion in `kdrama_velocity` (user, 2026-12-30).

The user changed two things on 2026-12-29: beat flashes are a 12% warm-white pulse of two frames (no colour tint), and the watermark sits upper right (x 76%, y 14%, 26%). In a two-person scene, `focus` can be a list of [source time, x] shots.
A ranking is framed at 100-102% zoom, never more: do not zoom further to dodge the leaderboard. `football_aura` never blinks: no white bursts or beat flicker, one soft push-in on the climax (`pulse` in the preset). Footage at 24 or 30 fps shows each frame more than once inside the 60 fps file: no invented frames.
`action_cinema` is a sharp cinema frame on pure black (y 26-76%, `frame` in the preset) with a bold white capital hook above it; never a tight 9:16 crop. `football_aura` carries a bold hook at y 13% (`hook_banner` in the plan; say only what the footage shows).
Every finished video is 1440x2560 at 60 fps (user, 2026-12-30): H.264 High, CRF 17, at most 18 Mbps, Lanczos (`SWS`), `cas=0.80`, all set in `tools/common.py` (`master`, `SWS`, `CAS`, `rate`). Sizes in `tools/look.py` are written for 1080x1920 and multiplied by `U`; use `W, H, U`, never a bare pixel number. Only footage above 1080p gains real detail; the rest is enlarged. Tests are that real file (source 1080p or better): no small preview copies. `tools/notify.py` lowers only the bit rate when a file is over Telegram's limit.

## Captions for wasted_meme
Deadpan group-chat voice: 8-11 words, all lowercase, one emoji at the end, no filler. No subtitles unless the plan says `"force_subtitles": true`. Layout (user, 2026-12-29): ONE meme per video, 10-18 s, on pure black; white bold lowercase caption 50 px (of 1080x1920) above the video's top edge, never above y 8% (user, 2026-12-29); the whole video centred at y 24-78%, never cropped or zoomed; handle small grey in the bottom black area. Needs a 1080p source; light contrast and sharpness grade (couples: the warm `ROMANCE` grade, and the caption plays off any writing already in the video). `wasted_trilogy` is off (a plan needs `"allow_trilogy": true`).
Watch the frames first, then write the caption yourself: three drafts, pick the sharpest, check it with `caption_linter.py`. The built-in drafts are only a fallback.

## Apps and branding
Only Doomroast (streamer_hype, wasted_meme, top5), Lumacue (football_aura, cinematic_drama) and NEARR (couples_meme): `config/promo_comments.json`. Offers keep the "#ad" mark. Handles (user, 2026-12-30): `@doomroast.clips`, `@lumacue.edits`, `@nearr.couples` in `config/channels.json`; K-drama types the wordmark; action scenes carry none. Strict separation (user, 2026-12-30): Lumacue gets only `football_aura` and action / badass `kdrama_velocity`, never a streamer's clip (`branding.wrong_channel` stops the render); football moments inside a stream (`--niche football`) go to Doomroast. Watermark place and loop fade: `config/branding.json`. Auto-posting stays off until the user says otherwise.

## Training phase (user, 2026-12-29)
`PROMO_CTA_ENABLED=false` (the default): no app pill and no comment pill on any video until the user says launch. `football_aura` and `streamer_hype` always have 2-3 word kinetic captions; a plan cannot switch them off.

## Other people's videos
Exception (user, 2026-12-30): the `couples` cloud job renders popular Reddit couples posts without asking first and sends them to Telegram only, creator and link in the caption. The job itself never uploads or queues them. Each has an "Approve & Auto-Post" button: `telegram_approvals.yml` schedules a tapped clip on YouTube and posts it on Instagram, only while the repository variable `UPLOAD` is true. The `chaos` lane does the same for Doomroast (posts over 800 upvotes from r/LivestreamFail, AbruptChaos, ContagiousLaughter, InstantKarma) without a button: never uploaded. Waiting clips sit encrypted (`ARTIFACT_KEY`) in the `cloud-drop` release, 14 days at most. TikTok is posted by hand (no API for own-account tools). Instagram: `instagram_publisher.py` (Meta's API; GITHUB_CLOUD_SETUP.md Part 4).
Reddit, TikTok and YouTube finds are for research. Download one for posting only when the owner said yes (`reddit_scout.py --get URL --permission "..."`). Reddit refuses this program (`.json` 403, `.rss` 404, tested 2026-12-29), so without its app login `reddit_scout.py` reads the Pullpush public archive: months behind, so never call its posts trending. For pages from Reddit itself use its app login, saved pages or the user's own cookies (`credentials/reddit_cookies.txt`, else Chrome), and keep the program's honest User-Agent; do not disguise requests as a browser. Instagram and Reddit logins are picked by `ytdlp()` in `tools/common.py`.

## Goal and lengths (user, 2026-12-29)
The goal is views, shares and watch time for brand promos and app funnels, not ad revenue. Sports highlights, film / K-drama / anime scenes and streamer clips are allowed as sources; say once that rights holders can still mute or remove them.
Single clips 12-18 s (`wasted_meme` 10-18 s), a Top 5 up to about 55 s. Automatic `channel_doomroast` plans have no reaction box and hold 3.5 s longer at the end (user, 2026-12-30). Talking clips start before a line and hold at least 1.5 s after the last one (`tools/speech.py`); K-drama zoom stays within 1.00-1.12x. No rank is cut before its action or punchline ends: the builder holds to the next clean speech pause plus 1.8 s (`"buffer": 0` on a segment keeps an end you checked on frames). Rank by views per hour and shares.
A Doomroast clip about a scam, giveaway, bet or prank must show how it turns out, not stop when the problem is found: `auto_director.resolve` adds the outcome (up to 14 s longer) or passes the moment over (user, 2026-12-30). The user's 10/10 for Doomroast: a hook in the first 2 seconds, chaos that builds, both speakers in the frame, a clean hold after the punchline.

## AI brain (optional)
`OPENAI_API_KEY` first (`gpt-5.4-mini`, else `gpt-4o-mini`), then `GEMINI_API_KEY`, then `GROQ_API_KEY`, then the built-in rules. Keys go in `.env` (never committed) or GitHub secrets. Transcript lines are sent to the provider, and with OpenAI the contact sheet too (`VISION_CHECK=off` stops that). The AI only suggests: captions still pass `caption_linter.py` and timestamps the story gate.

## Vision director
`visual_director.py` looks before cutting: a time-stamped frame grid (`work/*_story_grid.jpg`) goes to OpenAI, else Gemini. The pass score is 82/100 and each clip is scored three times, the middle score counts (user, 2026-12-30: the same file got 78 to 88); an action or punchline that is cut off, or a moment that is not strong (drama: heartbreak, villain confrontation, standoff, entrance, rescue; creator clips: a shock, fail, skill or punchline), scores 0. It picks setup, climax, end and close-ups and writes the line from the frames. Used by `kdrama_velocity`, `action_cinema` and meme plans (a link picked by hand is only warned about), and each finished single stream clip; not by the stream Top 5. No key, no answer or `VISION_CHECK=off`: the audio and motion director decides.

## Slots and sounds
Upper right (x 75-95%, y 18-35%) stays empty for a sponsor (`tools/sponsor.py`, off by default). The user's own tracks go in `assets/audio/trending/`; that folder and `assets/sponsors/` are never committed.

## Vault and publisher (user, 2026-12-30; setup: CLOUDFLARE_SETUP.md)
`fetch_vault.py` (this PC; the hidden Windows task `ClipChannelDailyVaultFetch` from `tools/fetch_task.ps1` starts it at log-in or unlock, once a WAT day: `logs/last_fetch_date.txt`, `--force` to repeat) plans and downloads, `tools/vault.py` packs it into the private R2 bucket (`tools/r2.py`, standard library), one daily batch in `daily_shorts.yml` draws at most `keep()` clips an account (2 a day in the first week of posting, then 5) and sends them to Telegram with an "Approve for Instagram" button. A tap (`tools/approvals.py`) puts a clip into `queue/`; the Worker in `cloudflare/drip-publisher` posts one per slot with a locked cover frame (`cover_maker.lock`, `thumb_offset`). Nothing is posted without a tap, a clip is never tried twice once it may be public, and the action channel is never in the vault.
Switches: `PUBLISH` (wrangler.toml) and `ANALYTICS_BRAIN` are off until the user turns them on; the daily batch runs unless the repository variable `DAILY_BATCH` is `off` (it only sends to Telegram).
From the user's web session (merged 2026-12-30): `tools/batch.py` sends one "Approve & Schedule All" card for every waiting clip: couples memes, tournament winners and edits (held by `notify.hold` with their channel in the note) and vault clips (Instagram only). `approvals.login` gives each clip its own account's YouTube login or none: never fall back to another account's. `tiktok_publisher.py` schedules through LimeSocial (address and header from their docs, `--check` tests the keys; their API's certificate was expired on 2026-12-30: never switch the certificate check off), `tools/dsp.py` is a second slowed + reverb version for own tracks. Both sessions push here: `git pull --rebase origin main` before working. `analytics_brain.py` only gives advice; it never changes a setting. GitHub's own YouTube jobs run only when `youtube_here` is ticked, because YouTube refuses those machines.
Slowed + reverb versions of a saved sound: `tools/slowed.py`. It is a sound, not a way around a copyright claim.

## Cloud
`--cloud-quality` is on by itself in GitHub Actions. The tournament renders six singles per channel and keeps two. The hourly sniper stays off until the repository variable `TREND_SNIPER` is `on`. Logs of a public repository are public: print no titles, quotes or logins there. A channel that makes nothing sends its reasons to Telegram (`tools/outcome.py`).
No file-hash jitter or other tricks to get past a platform's duplicate check.

## Drama edits (kdrama_velocity, user, 2026-12-29)
`auto_director.py --style kdrama_velocity` lists scenes for both accounts (revenge and badass to lumacue, romance to nearr; a link is routed by its title, or use `--channel`); `--yes` downloads short sections only (never full episodes), edits and checks. Sources: `config/sources.json`, scene packs and twixtor packs first. Renderer: `tools/kdrama.py`.
Look (user, 2026-12-30): two worlds. Act 1 (to the song's drop) is the build-up at 0.65x, the last 1.2 s slower with `minterpolate`, music only: 3 or 4 different angles that close in (approach, side profile, bruised face, eyes: `angles`), each with a slow push-in all the way, none on screen longer than 2.2 s (a nearly still one 1.8 s; the render stops if one is), and never a still face first, because people swipe (user, 2026-12-30). Act 2 is 7-9 sharp, composed power shots from another place or outfit, hard cuts on kicks and snares every 0.65-1.10 s. The drop: 3-frame damped shake, 2-frame bloom, 1.00 to 1.10 punch; strong snares a smaller one. No directional blur, no cursive. It ends on a bass hit: a 0.3 s fade to black from the last kick, never a held last face. Small spaced capitals at y 64%, gone on the drop frame (lower, down to 77%, only when a chin would be under it); watermark at y 84%. Zoom at most 1.12x, hair never cut. `GRADE` (deep blacks, warm skin); `FILM` sharpens the finished picture (`cas=0.80`), then a vignette and very fine grain (`noise` 2). Footage is fetched up to 2160p (`_4k_hd` parts), all scaling is Lanczos (`SWS`): the user wants it razor-sharp.
`visual_director.arc` sorts numbered camera shots into the two acts and gives the 82 score; a single scene (not a pack) must also pass `judge`. Look at the frames: skip a source with any burned-in mark or subtitles, and never crop one away. The song ducks under a riser and one hit on the drop (`mixer.sidechain`, `mixer.effects`). `tools/characters.py` remembers who led earlier edits (a few words about the look, no names, no face recognition): one lead from Act 1 to the drop, other people and shows get a turn. To Telegram with who collected the footage; Instagram only after the user's tap. Studios own the footage and the songs are other people's: say once that posts can be muted, blocked or struck.

## Football aura (user, 2026-12-30)
`auto_director.py --style football_aura --yes [--send]`: one real goal or skill, 12-18 s, with its own commentary as captions. Searches are in `config/sources.json`; from a longer video only the most replayed stretch is used; a score box or logo in a corner means the clip is skipped, never cropped. To Telegram; Instagram only after the user's tap. Leagues own the footage, so say once that posts can be muted, blocked or struck.

## Action scenes (channel_action)
`auto_director.py --style action_cinema` lists scenes; `--yes` downloads one 38 s section and edits 16 s of it. This is a separate experimental channel: never put it on the three app channels, never add an app pill or comment to it, and never upload it automatically. Videos with a logo burned into a corner are passed over (user's sources are fine only without one): do not crop a mark away to get around that. Studios can block or strike these clips, and a YouTube termination can reach the owner's other channels too.
