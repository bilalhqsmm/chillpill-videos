# Chill Pill: satisfying neon physics videos

A faceless channel that posts a daily "satisfying" physics video (vertical 1080x1920, 30fps, about 40-55s, with generated impact sounds).

## Accounts
All of these are in the Metricool brand **"Chill Pill"**.
- Instagram: @chill8pill
- TikTok: @chill0pill
- YouTube: @ChillPill008

## Repo layout
- `code/satisfy.py`: the video generator (Python + numpy + pygame + ffmpeg)
- `code/make_logo.py`: the script that makes the round logo
- `samples/`: the first 3 sample videos
- `brand/logo.png`: the final profile picture (round "chill face")
- `brand/youtube-banner.png`: the YouTube channel banner

## Video modes
| Mode | What happens | Hook |
|---|---|---|
| `strings` | Balls fall into a box of neon strings and snap them like rubber bands. A moving "x2" zone on the ceiling doubles any ball that touches it. | Can they snap all N strings? |
| `rings` | A ball is trapped inside rotating rainbow rings with gaps. Each ring it escapes shatters and adds a ball. | Can it escape all N rings? |
| `grow` | A ball grows on every bounce inside a circle and paints a rainbow trail until it fills the circle. | Can it fill the circle? |
| `climb` | The ball bounces higher each time and snaps strings hanging at the top. | Can it touch the top? |

## Make a video
```bash
pip install numpy pygame        # ffmpeg must be installed as well
# daily random video (picks a mode and a seed that ends in about 38-56s)
python3 code/satisfy.py --mode random --out today.mp4 --watermark @chill0pill
# remake an exact video
python3 code/satisfy.py --mode rings --seed 2 --out rings.mp4
```
The samples used these settings: `01-strings` = strings, seed 1; `02-rings` = rings, seed 2; `03-grow` = grow, seed 5.

## Plans
- Post one video a day to all 3 accounts through Metricool. Raw GitHub links to the mp4 files can be used as media URLs.
- A version with beats or music synced to the video is planned for later.
- New mechanics can be added to the generator. The channel covers all kinds of satisfying videos, not only balls and rings.
