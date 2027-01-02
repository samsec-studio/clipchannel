# Clip Channel

> **All rights reserved. No licence is given.** You may not copy, recreate, change, use, share or sell this project or any part of it without written permission from SamSec Studio. See [LICENSE](LICENSE).

An editor that turns long videos into short vertical clips. It runs on GitHub Actions: it finds footage, picks the best moment, edits it, checks it, and sends a preview to Telegram. **Nothing is posted until the owner taps Approve.**

| Channel | What it posts |
|---|---|
| Doomroast | Streamer moments, memes, fails |
| Lumacue | Film, action and sport edits |
| NEARR | Couples and romance |

## How a clip is made, step by step
1. **Find footage.** Twice a day (04:00 and 17:00 WAT) *Harvest the vault* looks for new videos and keeps the good parts in private storage (Cloudflare R2).
2. **Pick the moment.** An AI model looks at each candidate and marks the setup, the build-up and the payoff. Weak ones are dropped.
3. **Edit.** At 09:20 WAT the daily batch cuts the clip, frames it for phones, and adds captions, sound effects and a song that fits the mood.
4. **Check.** Every clip must pass the quality checks (picture, sound, captions, length). A clip that fails is not sent.
5. **Preview.** The clip arrives on Telegram with an Approve and a Reject button.
6. **Post.** After Approve it is posted to TikTok, Instagram and YouTube at a good hour.
7. **Learn.** The views of posted clips help to choose the next ones.

On Saturdays at 09:10 WAT there is also a 4K widescreen edit. GitHub often starts timed jobs a little late.

## Daily use
1. Open Telegram and watch the previews.
2. Tap **Approve** or **Reject**. Approve posts for real.
3. Want a certain video? Send its link in the chat:
   - `/drop LINK` keeps it for a later clip
   - `/drop lumacue LINK` chooses the channel
   - `/drop now LINK` starts at once
   - One exact film file from Mega or Google Drive: paste its link. Add one or two more file links for extra hard cuts at the end
   - `/drop` alone shows what is waiting
4. Paste up to 10 YouTube links in one message and it harvests them at once. Write `trend` in front when they have to be edited and posted first.
5. Want to see what is stored? Send `/vault`. You can watch clips, raw footage, scene packs and songs there. Nothing can be deleted there. Studio and the vault are one app: the menu at the bottom goes to Home, Schedule, Vault and Songs, and every clip has its own page with its video, posting times, views and song, and with Approve and Reject (Approve posts for real, as in the chat).
6. Phone lost or dead? Set a password once in Studio under *Use another phone*. Then open the bot on any Telegram account, press Start and type it. It opens for one hour.

## Start a job by hand
On GitHub: **Actions**, choose the job, **Run workflow**. Or in a terminal:

    gh workflow run daily_shorts.yml -f keep=2 -f harvest=false      # make clips from what is stored
    gh workflow run harvest_vault.yml -f only=all                    # look for new footage
    gh workflow run harvest_vault.yml -f only=montage                # one montage of one creator
    gh workflow run harvest_sounds.yml                               # new licensed songs
    gh workflow run weekly_masterpiece.yml                           # the widescreen edit
    gh workflow run draw_test.yml                                    # test the editing style, posts nothing

## Set it up again (for the owner)
1. Make the private storage: follow [CLOUDFLARE_SETUP.md](CLOUDFLARE_SETUP.md).
2. Add the keys as GitHub secrets: follow [GITHUB_CLOUD_SETUP.md](GITHUB_CLOUD_SETUP.md). The names are listed in `.env.example`.
3. Run `draw_test.yml` first. It checks the editor without posting.
4. Run `daily_shorts.yml` with `preview_only` on, and watch the previews before you go live.

Never put a key, a cookie or a password in a file that is committed. `.env` and `credentials/` stay on your own computer.

## Where things are
| What | Where |
|---|---|
| Footage, songs, finished clips | Cloudflare R2 (private) |
| Song list with licences and credits | `config/sounds.json` |
| Where songs come from, favourites | `config/sound_sources.json` |
| Channels and sources | `config/` |
| The editor | `tools/make_clip.py` |
| Jobs and their times | `.github/workflows/` |
| Posting and the Telegram app | `cloudflare/drip-publisher/` |
| All editing rules | [CLAUDE.md](CLAUDE.md) |
| Format of an edit plan | [PLAN_FORMAT.md](PLAN_FORMAT.md) |

## Music and footage
- The automatic edits only take songs whose licence allows use in videos. The credit goes into the caption.
- A licence does not rule out a claim by a platform.
- Footage belongs to its creators. Only use what you have the right to use.

## Licence
No licence: nobody may copy, recreate, change, use, share or sell this project without written permission from SamSec Studio. The full text is in [LICENSE](LICENSE). The sounds and fonts below and the [models](tools/models/README.md) keep their own licences.

## Sound licences
The sounds in this repository are free for commercial use, no credit needed. They are in `assets/audio/`, names in `library.json`.
- Most effects: CC0, https://github.com/levyxdev/sfx
- `sub_drop`, `riser_1s`, `whoosh_fast`, `glitch_hit`, `record_stop`, `sub_bass_impact`, `tension_riser`, `heartbeat_thump`, `camera_flash_snap`: made here by `tools/generate_core_sfx.py`
- `insistent_dread.ogg`: CC0, https://opengameart.org/content/insistent-background-loop
- `tension_distress.mp3`: CC0, https://opengameart.org/content/tension-and-distress
- `dark_pulse.mp3`, `urgent.mp3`: CC0, https://opengameart.org/content/dark-sci-fi-audio-pack

## Fonts
Montserrat Black and Archivo Black (SIL Open Font License), Noto Color Emoji (SIL Open Font License). Licences are in `assets/fonts/`.
