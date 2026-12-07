# Setup and running

The pipeline breaks down a game's video ads from the Meta Ad Library. It finds the shared "bodies" of videos and the hooks attached to them, plus language, launch dates and reach. The output is a set of HTML reports in `data/reports/`.

There are two ways to run it:

- **locally**, on your own computer: good for a one-off teardown;
- **on a VPS**: good for daily collection, so the data does not fill up your laptop.

No GPU is required. On an Apple Silicon Mac the models run on the built-in GPU; on other machines they run on the CPU. NVIDIA GPUs are not used by the code yet.

> **A VPS without a GPU is slow.** Expect about 1.5 minutes per new video. The first full run of a game with a thousand videos takes about a day. After that only new videos are processed, so daily runs are short.

## Requirements

| | Minimum |
|---|---|
| Python | 3.11 or newer |
| ffmpeg | on `PATH` |
| RAM | 8 GB (processing uses up to 1.5 GB) |
| Disk | about 5 MB per video with the video file, about 1 MB without it; models take 0.6 GB |
| Meta token | for the `collect` step, see [meta-token.md](meta-token.md) |

For scale: 1,054 Whiteout Survival iOS videos take 4.5 GB of video, 1 GB of frames and 0.2 GB of embeddings.

## Speed

| Machine | Time |
|---|---|
| Apple Silicon Mac | embeddings for 461 videos: about 7 minutes per model (there are two models) |
| VPS, 4 cores, 8 GB, no GPU | about 1.5 minutes per new video, all steps together |

On a CPU most of the time goes to language detection (on-screen text), about 55 s per video.

## Local setup

### 1. Code and dependencies

```bash
git clone https://github.com/Ibeliveicanfly232/meta-ads-creative-map.git
```

```bash
cd meta-ads-creative-map
```

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/playwright install chromium
```

Chromium is needed for the `download` step: videos come from the public Ad Library.

### 2. ffmpeg

macOS:

```bash
brew install ffmpeg
```

Ubuntu or Debian:

```bash
sudo apt install -y ffmpeg
```

### 3. Models

The SSCD weights (94 MB) are downloaded by hand:

```bash
mkdir -p models
```

```bash
curl -L -o models/sscd_disc_mixup.torchscript.pt https://dl.fbaipublicfiles.com/sscd-copy-detection/sscd_disc_mixup.torchscript.pt
```

The other models (DINOv3, Whisper, text recognition) download themselves on first run.

The models have their own licenses. Check the terms of [SSCD](https://github.com/facebookresearch/sscd-copy-detection) and [DINOv3](https://github.com/facebookresearch/dinov3) before commercial use.

### 4. Token

```bash
cp .env.example .env
```

Put the value into `META_ACCESS_TOKEN=` in `.env`. How to get a token: [meta-token.md](meta-token.md). The `.env` file is not tracked by git.

### 5. Your game

Games are described in `projects.toml`, one block per game:

```toml
[apps.mygame]
name = "My Game"
page_id = "1234567890"              # the game's page ID from the Ad Library
ios_id = "1234567890"               # apps.apple.com/app/id<number>
android_package = "com.studio.mygame"
names = ["my game"]                 # how the game is named in ad copy
payers = 'studio name'              # who pays for the ads, a regular expression
brand = ["MY", "GAME"]              # logo words, removed before on-screen language detection
date_min = "2026-09-01"             # take ads shown on or after this date
platforms = ["ios", "android"]
```

Default countries and period are set in the `[defaults]` block. The Ad Library reports reach only for EU countries and the UK.

Check that the game is listed:

```bash
.venv/bin/python run.py --list
```

### 6. Run

First look at the commands that will be executed:

```bash
.venv/bin/python run.py --app mygame --platform ios --dry-run
```

Then run the whole pipeline:

```bash
.venv/bin/python run.py --app mygame --platform ios
```

The steps run in order: `collect → attribute → download → manifest → frames → embed → bodies → lang → hooks → board`. iOS and Android are processed separately.

If a step fails, the rest do not start. To continue from a given step:

```bash
.venv/bin/python run.py --app mygame --platform ios --from lang
```

A repeated run only processes what is new: downloaded videos, existing frames and detected languages are skipped.

### 7. Reports

```bash
.venv/bin/python -m http.server 8765 --bind 127.0.0.1 --directory data
```

Open `http://127.0.0.1:8765/reports/board_mygame_ios.html` in a browser.

Report files:

- `board_<game>_<platform>.html`: the dashboard with overview, creative map and scale;
- `hooks_<game>_<platform>.html`: hook groups and bodies;
- `bodies_<game>_<platform>.md`: a text summary of bodies.

Open reports through the server, not by double-clicking the file: frames are loaded by relative paths from `data/frames/`.

The dashboard interface is in English, with a switch to Russian and Spanish; the scripts' console output is still in Russian.

## VPS setup

Any Ubuntu or Debian server with 4 cores and 8 GB of RAM will do.

### 1. System

```bash
sudo apt update && sudo apt install -y python3-venv ffmpeg git
```

### 2. Code and dependencies

```bash
git clone https://github.com/Ibeliveicanfly232/meta-ads-creative-map.git /opt/creative-intel
```

```bash
cd /opt/creative-intel && python3 -m venv .venv
```

Install the CPU build of PyTorch first, otherwise pip downloads a CUDA build that is several gigabytes larger:

```bash
.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/playwright install --with-deps chromium
```

Models, token and `projects.toml` are set up as in the local setup, steps 3–5.

### 3. Run without keeping videos

On a server you can delete video files after processing. Frames and analytics stay, and reports are rebuilt without the videos:

```bash
.venv/bin/python run.py --app mygame --platform ios --drop-videos
```

**The first run is long**: about 1.5 minutes per video, so roughly a day for a thousand videos. Start it in `tmux` or with `nohup` so that it does not stop when the SSH session closes. If you need the result today, do the first run on a Mac and copy the `data/` folder to the server.

### 4. Daily run

`daily_update.py` updates every project that already has a dashboard: it runs the steps of `run.py` one by one, so a failure is pinned to a step, and writes the day's status to `data/reports/update_status.js`. The dashboards show that status in small print under the header ("daily update 8 Dec 09:23: ok · +212 ads · +14 videos · 23 min"), and the full output goes to `data/logs/daily_<date>.log`.

```bash
.venv/bin/python daily_update.py --dry-run
```

```bash
.venv/bin/python daily_update.py --only mygame_ios --no-publish
```

```bash
.venv/bin/python daily_update.py --status
```

An example line for `crontab -e`, running every day at 09:00:

```cron
0 9 * * * cd /opt/creative-intel && .venv/bin/python daily_update.py >> data/logs/cron.log 2>&1
```

On macOS use a launchd agent with `StartCalendarInterval` instead of cron; a job missed while the computer slept runs when it wakes up.

If the pipeline runs on your own computer and the reports are served from a server, copy `deploy/site.env.example` to `deploy/site.env` and fill it in: after each update `deploy/publish_from_mac.sh` sends the reports and only the frames they reference, never the videos.

A Meta token lives for about 60 days. When it expires, the `collect` step fails, the status line says so and the other projects are skipped; extend the token, see [meta-token.md](meta-token.md).

### 5. Access to reports

Reports are static files. A web server (Caddy, nginx) has to serve two folders, keeping their structure:

- `data/reports/`: the HTML reports;
- `data/frames/`: the frames that reports reference as `../frames/...`.

The `deploy/publish_site.sh` script copies reports and frames to a separate folder for the web server. Paths are set with the `SRC` and `DST` variables:

```bash
SRC=/opt/creative-intel/data DST=/var/www/intel deploy/publish_site.sh
```

Protect the section with a password and block indexing: the reports contain frames of other companies' ads. Do not serve the `data/media/` folder with the videos.

## Troubleshooting

- **`collect` returns an access error**: the token has expired or identity is not confirmed, see [meta-token.md](meta-token.md).
- **`download` finds few videos**: the Ad Library serves its feed slowly; a repeated run fetches what is missing.
- **`frames` or `lang` fails on ffmpeg**: ffmpeg is not on `PATH`. Check with `ffmpeg -version`.
- **`embed` fails on SSCD**: the file `models/sscd_disc_mixup.torchscript.pt` is missing, see step 3.
- **A warning about the HF Hub without a token**: not an error, models download without one.
- **A report opens without images**: it was opened as a file instead of through the server, or the web server does not serve `data/frames/`.
