# Chill Pill: satisfying neon physics videos

A faceless channel that posts daily "satisfying" physics videos (vertical 1080x1920, 30fps, stereo generated sound). **Every video is at least 61.5 s long** (TikTok Creator Rewards needs more than 1 minute).

## Accounts
All of these are in the Metricool brand **"Chill Pill"**.
- Instagram: @chill8pill
- TikTok: @chill0pill
- YouTube: @ChillPill008

## Repo layout
- `code/satisfy.py`: the video generator (Python + numpy + pygame + ffmpeg)
- `code/make_logo.py`: the script that makes the round logo
- `samples/`: the first 3 sample videos
- `week1/`, `week2/`: the scheduled videos of each week (`week2/*-cover.jpg` are the cover images)
- `brand/logo.png`: the final profile picture (round "chill face")
- `brand/youtube-banner.png`: the YouTube channel banner

## Video modes
| Mode | What happens |
|---|---|
| `strings` | Balls fall into a box of neon strings and snap them like rubber bands. A moving x2 zone on the ceiling doubles any ball that touches it. |
| `climb` | The ball bounces higher each time and snaps strings hanging at the top. The floor has the x2 zone. |
| `rings` | A ball is trapped inside 24-30 rotating rings with gaps. Each ring it escapes shatters and adds a ball. |
| `grow` | A ball grows on every bounce inside a circle and paints a trail until it fills the circle. |
| `bricks` (new) | Balls smash a wall of neon bricks. A moving x2 zone on the floor doubles balls. |
| `wave` (new) | Pendulum wave: rows of balls swing at slightly different speeds, make patterns, and line up again at the end. |
| `gears` (week 2) | Balls drop on two spinning gears. A ball that falls into the gap where the teeth meet comes out as 2 balls (x2) into a ring; the rest are flung off (missed). The ring bursts when full. |
| `galton` (week 2) | Galton board: 1000 balls fall through 12 rows of pins (50/50 at each pin) and pile up into a bell curve. |
| `planets` (week 2) | Merge game with physics: two equal planets that touch merge into the next one, Moon to Sun. |
| `harp` (week 2) | Vertical rainbow strings, low notes left and high notes right; the balls snap their way out from the middle so every string plays its own note. |
| `battle` (week 2) | Red vs Blue in a ring of tiles: each ball flips the other team's tiles it hits. A random team gets +1 ball every ~9 s. |
| `heart` (week 2) | Every bounce = 2 balls; the balls pile up inside a heart until it is full. |
| `laser` (week 2) | 100 balls bounce in a circle while rotating laser bars switch on one by one. Touch a laser = pop. How many survive? |
| `star` (week 2) | Balls cut through a neon star made of small pieces; a new ball joins every ~13 s. |

## What changes on every video (from the seed)
So that no two videos look the same (helps against YouTube "repetitive content"):
- **Colours**: 13 palettes (ice, sunset, toxic, candy, ember, aurora, ocean, gold, sakura, mint, lava, grape, rainbow), 7 background tints, 3 ball styles. Applies to all modes.
- **Text**: the big hook on the very first frame ("WAIT FOR THE END", "TURN YOUR SOUND ON", ...), the question, the rule hint, the win message and the follow line are each picked from a pool.
- **Sound**: 6 instruments (pluck, marimba, bell, glass, kalimba, soft) x 7 scales x 8 keys, optional soft pad. Stereo: sounds are panned to where they happen. Loudness is normalised to -14 LUFS.
- **Layout and physics**: ball size, gravity, number of strings/rings/bricks/rows, zone size and speed.

Videos never show a timer or countdown (viewers skip when they see a video is 1 minute). Each video has a progress bar for the task (not in `wave`, where it would act like a clock), and an outro with the logo and a follow line. Text stays out of the bottom area that captions cover on Shorts/TikTok/Reels.

## Make a video
```bash
pip install numpy pygame        # ffmpeg must be installed as well
# daily random video: picks a mode and a seed that finishes in 57-68 s (61.5-72 s total)
python3 code/satisfy.py --mode random --out today.mp4
# remake an exact video
python3 code/satisfy.py --mode rings --seed 659708 --out rings.mp4
# force a look or sound
python3 code/satisfy.py --mode wave --palette ocean --instrument bell --scale in-sen --out w.mp4
python3 code/satisfy.py --list   # all modes, palettes, instruments, scales
# set the main count and the on-screen question (used for week 2)
python3 code/satisfy.py --mode strings --n 600 --question "1 ball vs 600 strings" --out s.mp4
```
Every render also writes a `.json` file next to the video with the mode, seed, palette, sound, hook and question (useful for the title and caption). The watermark defaults to "Chill Pill" (`--watermark ""` turns it off). A render takes about 4 minutes on a 4-core machine.

`samples/` has one video per mode; the `.json` next to each one has its exact remake command.

## Plans
- Post two videos a day to all 3 accounts through Metricool. Raw GitHub links to the mp4 files can be used as media URLs.
- A version with beats or music synced to the video is planned for later.
- New mechanics can be added to the generator. The channel covers all kinds of satisfying videos, not only balls and rings.
