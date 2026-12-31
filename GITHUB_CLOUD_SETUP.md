# Run the channel by itself

There are two free ways. Read "Before you start" first, it can save your accounts.

## Before you start
1. **GitHub's rules.** Free GitHub machines may only be used for building, testing and publishing the software project in the repository ([GitHub's terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features)). A daily video maker may break that rule, and GitHub can switch off Actions or the repository. The safe free way is **your own PC**: see the last part.
2. **Check the first upload of each channel.** Since 2 November 2026 YouTube no longer locks uploads from unchecked apps to private ([revision history](https://developers.google.com/youtube/v3/revision_history)). One project allows 100 uploads a day.
3. **Speed's videos belong to him.** Clips can be claimed or taken down, and three copyright strikes close a channel. Automatic posting means nobody looks first. Watch the first weeks yourself.

## Part 1: Google login (once, on your PC)
1. Open https://console.cloud.google.com, make a project, and switch on **YouTube Data API v3**.
2. **OAuth consent screen**: External. Add your own Google address. Then press **Publish app** so it says "In production". If it stays in "Testing", the login stops working after 7 days.
3. **Credentials > Create credentials > OAuth client ID > Desktop app**. Download the file and save it as `credentials/client_secrets.json`.
4. Make the three YouTube channels first (youtube.com > your picture > Settings > **Create a new channel**), one each for Doomroast, Lumacue and NEARR.
5. Log in once per channel, picking that channel on Google's page. It prints the channel it connected:

        .venv\Scripts\python youtube_scheduler.py login --channel doomroast
        .venv\Scripts\python youtube_scheduler.py login --channel lumacue
        .venv\Scripts\python youtube_scheduler.py login --channel nearr

   Google may warn that the app is not verified: it is your own app. Each login is saved as `credentials/token_<channel>.json`.
6. Put each file into its GitHub secret: `YT_TOKEN_DOOMROAST`, `YT_TOKEN_LUMACUE`, `YT_TOKEN_NEARR`; and `credentials/client_secrets.json` into `YT_CLIENT_SECRETS`.

## Part 2: cookies (only for GitHub)
YouTube often blocks rented machines with "Sign in to confirm you're not a bot". Cookies from a signed-in browser can help, but not always.
- Use a **spare Google account, never the channel's own**: accounts used this way can be blocked.
- In a private browser window: sign in to YouTube with the spare account, export the cookies of youtube.com with a "cookies.txt" extension, then close that window without signing out.
- They expire. When the runs fail with that message, export them again.

## Part 3: GitHub
1. The repository is **public**: anyone can read the code, the build logs and fork it. Logins go only into GitHub Secrets, never into a file you commit. The first commit is already made. Create an empty repository on GitHub, then in this folder:

        git remote add origin https://github.com/YOURNAME/YOURREPO.git
        git push -u origin main

2. In the repository: **Settings > Secrets and variables > Actions > New repository secret**. Add these (the last two are optional):

| Name | What to paste |
|---|---|
| `YT_CLIENT_SECRETS` | everything inside `credentials/client_secrets.json` |
| `YT_TOKEN_JSON` | everything inside `credentials/token.json` |
| `YT_COOKIES_TXT` | everything inside the spare account's cookies file (youtube.com only; GitHub allows 48 KB) |
| `IG_COOKIES_TXT` | optional: `credentials/ig_cookies.txt`, a spare Instagram account's cookies (instagram.com only) |
| `REDDIT_COOKIES_TXT` | optional: `credentials/reddit_cookies.txt`, a spare Reddit account's cookies (reddit.com only) |
| `REDDIT_APP_JSON` | optional: Reddit's own app login, `{"client_id": "...", "client_secret": "..."}`. Used before Pullpush, which often refuses GitHub's computers |
| `TG_API_ID`, `TG_API_HASH`, `TG_SESSION_STRING` | optional: scene packs from public Telegram channels. The first two are free at my.telegram.org; put them in `.env`, then `python tools\telethon_harvester.py --login` makes the third. It is a full login to that Telegram account, so use a second account. List the channels in `config/vault_sources.json` (`telegram_channels`) |
| `RESIDENTIAL_PROXY_URL` | optional: a proxy for YouTube lookups on GitHub (`http://name:password@host:port`). Downloads never use it. YouTube often ties a video link to the address that asked, so test it with a small plan before paying for one |

A cookies file is as good as the password, and a site can ban an account that a program uses, so use spare accounts. Sites often refuse GitHub's computers even with a login.

3. **Actions > Daily Shorts > Run workflow** with Upload **off** tests that a video can be made.
4. When you are happy, switch the timer on (below). To stop it: Actions > Daily Shorts > ... > Disable workflow.

**The analytics loop** (`analytics_loop.yml`) runs at 04:00 UTC, one hour before the daily batch. It needs nothing new to start and does nothing while no video is posted. Later it needs: for Instagram the permission `instagram_manage_insights` in the login; for YouTube's watch time a new login of each channel (`python youtube_scheduler.py login`, it now also asks for "view YouTube Analytics reports") and the "YouTube Analytics API" switched on in the same Google Cloud project. Without them it works with views, likes and comments. Settings > Actions > General > Workflow permissions must allow "Read and write", so that it can save the new weights.

**The daily batch runs** at 05:00 UTC and only sends clips to Telegram. The repository variable `DAILY_BATCH` = `off` pauses it. The daily batch and the Instagram publisher are explained in `CLOUDFLARE_SETUP.md`. The finished video is not kept on GitHub, so test the look on your PC. The list of used moments is kept in the Actions cache.

A run makes one video. Expect roughly 10 to 20 minutes, not 3: downloading and drawing 1440x2560 video at 60 fps takes time. A private repository has 2,000 free minutes a month; a public one has no such limit.

## Preview mode, and a test run from your phone
Everything goes to Telegram only until you say otherwise. Nothing can reach YouTube, Instagram or TikTok while the repository variable `PREVIEW_ONLY` is missing or anything else than `false`.

**Once:** add these three secrets (Settings > Secrets and variables > Actions > New repository secret). You find the values in `.env` on your PC, behind the `=`:
1. `TG_API_ID`
2. `TG_API_HASH`
3. `TG_SESSION_STRING` (a full login to that Telegram account: never send it to anybody)

**A test run:** GitHub app or website > this repository > **Actions** > **Daily Shorts** > **Run workflow** > the green button. It looks for new scene packs, draws and sends what passes. This takes one to three hours. Telegram is asked at most once in 20 hours, because the account is new; a second run on the same day uses what lies in the vault.

**Under every clip** there are two buttons:
- **Approve**: more like this. In preview nothing is posted.
- **Reject**: the bot then asks why. A rejected video never comes back, and a source or a search with several bad clips is not used any more.

GitHub reads your taps about every 15 minutes, often later.

**To go live later:** set the variable `PREVIEW_ONLY` to `false` (and `UPLOAD` to `true`). For Instagram also change both switches in `cloudflare/drip-publisher/wrangler.toml`.

## The free way without GitHub: your own PC
Right-click `tools/schedule_on_this_pc.ps1` > Run with PowerShell. It adds three daily tasks (09:00, 14:00, 18:00) that only run when the PC is on and plugged in. No cookies needed. To stop them: `tools\schedule_on_this_pc.ps1 -Remove`.

## Things you can change
- Posting times, page name, how far back to look: `config/auto.json`
- Accounts and searches: `config/sources.json`
- Comments, offers and the badge text: `config/promo_comments.json`
- Words that must never appear: `config/blocked_words.txt`

## Part 3: the tournament and the trend sniper
Lumacue gets only its own edits: one `football_aura` and one action `kdrama_velocity` per run. NEARR gets a romance `kdrama_velocity` when the box is ticked. They go to Telegram only (needs `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`), which also gets the reason when nothing passed.

To start a test run without the website: `git tag test-run-1`, then `git push origin test-run-1` (a new number each time). A test run never uploads.

With `youtube_here` ticked, the workflow also renders six moments for `channel_doomroast` (streamers), keeps the best one or two, and makes up to two `channel_nearr` couples memes from Reddit posts, sent to Telegram only with the creator's name and link (ask them before posting).

| Name | What to paste |
|---|---|
| `ARTIFACT_KEY` | needed: any long random text. It locks the videos while they pass between jobs |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | optional: from @BotFather; winners and alerts are sent to this chat |
| `YT_TOKEN_DOOMROAST`, `YT_TOKEN_LUMACUE` | only for uploading: each channel's `token.json` |

Without Telegram or an upload, the finished videos are thrown away with the machine.
The **Trend Sniper** runs hourly but does nothing until you add the repository variable `TREND_SNIPER` = `on` (Settings > Secrets and variables > Actions > Variables).
GitHub's terms do not allow using Actions for work that is not about the repository's software, and a video farm can get an account suspended. YouTube and Reddit also often refuse GitHub's computers.

## Approve from your phone (couples clips)
Each couples clip made in the cloud arrives in Telegram with an **Approve** button. Ask the creator first, then tap it. Within about 15 minutes (GitHub is often later) the clip is scheduled on the @nearr.couples YouTube channel and, if Part 4 is done, posted on its Instagram. TikTok is posted by hand.

Needed: the secrets `ARTIFACT_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `YT_CLIENT_SECRETS`, `YT_TOKEN_NEARR`, and the repository **variable** `UPLOAD` = `true`. Without `UPLOAD`, a tap only tells you it is switched off.

## Part 4: Instagram (once)
Posting uses Meta's official API. Uploading a file straight from the machine needs each Instagram account linked to a Facebook Page.
1. Make a Facebook Page for each of the three accounts, and link it: Instagram app > Settings > Business tools and controls > Connect a Facebook Page.
2. At https://developers.facebook.com make an app of type **Business** and add **Facebook Login for Business**. For your own accounts Standard Access is enough: no App Review.
3. In **Tools > Graph API Explorer** pick your app, add the permissions `instagram_basic`, `instagram_content_publish`, `instagram_manage_comments` (for the first comment), `pages_show_list`, `pages_read_engagement`, `instagram_manage_insights` for the weekly brain (and `business_management` if the Pages sit in a business portfolio), press **Generate Access Token** and tick all three Pages.
4. Run `.venv\Scripts\python instagram_publisher.py connect` and paste the app ID, app secret and that token. It saves `credentials/instagram.json`; the Page logins in it do not run out unless you change your password or remove the app.
5. Bring it to GitHub and to the Cloudflare Worker: `.venv\Scripts\python tools\sync_instagram.py`. Instead of step 4 you can also put `META_APP_ID`, `META_APP_SECRET` and `META_ACCESS_TOKEN` into `.env`: the script then does step 4 itself. `--check` only tests, nothing is sent anywhere.
6. Post one test (`instagram_publisher.py post output\...mp4 --channel doomroast`) and check from another account that people can see it: Meta's pages do not say whether an app still in development mode posts publicly.

A Reel is public the moment it is posted. Each tournament run posts its best clip only.

## Switching hands-free on
1. Run **Daily Shorts** by hand with **Upload** ticked, videos per channel **1**. YouTube gets it as scheduled (see YouTube Studio); the Instagram Reel is public at once.
2. For Instagram every day, follow `CLOUDFLARE_SETUP.md`: 2 posts a day an account in the first week, then 5, each after your tap. The variable `UPLOAD` = `true` lets a tapped couples clip go to YouTube too.

On your tap: everything on Instagram (for Reddit clips ask the creator first). By hand: everything on TikTok, whose rules do not accept a tool for posting to your own accounts ([guidelines](https://developers.tiktok.com/docs/en/content-sharing-guidelines)) and keep unaudited apps' posts private.
