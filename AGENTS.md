# Instructions for an AI coding agent

You are helping a person set up this repository and analyse the video ads of a mobile game from the Meta Ad Library. Read this file to the end before running anything. The detailed guide is [docs/install.md](docs/install.md); this file tells you what to ask and in what order to work.

## 1. Ask before doing anything

Do not guess these. Ask the person, in one message, and wait for the answers:

1. **Which game do you want to analyse?** Ask for the name and, if they have them, the App Store and Google Play links. One game at a time.
2. **Which platform: iOS, Android or both?** They are analysed separately, and each one is a full run.
3. **From what date?** Ads shown on or after this date are collected (`date_min`). A shorter period means fewer videos and a faster first run. Suggest the last 2–3 months if they have no preference.
4. **Do you already have a Meta Ad Library API token?** If not, walk them through [docs/meta-token.md](docs/meta-token.md). It needs identity confirmation at Meta, which can take a day or more, so raise it first.
5. **Where should it run: this computer or a server?** A Mac with Apple Silicon is fast. A server without a GPU needs about 1.5 minutes per video.
6. **One-off teardown or daily updates?** Daily updates need the machine to be on every day (see "Daily run" in the install guide).

If the person named the game in their first message, do not ask for it again; ask only for what is missing.

## 2. Find the game's identifiers

A game block in `projects.toml` needs these values. Find them yourself where you can, then show them to the person and get a yes before writing the block:

- `ios_id`: the number in `apps.apple.com/app/id<number>`.
- `android_package`: the `id=` value in the Google Play link.
- `page_id`: the game's official Facebook page ID, shown as "Page ID" in the Ad Library (`facebook.com/ads/library`, search by the game's name, open the advertiser).
- `names`: how the game is called in ad copy, lower case.
- `payers`: the publisher that pays for the ads, as a regular expression.
- `brand`: the words of the logo in capitals; they are removed before on-screen language detection.

An advertiser here is the app (the store link), not the page: one game often has many pages (fan pages, local pages, agencies). `discover.py` searches by the game's name to find them.

Use a short lower-case key for the block, for example `[apps.mygame]`. Copy the layout from the existing blocks. Then check: `.venv/bin/python run.py --list`.

## 3. Set up

Follow "Local setup" (or "VPS setup") in [docs/install.md](docs/install.md): virtual environment, dependencies, Chromium for Playwright, ffmpeg, the SSCD model file, `.env`.

Always run scripts with `.venv/bin/python`.

## 4. The token is a secret

- The token lives only in `.env` as `META_ACCESS_TOKEN`. The person pastes it there themselves. Do not ask them to paste it into the chat.
- Never print the token, never put it into a command line, a log, a commit or a report. To check it, test only that the value is not empty.
- Do not overwrite an existing `.env`.
- Meta puts the token into `ad_snapshot_url`; `db.py` strips it before saving. After any change to the collection code, check that the database and the reports do not contain the substring `access_token`.

## 5. Estimate first, then run

Before a long step, tell the person how many videos there are and how long it will take, and start only after they agree.

1. Show the plan: `.venv/bin/python run.py --app <key> --platform <ios|android> --dry-run`.
2. Run the cheap steps first: `--steps collect,attribute`. Report how many ads were found and how many belong to the game on this platform.
3. Estimate the rest. Disk: about 5 MB per video. Time: a few minutes per hundred videos on an Apple Silicon Mac, about 1.5 minutes per video on a CPU-only server.
4. After a yes, continue: `--from download`.

Steps, in order: `collect → attribute → download → manifest → frames → embed → bodies → lang → hooks → board`. If a step fails, fix the cause and continue with `--from <step>`; finished work is not redone.

## 6. Show the result

Start a local server and give the person the address:

```bash
.venv/bin/python -m http.server 8765 --bind 127.0.0.1 --directory data
```

`http://127.0.0.1:8765/reports/board_<key>_<platform>.html`

The dashboard has a language switch (English, Russian, Spanish). Explain the two terms the reports are built on: a **body** is the gameplay part shared by several videos, a **hook** is the opening attached in front of it.

## 7. What the data cannot tell

Say this when you present numbers:

- Reach exists only for the EU and the UK. For the US and other countries the Ad Library tells only whether an ad was shown there.
- There is no spend, no installs and no performance data. "Pace" is reach per day in rotation, a proxy.
- Ads that stopped before `date_min` are not in the sample.
- The "What's growing" curves are modeled until about a week of daily snapshots has accumulated; the tab says so.

## 8. Rules

- Heavy files (videos, frames, embeddings, databases, models) stay in `data/` and `models/`, which are not tracked by git. Do not commit them.
- Do not push, publish reports to a server or share them outside this computer unless the person asks. The reports contain frames of other companies' ads; if they are put online, protect them with a password and block indexing.
- Respect the terms of the Meta Ad Library and of the models (see "Terms and license" in the README).
- Do not change the analysis code to make a run pass. If a step fails for a reason you cannot fix by setup, show the error to the person.
