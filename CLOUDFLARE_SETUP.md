# Cloudflare setup: the vault and the publisher

How it fits together:

1. **Your PC** (`fetch_vault.py`) finds and downloads footage, where YouTube answers, and stores small packages in the **R2 vault**.
2. **GitHub**, once a day, draws the packages and sends each clip to your **Telegram** with an "Approve for Instagram" button.
3. **You tap** the ones you like. No tap, no post.
4. **Cloudflare** posts the approved clips, one per slot: on TikTok at the times in `wrangler.toml` (West Africa Time), on Instagram two hours later; YouTube follows four hours after TikTok. It looks every 5 minutes, so a clip is live about 5 minutes after its slot.

Each account starts with **2 a day** (12:30 and 19:30). From 5 January 2027 on it is **7 a day** for Doomroast and **5 a day** for Lumacue and NEARR, by itself.

Posting is **off** until you switch it on in Part 5. The daily batch already runs: it only sends clips to Telegram.

## Before you start
- **Cost.** R2 is free up to 10 GB, 1 million writes and 10 million reads a month ([prices](https://developers.cloudflare.com/r2/pricing/)). Switching it on goes through a checkout page, which may ask for a card, and use above the free amount is billed. The program stops adding files at 200 GB (`ROOM` in `tools/r2.py`), about 3 dollars a month when it is full. Delete nothing by hand: unused packages and clips go after 14 days, unused footage after 90.
- **Workers** are free for this ([limits](https://developers.cloudflare.com/workers/platform/limits/)).
- **GitHub's terms** allow free machines only for work on the repository's own software. A daily video maker may break that, and GitHub can switch it off. If that happens, everything can be drawn on your PC.
- **Rights.** The films, matches, streams and songs belong to other people. A post can be muted, blocked or struck, and several strikes can close an account.

## Part 1: the vault (about 5 minutes)
- [ ] Make a free account at https://dash.cloudflare.com
- [ ] **R2 Object Storage** in the menu > finish the checkout.
- [ ] **Create bucket**, name `clipchannel-vault`, location Automatic, class **Standard**. Leave public access **off**.
- [ ] R2 > **Overview** > **Manage** next to "API Tokens" > create an **Account API token**: permission **Object Read & Write**, only the bucket `clipchannel-vault`. Copy the two keys now; they are shown once.
- [ ] Open `.env` on your PC and add (the page that shows the keys also shows the address):

      R2_ENDPOINT_URL=https://YOUR-ACCOUNT-ID.r2.cloudflarestorage.com
      R2_ACCESS_KEY_ID=...
      R2_SECRET_ACCESS_KEY=...
      R2_BUCKET_NAME=clipchannel-vault

- [ ] Test it: `.venv\Scripts\python tools\r2.py check` should end with "The vault works."

## Part 2: GitHub
- [ ] Repository > **Settings > Secrets and variables > Actions > New repository secret**: add the first three names with the same values (`R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`).

## Part 3: Instagram
- [ ] Do Part 4 of `GITHUB_CLOUD_SETUP.md` (three professional accounts, each linked to a Facebook Page). For the weekly brain, also tick the permission `instagram_manage_insights`, and for the question that is posted as the first comment `instagram_manage_comments`.
- [ ] You now have `credentials\instagram.json`. Never send it to anyone.

## Part 4: the publisher
Open a terminal in the project folder:

- [ ] `cd cloudflare\drip-publisher`
- [ ] `npx wrangler login` (it downloads Cloudflare's own tool the first time; say yes, then allow it in the browser)
- [ ] `npx wrangler deploy` and copy the address it prints, like `https://clip-drip.YOURNAME.workers.dev`
- [ ] Give it that address once: `npx wrangler deploy --var PUBLIC_URL:https://clip-drip.YOURNAME.workers.dev` (it is kept at every later deploy and never stands in the public repository)
- [ ] Add the secrets. Each command asks for the value; it is not shown:
  - `npx wrangler secret put LINK_KEY` (any long random text)
  - `IG_ACCOUNTS_JSON`: run `.venv\Scripts\python tools\sync_instagram.py` in the project folder; it sends `credentials\instagram.json` to GitHub and here
  - `npx wrangler secret put TELEGRAM_BOT_TOKEN` and `npx wrangler secret put TELEGRAM_CHAT_ID` (so it can tell you what it posted)
- [ ] `npx wrangler deploy` again

## Part 5: a test, then the switches
- [ ] `.venv\Scripts\python fetch_vault.py` shows what each account needs. With `--yes --only lumacue` it fills one. What each account is made of (its pillars) is in `config/vault_sources.json`: change the searches there, or add `"off": true` to a pillar.
- [ ] Teach it your taste: send `/learn doomroast` (or `lumacue`, `nearr`) to your Telegram bot, then forward 10/10 videos (up to 20 MB) or links. The bot reads its messages about every 15 minutes, and it needs the three R2 secrets on GitHub. On the PC: put videos in `references/<account>/` and run `.venv\Scripts\python tools\reference_learner.py`.
- [ ] GitHub > **Actions > Daily Shorts > Run workflow** (keep `auto`). The clips come to Telegram.
- [ ] Tap **Approve for Instagram** under one clip. Within about 15 minutes (GitHub is often later) the message says it is in the queue.
- [ ] In `wrangler.toml` set `PREVIEW_ONLY = "false"` and `PUBLISH = "on"`, then `npx wrangler deploy`. The clip goes out in the next slot. **This post is public.**
- [ ] Check it on Instagram from another account: the cover, the sound and the caption.
- GitHub draws one batch every morning from 06:00 WAT. To pause it, add the repository **variable** `DAILY_BATCH` = `off` (Settings > Secrets and variables > Actions > Variables).
- [ ] After a few weeks: the variable `ANALYTICS_BRAIN` = `on`. Every Monday you get advice about what works. It changes nothing by itself.

## Every day
1. The daily Windows task is switched off (31 December 2026): GitHub fetches from Telegram every day by itself. For YouTube footage run `.venv\Scripts\python fetch_vault.py --yes` by hand when you want it. To have it every day again: `powershell -ExecutionPolicy Bypass -File tools\fetch_task.ps1` (with `-Remove` to take it away). 45 seconds after you log in or unlock the PC it fetches the day's footage, unseen, once a day. What it did: `logs\fetch_vault.log`.
   By hand: `.venv\Scripts\python fetch_vault.py --yes` (`--days 3` for three days, `--force` to fetch again on the same day).
2. In Telegram: tap the clips you like.

`.venv\Scripts\python tools\vault.py status` shows what is waiting, approved and posted.

## To stop
- **Posting:** `PUBLISH = "off"` and `npx wrangler deploy`. Or in the Cloudflare dashboard: Workers > clip-drip > Settings > Triggers > remove the cron.
- **Drawing:** set the variable `DAILY_BATCH` to `off`.

## Good to know
- If the publisher is not sure whether a clip went out, it does not try again. It tells you to look at the account.
- **Approve & Schedule All** is a second way: one card after each run for every clip that waits (vault clips, Reddit couples memes, tournament winners, football and K-drama edits). Vault clips go into the queues of Instagram and TikTok. The others go on YouTube at set times and into the same two queues. Each clip uses only its own account's logins: with no login for that account it is not posted there. Tap Skip under a clip to leave it out: a clip you ignore counts as waiting. It needs the variable `UPLOAD` = `true`.
- TikTok goes through Zernio, in the same slots as Instagram, behind the same two locks (`PREVIEW_ONLY` and `PUBLISH`). For new keys: put `ZERNIO_API_KEY` (Doomroast and Lumacue) and `ZERNIO_API_KEY_NEARR` in `.env`, run `.venv\Scripts\python tools\sync_zernio.py`, then `... sync_zernio.py --empty` to take them out of `.env` again. It tests the three accounts and posts nothing.
- LimeSocial is the old way for TikTok and sleeps. Only the repository variable `TIKTOK_FALLBACK` = `limesocial` wakes it, and then instead of Zernio. On 2026-12-31 the security certificate of its API was still expired.
- The variable `KEEP` (1 to 5) overrides the number of clips a day.

## Replies to viewers and bio comments
- The Worker answers up to five comments, 15 to 45 minutes after each post, once `PREVIEW_ONLY` is `false`. For that it needs the AI key and the three YouTube logins: `.venv\Scripts\python tools\engagement_bot.py --sync` brings them there. `REPLIES = "off"` in `wrangler.toml` and `npx wrangler deploy` switch only the replies off.
- A video over 10,000 views gets one comment that points to the bio. The words are in `config/engagement.json`; an empty line switches a brand off. Put what the line promises into the bio first.
- Once an account has 14 posts with numbers, its clips go to its strongest slots first.

## The dashboard in Telegram (ClipChannel Studio)
1. In `cloudflare/drip-publisher`: `npx wrangler secret put TELEGRAM_BOT_TOKEN` and `npx wrangler secret put TELEGRAM_CHAT_ID` (the same two as in `.env`), then `npx wrangler deploy`.
2. The address is the Worker's own address with `/studio` at the end. Put it into the repository secret `STUDIO_URL`: then the bot answers `/studio` with a button.
3. For a button that is always there: @BotFather, `/mybots`, your bot, Bot Settings, Menu Button, and paste the address.
Only the Telegram account of `TELEGRAM_CHAT_ID` sees numbers. Everybody else who finds the address sees an empty page.
