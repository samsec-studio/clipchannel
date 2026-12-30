# Run the channel by itself

There are two free ways. Read "Before you start" first, it can save your accounts.

## Before you start
1. **GitHub's rules.** Free GitHub machines may only be used for building, testing and publishing the software project in the repository ([GitHub's terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features)). A daily video maker may break that rule, and GitHub can switch off Actions or the repository. The safe free way is **your own PC**: see the last part.
2. **YouTube keeps uploads from new apps private.** Videos uploaded by a new Google project stay private until YouTube has checked the project ([YouTube's page](https://developers.google.com/youtube/v3/docs/videos/insert), form: [audit request](https://support.google.com/youtube/contact/yt_api_form)). Until then, make the videos here and post them by hand.
3. **Speed's videos belong to him.** Clips can be claimed or taken down, and three copyright strikes close a channel. Automatic posting means nobody looks first. Watch the first weeks yourself.

## Part 1: Google login (once, on your PC)
1. Open https://console.cloud.google.com, make a project, and switch on **YouTube Data API v3**.
2. **OAuth consent screen**: External. Add your own Google address. Then press **Publish app** so it says "In production". If it stays in "Testing", the login stops working after 7 days.
3. **Credentials > Create credentials > OAuth client ID > Desktop app**. Download the file and save it as `credentials/client_secrets.json`.
4. Run `.venv\Scripts\python youtube_scheduler.py login`. Your browser opens; choose the clip channel's account. Google may warn that the app is not verified: it is your own app.
5. Run `.venv\Scripts\python youtube_scheduler.py check`. It should say "The YouTube login works."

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

A cookies file is as good as the password, and a site can ban an account that a program uses, so use spare accounts. Sites often refuse GitHub's computers even with a login.

3. **Actions > Daily Shorts > Run workflow** with Upload **off** tests that a video can be made.
4. When you are happy, switch the timer on (below). To stop it: Actions > Daily Shorts > ... > Disable workflow.

**The timer is off** while the editor is being trained: nothing runs or posts until you press Run workflow, or remove the # marks under `schedule:` in `.github/workflows/daily_shorts.yml`. The finished video is not kept on GitHub, so test the look on your PC. The list of used moments is kept in the Actions cache.

A run makes one video. Expect roughly 10 to 20 minutes, not 3: downloading and drawing 60 fps video takes time. A private repository has 2,000 free minutes a month, so `"fps": 30` in `config/auto.json` helps to stay under it.

## The free way without GitHub: your own PC
Right-click `tools/schedule_on_this_pc.ps1` > Run with PowerShell. It adds three daily tasks (09:00, 14:00, 18:00) that only run when the PC is on and plugged in. No cookies needed. To stop them: `tools\schedule_on_this_pc.ps1 -Remove`.

## Things you can change
- Posting times, page name, how far back to look: `config/auto.json`
- Accounts and searches: `config/sources.json`
- Comments, offers and the badge text: `config/promo_comments.json`
- Words that must never appear: `config/blocked_words.txt`

## Part 3: the tournament and the trend sniper
The same workflow also builds one `kdrama_velocity` edit for `channel_lumacue` and one for `channel_nearr` and sends them to Telegram only (needs `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`; a red job means no clean scene passed that day).

The daily workflow renders six moments for `channel_doomroast` (streamers) and `channel_lumacue` (football), keeps the best two of each, and makes up to two `channel_nearr` couples memes from Reddit posts, sent to Telegram only with the creator's name and link (ask them before posting).

| Name | What to paste |
|---|---|
| `ARTIFACT_KEY` | needed: any long random text. It locks the videos while they pass between jobs |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | optional: from @BotFather; winners and alerts are sent to this chat |
| `YT_TOKEN_DOOMROAST`, `YT_TOKEN_LUMACUE` | only for uploading: each channel's `token.json` |

Without Telegram or an upload, the finished videos are thrown away with the machine.
The **Trend Sniper** runs hourly but does nothing until you add the repository variable `TREND_SNIPER` = `on` (Settings > Secrets and variables > Actions > Variables).
GitHub's terms do not allow using Actions for work that is not about the repository's software, and a video farm can get an account suspended. YouTube and Reddit also often refuse GitHub's computers.

## Approve from your phone (couples clips)
Each couples clip made in the cloud arrives in Telegram with an **Approve & Auto-Post** button. Ask the creator first, then tap it. Within about 15 minutes (GitHub is often later) the clip is scheduled on the @nearr.couples YouTube channel. TikTok and Instagram are posted by hand.

Needed: the secrets `ARTIFACT_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `YT_CLIENT_SECRETS`, `YT_TOKEN_NEARR`, and the repository **variable** `UPLOAD` = `true`. Without `UPLOAD`, a tap only tells you it is switched off.

