# Running the engine without help

Your PC can be off. GitHub makes the clips, Cloudflare posts them. **Nothing is posted until somebody taps Approve.**

## Every day (about 5 minutes)
1. From about 10:00 (Nigeria time) the clips arrive in Telegram.
2. Tap **Approve** or **Reject** under each one. A waiting clip is removed after 14 days.
3. Posting then happens by itself, in the next free time.

## Feed it
- Paste up to 10 YouTube, Twitch or Reddit links to the bot (Doomroast). Write `trend` in front to jump the queue.
- Scene packs or films: Studio, then **Add** (Mega, Drive, MediaFire, Dropbox, Pixeldrain).
- Doomroast has little stored footage, so links help it most.

## A helper
Studio, then **Helpers**. Type their @username, then they press **Start** in the bot.

## If something goes wrong
| What you see | What to do |
|---|---|
| "A login has stopped working" | Renew the one it names. YouTube: `GITHUB_CLOUD_SETUP.md`. TikTok: reconnect it in Zernio. Instagram: `CLOUDFLARE_SETUP.md`. |
| No clips by noon | github.com, your repository, **Actions**, **Daily Shorts**, **Run workflow** (once). |
| "Not this time" after a link | Nothing. It tries again at the next harvest. |
| Red run on GitHub | One is fine. The same one three days in a row needs fixing. |
| The AI answers are used up | Nothing. They come back at 09:00. |

## What happens by itself when something fails
| Failure | What happens |
|---|---|
| Free AI used up for the day | No new clips until 09:00 next morning. Your links and stored footage are kept. |
| GitHub's timer is late | Cloudflare starts the daily batch at 10:30. |
| GitHub is down | No new clips. Approved ones still post, because Cloudflare does that. |
| No approved clip at a posting time | That time is skipped. The next approved clip takes the next time. |
| A posting time is missed | Posted within 60 minutes, otherwise at the next time. Never a burst of old ones. |
| YouTube's daily upload limit | The clip waits and goes the next day. |
| YouTube's free tunnel is down | No YouTube footage. Telegram, Mega, Drive and Reddit carry on. |
| Telegram login expires | You get a message. Mega and Drive links still work. |

## Check once
Google Cloud, **OAuth consent screen**: it must say **In production**. In "Testing", YouTube uploads stop after 7 days.

## To pause
- **No new clips:** GitHub, Actions, Daily Shorts, the "..." menu, **Disable workflow**.
- **No posting:** just don't tap Approve. Reject takes an approved clip out of the queue.

## Do not
Share the `.env` file or anything in `credentials`, or paste a key into a chat.
