# meta-ads-creative-map

A teardown tool for mobile game video ads from the Meta Ad Library: what a competitor actually produces.

The pipeline downloads a game's videos, splits each one into a hook (the opening) and a body (the main part), and finds frame-level repeats. The result shows:

- how many unique bodies and hooks the game has;
- which videos are a new body, a new hook on an old body, a localization or a relaunch;
- how much new material ships each week;
- which bodies live longest and collect the most reach.

Overview: what ran in a chosen period. Example: Whiteout Survival on Android, Meta, November 2026. 961 video ads used 451 distinct video files. 314 of them are old videos: launched before the period, re-uploaded or translated. The other 137 carry new content: a new body, a new hook on an old body, or an existing hook moved to another body.

![Overview: from ads to video files to old and new content](docs/img/overview.png)

Creative map, example: Whiteout Survival on iOS, ads shown since August 2026. Each lane is a body and each dot is a video: dot size is EU reach, colour is the creative type. Body 1 is expanded: the original video, four new hooks attached to it later, and one hook moved in from another body. The card on the right is one of those new hooks.

![Creative map: bodies as rows, videos as dots on a timeline](docs/img/map.png)

What's growing: videos launched in the last 7, 14 or 30 days, new videos by day with their creative types, and how the largest new videos build reach. The reach curves are modeled until a week of daily snapshots has accumulated, and the tab says so:

![What's growing tab: new videos by day and reach build-up](docs/img/grow.png)

Several games or platforms side by side: new videos per period by type, launches per week, reach of new videos:

![Project comparison](docs/img/cmp.png)

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
cp .env.example .env   # put your META_ACCESS_TOKEN here
.venv/bin/python run.py --app wos --platform ios --dry-run
```

The full guide, including models, adding your own game and VPS setup: [docs/install.md](docs/install.md).

### With an AI coding agent

If you use Claude Code, Codex or a similar agent, clone the repository, open it in the agent and paste this:

```text
Read AGENTS.md in this repository and follow it. Before running anything, ask me which game I want to analyse and the other questions listed there.
```

[AGENTS.md](AGENTS.md) tells the agent what to ask (the game, platform, period, token), how to add the game to `projects.toml`, to estimate time before long steps and never to print the token.

It runs locally or on a VPS without a GPU. On an Apple Silicon Mac the models use the built-in GPU. A VPS without a GPU is slow: about 1.5 minutes per new video, so the first run of a large game takes about a day.

## Documentation

- [docs/install.md](docs/install.md): setup and running, locally and on a VPS.
- [AGENTS.md](AGENTS.md): instructions for an AI coding agent that sets the project up for you.
- [docs/meta-token.md](docs/meta-token.md): how to get an Ad Library API token.
- [research/video-creative-methods.md](research/video-creative-methods.md): how bodies and hooks are found.

## How it works

1. `collector.py`: ads of the game's page through the Ad Library API into DuckDB.
2. `download_media.py`: videos from the public Ad Library, duplicates stored once.
3. `analyze.py`: frames and embeddings from two visual models, [SSCD](https://github.com/facebookresearch/sscd-copy-detection) and [DINOv3](https://github.com/facebookresearch/dinov3).
4. `bodies.py` and `align.py`: frame alignment that finds where the hook ends and the shared body starts.
5. `lang.py`: video language from the voice-over and on-screen text.
6. `hooks_report.py`, `board_report.py`: reports and the dashboard.

`run.py` runs all steps with one command. Games are described in `projects.toml`.

The dashboard interface is in English, with a language switch for Russian and Spanish (texts in `i18n/*.json`, see `i18n.py`; `i18n_check.py` reports missing entries). Console output of the pipeline scripts and most code comments are still in Russian, and so are two side reports (`history_report.py`, `project_report.py`).

## What the data can and cannot tell

- Reach is published by Meta only for the EU and the UK. The dashboard counts it for all of them or by country group (Tier-1 Europe, Tier-2 Europe, rest of Europe); single countries are not selectable on purpose. For the US and other countries only the fact that an ad was shown there is known.
- The Ad Library API returns only ads that were shown in the EU or the UK at least once.
- There is no spend, installs or performance data. "Works better" here is a proxy: number of ads, days in rotation, EU reach.
- A video's first-shown date is the earliest ad start date with that file, not the day the creative was made.

## Data

Videos, frames, embeddings, the database and models stay local in `data/` and `models/` and are not tracked by git. The repository holds only scripts and documentation. The token is stored only in `.env`.

## Terms and license

The code is under the [MIT license](LICENSE). The models it downloads have their own licenses, and the ads belong to their advertisers: read Meta's terms for the Ad Library before publishing anything built on this data. Do not publish downloaded videos.
