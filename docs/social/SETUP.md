# Setting up the content agent (one time, ~30 minutes)

The agent itself is done: `src/content_run.py`, run by `.github/workflows/content.yml` after the daily data job.
What it needs from you is accounts and keys. You type every password yourself; keys go straight into GitHub secrets.

Do the parts in this order. Each one works on its own: whatever isn't set up yet is skipped, never an error.

## 1. Telegram: how TikTok posts reach your phone (5 min)

TikTok only lets audited apps post publicly, so each TikTok slideshow is sent to you on Telegram; you post it with a few taps (and pick a trending sound, which the API couldn't do anyway).

1. Install Telegram on your phone and sign up with your phone number.
2. Open BotFather: on your phone, tap **https://t.me/BotFather** (it opens Telegram), or search Telegram for `BotFather` and pick the one with the **blue check mark** (there are fakes). Tap **Start**.
3. Send `/newbot`. When asked, send a name (`FPL Engine Posts`), then a username that ends in `bot` (e.g. `fpl_engine_posts_bot`; try another if it's taken). BotFather replies with a **token** (`123456:ABC...`). Keep it secret: anyone with it controls the bot.
4. Tap the link to your new bot in that reply, press **Start**, and send it any message ("hi").
5. On the laptop, in the project folder, run the script below and paste the token when asked (hidden as you type). It finds your chat ID, saves both GitHub secrets and sends you a test message:

```bash
source .venv/bin/activate && python src/content_setup_telegram.py
```

If Telegram pings you with "FPL Engine is connected", you're done.

## 2. TikTok account (5 min)

1. Make a new TikTok account: `@fpl_engine` (`@fplengine` is taken).
2. Bio: `An AI plays FPL in public 🤖 Free transfer plan for your team: fplengine.streamlit.app`. A clickable bio link needs 1,000 followers on a personal account, so the address is written out until then.
3. Nothing else: no developer app needed while posts go through your phone.

**Posting one** (when Telegram pings you): save the photos → TikTok **+** → **Photos** → select them in order → pick a sound (the note above the caption lists this week's picks, from `data/content/sounds.json`) → paste the caption from the next Telegram message → in **More options**, turn on the AI-generated label if TikTok asks → **Post**.

## 3. Instagram (15–20 min, the fiddly one)

1. **Account.** Make a new Instagram account, `@fpl_engine` (not your personal one; a Gmail `+fplengine` address keeps it separate). Settings → *Account type and tools* → *Switch to professional account* → **Creator**. Put `fplengine.streamlit.app` in the bio's link field (Instagram allows it at any follower count).
2. **Facebook Page.** Instagram's posting API only works through a Facebook Page. Create one at facebook.com/pages/create (name: FPL Engine), then link it: in Instagram, *Settings → Accounts Center → Accounts → Add accounts*, or on the Page, *Settings → Linked accounts → Instagram*.
3. **Meta developer app.** At developers.facebook.com: *My Apps → Create app*, use case **Other**, type **Business**, name it `FPL Engine Poster`. In the app, add the **Instagram** product and choose *API setup with Facebook login*. Copy the **App ID** and **App secret** (*App settings → Basic*). The app can stay in development mode: you're its admin, and it only posts to your own account.
4. **Short token.** Open the Graph API Explorer (developers.facebook.com/tools/explorer), pick your app, and add these permissions: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`. Click **Generate Access Token**, log in, and tick your Page and Instagram account. Copy the token.
5. **Store it.** In the project folder run the script below and paste the three values when asked (they're hidden as you type). It swaps the token for one that never expires and saves it as a GitHub secret without printing it:

```bash
source .venv/bin/activate && python src/content_setup_instagram.py
```

It ends by printing your Instagram username. If that's right, Instagram is done.

## 4. Optional: Claude writes the cover lines (2 min)

Without this, a template writes them ("Don't buy these 3 for GW15"). With it, Claude writes punchier ones. Every number and name it writes is checked against the data; anything off falls back to the template. Cost: about a cent per post.

Create a key at console.anthropic.com (*API keys*), then:

```bash
gh secret set ANTHROPIC_API_KEY
```

## 5. Try it

On GitHub: **Actions → content → Run workflow**. Set slot to `captain` and tick **dry run** to see the slides without posting (they're attached to the run as *slides*). Untick dry run to post for real: Instagram posts on its own, and Telegram pings you with the TikTok version.

After that it runs by itself every day after the data job.

## What it posts, and when

| Days before the deadline | Post |
|---|---|
| ~4 (once last GW is finished) | Results: the AI's score vs the FPL average (+ creators, once their team IDs are in `data/content/config.json`) |
| ~3 | Avoid these popular players |
| ~2 | Transfer targets |
| ~1 | Best captain |
| as soon as it decides | The AI's team: its transfers and captain |

Posts that name a creator wait for approval until 2026-12-24: GitHub opens an issue showing the post, and you comment `post` on it (the GitHub phone app works) to publish it. Close the issue to drop it.
