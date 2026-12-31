#!/usr/bin/env python3
"""
Chill Pill: satisfying neon physics video generator.
1080x1920, 30fps, stereo synthesized sound. Every video is at least 61.5 s long.

Modes:
  strings  - balls fall into a box of neon strings and snap them; balls that touch
             the glowing x2 zone on the ceiling split in two.
  climb    - ball gains energy on each floor bounce and snaps strings hanging at
             the top; the floor has the x2 zone.
  grow     - one ball grows on every bounce inside a circle until it fills it.
  rings    - one ball trapped inside rotating rings with gaps; each ring it
             escapes shatters and adds a new ball.
  bricks   - balls smash a wall of neon bricks; the floor has a moving x2 zone.
  wave     - pendulum wave: rows of swinging balls drift out of sync, make
             patterns, and line up again at the end. No timer on screen.

Every seed also picks its own colour palette, background, ball style, hook text,
question, sound instrument, musical scale and key, so no two videos look or
sound the same. --seed always reproduces the exact same video.

Usage:
  python3 satisfy.py --mode random --out today.mp4            # random mode + seed
  python3 satisfy.py --mode rings --seed 7 --out rings.mp4     # exact remake
  python3 satisfy.py --mode wave --palette ocean --instrument bell --out w.mp4
  python3 satisfy.py --list                                    # show options
Requirements: python3, numpy, pygame, ffmpeg.
"""
import argparse, colorsys, json, math, os, random, subprocess, sys, tempfile, wave

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import numpy as np
import pygame
import pygame.freetype as ft

W, H, FPS = 1080, 1920, 30
SR = 44100
SUB = 4  # physics substeps per frame
CRF = 19

# ---- length rules (TikTok Creator Rewards needs > 60 s) ----
MIN_TOTAL = 61.5          # hard floor for every video, including the outro
OUTRO_MIN = 4.0           # celebration + follow card after the finish
FINISH_LO, FINISH_HI = 57.0, 68.0   # --mode random only accepts seeds finishing here
DURATION_CAP = 70.0       # stop waiting for a finish after this

# ---- layout: keep text out of the bottom ~280 px (Shorts/TikTok captions) ----
HOOK_Y = 165
BAR_Y = 1622
WM_Y = 1665

MODES = ["strings", "climb", "rings", "grow", "bricks", "wave",
         "gears", "galton", "planets", "harp", "battle", "heart", "laser", "star", "scissor", "bands", "clash", "hammer", "tstrings", "tclimb", "boss", "climbboss", "thick", "race", "tbands", "press", "mega", "climbrace", "twin"]

BRAND = "chillpill"   # --brand gravity: Gravity Teaser look (own backgrounds, frame, text, no Chill Pill logo)

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(HERE, "..", "brand", "logo.png")
FONT_PATHS = [
    "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
    "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]

# --------------------------------------------------------------------------- looks
PALETTES = {
    # name: start colour, end colour, accent (UI / x2 zone)
    "ice":     ((60, 240, 255), (150, 70, 255), (120, 255, 250)),
    "sunset":  ((255, 200, 60), (255, 40, 130), (255, 225, 90)),
    "toxic":   ((180, 255, 60), (20, 160, 255), (200, 255, 90)),
    "candy":   ((255, 110, 220), (90, 120, 255), (255, 160, 235)),
    "ember":   ((255, 140, 30), (200, 20, 60), (255, 190, 70)),
    "aurora":  ((40, 255, 170), (170, 60, 255), (110, 255, 200)),
    "ocean":   ((0, 220, 255), (20, 70, 255), (100, 225, 255)),
    "gold":    ((255, 235, 140), (255, 120, 0), (255, 220, 110)),
    "sakura":  ((255, 200, 230), (255, 70, 150), (255, 170, 210)),
    "mint":    ((150, 255, 210), (255, 110, 190), (170, 255, 220)),
    "lava":    ((255, 230, 60), (255, 30, 30), (255, 200, 60)),
    "grape":   ((200, 120, 255), (60, 30, 200), (210, 160, 255)),
    "xmas":    ((255, 50, 70), (40, 225, 100), (255, 215, 90)),
    "rainbow": (None, None, (255, 230, 90)),
    # Gravity Teaser set
    "fireice":   ((255, 95, 40), (40, 170, 255), (255, 205, 120)),
    "cyber":     ((255, 240, 40), (255, 30, 200), (90, 255, 245)),
    "emerald":   ((190, 255, 90), (0, 170, 130), (240, 255, 150)),
    "royal":     ((255, 205, 70), (110, 50, 255), (255, 225, 130)),
    "peach":     ((255, 175, 120), (255, 80, 110), (255, 225, 190)),
    "arctic":    ((225, 250, 255), (40, 130, 255), (170, 240, 255)),
    "coral":     ((255, 120, 100), (0, 200, 190), (255, 200, 150)),
    "plasma":    ((255, 60, 120), (90, 40, 255), (255, 140, 220)),
    "citrus":    ((255, 235, 60), (70, 220, 60), (255, 250, 140)),
    "newyear":   ((255, 245, 200), (255, 150, 20), (255, 225, 120)),
}
GT_BACKS = [((10, 6, 30), (2, 2, 8)), ((4, 14, 32), (2, 3, 9)), ((24, 5, 20), (5, 2, 8)), ((3, 20, 22), (2, 4, 8)),
            ((22, 12, 4), (6, 3, 6)), ((14, 14, 22), (3, 3, 6))]
GT_PATTERNS = ["stars", "grid", "dots", "rays"]
GT_OUTRO = ["What should it break next?", "Did you guess it right?", "Which ball was yours?", "Could you look away?"]
GT_FOLLOWS = ["Follow for the next challenge", "New ball challenge every day", "Next one is even harder"]
BACKGROUNDS = [(4, 4, 9), (6, 3, 14), (2, 6, 13), (9, 4, 7), (3, 9, 9), (0, 0, 0), (8, 6, 3)]
BALL_STYLES = ["core", "solid", "ring"]

# --------------------------------------------------------------------------- text pools
HOOKS = [
    "WAIT FOR THE END", "WATCH TILL THE END", "TURN YOUR SOUND ON", "DON'T SKIP THIS",
    "SO SATISFYING", "RELAX AND WATCH", "THE ENDING THOUGH...", "TRY NOT TO REWATCH",
    "PURE SATISFACTION", "YOUR DAILY CHILL PILL", "99% CAN'T LOOK AWAY", "WAIT FOR IT...",
    "BREATHE AND WATCH", "THIS WILL CALM YOU",
]
QUESTIONS = {
    "mega":    ["1 ball vs {n} strings", "Wait for the MEGA ball"],
    "climbrace": ["Red or Blue: who climbs faster?", "Pick your ball: Red or Blue?"],
    "twin":    ["Top or bottom: which clears first?"],
    "press":   ["Will it reach {n}?", "Caught in the clap = 2x", "Can 1 ball become {n}?"],
    "tstrings": ["Can they snap all {n} strings?", "1 ball vs {n} strings", "Will all {n} strings break?"],
    "tclimb":  ["Can it touch the top?", "Can 1 ball climb {n} strings?", "Will it reach the top?"],
    "boss":    ["Can they beat the BOSS band?", "{n} strings + 1 BOSS. Can they win?", "Wait for the BOSS band"],
    "climbboss": ["Can it break the BOSS at the top?", "Climb {n} strings, then the BOSS", "Can 1 ball beat the BOSS?"],
    "thick":   ["Can they break {n} thick bands?", "Thick bands need 3 hits. Can they?", "1 ball vs {n} thick bands"],
    "race":    ["Red vs Blue: who snaps more?", "Pick a side: Red or Blue?", "Red or Blue? Comment now"],
    "tbands":  ["How big will it get?", "Every snap = bigger ball", "Can it break all {n} bands?"],
    "strings": ["Can they snap all {n} strings?", "Will all {n} strings break?",
                "1 ball vs {n} strings", "Can they clear {n} strings?",
                "How fast can {n} strings snap?"],
    "climb":   ["Can it touch the top?", "Will it reach the top?", "Can it climb {n} strings?",
                "Can 1 ball reach the top?", "Will it ever make it up?"],
    "rings":   ["Can it escape all {n} rings?", "Will it break free?", "{n} rings. 1 ball. Escape?",
                "Can it break all {n} rings?", "Can it get out?"],
    "grow":    ["Can it fill the circle?", "Will it get too big?", "Can it reach 100%?",
                "How many bounces to fill it?", "Will it fit perfectly?"],
    "bricks":  ["Can they break all {n} bricks?", "Will the wall fall?", "1 ball vs {n} bricks",
                "Can they clear the wall?", "How fast will {n} bricks fall?"],
    "wave":    ["Will they line up again?", "Wait for the perfect sync", "{n} balls. 1 perfect moment",
                "Can you spot the patterns?", "Watch them sync up again"],
    "gears":   ["2x or miss? Will the ring burst?", "Can they fill the ring?", "Caught = 2x. Will it burst?"],
    "galton":  ["Guess where most balls land", "{n} balls. Where do most land?", "Left, middle or right?"],
    "planets": ["What's waiting at the top?", "Can they make the Sun?", "What comes after Jupiter?"],
    "harp":    ["Every string plays a note", "Can they play all {n} notes?", "{n} strings. {n} notes."],
    "battle":  ["Red vs Blue: who takes the ring?", "Who owns the ring at the end?", "Red or Blue?"],
    "heart":   ["Can they fill the heart?", "Every bounce = 2 balls. Fill it?", "How fast will the heart fill?"],
    "laser":   ["How many survive the lasers?", "{n} balls vs lasers", "Guess how many survive"],
    "hammer":  ["Will it fill the circle?", "Every clash = more balls", "Can they fill it to 100%?"],
    "clash":   ["Will it reach {n}?", "Can 1 ball become {n}?", "Caught in the clash = 2x"],
    "scissor": ["Will it reach {n}?", "Can 1 ball become {n}?", "Caught = 2x. Can it hit {n}?"],
    "bands":   ["How big will it get?", "Every snap = bigger ball", "Can it break all {n} bands?"],
    "star":    ["1 ball vs a neon star", "Can they cut the whole star?", "How many pieces?"],
}
HINTS = {
    "mega":    ["A MEGA ball is coming", "x2 zone = DOUBLE"],
    "climbrace": ["Every bounce = higher", "Floor x2 = DOUBLE"],
    "twin":    ["Zero gravity. Side x2 = DOUBLE"],
    "press":   ["Caught in the clap = 2X", "Squeezed = DOUBLE", "Sound on"],
    "tstrings": ["Touch the x2 zone = DOUBLE", "x2 zone = 2 balls", "Every x2 = twice the power"],
    "tclimb":  ["Every bounce = higher", "Floor x2 = DOUBLE", "Each bounce gains height"],
    "boss":    ["The last band has 300 HP", "x2 zone = DOUBLE", "Save power for the BOSS"],
    "climbboss": ["Floor x2 = DOUBLE", "The top band is a BOSS", "Every bounce = higher"],
    "thick":   ["Thick bands need more hits", "x2 zone = DOUBLE", "Bright = 3 hits left"],
    "race":    ["Each colour doubles on its own", "x2 zone = DOUBLE", "Every snap = 1 point"],
    "tbands":  ["Every snap = BIGGER ball", "Thick bands need more hits", "Snap = it grows"],
    "strings": ["Touch the x2 zone = DOUBLE", "x2 zone = 2 balls", "Every x2 = twice the power"],
    "climb":   ["Every bounce = higher", "Each bounce gains height", "Floor x2 = DOUBLE"],
    "rings":   ["Every ring broken = +1 ball", "Find the gap = +1 ball", "Each escape adds a ball"],
    "grow":    ["Every bounce = it grows", "Each hit makes it bigger", "Bigger on every bounce"],
    "bricks":  ["Floor x2 zone = DOUBLE", "Hit the x2 zone = 2 balls", "Every x2 = more balls"],
    "wave":    ["Each row swings a bit faster", "Same start. Different speeds.", "Listen to the patterns"],
    "gears":   ["Caught between gears = 2X", "Into the gap = 2 balls", "Missed = gone"],
    "galton":  ["Every pin = 50/50", "Left or right at every pin", "Every pin: 50/50 chance"],
    "planets": ["2 same planets = 1 bigger", "Same planets merge", "Merge to grow"],
    "harp":    ["Every string = its own note", "Low notes left, high right", "Sound on"],
    "battle":  ["Hit a tile = it changes colour", "Red ball paints red", "Every hit flips a tile"],
    "heart":   ["Every bounce = 2 balls", "1 bounce = 2 balls", "Bounce = double"],
    "laser":   ["Touch a laser = pop", "A new laser every few seconds", "Avoid the beams"],
    "hammer":  ["Every clash = more balls", "Sound on", "Clash = new balls"],
    "clash":   ["Caught in the clash = 2X", "Between the blades = DOUBLE", "Slip past = missed"],
    "scissor": ["Caught between the rods = 2X", "Squeezed = 2 balls", "Out of the gap = gone"],
    "bands":   ["Every snap = BIGGER ball", "Thick bands need more hits", "Snap = it grows"],
    "star":    ["Every few seconds +1 ball", "The ball cuts the star", "Cut every piece"],
}
WINS = {
    "mega":    ["ALL SNAPPED!", "CLEAN SWEEP!"],
    "climbrace": ["RED WINS!"],
    "twin":    ["ALL CLEAR!"],
    "press":   ["1000 REACHED!", "IT MADE IT!", "THE CIRCLE BURST!"],
    "tstrings": ["ALL SNAPPED!", "CLEAN SWEEP!", "ALL GONE!"],
    "tclimb":  ["IT TOUCHED THE TOP!", "TOP REACHED!", "IT MADE IT!"],
    "boss":    ["BOSS DEFEATED!", "THE BOSS FELL!", "VICTORY!"],
    "climbboss": ["BOSS DEFEATED!", "IT BROKE THROUGH!", "TOP REACHED!"],
    "thick":   ["ALL BANDS BROKEN!", "CLEAN SWEEP!", "ALL GONE!"],
    "race":    ["RED WINS!", "BLUE WINS!"],
    "tbands":  ["IT GOT HUGE!", "ALL BANDS SNAPPED!", "MAX SIZE!"],
    "strings": ["ALL SNAPPED!", "CLEAN SWEEP!", "ALL GONE!"],
    "climb":   ["IT TOUCHED THE TOP!", "TOP REACHED!", "IT MADE IT!"],
    "rings":   ["ESCAPED!", "FREEDOM!", "ALL RINGS BROKEN!"],
    "grow":    ["FILLED!", "100%!", "PERFECT FIT!"],
    "bricks":  ["WALL DESTROYED!", "ALL BRICKS GONE!", "CLEARED!"],
    "wave":    ["PERFECT SYNC!", "LINED UP!", "IN SYNC!"],
    "gears":   ["IT BURST!", "RING FULL!", "BOOM!"],
    "galton":  ["BELL CURVE!", "A PERFECT CURVE!", "MOST LAND IN THE MIDDLE!"],
    "planets": ["THE SUN!", "THEY MADE THE SUN!", "SUN UNLOCKED!"],
    "harp":    ["ALL NOTES PLAYED!", "SONG COMPLETE!", "ALL SNAPPED!"],
    "battle":  ["RED WINS!", "BLUE WINS!"],
    "heart":   ["HEART FULL!", "FILLED!", "100% LOVE!"],
    "laser":   ["SURVIVED!"],
    "hammer":  ["100% FULL!", "FILLED!", "IT BURST!"],
    "clash":   ["1000 REACHED!", "IT MADE IT!", "THE CIRCLE BURST!"],
    "scissor": ["1000 REACHED!", "IT MADE IT!", "THE CIRCLE BURST!"],
    "bands":   ["IT GOT HUGE!", "ALL BANDS SNAPPED!", "MAX SIZE!"],
    "star":    ["STAR DESTROYED!", "ALL PIECES CUT!", "NOTHING LEFT!"],
}
FOLLOWS = ["Follow for your daily chill pill", "Follow for more satisfying videos",
           "A new chill pill every day", "Follow to relax every day"]

# --------------------------------------------------------------------------- sound styles
SCALES = {
    "major-penta": [0, 2, 4, 7, 9],
    "minor-penta": [0, 3, 5, 7, 10],
    "in-sen":      [0, 1, 5, 7, 10],
    "hirajoshi":   [0, 2, 3, 7, 8],
    "lydian":      [0, 2, 4, 6, 7, 9, 11],
    "dorian":      [0, 2, 3, 5, 7, 9, 10],
    "egyptian":    [0, 2, 5, 7, 10],
}
ROOTS = {"C": 130.81, "D": 146.83, "Eb": 155.56, "E": 164.81, "F": 174.61, "G": 196.00,
         "A": 220.00, "Bb": 233.08}
INSTRUMENTS = ["pluck", "marimba", "bell", "glass", "kalimba", "soft"]


def lerp_col(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def hue_col(h, s=0.85, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


def scale_col(c, f):
    return (int(c[0] * f), int(c[1] * f), int(c[2] * f))


def tri(x):
    """triangle wave 0..1..0 with period 1"""
    x = x % 1.0
    return 2 * x if x < 0.5 else 2 - 2 * x


def find_font():
    for p in FONT_PATHS:
        if os.path.exists(p):
            return p
    return None


class Theme:
    def __init__(self, seed, palette=None):
        r = random.Random(f"theme-{seed}")
        if palette is None:
            palette = "rainbow" if r.random() < 0.25 else r.choice([p for p in PALETTES if p != "rainbow"])
        self.name = palette
        a, b, acc = PALETTES[palette]
        self.rainbow = a is None
        self.a, self.b, self.accent = a, b, acc
        self.bg = r.choice(BACKGROUNDS)
        self.ball_style = r.choice(BALL_STYLES)
        self.h0 = r.random()
        self.span = r.uniform(0.6, 0.95)
        if r.random() < 0.5 and not self.rainbow:
            self.a, self.b = self.b, self.a

    def backdrop(self, seed):
        """Gravity Teaser: static gradient + faint pattern behind everything"""
        r = random.Random(f"back-{seed}")
        top, bot = r.choice(GT_BACKS)
        pat = r.choice(GT_PATTERNS)
        s = pygame.Surface((W, H))
        for y in range(H):
            pygame.draw.line(s, lerp_col(top, bot, abs(y / H - 0.12) ** 0.8), (0, y), (W, y))
        ink = lerp_col(top, self.accent, 0.13)
        if pat == "stars":
            for _ in range(170):
                f = r.uniform(0.15, 0.5)
                pygame.draw.circle(s, scale_col(lerp_col(self.accent, (255, 255, 255), 0.6), f),
                                   (r.randint(0, W), r.randint(0, H)), r.choice([1, 1, 2, 2, 3]))
        elif pat == "grid":
            for x in range(0, W + 1, 90):
                pygame.draw.line(s, ink, (x, 0), (x, H), 1)
            for y in range(0, H + 1, 90):
                pygame.draw.line(s, ink, (0, y), (W, y), 1)
        elif pat == "dots":
            for y in range(30, H, 60):
                for x in range(30 + (y // 60 % 2) * 30, W, 60):
                    pygame.draw.circle(s, ink, (x, y), 3)
        else:
            for k in range(24):
                a = k * math.pi / 12
                pygame.draw.polygon(s, lerp_col(top, self.accent, 0.022),
                                    [(W / 2, 980), (W / 2 + 2200 * math.cos(a), 980 + 2200 * math.sin(a)),
                                     (W / 2 + 2200 * math.cos(a + 0.13), 980 + 2200 * math.sin(a + 0.13))])
        return s

    def grad(self, t):
        """palette colour at position t (0..1)"""
        if self.rainbow:
            return hue_col(self.h0 + t * self.span, 0.8, 1.0)
        return lerp_col(self.a, self.b, max(0.0, min(1.0, t)))

    def ball(self, k, time, speed=0.05):
        """colour for ball value k (0..1) that slowly cycles in time"""
        if self.rainbow:
            return hue_col(k + time * speed, 0.85, 1.0)
        return self.grad(tri(k + time * speed))


class SoundStyle:
    def __init__(self, seed, instrument=None, scale=None):
        r = random.Random(f"sound-{seed}")
        self.scale_name = scale or r.choice(list(SCALES))
        self.scale = SCALES[self.scale_name]
        self.root_name = r.choice(list(ROOTS))
        self.root = ROOTS[self.root_name]
        self.inst = instrument or r.choice(INSTRUMENTS)
        self.pad = r.random() < 0.7
        self.wet = r.uniform(0.6, 1.15)

    def note(self, step, octave=0):
        o, i = divmod(int(step), len(self.scale))
        return self.root * 2 ** (o + octave + self.scale[i] / 12)

    def describe(self):
        return f"{self.inst} / {self.root_name} {self.scale_name}" + (" + pad" if self.pad else "")


# --------------------------------------------------------------------------- audio
def _env_t(dur):
    n = int(SR * dur)
    return np.arange(n) / SR


def inst_tone(inst, f):
    partials = {
        #            (ratio, amp, decay s)
        "pluck":   [(1, 1, .45), (2, .5, .22), (3, .3, .14), (4, .18, .1), (5, .1, .07), (6, .06, .05)],
        "marimba": [(1, 1, .28), (3.93, .35, .035), (9.2, .12, .01), (0.5, .08, .2)],
        "bell":    [(1, 1, 1.1), (2.76, .45, .55), (5.40, .25, .25), (8.93, .12, .12), (0.5, .22, 1.4)],
        "glass":   [(1, 1, .55), (2.01, .35, .35), (3.02, .15, .2), (4.17, .08, .1)],
        "kalimba": [(1, 1, .5), (5.95, .3, .045), (2.0, .12, .18)],
        "soft":    [(1, 1, .38), (2, .18, .16), (3, .05, .08)],
    }[inst]
    dur = min(2.0, max(p[2] for p in partials) * 4.5)
    t = _env_t(dur)
    s = np.zeros_like(t)
    for ratio, amp, dec in partials:
        fr = f * ratio
        if fr > 15000:
            continue
        s += amp * np.sin(2 * np.pi * fr * t) * np.exp(-t / dec)
    att = 0.012 if inst == "soft" else 0.0025
    s *= 1 - np.exp(-t / att)
    if inst == "kalimba":
        s[: int(SR * 0.004)] += np.random.default_rng(3).standard_normal(int(SR * 0.004)) * 0.15
    return (s / (np.abs(s).max() + 1e-9) * 0.6).astype(np.float32)


class Audio:
    def __init__(self, sfx):
        self.sfx = sfx
        self.events = []  # (time, kind, freq, gain, pan)
        self.cache = {}

    def add(self, t, kind, freq=440.0, gain=1.0, pan=0.0):
        self.events.append((t, kind, round(freq, 2), gain, max(-1.0, min(1.0, pan))))

    def _snd(self, kind, f):
        key = (kind, f)
        if key in self.cache:
            return self.cache[key]
        rng = np.random.default_rng(int(f * 10) % 9999)
        inst = self.sfx.inst
        if kind == "hit":
            s = inst_tone(inst, f)
        elif kind == "snap":  # rubbery chirp + click + instrument note
            t = _env_t(0.22)
            inst_f = f * (1 + 1.4 * np.exp(-t / 0.006))
            ph = 2 * np.pi * np.cumsum(inst_f) / SR
            chirp = np.sin(ph) * np.exp(-t / 0.045) + 0.35 * np.sin(2 * ph) * np.exp(-t / 0.02)
            click = np.diff(rng.standard_normal(len(t)), prepend=0) * np.exp(-t / 0.0025) * 0.35
            tone = inst_tone(inst, f)
            s = tone * 0.8
            s[: len(t)] += (0.45 * chirp + click)
        elif kind == "bounce":  # quiet, short, an octave up
            s = inst_tone(inst, f * 2)
            t = np.arange(len(s)) / SR
            s = s * np.exp(-t / 0.14) * 0.6
        elif kind == "double":  # bright rising chime
            t = _env_t(0.6)
            inst_f = f * (1 + 0.5 * (1 - np.exp(-t / 0.05)))
            ph = 2 * np.pi * np.cumsum(inst_f) / SR
            s = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)) * np.exp(-t / 0.18) * 0.5
        elif kind == "shatter":  # glass break burst + low thump + note
            t = _env_t(0.9)
            hp = np.diff(rng.standard_normal(len(t)), prepend=0)
            s = hp * np.exp(-t / 0.08) * 0.3
            for k, m in enumerate([1, 1.5, 2, 3]):
                s += np.sin(2 * np.pi * f * m * t + k) * np.exp(-t / (0.35 / m)) * 0.25
            s += np.sin(2 * np.pi * 70 * t) * np.exp(-t / 0.12) * 0.7
            tone = inst_tone(inst, f)
            m = min(len(s), len(tone))
            s[:m] += tone[:m] * 0.6
        elif kind == "bang":  # metal clash: low boom + clang + noise burst
            t = _env_t(1.2)
            boom = np.sin(2 * np.pi * (55 + 60 * np.exp(-t / 0.05)) * t) * np.exp(-t / 0.25)
            clang = sum(np.sin(2 * np.pi * f * m * t + k) * np.exp(-t / (0.5 / (k + 1)))
                        for k, m in enumerate([2.0, 2.76, 4.1, 5.4])) * 0.18
            nz = np.diff(rng.standard_normal(len(t)), prepend=0) * np.exp(-t / 0.03) * 0.5
            s = boom * 0.9 + clang + nz
        elif kind == "kick":
            t = _env_t(0.4)
            s = np.sin(2 * np.pi * np.cumsum(48 + 110 * np.exp(-t / 0.03)) / SR) * np.exp(-t / 0.16)
            s[: int(SR * 0.003)] += 0.3
        elif kind == "hat":
            t = _env_t(0.06)
            nz = np.diff(np.diff(rng.standard_normal(len(t) + 2)))
            s = nz * np.exp(-t / 0.012) * 0.25
        elif kind == "bongo":
            t = _env_t(0.3)
            ph = 2 * np.pi * np.cumsum(f * (1 + 0.35 * np.exp(-t / 0.015))) / SR
            s = (np.sin(ph) + 0.25 * np.sin(2.3 * ph)) * np.exp(-t / 0.09) * 0.6
        elif kind == "bass":
            t = _env_t(1.4)
            ph = 2 * np.pi * f * t
            s = (np.sin(ph) + 0.3 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)) * np.exp(-t / 0.7) * (1 - np.exp(-t / 0.01)) * 0.5
        elif kind == "win":  # rising arpeggio through the scale + held chord
            t = _env_t(3.2)
            s = np.zeros(len(t))
            nsc = len(self.sfx.scale)
            for k in range(nsc + 3):
                fk = self.sfx.note(k + nsc, 0)
                st = int(k * 0.075 * SR)
                tone = inst_tone(inst, fk)
                e = min(len(s), st + len(tone))
                s[st:e] += tone[: e - st] * 0.5
            for k in (0, 2, 4):
                fk = self.sfx.note(k, 0)
                s += np.sin(2 * np.pi * fk * t) * np.exp(-t / 1.0) * (1 - np.exp(-t / 0.05)) * 0.18
        else:
            s = np.zeros(10)
        s = np.asarray(s, np.float32)
        self.cache[key] = s
        return s

    def _pad(self, n):
        t = np.arange(n) / SR
        L = np.zeros(n, np.float32)
        R = np.zeros(n, np.float32)
        for k, (mult, amp) in enumerate([(0.5, 1.0), (0.75, 0.6), (1.0, 0.45), (1.5, 0.2)]):
            f = self.sfx.root * mult
            lfo = 0.6 + 0.4 * np.sin(2 * np.pi * (0.05 + 0.02 * k) * t + k * 1.7)
            L += (amp * lfo * np.sin(2 * np.pi * f * 0.997 * t + k)).astype(np.float32)
            R += (amp * lfo * np.sin(2 * np.pi * f * 1.003 * t + 2 * k)).astype(np.float32)
        fade = np.minimum(1, t / 3.0) * np.minimum(1, (t[-1] - t) / 2.0)
        return L * fade, R * fade

    def render(self, duration, path):
        n = int(duration * SR)
        out = np.zeros((n, 2), np.float32)
        # limit how many sounds of one kind per 1/30 s so swarms don't turn into noise
        buckets = {}
        for ev in self.events:
            buckets.setdefault((int(ev[0] * FPS), ev[1]), []).append(ev)
        for (_, kind), evs in buckets.items():
            if len(evs) > 6:
                evs = random.Random(len(evs)).sample(evs, 6)
            g = 1.0 / math.sqrt(len(evs))
            for t, k, f, gain, pan in evs:
                s = self._snd(k, f)
                i = int(t * SR)
                if i >= n:
                    continue
                j = min(n, i + len(s))
                a = (pan + 1) * math.pi / 4  # equal-power pan
                seg = s[: j - i] * gain * g
                out[i:j, 0] += seg * math.cos(a) * 1.414
                out[i:j, 1] += seg * math.sin(a) * 1.414
        # stereo multi-tap echo (different delays left/right = width)
        wet = np.zeros_like(out)
        for dl, dr, gn in [(0.083, 0.097, 0.30), (0.127, 0.143, 0.20), (0.191, 0.173, 0.13),
                           (0.263, 0.289, 0.08)]:
            a, b = int(dl * SR), int(dr * SR)
            wet[a:, 0] += (out[:-a, 0] * 0.7 + out[:-a, 1] * 0.3) * gn
            wet[b:, 1] += (out[:-b, 1] * 0.7 + out[:-b, 0] * 0.3) * gn
        out += wet * self.sfx.wet
        out = np.tanh(out * 0.9)
        peak = np.abs(out).max() or 1
        out = out / peak * 0.85
        if self.sfx.pad:
            L, R = self._pad(n)
            out[:, 0] += L * 0.045
            out[:, 1] += R * 0.045
        fo = int(0.6 * SR)
        out[-fo:] *= np.linspace(1, 0, fo)[:, None]
        out = np.clip(out, -0.98, 0.98)
        pcm = (out * 32767).astype(np.int16)
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())


# --------------------------------------------------------------------------- ropes
class Ropes:
    """Verlet chains for snapped strings (vectorised with numpy)."""

    LIFE = 2.6

    def __init__(self, xmin, xmax, ymin, ymax, gravity):
        self.P = np.zeros((0, 2))
        self.Q = np.zeros((0, 2))
        self.pin = np.zeros(0, bool)
        self.ci = np.zeros(0, int)
        self.cj = np.zeros(0, int)
        self.rest = np.zeros(0)
        self.ropes = []  # [start, count, colour, age]
        self.box = (xmin, xmax, ymin, ymax)
        self.g = gravity

    def add(self, x_pin, x_free, y, colour, kick_vy, shrink=0.5):
        L = abs(x_free - x_pin)
        n = int(max(3, min(10, L / 60)))
        xs = np.linspace(x_pin, x_free, n)
        pts = np.stack([xs, np.full(n, y)], 1)
        start = len(self.P)
        prev = pts.copy()
        w = np.linspace(0, 1, n) ** 1.5
        prev[:, 1] -= kick_vy * w / (FPS * SUB)
        self.P = np.vstack([self.P, pts])
        self.Q = np.vstack([self.Q, prev])
        pin = np.zeros(n, bool)
        pin[0] = True
        self.pin = np.concatenate([self.pin, pin])
        seg = max(L / (n - 1) * shrink, 6.0)  # rubber band: rest length shorter -> recoil
        ci = [np.arange(start, start + n - 1), np.arange(start, start + n - 2)]
        cj = [np.arange(start + 1, start + n), np.arange(start + 2, start + n)]
        rs = [np.full(n - 1, seg), np.full(n - 2, seg * 1.9)]
        self.ci = np.concatenate([self.ci] + ci)
        self.cj = np.concatenate([self.cj] + cj)
        self.rest = np.concatenate([self.rest] + rs)
        self.deg = np.maximum(np.bincount(np.concatenate([self.ci, self.cj]), minlength=len(self.P)), 1) * 0.6
        self.ropes.append([start, n, colour, 0.0])

    def add_seg(self, pin, free, colour, kick, shrink=0.5):
        """like add(), but for any direction: pin and free are (x, y), kick is (vx, vy)"""
        pin = np.asarray(pin, float)
        free = np.asarray(free, float)
        L = float(np.hypot(*(free - pin)))
        n = int(max(3, min(10, L / 60)))
        u = np.linspace(0, 1, n)[:, None]
        pts = pin + (free - pin) * u
        start = len(self.P)
        prev = pts.copy()
        w = (np.linspace(0, 1, n) ** 1.5)[:, None]
        prev -= np.asarray(kick, float) * w / (FPS * SUB)
        self.P = np.vstack([self.P, pts])
        self.Q = np.vstack([self.Q, prev])
        pinm = np.zeros(n, bool)
        pinm[0] = True
        self.pin = np.concatenate([self.pin, pinm])
        seg = max(L / (n - 1) * shrink, 6.0)
        ci = [np.arange(start, start + n - 1), np.arange(start, start + n - 2)]
        cj = [np.arange(start + 1, start + n), np.arange(start + 2, start + n)]
        rs = [np.full(n - 1, seg), np.full(n - 2, seg * 1.9)]
        self.ci = np.concatenate([self.ci] + ci)
        self.cj = np.concatenate([self.cj] + cj)
        self.rest = np.concatenate([self.rest] + rs)
        self.deg = np.maximum(np.bincount(np.concatenate([self.ci, self.cj]), minlength=len(self.P)), 1) * 0.6
        self.ropes.append([start, n, colour, 0.0])

    def compact(self):
        keep = [r for r in self.ropes if r[3] < self.LIFE]
        if not keep:
            self.__init__(*self.box, self.g)
            return
        P, Q, pin, ci, cj, rest, ropes = [], [], [], [], [], [], []
        off = 0
        for s, n, col, age in keep:
            P.append(self.P[s:s + n]); Q.append(self.Q[s:s + n]); pin.append(self.pin[s:s + n])
            m = (self.ci >= s) & (self.ci < s + n)
            ci.append(self.ci[m] - s + off); cj.append(self.cj[m] - s + off); rest.append(self.rest[m])
            ropes.append([off, n, col, age])
            off += n
        self.P, self.Q, self.pin = np.vstack(P), np.vstack(Q), np.concatenate(pin)
        self.ci, self.cj, self.rest = np.concatenate(ci), np.concatenate(cj), np.concatenate(rest)
        self.deg = np.maximum(np.bincount(np.concatenate([self.ci, self.cj]), minlength=len(self.P)), 1) * 0.6
        self.ropes = ropes

    def step(self, dt):
        if len(self.P) == 0:
            return
        for r in self.ropes:
            r[3] += dt
        if sum(1 for r in self.ropes if r[3] >= self.LIFE) > 60:
            self.compact()
            if len(self.P) == 0:
                return
        P, Q = self.P, self.Q
        vel = (P - Q) * 0.985
        Q[:] = P
        P += vel
        P[:, 1] += self.g * dt * dt
        for _ in range(4):
            d = P[self.cj] - P[self.ci]
            dist = np.sqrt((d ** 2).sum(1)) + 1e-6
            diff = ((dist - self.rest) / dist)[:, None] * d * 0.5
            corr = np.zeros_like(P)
            np.add.at(corr, self.ci, diff)
            np.add.at(corr, self.cj, -diff)
            corr[self.pin] = 0
            P += corr / self.deg[:, None]
        xmin, xmax, ymin, ymax = self.box
        np.clip(P[:, 0], xmin + 4, xmax - 4, out=P[:, 0])
        np.clip(P[:, 1], ymin + 2, ymax - 2, out=P[:, 1])

    def draw(self, surf, width=3):
        for s, n, col, age in self.ropes:
            if age >= self.LIFE:
                continue
            f = 1.0 if age < self.LIFE - 1.2 else (self.LIFE - age) / 1.2
            if BRAND == "gravity":  # thin out instead of turning black over the strings
                f, width_ = max(f, 0.4), max(1, int(round(width * f)))
                if f <= 0.4 and int(age * 30) % 2:
                    continue
            else:
                width_ = width
            pygame.draw.lines(surf, scale_col(col, f), False, self.P[s:s + n].tolist(), width_)


# --------------------------------------------------------------------------- helpers
def text(surf, font, s, size, col, center, alpha=255, shadow=True, max_w=990):
    r = font.get_rect(s, size=size)
    if r.width > max_w:
        size = int(size * max_w / r.width)
    img, rect = font.render(s, col, size=size)
    rect.center = (int(center[0]), int(center[1]))
    if shadow:
        sh, r2 = font.render(s, (0, 0, 0), size=size)
        r2.center = (rect.centerx + 3, rect.centery + 4)
        if alpha < 255:
            sh.set_alpha(alpha)
        surf.blit(sh, r2)
    if alpha < 255:
        img.set_alpha(alpha)
    surf.blit(img, rect)
    return rect


def draw_ball(surf, pos, r, col, style):
    if style == "comet":
        pygame.draw.circle(surf, scale_col(col, 0.45), pos, int(r * 1.3))
        pygame.draw.circle(surf, lerp_col(col, (255, 255, 255), 0.25), pos, r)
        pygame.draw.circle(surf, (255, 255, 255), pos, max(1, int(r * 0.7)))
    elif style == "ring":
        pygame.draw.circle(surf, col, pos, r)
        pygame.draw.circle(surf, scale_col(col, 0.25), pos, max(1, int(r * 0.62)))
        pygame.draw.circle(surf, (255, 255, 255), pos, max(1, int(r * 0.22)))
    elif style == "solid":
        pygame.draw.circle(surf, col, pos, r)
        hl = (pos[0] - r * 0.3, pos[1] - r * 0.3)
        pygame.draw.circle(surf, (255, 255, 255), hl, max(1, int(r * 0.28)))
    else:
        pygame.draw.circle(surf, col, pos, r)
        pygame.draw.circle(surf, (255, 255, 255), pos, max(1, int(r * 0.5)))


def draw_balls(surf, balls, trail, cols, r, style):
    n = len(balls)
    for k, tr in enumerate(trail[:-1]):
        f = (k + 1) / len(trail)
        rr = max(2, int(r * f * 0.85))
        for i in range(min(n, len(tr))):
            pygame.draw.circle(surf, scale_col(cols[i], f), tr[i], rr)
    for i in range(n):
        draw_ball(surf, balls[i, :2], r, cols[i], style)


def string_shade(y):
    """brightness of a waiting string; Gravity Teaser gets visible threads even when packed tight"""
    if BRAND != "gravity":
        return 0.4
    k = int(y) % 6
    return (0.5, 0.42, 0.26, 0.1, 0.1, 0.26)[k]


def pan_of(x):
    return (x - W / 2) / (W / 2) * 0.8


# --------------------------------------------------------------------------- base
class Scene:
    mode = ""
    hook_y = HOOK_Y
    show_bar = True

    def __init__(self, seed, theme, sfx):
        self.seed = seed
        self.rng = random.Random(seed)
        self.vrng = random.Random(f"view-{seed}")  # drawing-only randomness (never touches the physics)
        self.trng = random.Random(f"text-{seed}")
        self.theme = theme
        self.sfx = sfx
        self.audio = Audio(sfx)
        self.t = 0.0
        self.done_at = None
        self.flash = 0.0
        self.pop = 0.0  # counter pop animation
        self.counter = 1

    def pick_text(self, n):
        tr = self.trng
        self.hook = tr.choice(HOOKS)
        self.question = tr.choice(QUESTIONS[self.mode]).format(n=n)
        self.hint = tr.choice(HINTS[self.mode])
        self.win_msg = tr.choice(WINS[self.mode])
        self.follow = tr.choice(FOLLOWS)
        if BRAND == "gravity":
            self.follow = tr.choice(GT_FOLLOWS)
            self.outro_q = tr.choice(GT_OUTRO[:2])
            if "PILL" in self.hook:
                self.hook = "WAIT FOR THE END"

    # subclasses: step(dt), draw(surf, font), draw_ui(surf, font), finished(), progress()
    def run_frame(self):
        dt = 1.0 / FPS / SUB
        for _ in range(SUB):
            self.step(dt)
            self.t += dt
        if self.done_at is None and self.finished():
            self.done_at = self.t
            self.on_finish()
        self.flash = max(0.0, self.flash - 1.0 / FPS * 2.5)
        self.pop = max(0.0, self.pop - 1.0 / FPS * 4)

    def on_finish(self):
        self.audio.add(self.t, "win", 261.63, 1.2)
        self.flash = 1.0

    def total_time(self):
        end = self.done_at if self.done_at is not None else DURATION_CAP
        return max(end + OUTRO_MIN, MIN_TOTAL)

    def over(self):
        return self.t >= self.total_time() - 1e-6

    def win_alpha(self):
        return 255

    # ---- shared overlays
    def draw_frame(self, surf):
        x0, x1, y0, y1 = self.x0, self.x1, self.y0, self.y1
        if BRAND != "gravity":
            pygame.draw.rect(surf, (55, 60, 80), (x0 - 3, y0 - 3, x1 - x0 + 6, y1 - y0 + 6), 3, border_radius=6)
            return
        c = scale_col(self.theme.grad(0.5), 0.75)
        pygame.draw.rect(surf, scale_col(c, 0.4), (x0 - 11, y0 - 11, x1 - x0 + 22, y1 - y0 + 22), 3, border_radius=16)
        pygame.draw.rect(surf, c, (x0 - 5, y0 - 5, x1 - x0 + 10, y1 - y0 + 10), 5, border_radius=10)

    def draw_veil(self, surf):
        if self.done_at is None:
            return
        a = (self.t - self.done_at - 1.4) / 0.8
        if a <= 0:
            return
        v = pygame.Surface((W, H), pygame.SRCALPHA)
        v.fill((0, 0, 0, int(140 * min(1, a))))
        surf.blit(v, (0, 0))

    def draw_overlay(self, surf, font, logo):
        cx = W // 2
        acc = self.theme.accent
        t = self.t
        # 1) hook: on screen from the very first frame, punches in
        if t < 2.6:
            k = min(1.0, t / 0.2)
            size = int(78 * (1.3 - 0.3 * k))
            a = 255 if t < 2.2 else int(255 * (2.6 - t) / 0.4)
            text(surf, font, self.hook, size, acc, (cx, self.hook_y), alpha=a)
        # 2) rule hint
        elif t < 7.5:
            a = int(255 * min(1, (t - 2.6) / 0.3, (7.5 - t) / 0.5))
            text(surf, font, self.hint, 48, acc, (cx, self.hook_y), alpha=a)
        # 3) progress bar (task progress only; never a clock, so wave mode has none)
        if not self.show_bar:
            return self.draw_outro(surf, font, logo)
        p = 1.0 if self.done_at is not None else max(0.0, min(1.0, self.progress()))
        bw, bh = 640, 10
        x0 = cx - bw // 2
        pygame.draw.rect(surf, (38, 40, 54), (x0, BAR_Y, bw, bh), border_radius=5)
        if p > 0:
            pygame.draw.rect(surf, acc, (x0, BAR_Y, max(bh, int(bw * p)), bh), border_radius=5)
            pygame.draw.circle(surf, (255, 255, 255), (x0 + max(bh // 2, int(bw * p) - bh // 2), BAR_Y + bh // 2), 8)
        self.draw_outro(surf, font, logo)

    def draw_outro(self, surf, font, logo):
        cx = W // 2
        t = self.t
        if self.done_at is not None:
            a = (t - self.done_at - 1.4) / 0.8
            if a > 0:
                a = min(1.0, a)
                if BRAND == "gravity":
                    s = 1 + 0.03 * math.sin((t - self.done_at) * 4)
                    text(surf, font, self.outro_q, int(66 * s), self.theme.accent, (cx, 900), alpha=int(255 * a))
                    text(surf, font, "COMMENT BELOW", 40, (225, 230, 245), (cx, 985), alpha=int(255 * a))
                elif logo is not None:
                    lg = logo.copy()
                    lg.set_alpha(int(255 * a))
                    s = 1 + 0.04 * math.sin((t - self.done_at) * 3)
                    lg2 = pygame.transform.smoothscale(lg, (int(lg.get_width() * s), int(lg.get_height() * s)))
                    lg2.set_alpha(int(255 * a))
                    surf.blit(lg2, lg2.get_rect(center=(cx, 1000)))
                text(surf, font, self.follow, 52, (255, 255, 255), (cx, 1200), alpha=int(255 * a))


# --------------------------------------------------------------------------- strings / climb
class StringsScene(Scene):
    q_y, c_y, l_y = 262, 375, 445

    def __init__(self, seed, theme, sfx, climb=False, nstr=None, y0=500):
        super().__init__(seed, theme, sfx)
        self.mode = "climb" if climb else "strings"
        r = self.rng
        self.climb = climb
        self.x0, self.x1 = 130, 950
        self.y0, self.y1 = y0, 1560
        self.g = r.uniform(2100, 2500)
        self.br = r.randint(13, 17)
        n = r.randint(520, 640) if not climb else r.randint(330, 400)
        if nstr:
            n = nstr
        self.nstr = n
        if not climb:
            ys = np.linspace(self.y0 + 420, self.y1 - 8, n)
        else:
            ys = np.linspace(self.y0 + 8, self.y0 + 400, n)[::-1]  # bottom-most first
        self.sy = ys
        self.scol = [theme.grad(i / (n - 1)) for i in range(n)]
        if climb:
            self.scol = self.scol[::-1]
        self.cur = 0
        self.zone_w = r.randint(80, 105) if not climb else r.randint(70, 95)
        self.zone_phase = r.random() * 6.28
        self.zone_speed = r.uniform(0.35, 0.6)
        self.ropes = Ropes(self.x0, self.x1, self.y0, self.y1, self.g * 0.12)
        self.max_balls = 1024
        b0x = r.uniform(self.x0 + 150, self.x1 - 150)
        if climb:
            self.balls = np.array([[b0x, self.y1 - 200, r.choice([-1, 1]) * r.uniform(280, 420), -1400.0]])
        else:  # already falling fast: first snap inside the first second
            self.balls = np.array([[b0x, self.y0 + 150, r.choice([-1, 1]) * r.uniform(300, 520), 900.0]])
        self.bhue = np.array([r.random()])
        self.trail = [self.balls[:, :2].copy()]
        self.zone_hits = 0
        self.steps = r.randint(14, 18)
        self.pick_text(n)

    def zone_x(self):
        cx = (self.x0 + self.x1) / 2 + math.sin(self.t * self.zone_speed + self.zone_phase) * (
            (self.x1 - self.x0) / 2 - self.zone_w / 2 - 10)
        return cx - self.zone_w / 2, cx + self.zone_w / 2

    def left(self):
        return self.nstr - self.cur

    def progress(self):
        return self.cur / self.nstr

    def finished(self):
        return self.cur >= self.nstr

    def string_note(self, i):
        k = int(i / self.nstr * self.steps)
        return self.sfx.note(self.steps - k) if not self.climb else self.sfx.note(k)

    def split(self, idx):
        if len(self.balls) >= self.max_balls:
            return
        b = self.balls[idx].copy()
        b[2] = -b[2] + self.rng.uniform(-80, 80)
        self.balls = np.vstack([self.balls, b])
        self.bhue = np.append(self.bhue, (self.bhue[idx] + 0.37) % 1)
        self.trail = [np.vstack([tr, tr[idx:idx + 1]]) for tr in self.trail]

    def step(self, dt):
        B = self.balls
        r = self.br
        B[:, 3] += self.g * dt
        B[:, 0] += B[:, 2] * dt
        B[:, 1] += B[:, 3] * dt
        m = B[:, 0] < self.x0 + r
        B[m, 0] = self.x0 + r
        B[m, 2] = np.abs(B[m, 2])
        m = B[:, 0] > self.x1 - r
        B[m, 0] = self.x1 - r
        B[m, 2] = -np.abs(B[m, 2])
        zx0, zx1 = self.zone_x()
        splits = []
        if not self.climb:
            m = np.where(B[:, 1] < self.y0 + r)[0]
            for i in m:
                B[i, 1] = self.y0 + r
                B[i, 3] = abs(B[i, 3])
                if zx0 <= B[i, 0] <= zx1:
                    splits.append(i)
                else:
                    self.audio.add(self.t, "bounce", self.sfx.note(10), 0.22, pan_of(B[i, 0]))
            if self.cur < self.nstr:
                hit = np.where((B[:, 3] > 0) & (B[:, 1] + r >= self.sy[self.cur]))[0]
                for i in hit:
                    if self.cur >= self.nstr:
                        break
                    y = self.sy[self.cur]
                    self.strike(i, B[i, 0], B[i, 3])
                    B[i, 1] = y - r
                    h = B[i, 1] - (self.y0 + r)
                    B[i, 3] = -math.sqrt(2 * self.g * max(h, 1)) * 1.01
                    B[i, 2] += self.rng.uniform(-70, 70)
                    B[i, 2] = math.copysign(min(max(abs(B[i, 2]), 220), 650), B[i, 2])
            m = B[:, 1] > self.y1 - r
            B[m, 1] = self.y1 - r
            B[m, 3] = -np.abs(B[m, 3])
        else:
            m = B[:, 1] < self.y0 + r
            B[m, 1] = self.y0 + r
            B[m, 3] = np.abs(B[m, 3])
            if self.cur < self.nstr:
                hit = np.where((B[:, 3] < 0) & (B[:, 1] - r <= self.sy[self.cur]))[0]
                for i in hit:
                    if self.cur >= self.nstr:
                        break
                    y = self.sy[self.cur]
                    self.strike(i, B[i, 0], B[i, 3])
                    B[i, 1] = y + r
                    B[i, 3] = abs(B[i, 3]) * 0.92
                    B[i, 2] += self.rng.uniform(-70, 70)
            m = np.where(B[:, 1] > self.y1 - r)[0]
            vmax = math.sqrt(2 * self.g * (self.y1 - self.y0 - 2 * r)) * 1.02
            for i in m:
                B[i, 1] = self.y1 - r
                B[i, 3] = -min(abs(B[i, 3]) * 1.012 + 6, vmax)
                if zx0 <= B[i, 0] <= zx1:
                    splits.append(i)
                else:
                    self.audio.add(self.t, "bounce", self.sfx.note(3), 0.3, pan_of(B[i, 0]))
        for i in splits:
            if len(self.balls) < self.max_balls:
                self.split(i)
                self.zone_hits += 1
        if splits:
            self.counter = len(self.balls)
            self.pop = 1.0
            self.audio.add(self.t, "double", self.sfx.note(10) * (1 + 0.06 * min(self.zone_hits, 12)), 0.65,
                           pan_of(B[splits[0], 0]))
        self.ropes.step(dt)

    def strike(self, bi, x, vy):
        """ball bi hits the current string; base: it always snaps"""
        self.snap(self.cur, x, vy)
        self.cur += 1

    def snap(self, i, x, vy):
        y = self.sy[i]
        col = self.scol[i]
        x = min(max(x, self.x0 + 20), self.x1 - 20)
        kick = vy * 0.6
        self.ropes.add(self.x0, x, y, col, kick)
        self.ropes.add(self.x1, x, y, col, kick)
        self.audio.add(self.t, "snap", self.string_note(i), 0.8, pan_of(x))

    def draw(self, surf, font):
        x0, x1, y0, y1 = self.x0, self.x1, self.y0, self.y1
        if self.cur < self.nstr:
            if not self.climb:
                top = int(self.sy[self.cur])
                fill = pygame.Surface((x1 - x0, y1 - top), pygame.SRCALPHA)
                fill.fill((*self.scol[-1], 14))
                surf.blit(fill, (x0, top))
            else:
                bot = int(self.sy[self.cur])
                fill = pygame.Surface((x1 - x0, bot - y0), pygame.SRCALPHA)
                fill.fill((*self.scol[0], 14))
                surf.blit(fill, (x0, y0))
        for i in range(self.cur, self.nstr):
            y = self.sy[i]
            pygame.draw.line(surf, scale_col(self.scol[i], string_shade(y)), (x0, y), (x1, y), 1)
        if self.cur < self.nstr:
            y = self.sy[self.cur]
            pygame.draw.line(surf, self.scol[self.cur], (x0, y), (x1, y), 3)
        self.ropes.draw(surf, 3)
        self.draw_frame(surf)
        zx0, zx1 = self.zone_x()
        zy = y0 - 2 if not self.climb else y1 + 2
        zc = self.theme.accent
        pygame.draw.line(surf, zc, (zx0, zy), (zx1, zy), 9)
        lbl_y = zy + 32 if not self.climb else zy - 32
        text(surf, font, "x2", 38, zc, ((zx0 + zx1) / 2, lbl_y), shadow=False)
        self.trail.append(self.balls[:, :2].copy())
        nt = 7 if len(self.balls) < 120 else 3
        self.trail = self.trail[-nt:]
        cols = self.ball_colors()
        draw_balls(surf, self.balls, self.trail, cols, self.br, self.theme.ball_style)

    def ball_colors(self):
        return [self.theme.ball(self.bhue[i], self.t) for i in range(len(self.balls))]

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, self.q_y))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, self.q_y))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"{self.counter}", s, (255, 255, 255), (cx - 150, self.c_y))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx - 150, self.l_y), shadow=False)
        text(surf, font, f"{self.left()}", 96, (255, 255, 255), (cx + 150, self.c_y))
        text(surf, font, "BANDS LEFT" if self.mode == "thick" and BRAND == "gravity" else "STRINGS LEFT", 30, (170, 175, 200), (cx + 150, self.l_y), shadow=False)


# --------------------------------------------------------------------------- rings
class RingsScene(Scene):
    mode = "rings"

    def __init__(self, seed, theme, sfx):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.c = np.array([540.0, 1010.0])
        self.nr = r.randint(24, 30)
        self.radii = np.linspace(110, 500, self.nr)
        gmin = r.uniform(12, 15)
        self.gap = np.array([max(math.radians(r.uniform(gmin, gmin + 6)), 2.4 * 18 / R) for R in self.radii])
        self.rot0 = np.array([r.random() * 6.28 for _ in range(self.nr)])
        sp = r.uniform(0.6, 1.0)
        self.rspeed = np.array([(sp + 0.25 * r.random()) * (1 if k % 2 == 0 else -1) for k in range(self.nr)])
        self.cur = 0
        self.g = 1500.0
        self.br = 16
        ang = r.random() * 6.28
        self.balls = np.array([[self.c[0], self.c[1] - 40, math.cos(ang) * 700, math.sin(ang) * 700]])
        self.bhue = np.array([r.random()])
        self.trail = [self.balls[:, :2].copy()]
        self.frags = []  # [x,y,vx,vy,ang,angv,len,col,life]
        self.pick_text(self.nr)

    def ring_col(self, k):
        return self.theme.grad(k / (self.nr - 1))

    def progress(self):
        return self.cur / self.nr

    def finished(self):
        return self.cur >= self.nr

    def rot(self, k):
        return self.rot0[k] + self.rspeed[k] * self.t

    def step(self, dt):
        B = self.balls
        r = self.br
        B[:, 3] += self.g * dt
        B[:, 0] += B[:, 2] * dt
        B[:, 1] += B[:, 3] * dt
        broke = False
        if self.cur < self.nr:
            R = self.radii[self.cur]
            d = B[:, :2] - self.c
            dist = np.sqrt((d ** 2).sum(1))
            for i in np.where(dist + r >= R)[0]:
                if self.cur >= self.nr:
                    break
                a = math.atan2(d[i, 1], d[i, 0])
                rel = (a - self.rot(self.cur)) % (2 * math.pi)
                margin = r / R
                if margin <= rel <= self.gap[self.cur] - margin:
                    if not broke:
                        self.shatter(self.cur)
                        broke = True
                        self.cur += 1
                    continue
                n = d[i] / dist[i]
                v = B[i, 2:4]
                vn = v @ n
                if vn > 0:
                    v -= 2 * vn * n
                    tng = np.array([-n[1], n[0]])
                    v += tng * self.rng.uniform(-30, 30)
                    sp = np.linalg.norm(v)
                    target = min(max(sp * 1.01, 650), 1400)
                    v *= target / sp
                    B[i, 2:4] = v
                    self.audio.add(self.t, "bounce", self.sfx.note(self.cur % 10 + 5), 0.5, pan_of(B[i, 0]))
                B[i, :2] = self.c + n * (R - r - 0.5)
        else:
            m = (B[:, 0] < r) | (B[:, 0] > W - r)
            B[m, 2] *= -1
            B[:, 0] = np.clip(B[:, 0], r, W - r)
            m = B[:, 1] > H - r
            B[m, 3] = -np.abs(B[m, 3])
        if broke:
            ang = self.rng.random() * 6.28
            nb = np.array([[self.c[0], self.c[1], math.cos(ang) * 800, math.sin(ang) * 800]])
            self.balls = np.vstack([self.balls, nb])
            self.bhue = np.append(self.bhue, self.rng.random())
            self.trail = [np.vstack([tr, nb[:, :2]]) for tr in self.trail]
            self.counter = len(self.balls)
            self.pop = 1.0
        for f in self.frags:
            f[3] += self.g * dt
            f[0] += f[2] * dt
            f[1] += f[3] * dt
            f[4] += f[5] * dt
            f[8] -= dt
        if self.frags and self.frags[0][8] <= 0:
            self.frags = [f for f in self.frags if f[8] > 0]

    def shatter(self, k):
        R = self.radii[k]
        col = self.ring_col(k)
        nseg = 36
        rot = self.rot(k)
        span = 2 * math.pi - self.gap[k]
        for j in range(nseg):
            a = rot + self.gap[k] + span * (j + 0.5) / nseg
            sp = self.rng.uniform(250, 650)
            self.frags.append([self.c[0] + math.cos(a) * R, self.c[1] + math.sin(a) * R,
                               math.cos(a) * sp + self.rng.uniform(-80, 80),
                               math.sin(a) * sp - self.rng.uniform(100, 400),
                               a + math.pi / 2, self.rng.uniform(-8, 8),
                               span * R / nseg * 0.8, col, self.rng.uniform(1.2, 2.0)])
        self.audio.add(self.t, "shatter", self.sfx.note(k % 12 + 3), 1.0)
        self.flash = max(self.flash, 0.35)

    def draw(self, surf, font):
        for k in range(self.cur, self.nr):
            R = self.radii[k]
            rot = self.rot(k)
            span = 2 * math.pi - self.gap[k]
            n = max(24, int(R / 4))
            angs = rot + self.gap[k] + np.linspace(0, span, n)
            pts = np.stack([self.c[0] + np.cos(angs) * R, self.c[1] + np.sin(angs) * R], 1)
            col = self.ring_col(k)
            if k > self.cur:
                col = scale_col(col, 0.75)
            pygame.draw.lines(surf, col, False, pts.tolist(), 9 if k == self.cur else 6)
        for f in self.frags:
            life = max(0.0, min(1.0, f[8]))
            dx, dy = math.cos(f[4]) * f[6] / 2, math.sin(f[4]) * f[6] / 2
            pygame.draw.line(surf, scale_col(f[7], life), (f[0] - dx, f[1] - dy), (f[0] + dx, f[1] + dy), 7)
        self.trail.append(self.balls[:, :2].copy())
        self.trail = self.trail[-8:]
        cols = [self.theme.ball(self.bhue[i], self.t, 0.08) for i in range(len(self.balls))]
        draw_balls(surf, self.balls, self.trail, cols, self.br, self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        left = self.nr - self.cur
        if self.done_at is None:
            s = int(110 * (1 + 0.3 * self.pop))
            text(surf, font, f"{left}", s, (255, 255, 255), tuple(self.c))
            text(surf, font, self.question, 56, (255, 255, 255), (cx, 330))
        else:
            text(surf, font, self.win_msg, 110, self.theme.accent, (cx, 330))
        text(surf, font, f"{self.counter} ball" + ("s" if self.counter > 1 else ""), 42,
             (170, 175, 200), (cx, 1570), shadow=False)


# --------------------------------------------------------------------------- grow
class GrowScene(Scene):
    """A ball bouncing inside a circle grows a little on every bounce, painting
    a fading trail, until it fills the circle."""
    mode = "grow"

    def __init__(self, seed, theme, sfx):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.c = np.array([540.0, 1060.0])
        self.R = r.uniform(440, 480)
        self.br = 14.0
        self.grow = r.uniform(1.0075, 1.0095)
        self.add = r.uniform(1.4, 1.7)
        self.g = r.uniform(1500, 1900)
        ang = r.uniform(0, 6.28)
        self.b = np.array([self.c[0] + 60, self.c[1] - 100, math.cos(ang) * 900, math.sin(ang) * 900])
        self.hue_speed = r.uniform(0.06, 0.12)
        self.bounces = 0
        self.layer = None
        self.trail_w = r.choice([2, 3, 4])
        self.fade = r.choice([0.965, 0.97, 0.975])
        self.pick_text(0)

    def finished(self):
        return self.br >= self.R - 3

    def on_finish(self):
        self.br = self.R - 3
        self.b[:2] = self.c
        self.b[2:] = 0
        super().on_finish()

    def progress(self):
        return self.br / self.R

    def pct(self):
        if self.done_at is not None:
            return 100
        return min(99, int(100 * self.br / self.R))

    def step(self, dt):
        if self.done_at is not None:
            return
        b = self.b
        b[3] += self.g * dt
        b[:2] += b[2:] * dt
        d = b[:2] - self.c
        dist = math.hypot(*d)
        if dist + self.br >= self.R:
            n = d / (dist + 1e-9)
            vn = b[2:] @ n
            if vn > 0:
                v = b[2:] - 2 * vn * n
                tng = np.array([-n[1], n[0]])
                v += tng * self.rng.uniform(-40, 40)
                sp = np.linalg.norm(v)
                v *= min(max(sp, 700), 1500) / sp
                b[2:] = v
                self.br = min(self.br * self.grow + self.add, self.R - 3)
                self.bounces += 1
                self.pop = 1.0
                self.audio.add(self.t, "snap", self.sfx.note(self.bounces % 20 + 2, -1) * 2, 0.9,
                               pan_of(b[0] + n[0] * self.br))
            room = self.R - self.br
            b[:2] = self.c + n * max(room - 0.5, 0)

    def col(self):
        return self.theme.ball(0.0, self.t, self.hue_speed)

    def draw(self, surf, font):
        if self.layer is None:
            self.layer = pygame.Surface((W, H))
        v = int(255 * self.fade)
        self.layer.fill((v, v, v), special_flags=pygame.BLEND_MULT)
        c = self.col()
        pygame.draw.circle(self.layer, c, self.b[:2], self.br, self.trail_w)
        surf.blit(self.layer, (0, 0), special_flags=pygame.BLEND_ADD)
        pygame.draw.circle(surf, (230, 230, 245), self.c, self.R + 6, 5)
        pygame.draw.circle(surf, c, self.b[:2], self.br)
        if self.br > 10:
            pygame.draw.circle(surf, scale_col(c, 0.35), self.b[:2], self.br - 6)

    def draw_ui(self, surf, font):
        cx = W // 2
        s = int(130 * (1 + 0.15 * self.pop))
        text(surf, font, f"{self.pct()}%", s, (255, 255, 255), (cx, 420))
        if self.done_at is None:
            text(surf, font, self.question, 60, (255, 255, 255), (cx, 270))
        else:
            text(surf, font, self.win_msg, 120, self.theme.accent, (cx, 270))
        text(surf, font, f"{self.bounces} bounce" + ("" if self.bounces == 1 else "s"), 42, (170, 175, 200), (cx, 1572), shadow=False)


# --------------------------------------------------------------------------- bricks
class BricksScene(Scene):
    """Balls smash a wall of neon bricks. A moving x2 zone on the floor splits balls."""
    mode = "bricks"

    def __init__(self, seed, theme, sfx):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.x0, self.x1 = 130, 950
        self.y0, self.y1 = 500, 1560
        self.rows = r.randint(26, 32)
        self.cols = r.randint(12, 16)
        self.bh = 20.0
        self.cw = (self.x1 - self.x0) / self.cols
        self.top = self.y0 + r.choice([0, 0, 60])  # sometimes a gap above the wall
        self.alive = np.ones((self.rows, self.cols), bool)
        self.total = self.rows * self.cols
        self.left = self.total
        self.rowcol = [theme.grad(i / (self.rows - 1)) for i in range(self.rows)]
        self.speed = r.uniform(950, 1150)
        self.br = r.randint(11, 14)
        self.zone_w = r.randint(70, 95)
        self.zone_phase = r.random() * 6.28
        self.zone_speed = r.uniform(0.3, 0.55)
        a = math.radians(r.uniform(-120, -60))
        self.balls = np.array([[r.uniform(300, 780), self.y1 - 120, math.cos(a) * self.speed,
                                math.sin(a) * self.speed]])
        self.bhue = np.array([r.random()])
        self.trail = [self.balls[:, :2].copy()]
        self.max_balls = 120
        self.parts = np.zeros((0, 6))  # x, y, vx, vy, life, row
        self.steps = r.randint(12, 16)
        self.zone_hits = 0
        self.pick_text(self.total)

    def zone_x(self):
        cx = (self.x0 + self.x1) / 2 + math.sin(self.t * self.zone_speed + self.zone_phase) * (
            (self.x1 - self.x0) / 2 - self.zone_w / 2 - 10)
        return cx - self.zone_w / 2, cx + self.zone_w / 2

    def progress(self):
        return 1 - self.left / self.total

    def finished(self):
        return self.left <= 0

    def cell(self, x, y):
        row = int((y - self.top) // self.bh)
        col = int((x - self.x0) // self.cw)
        if 0 <= row < self.rows and 0 <= col < self.cols and self.alive[row, col]:
            return row, col
        return None

    def destroy(self, row, col, x):
        self.alive[row, col] = False
        self.left -= 1
        cx = self.x0 + (col + 0.5) * self.cw
        cy = self.top + (row + 0.5) * self.bh
        k = 5
        ang = np.array([self.rng.uniform(0, 6.28) for _ in range(k)])
        sp = np.array([self.rng.uniform(120, 420) for _ in range(k)])
        p = np.stack([np.full(k, cx), np.full(k, cy), np.cos(ang) * sp, np.sin(ang) * sp - 150,
                      np.full(k, 1.0), np.full(k, row)], 1)
        self.parts = np.vstack([self.parts, p])[-1500:]
        step = int((self.rows - 1 - row) / self.rows * self.steps) + 2
        self.audio.add(self.t, "hit", self.sfx.note(step), 0.7, pan_of(cx))

    def step(self, dt):
        B = self.balls
        r = self.br
        B[:, 0] += B[:, 2] * dt
        B[:, 1] += B[:, 3] * dt
        m = B[:, 0] < self.x0 + r
        B[m, 0] = self.x0 + r
        B[m, 2] = np.abs(B[m, 2])
        m = B[:, 0] > self.x1 - r
        B[m, 0] = self.x1 - r
        B[m, 2] = -np.abs(B[m, 2])
        m = B[:, 1] < self.y0 + r
        B[m, 1] = self.y0 + r
        B[m, 3] = np.abs(B[m, 3])
        # bricks
        wall_bot = self.top + self.rows * self.bh
        for i in np.where(B[:, 1] - r < wall_bot)[0]:
            x, y, vx, vy = B[i]
            hv = self.cell(x, y + math.copysign(r, vy))
            if hv:
                self.destroy(*hv, x)
                B[i, 3] = -vy
                continue
            hh = self.cell(x + math.copysign(r, vx), y)
            if hh:
                self.destroy(*hh, x)
                B[i, 2] = -vx
        # floor + x2 zone
        zx0, zx1 = self.zone_x()
        splits = []
        for i in np.where(B[:, 1] > self.y1 - r)[0]:
            B[i, 1] = self.y1 - r
            B[i, 3] = -abs(B[i, 3])
            B[i, 2] += self.rng.uniform(-60, 60)
            if zx0 <= B[i, 0] <= zx1:
                splits.append(i)
            else:
                self.audio.add(self.t, "bounce", self.sfx.note(4), 0.25, pan_of(B[i, 0]))
        for i in splits:
            if len(self.balls) < self.max_balls:
                b = self.balls[i].copy()
                b[2] = -b[2] + self.rng.uniform(-90, 90)
                self.balls = np.vstack([self.balls, b])
                self.bhue = np.append(self.bhue, (self.bhue[i] + 0.37) % 1)
                self.trail = [np.vstack([tr, tr[i:i + 1]]) for tr in self.trail]
                self.zone_hits += 1
        if splits:
            self.counter = len(self.balls)
            self.pop = 1.0
            self.audio.add(self.t, "double", self.sfx.note(10) * (1 + 0.05 * min(self.zone_hits, 12)), 0.6,
                           pan_of(B[splits[0], 0]))
        # keep speed constant and avoid flat angles
        B = self.balls
        sp = np.sqrt(B[:, 2] ** 2 + B[:, 3] ** 2) + 1e-6
        B[:, 2:4] *= (self.speed / sp)[:, None]
        flat = np.abs(B[:, 3]) < self.speed * 0.35
        if flat.any():
            B[flat, 3] = np.sign(B[flat, 3] + 1e-6) * self.speed * 0.35
            B[flat, 2] = np.sign(B[flat, 2]) * math.sqrt(self.speed ** 2 * (1 - 0.35 ** 2))
        # particles
        if len(self.parts):
            P = self.parts
            P[:, 3] += 1400 * dt
            P[:, 0] += P[:, 2] * dt
            P[:, 1] += P[:, 3] * dt
            P[:, 4] -= dt * 0.9
            self.parts = P[P[:, 4] > 0]

    def draw(self, surf, font):
        x0, y0 = self.x0, self.top
        rows, cols = np.nonzero(self.alive)
        for rw, cl in zip(rows.tolist(), cols.tolist()):
            c = self.rowcol[rw]
            pygame.draw.rect(surf, c, (x0 + cl * self.cw + 2, y0 + rw * self.bh + 2, self.cw - 4, self.bh - 4),
                             border_radius=3)
        for x, y, vx, vy, life, rw in self.parts:
            pygame.draw.rect(surf, scale_col(self.rowcol[int(rw)], min(1, life)), (x - 4, y - 4, 8, 8))
        pygame.draw.rect(surf, (55, 60, 80), (self.x0 - 3, self.y0 - 3, self.x1 - self.x0 + 6,
                                               self.y1 - self.y0 + 6), 3, border_radius=6)
        zx0, zx1 = self.zone_x()
        zc = self.theme.accent
        pygame.draw.line(surf, zc, (zx0, self.y1 + 2), (zx1, self.y1 + 2), 9)
        text(surf, font, "x2", 38, zc, ((zx0 + zx1) / 2, self.y1 - 30), shadow=False)
        self.trail.append(self.balls[:, :2].copy())
        self.trail = self.trail[-(6 if len(self.balls) < 60 else 3):]
        cols_ = [self.theme.ball(self.bhue[i], self.t) for i in range(len(self.balls))]
        draw_balls(surf, self.balls, self.trail, cols_, self.br, self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"{self.counter}", s, (255, 255, 255), (cx - 150, 375))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx - 150, 445), shadow=False)
        text(surf, font, f"{self.left}", 96, (255, 255, 255), (cx + 150, 375))
        text(surf, font, "BRICKS LEFT", 30, (170, 175, 200), (cx + 150, 445), shadow=False)


# --------------------------------------------------------------------------- wave
class WaveScene(Scene):
    """Pendulum wave seen from above: row k swings (base+k) times before all rows
    line up again at time T."""
    mode = "wave"
    show_bar = False

    def __init__(self, seed, theme, sfx):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.n = r.randint(16, 24)
        self.T = r.uniform(FINISH_LO + 0.5, FINISH_HI - 1.0)
        self.base = r.randint(16, 22)
        self.freq = np.array([(self.base + k) / self.T for k in range(self.n)])
        self.ys = np.linspace(560, 1480, self.n)
        self.A = 380.0
        self.br = int(min(22, (self.ys[1] - self.ys[0]) * 0.42))
        self.cols = [theme.grad(k / (self.n - 1)) for k in range(self.n)]
        self.snake = r.random() < 0.7
        self.sound_right = r.random() < 0.5
        self.last_side = np.zeros(self.n)
        self.glow = np.zeros((self.n, 2))
        self.trail = []
        self.cycles = 0
        self.pick_text(self.n)
        self.counter = self.n

    def xs(self, t):
        return W / 2 + self.A * np.sin(2 * np.pi * self.freq * t)

    def progress(self):
        return min(1.0, self.t / self.T)

    def finished(self):
        return self.t >= self.T

    def step(self, dt):
        ph = (2 * np.pi * self.freq * self.t) % (2 * np.pi)
        # extremes at phase pi/2 (right) and 3pi/2 (left)
        side = np.where(np.sin(ph) > 0, 1, -1) * (np.abs(np.cos(ph)) < 0.12)
        for k in np.where((side != 0) & (side != self.last_side))[0]:
            right = side[k] > 0
            self.glow[k, 1 if right else 0] = 1.0
            if right == self.sound_right:  # one side only, so the notes stay calm
                self.audio.add(self.t, "hit", self.sfx.note(self.n - 1 - k + 2), 0.5,
                               0.6 if right else -0.6)
        self.last_side = np.where(side != 0, side, self.last_side)
        self.glow = np.maximum(0, self.glow - dt * 4)

    def draw(self, surf, font):
        xs = self.xs(self.t)
        pts = np.stack([xs, self.ys], 1)
        for k in range(self.n):
            c = self.cols[k]
            pygame.draw.line(surf, scale_col(c, 0.18), (W / 2 - self.A, self.ys[k]), (W / 2 + self.A, self.ys[k]), 2)
            for s, xw in ((0, W / 2 - self.A - self.br - 8), (1, W / 2 + self.A + self.br + 8)):
                g = self.glow[k, s]
                pygame.draw.circle(surf, scale_col(c, 0.25 + 0.75 * g), (xw, self.ys[k]), 5 + int(5 * g))
        pygame.draw.line(surf, (45, 48, 66), (W / 2, self.ys[0] - 40), (W / 2, self.ys[-1] + 40), 2)
        self.trail.append(pts.copy())
        self.trail = self.trail[-7:]
        if self.snake:
            for k, tr in enumerate(self.trail[:-1]):
                f = (k + 1) / len(self.trail) * 0.35
                pygame.draw.lines(surf, scale_col(self.theme.accent, f), False, tr.tolist(), 2)
            pygame.draw.lines(surf, scale_col(self.theme.accent, 0.7), False, pts.tolist(), 3)
        draw_balls(surf, pts, self.trail, self.cols, self.br, self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            # no countdown / timer on screen: it tells viewers how long the video is
            text(surf, font, self.question, 60, (255, 255, 255), (cx, 300))
        else:
            text(surf, font, self.win_msg, 110, self.theme.accent, (cx, 300))


# --------------------------------------------------------------------------- shared (week 2)
def burst_parts(rng, x, y, col, k=8, sp=(150, 480), up=150):
    out = []
    for _ in range(k):
        a = rng.uniform(0, 6.28)
        s = rng.uniform(*sp)
        out.append([x, y, math.cos(a) * s, math.sin(a) * s - up, 1.0, col])
    return out


def step_parts(parts, dt, g=1400, decay=0.9):
    for p in parts:
        p[3] += g * dt
        p[0] += p[2] * dt
        p[1] += p[3] * dt
        p[4] -= dt * decay
    return [p for p in parts if p[4] > 0]


def draw_parts(surf, parts, size=4):
    for x, y, vx, vy, life, col in parts:
        pygame.draw.circle(surf, scale_col(col, min(1.0, life)), (x, y), size)


def seg_dist(P, a, b):
    """distance from points P (n,2) to segment a-b"""
    ab = b - a
    t = np.clip(((P - a) @ ab) / (ab @ ab + 1e-9), 0, 1)
    q = a + t[:, None] * ab
    return np.sqrt(((P - q) ** 2).sum(1))


def in_poly(xs, ys, poly):
    """vectorised even-odd point in polygon"""
    inside = np.zeros(xs.shape, bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cond = ((y1 > ys) != (y2 > ys))
        xint = (x2 - x1) * (ys - y1) / ((y2 - y1) + 1e-12) + x1
        inside ^= cond & (xs < xint)
    return inside


# --------------------------------------------------------------------------- gears
def gear_poly(c, rb, rt, teeth, ang):
    pts = []
    m = teeth * 4
    for k in range(m):
        a = ang + k * 2 * math.pi / m
        rr = rt if (k % 4) in (1, 2) else rb
        pts.append((c[0] + rr * math.cos(a), c[1] + rr * math.sin(a)))
    return pts


class GearsScene(Scene):
    """Balls drop onto two spinning gears. A ball that falls into the gap where the
    teeth meet is caught and comes out as 2 balls (x2) into the ring below; any other
    ball is flung off the gears and missed. When the ring is full it bursts."""
    mode = "gears"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.cy = 880.0
        self.rb, self.rt = 146.0, 176.0
        self.off = 170.0
        self.gc = [np.array([540 - self.off, self.cy]), np.array([540 + self.off, self.cy])]
        self.spin = [-1, 1]  # left gear's top moves left, right gear's top moves right
        self.teeth = r.randint(10, 13)
        self.omega = r.uniform(1.0, 1.4)
        self.ang0 = r.random() * 6.28
        self.ring_c = np.array([540.0, 1340.0])
        self.ring_R = 200.0
        self.target = n or r.randint(100, 120)
        self.fill = 0
        self.g = 1700.0
        self.br = 12
        self.balls = []  # [x, y, vx, vy, state, hue]  state 0 drop, 1 doubled, 2 missed
        self.drop_amp = r.uniform(250, 330)
        self.drop_sp = r.uniform(0.7, 1.0)
        self.drop_ph = r.random() * 6.28
        self.rate0 = r.uniform(1.4, 1.8)
        self.rate1 = r.uniform(0.085, 0.11)
        self.acc = 0.6  # first ball right away
        self.caught = 0
        self.missed = 0
        self.parts = []
        self.frags = []
        self.splash = 0.0
        self.pick_text(self.target)

    def drop_x(self):
        return 540 + self.drop_amp * math.sin(self.t * self.drop_sp + self.drop_ph)

    def progress(self):
        return self.fill / self.target

    def finished(self):
        return self.fill >= self.target

    def gear_ang(self, k):
        a = self.ang0 + self.omega * self.t
        return a if k == 0 else -a + math.pi / self.teeth

    def on_finish(self):
        super().on_finish()
        self.audio.add(self.t, "shatter", self.sfx.note(2), 1.1, 0)
        c = self.ring_c
        for k in range(36):
            a = k / 36 * 6.28
            sp = self.rng.uniform(300, 700)
            self.frags.append([c[0] + math.cos(a) * self.ring_R, c[1] + math.sin(a) * self.ring_R,
                               math.cos(a) * sp, math.sin(a) * sp - 300, a, self.rng.uniform(-6, 6), 1.0])
        for k in range(160):
            a = self.rng.uniform(0, 6.28)
            rr = self.rng.uniform(0, self.ring_R * 0.9)
            sp = self.rng.uniform(250, 900)
            col = self.theme.ball(self.rng.random(), self.t)
            self.parts.append([c[0] + math.cos(a) * rr, c[1] + math.sin(a) * rr, math.cos(a) * sp,
                               math.sin(a) * sp - 400, 1.6, col])
        self.fill = self.target

    def step(self, dt):
        r = self.br
        if self.done_at is None:
            rate = self.rate0 + self.rate1 * self.t
            self.acc += rate * dt
            while self.acc >= 1:
                self.acc -= 1
                self.balls.append([self.drop_x() + self.rng.uniform(-6, 6), 600.0,
                                   self.rng.uniform(-40, 40), 120.0, 0, self.rng.random()])
        keep = []
        for b in self.balls:
            b[3] += self.g * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[4] == 0:
                # caught in the nip?
                if abs(b[0] - 540) < 24 and b[1] > self.cy - 92:
                    self.caught += 1
                    self.counter = self.caught
                    self.pop = 1.0
                    for s in (-1, 1):
                        keep.append([540 + s * 10, self.cy + 60, s * self.rng.uniform(70, 170),
                                     self.rng.uniform(150, 260), 1, (b[5] + (0.37 if s > 0 else 0)) % 1])
                    self.audio.add(self.t, "double", self.sfx.note(9) * (1 + 0.004 * min(self.caught, 90)), 0.6, 0)
                    continue
                for k in (0, 1):
                    c = self.gc[k]
                    dx, dy = b[0] - c[0], b[1] - c[1]
                    dist = math.hypot(dx, dy)
                    if dist < self.rt + r:
                        nx, ny = dx / dist, dy / dist
                        b[0], b[1] = c[0] + nx * (self.rt + r), c[1] + ny * (self.rt + r)
                        vn = b[2] * nx + b[3] * ny
                        if vn < 0:
                            b[2] -= 1.55 * vn * nx
                            b[3] -= 1.55 * vn * ny
                            tx, ty = -ny, nx
                            surf_v = self.spin[k] * self.omega * self.rt * 1.6
                            vt = b[2] * tx + b[3] * ty
                            dv = (surf_v - vt) * 0.5
                            b[2] += dv * tx
                            b[3] += dv * ty
                            if abs(vn) > 250:
                                self.audio.add(self.t, "bounce", self.sfx.note(5), 0.25, pan_of(b[0]))
                if b[1] > self.cy + 40:
                    b[4] = 2
                    self.missed += 1
            elif b[4] == 1:
                d = math.hypot(b[0] - self.ring_c[0], b[1] - self.ring_c[1])
                if d < self.ring_R - r * 2 and b[1] > self.ring_c[1] - self.ring_R + 40:
                    if self.done_at is None:
                        self.fill += 1
                        self.splash = 1.0
                        k = int(self.fill / self.target * 14)
                        self.audio.add(self.t, "hit", self.sfx.note(k + 2), 0.55, pan_of(b[0]))
                    continue
            if b[1] > H + 40:
                continue
            keep.append(b)
        self.balls = keep
        self.parts = step_parts(self.parts, dt, 1300, 0.7)
        for f in self.frags:
            f[3] += 1300 * dt
            f[0] += f[2] * dt
            f[1] += f[3] * dt
            f[4] += f[5] * dt
            f[6] -= dt * 0.6
        self.frags = [f for f in self.frags if f[6] > 0]
        self.splash = max(0.0, self.splash - dt * 3)

    def level_y(self):
        """liquid surface height for the current fill (area fraction -> height)"""
        f = min(1.0, self.fill / self.target)
        lo, hi = -1.0, 1.0
        for _ in range(30):  # solve segment area fraction
            m = (lo + hi) / 2
            a = (math.acos(-m) - (-m) * math.sqrt(1 - m * m)) / math.pi
            if a < f:
                lo = m
            else:
                hi = m
        h = (lo + hi) / 2
        return self.ring_c[1] + self.ring_R - (h + 1) * self.ring_R

    def draw(self, surf, font):
        th = self.theme
        # dropper
        dx = self.drop_x()
        if self.done_at is None:
            pygame.draw.polygon(surf, th.accent, [(dx - 34, 560), (dx + 34, 560), (dx + 12, 590), (dx - 12, 590)], 3)
        # ring + liquid
        c, R = self.ring_c, self.ring_R
        if self.done_at is None:
            ly = self.level_y()
            liq = pygame.Surface((W, H), pygame.SRCALPHA)
            col = th.ball(0.5, self.t, 0.03)
            pygame.draw.circle(liq, (*scale_col(col, 0.55), 170), c, R - 8)
            liq.fill((0, 0, 0, 0), (0, 0, W, int(ly)))
            wob = 6 + 10 * self.splash
            pts = [(x, ly + math.sin(x * 0.03 + self.t * 5) * wob) for x in range(int(c[0] - R), int(c[0] + R) + 1, 12)]
            surf.blit(liq, (0, 0))
            for i in range(len(pts) - 1):
                if math.hypot(pts[i][0] - c[0], pts[i][1] - c[1]) < R - 8:
                    pygame.draw.line(surf, (255, 255, 255), pts[i], pts[i + 1], 3)
            pygame.draw.circle(surf, th.grad(0.2), c, R, 7)
            pygame.draw.circle(surf, scale_col(th.grad(0.2), 0.5), c, R + 10, 2)
            self.pct_pos = (c[0], c[1] - 10)
        for f in self.frags:
            x, y, vx, vy, a, av, life = f
            d = 22
            pygame.draw.line(surf, scale_col(th.grad(0.2), min(1, life)), (x - math.cos(a + 1.57) * d, y - math.sin(a + 1.57) * d),
                             (x + math.cos(a + 1.57) * d, y + math.sin(a + 1.57) * d), 7)
        # gears
        for k in (0, 1):
            col = th.grad(0.15 + 0.7 * k)
            pts = gear_poly(self.gc[k], self.rb, self.rt, self.teeth, self.gear_ang(k))
            pygame.draw.polygon(surf, scale_col(col, 0.18), pts)
            pygame.draw.polygon(surf, col, pts, 4)
            pygame.draw.circle(surf, col, self.gc[k], 46, 4)
            a = self.gear_ang(k)
            for s in range(5):
                aa = a + s * 2 * math.pi / 5
                p1 = (self.gc[k][0] + math.cos(aa) * 46, self.gc[k][1] + math.sin(aa) * 46)
                p2 = (self.gc[k][0] + math.cos(aa) * (self.rb - 14), self.gc[k][1] + math.sin(aa) * (self.rb - 14))
                pygame.draw.line(surf, scale_col(col, 0.7), p1, p2, 4)
            pygame.draw.circle(surf, (255, 255, 255), self.gc[k], 12)
        # x2 marker at the nip
        text(surf, font, "x2", 40, th.accent, (540, self.cy - 140), shadow=False)
        for b in self.balls:
            col = th.ball(b[5], self.t)
            if b[4] == 2:
                col = scale_col((150, 150, 165), 0.6)
            draw_ball(surf, (b[0], b[1]), self.br, col, th.ball_style)
        draw_parts(surf, self.parts, 7)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, f"{int(100 * self.fill / self.target)}%", 84, (255, 255, 255), self.ring_c - (0, 10))
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(90 * (1 + 0.25 * self.pop))
        text(surf, font, f"{self.caught}", s, (255, 255, 255), (cx - 170, 375))
        text(surf, font, "CAUGHT = 2X", 30, (170, 175, 200), (cx - 170, 445), shadow=False)
        text(surf, font, f"{self.missed}", 90, (200, 200, 215), (cx + 170, 375))
        text(surf, font, "MISSED", 30, (170, 175, 200), (cx + 170, 445), shadow=False)


# --------------------------------------------------------------------------- galton board
class GaltonScene(Scene):
    """1000 balls fall through rows of pins (50/50 left or right at each pin) and
    pile up into a bell curve."""
    mode = "galton"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.N = n or 1000
        self.rows = 12
        self.dx, self.dy = 64.0, 40.0
        self.top_y = 610.0
        self.cx = 540.0
        self.br = 5
        self.nb = self.rows + 1
        self.bx0 = self.cx - self.nb * self.dx / 2
        self.bin_top = self.top_y + self.rows * self.dy + 20
        self.bin_bot = 1560.0
        self.t_row = r.uniform(0.10, 0.12)
        self.spawn_T = r.uniform(58.5, 62.0) - (0.25 + self.rows * self.t_row + 0.45)
        self.g = 2400.0
        rng = np.random.default_rng(seed)
        self.path = (rng.random((self.N, self.rows)) < 0.5).astype(int)
        self.cum = np.concatenate([np.zeros((self.N, 1), int), np.cumsum(self.path, 1)], 1)
        self.t0 = np.arange(self.N) * (self.spawn_T / self.N)
        self.last_row = np.full(self.N, -1)
        self.slot = np.full(self.N, -1)
        self.state = np.zeros(self.N, int)  # 0 waiting, 1 pins, 2 falling, 3 settled
        self.fall_t = np.zeros(self.N)
        self.counts = np.zeros(self.nb, int)
        self.landed = 0
        self.glow = np.zeros((self.rows, self.rows))
        self.layer = None
        self.new_settled = []
        self.ball_hue = rng.random(self.N)
        self.pick_text(self.N)
        self.counter = 0

    def bin_col(self, j):
        return self.theme.grad(j / (self.nb - 1))

    def progress(self):
        return self.landed / self.N

    def finished(self):
        return self.landed >= self.N

    def pin_xy(self, k, j):
        return self.cx + (j - k / 2) * self.dx, self.top_y + k * self.dy

    def slot_xy(self, j, s):
        per = 6
        L, c = divmod(s, per)
        x = self.bx0 + j * self.dx + 2 + self.br + c * (2 * self.br) - (0 if L % 2 == 0 else 0)
        y = self.bin_bot - self.br - L * (2 * self.br)
        return x + 1, y

    def pos(self, i, now):
        tau = now - self.t0[i] - 0.25
        if tau < 0:  # dropping from the funnel to the first pin
            u = 1 + tau / 0.25
            return self.cx, self.top_y - 70 + 70 * u * u - 5 - self.br
        k = int(tau / self.t_row)
        if k >= self.rows:
            return None
        u = tau / self.t_row - k
        x0, y0 = self.pin_xy(k, self.cum[i, k])
        d = 1 if self.path[i, k] else -1
        x = x0 + d * self.dx / 2 * u
        y = y0 + self.dy * u * u - 16 * math.sin(math.pi * u) * (1 - u) - 5 - self.br
        return x, y

    def step(self, dt):
        now = self.t + dt
        idx = np.where((self.state < 3) & (self.t0 <= now))[0]
        for i in idx:
            st = self.state[i]
            if st == 0:
                self.state[i] = 1
                st = 1
            if st == 1:
                tau = now - self.t0[i] - 0.25
                k = int(tau / self.t_row) if tau >= 0 else -1
                if k > self.last_row[i] and 0 <= k < self.rows:
                    self.last_row[i] = k
                    j = self.cum[i, k]
                    self.glow[k, j] = 1.0
                    if self.rng.random() < 0.18:
                        self.audio.add(self.t, "bounce", self.sfx.note(12 - k // 2), 0.12,
                                       pan_of(self.pin_xy(k, j)[0]))
                if k >= self.rows:
                    j = self.cum[i, self.rows]
                    self.slot[i] = self.counts[j]
                    self.counts[j] += 1
                    self.state[i] = 2
                    self.fall_t[i] = now
            elif st == 2:
                j = self.cum[i, self.rows]
                sx, sy = self.slot_xy(j, self.slot[i])
                y0 = self.top_y + self.rows * self.dy - 5 - self.br
                tt = now - self.fall_t[i]
                y = y0 + 300 * tt + 0.5 * self.g * tt * tt
                if y >= sy:
                    self.state[i] = 3
                    self.landed += 1
                    self.counter = self.landed
                    self.new_settled.append(i)
                    self.audio.add(self.t, "hit", self.sfx.note(j + 2), 0.35, pan_of(sx))
        self.glow = np.maximum(0, self.glow - dt * 5)

    def on_finish(self):
        super().on_finish()

    def draw(self, surf, font):
        th = self.theme
        if self.layer is None:
            self.layer = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in self.new_settled:
            j = self.cum[i, self.rows]
            sx, sy = self.slot_xy(j, self.slot[i])
            pygame.draw.circle(self.layer, self.bin_col(j), (sx, sy), self.br)
        self.new_settled = []
        # funnel
        pygame.draw.lines(surf, (90, 95, 120), False, [(self.cx - 120, 520), (self.cx - 18, self.top_y - 60),
                                                         (self.cx - 18, self.top_y - 40)], 4)
        pygame.draw.lines(surf, (90, 95, 120), False, [(self.cx + 120, 520), (self.cx + 18, self.top_y - 60),
                                                         (self.cx + 18, self.top_y - 40)], 4)
        # pins
        for k in range(self.rows):
            col = th.grad(k / (self.rows - 1))
            for j in range(k + 1):
                x, y = self.pin_xy(k, j)
                g = self.glow[k, j]
                pygame.draw.circle(surf, scale_col(col, 0.55 + 0.45 * g), (x, y), 5 + int(3 * g))
        # bins
        for j in range(self.nb + 1):
            x = self.bx0 + j * self.dx
            pygame.draw.line(surf, (60, 64, 86), (x, self.bin_top), (x, self.bin_bot), 2)
        pygame.draw.line(surf, (60, 64, 86), (self.bx0, self.bin_bot + 2), (self.bx0 + self.nb * self.dx, self.bin_bot + 2), 3)
        surf.blit(self.layer, (0, 0))
        # moving balls
        now = self.t
        for i in np.where((self.state == 1) | (self.state == 2))[0]:
            if self.state[i] == 1:
                p = self.pos(i, now)
                if p is None:
                    continue
            else:
                j = self.cum[i, self.rows]
                y0 = self.top_y + self.rows * self.dy - 5 - self.br
                tt = now - self.fall_t[i]
                bx = self.cx + (j - self.rows / 2) * self.dx
                sx, sy = self.slot_xy(j, self.slot[i])
                p = (bx + (sx - bx) * min(1.0, tt / 0.25), y0 + 300 * tt + 0.5 * self.g * tt * tt)
            pygame.draw.circle(surf, th.ball(self.ball_hue[i], now), p, self.br + 1)
            pygame.draw.circle(surf, (255, 255, 255), p, 2)
        # bell curve at the end
        if self.done_at is not None:
            a = min(1.0, (self.t - self.done_at) / 0.8)
            mu = self.rows / 2
            sd = math.sqrt(self.rows) / 2
            pts = []
            for k in range(161):
                xj = -0.5 + k / 160 * self.nb
                dens = self.N / (sd * math.sqrt(2 * math.pi)) * math.exp(-((xj - mu) ** 2) / (2 * sd * sd))
                h = dens / 6 * (2 * self.br)
                pts.append((self.bx0 + (xj + 0.5) * self.dx - self.dx / 2 + self.dx / 2, self.bin_bot - h))
            n = max(2, int(len(pts) * a))
            pygame.draw.lines(surf, (255, 255, 255), False, pts[:n], 6)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        text(surf, font, f"{self.landed}", 96, (255, 255, 255), (cx, 375))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx, 445), shadow=False)


# --------------------------------------------------------------------------- planet merge
PLANETS = [("MOON", 24, (205, 210, 225)), ("MERCURY", 31, (200, 165, 130)), ("MARS", 40, (240, 100, 60)),
           ("VENUS", 50, (250, 210, 120)), ("EARTH", 62, (70, 150, 255)), ("NEPTUNE", 76, (80, 110, 255)),
           ("URANUS", 92, (130, 235, 240)), ("SATURN", 111, (240, 205, 135)), ("JUPITER", 134, (230, 160, 100)),
           ("SUN", 168, (255, 200, 40))]


def draw_planet(surf, k, x, y, r, t=0.0, dim=False):
    name, _, col = PLANETS[k]
    if dim:
        pygame.draw.circle(surf, (40, 42, 58), (x, y), r)
        pygame.draw.circle(surf, (90, 94, 120), (x, y), r, 2)
        return
    if k == 9:  # sun: rays
        for a in range(16):
            aa = a / 16 * 6.28 + t * 0.6
            l = r * (1.22 + 0.06 * math.sin(t * 5 + a))
            pygame.draw.line(surf, (255, 150, 30), (x + math.cos(aa) * r * 0.9, y + math.sin(aa) * r * 0.9),
                             (x + math.cos(aa) * l, y + math.sin(aa) * l), max(2, int(r * 0.07)))
    pygame.draw.circle(surf, scale_col(col, 0.45), (x, y), r)
    pygame.draw.circle(surf, scale_col(col, 0.75), (x - r * 0.12, y - r * 0.12), r * 0.78)
    if k == 4:  # earth: land
        pygame.draw.circle(surf, (60, 200, 110), (x - r * 0.3, y - r * 0.1), r * 0.32)
        pygame.draw.circle(surf, (60, 200, 110), (x + r * 0.32, y + r * 0.3), r * 0.25)
    if k == 8:  # jupiter: bands
        for b in (-0.45, -0.1, 0.3):
            pygame.draw.line(surf, (190, 110, 70), (x - r * math.sqrt(1 - b * b) * 0.9, y + b * r),
                             (x + r * math.sqrt(1 - b * b) * 0.9, y + b * r), max(2, int(r * 0.1)))
    pygame.draw.circle(surf, col, (x, y), r, max(2, int(r * 0.09)))
    pygame.draw.circle(surf, (255, 255, 255), (x - r * 0.35, y - r * 0.35), max(2, r * 0.13))
    if k == 7:  # saturn ring
        rect = pygame.Rect(0, 0, r * 2.9, r * 0.8)
        rect.center = (x, y)
        pygame.draw.ellipse(surf, (255, 230, 170), rect, max(2, int(r * 0.08)))


class PlanetsScene(Scene):
    """Merge game with physics: two equal planets that touch merge into the next one
    (Moon -> Mercury -> ... -> Jupiter -> Sun). What's waiting at the top?"""
    mode = "planets"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.x0, self.x1 = 110.0, 970.0
        self.y0, self.y1 = 600.0, 1560.0
        self.g = 1700.0
        self.drop_iv = r.uniform(0.75, 0.9)
        self.big_p = r.uniform(0.35, 0.5)
        self.cap = 4
        self.B = []  # [x, y, vx, vy, tier, age]
        for k in range(4):  # a few planets already falling on frame 1
            tier = r.choice([0, 0, 1, 2])
            self.B.append([r.uniform(250, 830), r.uniform(700, 1300), r.uniform(-100, 100), 300.0, tier, 1.0])
        self.next_t = 0.35
        self.hand_x = 540.0
        self.next_tier = 0
        self.target_x = 540.0
        self.best = max(b[4] for b in self.B)
        self.merges = 0
        self.parts = []
        self.rings = []  # merge shock rings [x, y, r, life, col]
        self.choose_next()
        self.pick_text(10)
        self.question = self.trng.choice(["What's waiting at the top?", "Can they make the Sun?",
                                          "What comes after Jupiter?"])

    def progress(self):
        return self.best / 9

    def finished(self):
        return self.best >= 9

    def choose_next(self):
        r = self.rng
        cand = [b for b in self.B if b[4] <= self.cap]
        if cand and r.random() < 0.9:
            if r.random() < self.big_p:
                b = max(cand, key=lambda b: (b[4], -b[1]))
            else:
                b = min(cand, key=lambda b: b[1] - PLANETS[b[4]][1])
            self.next_tier = b[4]
            self.target_x = b[0] + r.uniform(-10, 10)
        else:
            self.next_tier = r.choice([0, 0, 1, 1, 2])
            self.target_x = r.uniform(self.x0 + 80, self.x1 - 80)
        rr = PLANETS[self.next_tier][1]
        self.target_x = min(max(self.target_x, self.x0 + rr), self.x1 - rr)

    def step(self, dt):
        r = self.rng
        if self.done_at is None:
            self.hand_x += (self.target_x - self.hand_x) * min(1, dt * 14)
            if self.t >= self.next_t:
                self.next_t = self.t + self.drop_iv
                rr = PLANETS[self.next_tier][1]
                self.B.append([self.hand_x, self.y0 + rr + 2, 0.0, 200.0, self.next_tier, 0.0])
                self.choose_next()
        B = self.B
        for b in B:
            b[3] += self.g * dt
            b[2] *= 0.999
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[5] += dt
        n = len(B)
        merged = set()
        new = []
        for it in range(3):
            for i in range(n):
                bi = B[i]
                ri = PLANETS[bi[4]][1]
                for j in range(i + 1, n):
                    bj = B[j]
                    rj = PLANETS[bj[4]][1]
                    dx, dy = bj[0] - bi[0], bj[1] - bi[1]
                    rs = ri + rj
                    same = bi[4] == bj[4]
                    if not same and (abs(dx) > rs or abs(dy) > rs):
                        continue
                    d2 = dx * dx + dy * dy
                    d = math.sqrt(d2) + 1e-6
                    if same and it == 0 and i not in merged and j not in merged:
                        f = (1500 if d < rs * 2 else 700) * dt  # equal planets pull together
                        bi[2] += dx / d * f
                        bi[3] += dy / d * f
                        bj[2] -= dx / d * f
                        bj[3] -= dy / d * f
                    if d < rs:
                        if same and bi[4] < 9 and i not in merged and j not in merged and bi[5] > 0.05 and bj[5] > 0.05:
                            merged.add(i)
                            merged.add(j)
                            new.append(((bi[0] + bj[0]) / 2, (bi[1] + bj[1]) / 2, (bi[2] + bj[2]) / 2,
                                        (bi[3] + bj[3]) / 2, bi[4] + 1))
                            continue
                        nx, ny = dx / d, dy / d
                        mi, mj = ri * ri, rj * rj
                        ov = rs - d
                        bi[0] -= nx * ov * mj / (mi + mj)
                        bi[1] -= ny * ov * mj / (mi + mj)
                        bj[0] += nx * ov * mi / (mi + mj)
                        bj[1] += ny * ov * mi / (mi + mj)
                        rv = (bj[2] - bi[2]) * nx + (bj[3] - bi[3]) * ny
                        if rv < 0:
                            imp = -1.25 * rv / (1 / mi + 1 / mj)
                            bi[2] -= imp / mi * nx
                            bi[3] -= imp / mi * ny
                            bj[2] += imp / mj * nx
                            bj[3] += imp / mj * ny
            for b in B:
                rr = PLANETS[b[4]][1]
                if b[0] < self.x0 + rr:
                    b[0] = self.x0 + rr
                    b[2] = abs(b[2]) * 0.3
                if b[0] > self.x1 - rr:
                    b[0] = self.x1 - rr
                    b[2] = -abs(b[2]) * 0.3
                if b[1] > self.y1 - rr:
                    b[1] = self.y1 - rr
                    b[3] = -abs(b[3]) * 0.2
                    b[2] *= 0.98
                if b[1] < self.y0 + rr - 60:
                    b[1] = self.y0 + rr - 60
                    b[3] = abs(b[3])
        if merged:
            self.B = [b for k, b in enumerate(B) if k not in merged]
            for x, y, vx, vy, tier in new:
                self.B.append([x, y, vx, vy - 120, tier, 0.0])
                self.merges += 1
                self.counter = self.merges
                self.pop = 1.0
                col = PLANETS[tier][2]
                self.rings.append([x, y, PLANETS[tier][1], 1.0, col])
                self.parts += burst_parts(self.rng, x, y, col, 6 + tier)
                if tier > self.best:
                    self.best = tier
                    self.flash = max(self.flash, 0.5)
                    self.audio.add(self.t, "double", self.sfx.note(tier + 6), 0.7, pan_of(x))
                if tier >= 6:
                    self.audio.add(self.t, "shatter", self.sfx.note(tier - 4), 0.6, pan_of(x))
                else:
                    self.audio.add(self.t, "snap", self.sfx.note(tier * 2 + 1), 0.75, pan_of(x))
        for b in self.B:
            if b[5] < dt * 1.5 and b[4] <= 5 and b[1] < self.y0 + 200:
                pass
        self.parts = step_parts(self.parts, dt, 900, 1.1)
        for g in self.rings:
            g[2] += 260 * dt
            g[3] -= dt * 2.2
        self.rings = [g for g in self.rings if g[3] > 0]

    def draw(self, surf, font):
        pygame.draw.rect(surf, (55, 60, 80), (self.x0 - 4, self.y0 - 4, self.x1 - self.x0 + 8, self.y1 - self.y0 + 8),
                         3, border_radius=8)
        if self.done_at is None:
            rr = PLANETS[self.next_tier][1]
            pygame.draw.line(surf, (70, 74, 96), (self.hand_x, self.y0 + 2 * rr + 10), (self.hand_x, self.y1), 1)
            draw_planet(surf, self.next_tier, self.hand_x, self.y0 + rr - 40 + 40, rr, self.t)
        for b in sorted(self.B, key=lambda b: b[4]):
            draw_planet(surf, b[4], b[0], b[1], PLANETS[b[4]][1], self.t)
        for x, y, rr, life, col in self.rings:
            pygame.draw.circle(surf, scale_col(col, life), (x, y), rr, 4)
        draw_parts(surf, self.parts, 5)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        # evolution ladder
        xs = np.linspace(110, 970, 10)
        for k in range(10):
            rr = 14 + k * 2.2
            if k <= self.best:
                draw_planet(surf, k, xs[k], 400, rr, self.t)
            else:
                draw_planet(surf, k, xs[k], 400, rr, dim=True)
                text(surf, font, "?", int(rr * 1.4), (150, 155, 185), (xs[k], 400), shadow=False)
            if k < 9:
                pygame.draw.line(surf, (70, 74, 96), (xs[k] + rr + 4, 400), (xs[k + 1] - rr - 8, 400), 2)
        name = PLANETS[self.best][0]
        s = int(52 * (1 + 0.2 * self.pop))
        text(surf, font, name, s, PLANETS[self.best][2], (cx, 490))


# --------------------------------------------------------------------------- harp (strings B)
class HarpScene(Scene):
    """Vertical rainbow strings, low notes on the left, high on the right. The balls
    start in the middle and snap their way out, so every string plays its own note."""
    mode = "harp"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.x0, self.x1 = 130.0, 950.0
        self.y0, self.y1 = 540.0, 1560.0
        self.n = n or r.randint(230, 270)
        self.xs = np.linspace(self.x0 + 6, self.x1 - 6, self.n)
        mid = (self.x0 + self.x1) / 2
        self.L = int(np.searchsorted(self.xs, mid - 40)) - 1
        self.R = int(np.searchsorted(self.xs, mid + 40))
        self.total = self.L + 1 + self.n - self.R
        self.cols = [theme.grad(i / (self.n - 1)) for i in range(self.n)]
        self.steps = r.choice([15, 17, 19])
        self.g = r.uniform(1500, 1800)
        self.br = 13
        self.vx = r.uniform(430, 520)
        self.add_every = r.randint(44, 52)
        self.balls = np.array([[mid, 900.0, r.choice([-1, 1]) * self.vx, -300.0]])
        self.bhue = np.array([r.random()])
        self.trail = [self.balls[:, :2].copy()]
        self.ropes = Ropes(self.x0, self.x1, self.y0, self.y1, self.g * 0.12)
        self.snapped = 0
        self.pick_text(self.total)

    def left(self):
        return self.total - self.snapped

    def progress(self):
        return self.snapped / self.total

    def finished(self):
        return self.snapped >= self.total

    def note(self, i):
        return self.sfx.note(int(i / (self.n - 1) * self.steps) - 2)

    def snap(self, i, y, vx):
        x = self.xs[i]
        col = self.cols[i]
        y = min(max(y, self.y0 + 30), self.y1 - 30)
        self.ropes.add_seg((x, self.y0), (x, y), col, (vx * 0.5, 0))
        self.ropes.add_seg((x, self.y1), (x, y), col, (vx * 0.5, 0))
        self.audio.add(self.t, "snap", self.note(i), 0.8, pan_of(x))
        self.snapped += 1
        if self.snapped % self.add_every == 0 and len(self.balls) < 60:
            b = self.balls[0].copy()
            b[0] = (self.x0 + self.x1) / 2 if self.L >= 0 and self.R < self.n else b[0]
            b[1] = self.rng.uniform(800, 1200)
            b[2] = self.rng.choice([-1, 1]) * self.vx
            b[3] = -self.rng.uniform(200, 600)
            self.balls = np.vstack([self.balls, b])
            self.bhue = np.append(self.bhue, self.rng.random())
            self.trail = [np.vstack([tr, b[None, :2]]) for tr in self.trail]
            self.counter = len(self.balls)
            self.pop = 1.0

    def step(self, dt):
        B = self.balls
        r = self.br
        B[:, 3] += self.g * dt
        B[:, 0] += B[:, 2] * dt
        B[:, 1] += B[:, 3] * dt
        m = B[:, 1] > self.y1 - r
        if m.any():
            for i in np.where(m)[0]:
                B[i, 1] = self.y1 - r
                h = self.rng.uniform(520, 900)
                B[i, 3] = -math.sqrt(2 * self.g * h)
        m = B[:, 1] < self.y0 + r
        B[m, 1] = self.y0 + r
        B[m, 3] = np.abs(B[m, 3])
        lw = self.xs[self.L] if self.L >= 0 else self.x0
        rw = self.xs[self.R] if self.R < self.n else self.x1
        for i in range(len(B)):
            if B[i, 2] < 0 and B[i, 0] - r <= lw:
                if self.L >= 0:
                    self.snap(self.L, B[i, 1], B[i, 2])
                    self.L -= 1
                B[i, 0] = lw + r
                B[i, 2] = abs(B[i, 2])
                lw = self.xs[self.L] if self.L >= 0 else self.x0
            elif B[i, 2] > 0 and B[i, 0] + r >= rw:
                if self.R < self.n:
                    self.snap(self.R, B[i, 1], B[i, 2])
                    self.R += 1
                B[i, 0] = rw - r
                B[i, 2] = -abs(B[i, 2])
                rw = self.xs[self.R] if self.R < self.n else self.x1
        self.balls = self.balls  # rows may have been added in snap()
        self.ropes.step(dt)

    def draw(self, surf, font):
        for i in list(range(0, self.L + 1)) + list(range(self.R, self.n)):
            x = self.xs[i]
            front = i == self.L or i == self.R
            pygame.draw.line(surf, self.cols[i] if front else scale_col(self.cols[i], 0.42),
                             (x, self.y0), (x, self.y1), 3 if front else 1)
        self.ropes.draw(surf, 3)
        pygame.draw.rect(surf, (55, 60, 80), (self.x0 - 3, self.y0 - 3, self.x1 - self.x0 + 6, self.y1 - self.y0 + 6), 3,
                         border_radius=6)
        self.trail.append(self.balls[:, :2].copy())
        self.trail = self.trail[-6:]
        cols = [self.theme.ball(self.bhue[i], self.t) for i in range(len(self.balls))]
        draw_balls(surf, self.balls, self.trail, cols, self.br, self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"{len(self.balls)}", s, (255, 255, 255), (cx - 150, 375))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx - 150, 445), shadow=False)
        text(surf, font, f"{self.left()}", 96, (255, 255, 255), (cx + 150, 375))
        text(surf, font, "NOTES LEFT", 30, (170, 175, 200), (cx + 150, 445), shadow=False)


# --------------------------------------------------------------------------- color battle
RED, BLUE = (255, 55, 85), (40, 140, 255)


class BattleScene(Scene):
    """Red vs Blue inside a ring of tiles. A red ball turns every blue tile it hits red
    (and bounces), and the other way round. Who owns the ring at the end?"""
    mode = "battle"
    show_bar = False

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.c = np.array([540.0, 1080.0])
        self.R = 430.0
        self.cell = 22.0
        G = int(2 * self.R / self.cell) + 1
        self.G = G
        self.gx0 = self.c[0] - G * self.cell / 2
        self.gy0 = self.c[1] - G * self.cell / 2
        ii, jj = np.meshgrid(np.arange(G), np.arange(G), indexing="ij")
        cxs = self.gx0 + (jj + 0.5) * self.cell
        cys = self.gy0 + (ii + 0.5) * self.cell
        inside = (cxs - self.c[0]) ** 2 + (cys - self.c[1]) ** 2 <= (self.R - self.cell * 0.5) ** 2
        self.own = np.where(inside, np.where(cxs < self.c[0], 0, 1), -1)
        self.flip = np.zeros((G, G))
        self.total = int(inside.sum())
        self.T = r.uniform(58.0, 63.0)
        self.speed = r.uniform(820, 960)
        nb = n or r.choice([2, 3])
        self.br = 13
        balls = []
        for team in (0, 1):
            for k in range(nb):
                sgn = -1 if team == 0 else 1
                x = self.c[0] + sgn * r.uniform(80, 300)
                y = self.c[1] + r.uniform(-250, 250)
                a = r.uniform(0, 6.28)
                balls.append([x, y, math.cos(a) * self.speed, math.sin(a) * self.speed, team])
        self.balls = balls
        self.lead = None
        self.lead_changes = 0
        self.boost_iv = r.uniform(8.0, 10.0)
        self.next_boost = self.boost_iv
        self.boost_msg = None
        self.pick_text(0)

    def pct(self):
        red = int((self.own == 0).sum())
        return red / self.total

    def progress(self):
        return self.t / self.T

    def finished(self):
        p = self.pct()
        return self.t >= self.T or p >= 0.995 or p <= 0.005

    def cell_of(self, x, y):
        j = int((x - self.gx0) // self.cell)
        i = int((y - self.gy0) // self.cell)
        if 0 <= i < self.G and 0 <= j < self.G:
            return i, j
        return None

    def on_finish(self):
        super().on_finish()
        p = self.pct()
        self.winner = 0 if p >= 0.5 else 1
        self.win_msg = "RED WINS!" if self.winner == 0 else "BLUE WINS!"

    def step(self, dt):
        if self.done_at is not None:
            return
        r = self.br
        if self.t >= self.next_boost and len(self.balls) < 16:
            self.next_boost += self.boost_iv
            team = self.rng.choice([0, 1])
            src = [b for b in self.balls if b[4] == team][0]
            a = self.rng.uniform(0, 6.28)
            self.balls.append([src[0], src[1], math.cos(a) * self.speed, math.sin(a) * self.speed, team])
            self.boost_msg = (team, self.t)
            self.audio.add(self.t, "double", self.sfx.note(9 if team else 7), 0.6, pan_of(src[0]))
        for b in self.balls:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            team = b[4]
            for axis in (0, 1):
                v = b[2 + axis]
                px = b[0] + (math.copysign(r, v) if axis == 0 else 0)
                py = b[1] + (math.copysign(r, v) if axis == 1 else 0)
                ij = self.cell_of(px, py)
                if ij is None:
                    continue
                o = self.own[ij]
                if o >= 0 and o != team:
                    self.own[ij] = team
                    self.flip[ij] = 1.0
                    b[2 + axis] = -v
                    step = int(ij[0] / self.G * 10)
                    self.audio.add(self.t, "hit", self.sfx.note(step + (0 if team == 0 else 7)), 0.4,
                                   pan_of(b[0]))
            dx, dy = b[0] - self.c[0], b[1] - self.c[1]
            d = math.hypot(dx, dy)
            if d > self.R - r - 4:
                nx, ny = dx / d, dy / d
                vn = b[2] * nx + b[3] * ny
                if vn > 0:
                    b[2] -= 2 * vn * nx
                    b[3] -= 2 * vn * ny
                b[0] = self.c[0] + nx * (self.R - r - 4)
                b[1] = self.c[1] + ny * (self.R - r - 4)
            # tiny random turn so balls never lock into a loop
            a = self.rng.uniform(-0.02, 0.02)
            ca, sa = math.cos(a), math.sin(a)
            b[2], b[3] = b[2] * ca - b[3] * sa, b[2] * sa + b[3] * ca
            sp = math.hypot(b[2], b[3])
            b[2] *= self.speed / sp
            b[3] *= self.speed / sp
            if abs(b[3]) < self.speed * 0.2:
                b[3] = math.copysign(self.speed * 0.2, b[3] if b[3] else 1)
            if abs(b[2]) < self.speed * 0.2:
                b[2] = math.copysign(self.speed * 0.2, b[2] if b[2] else 1)
        self.flip = np.maximum(0, self.flip - dt * 2.5)

    def track_lead(self):
        p = self.pct()
        lead = 0 if p > 0.52 else (1 if p < 0.48 else self.lead)
        if lead is not None and self.lead is not None and lead != self.lead:
            self.lead_changes += 1
        self.lead = lead

    def run_frame(self):
        super().run_frame()
        self.track_lead()

    def draw(self, surf, font):
        G = self.G
        own = self.own
        for team, col in ((0, RED), (1, BLUE)):
            ii, jj = np.nonzero(own == team)
            for i, j in zip(ii.tolist(), jj.tolist()):
                f = 0.42 + 0.58 * self.flip[i, j]
                pygame.draw.rect(surf, scale_col(col, f),
                                 (self.gx0 + j * self.cell + 1, self.gy0 + i * self.cell + 1, self.cell - 2, self.cell - 2),
                                 border_radius=3)
        pygame.draw.circle(surf, (230, 230, 245), self.c, self.R + 8, 5)
        for b in self.balls:
            col = RED if b[4] == 0 else BLUE
            pygame.draw.circle(surf, (255, 255, 255), (b[0], b[1]), self.br + 3)
            pygame.draw.circle(surf, col, (b[0], b[1]), self.br)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            col = RED if self.winner == 0 else BLUE
            text(surf, font, self.win_msg, 96, col, (cx, 262))
        p = self.pct()
        bw, bh, y = 820, 34, 380
        x0 = cx - bw // 2
        pygame.draw.rect(surf, BLUE, (x0, y, bw, bh), border_radius=17)
        pygame.draw.rect(surf, RED, (x0, y, max(bh, int(bw * p)), bh), border_radius=17)
        pygame.draw.line(surf, (255, 255, 255), (x0 + bw * p, y - 8), (x0 + bw * p, y + bh + 8), 4)
        pr = round(100 * p)
        text(surf, font, f"RED {pr}%", 46, RED, (cx - 230, 460))
        text(surf, font, f"{100 - pr}% BLUE", 46, BLUE, (cx + 230, 460))
        if self.boost_msg and self.t - self.boost_msg[1] < 1.6 and self.done_at is None:
            team = self.boost_msg[0]
            a = int(255 * min(1, (1.6 - (self.t - self.boost_msg[1])) / 0.4))
            text(surf, font, "+1 RED BALL" if team == 0 else "+1 BLUE BALL", 50, RED if team == 0 else BLUE,
                 (cx, 1600), alpha=a)


# --------------------------------------------------------------------------- heart fill (x2)
class HeartScene(Scene):
    """Every bounce = 2 balls. The balls pile up inside a heart until it is full."""
    mode = "heart"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.S = 25.0
        self.cx, self.cy = 540.0, 1000.0
        ts = np.linspace(0, 2 * math.pi, 240, endpoint=False)
        hx = 16 * np.sin(ts) ** 3
        hy = 13 * np.cos(ts) - 5 * np.cos(2 * ts) - 2 * np.cos(3 * ts) - np.cos(4 * ts)
        self.poly = np.stack([self.cx + self.S * hx, self.cy - self.S * hy - 40], 1)
        self.segA = self.poly
        self.segB = np.roll(self.poly, -1, 0)
        self.br = 10
        d = 2 * self.br
        xs = np.arange(self.poly[:, 0].min() + self.br, self.poly[:, 0].max(), d)
        self.colx = []
        self.slots = []  # per column: list of y (bottom first)
        for x in xs:
            ys = np.arange(self.poly[:, 1].max(), self.poly[:, 1].min(), -2.0)
            pts = np.stack([np.full(len(ys), x), ys], 1)
            ins = in_poly(pts[:, 0], pts[:, 1], self.poly)
            if not ins.any():
                continue
            yb = ys[ins].max()
            yt = ys[ins].min()
            col = []
            y = yb - self.br
            while y >= yt + self.br - 2:
                if self.wall_dist(np.array([[x, y]]))[0] >= self.br - 1.5:
                    col.append(y)
                y -= d
            if col:
                self.colx.append(x)
                self.slots.append(col)
        self.colx = np.array(self.colx)
        # coarse distance-to-wall grid so most steps skip the exact test
        self.gs = 8.0
        self.gx0, self.gy0 = self.poly[:, 0].min() - 16, self.poly[:, 1].min() - 16
        gxs = np.arange(self.gx0, self.poly[:, 0].max() + 16, self.gs)
        gys = np.arange(self.gy0, self.poly[:, 1].max() + 16, self.gs)
        GX, GY = np.meshgrid(gxs, gys)
        pts = np.stack([GX.ravel(), GY.ravel()], 1)
        dd = np.concatenate([self.wall_dist(pts[i:i + 2000]) for i in range(0, len(pts), 2000)])
        self.dgrid = dd.reshape(GX.shape)
        self.fillc = np.zeros(len(self.colx), int)
        self.total = sum(len(c) for c in self.slots)
        self.settled = 0
        self.g = r.uniform(1300, 1600)
        self.cap = n or r.randint(11, 13)
        self.max_b = 3
        a = r.uniform(-2.4, -0.7)
        self.free = [[self.cx + r.uniform(-60, 60), self.cy - 100, math.cos(a) * 700, math.sin(a) * 700, 0, r.random()]]
        self.moving = []  # [x, y, tx, ty, life, col]
        self.layer = None
        self.new = []
        self.made = 1
        self.counter = 1
        self.pick_text(0)

    def wall_dist(self, P):
        best = None
        A, Bp = self.segA, self.segB
        AB = Bp - A
        AP = P[:, None, :] - A[None, :, :]
        t = np.clip((AP * AB[None]).sum(2) / ((AB ** 2).sum(1)[None] + 1e-9), 0, 1)
        Q = A[None] + t[..., None] * AB[None]
        d = np.sqrt(((P[:, None, :] - Q) ** 2).sum(2))
        return d.min(1)

    def wall_normal(self, p):
        A, Bp = self.segA, self.segB
        AB = Bp - A
        t = np.clip(((p - A) * AB).sum(1) / ((AB ** 2).sum(1) + 1e-9), 0, 1)
        Q = A + t[:, None] * AB
        d = np.sqrt(((p - Q) ** 2).sum(1))
        k = d.argmin()
        n = p - Q[k]
        return d[k], n / (np.hypot(*n) + 1e-9), in_poly(np.array([p[0]]), np.array([p[1]]), self.poly)[0]

    def progress(self):
        return self.settled / self.total

    def finished(self):
        return self.settled >= self.total

    def surface_y(self, x):
        k = int(np.abs(self.colx - x).argmin())
        c = self.slots[k]
        if self.fillc[k] == 0:
            return None, k
        return c[self.fillc[k] - 1] - self.br, k

    def settle(self, b):
        k0 = int(np.abs(self.colx - b[0]).argmin())
        best = None
        lo, hi = max(0, k0 - 7), min(len(self.colx), k0 + 8)
        open_k = [k for k in range(lo, hi) if self.fillc[k] < len(self.slots[k])]
        if open_k:  # like a liquid: the lowest free spot nearby
            best = max(open_k, key=lambda k: (self.slots[k][self.fillc[k]], -abs(k - k0)))
        for dk in range(0, len(self.colx) if best is None else 0):
            for k in (k0 - dk, k0 + dk):
                if 0 <= k < len(self.colx) and self.fillc[k] < len(self.slots[k]):
                    best = k
                    break
            if best is not None:
                break
        if best is None:
            return
        y = self.slots[best][self.fillc[best]]
        self.fillc[best] += 1
        col = self.theme.grad(1 - (y - self.poly[:, 1].min()) / (self.poly[:, 1].max() - self.poly[:, 1].min()))
        self.moving.append([b[0], b[1], self.colx[best], y, 0.0, col])

    def split(self, b):
        if len(self.free) < self.cap and self.done_at is None:
            nb = b.copy()
            a = self.rng.uniform(0.35, 0.8) * self.rng.choice([-1, 1])
            ca, sa = math.cos(a), math.sin(a)
            nb[2], nb[3] = b[2] * ca - b[3] * sa, b[2] * sa + b[3] * ca
            nb[4] = 0
            nb[5] = (b[5] + 0.37) % 1
            self.made += 1
            self.counter = self.made
            self.pop = 1.0
            return nb
        return None

    def step(self, dt):
        r = self.br
        out = []
        newb = []
        for b in self.free:
            b[3] += self.g * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            bounced = False
            on_pile = False
            sy, k = self.surface_y(b[0])
            if sy is not None and b[1] + r > sy and b[3] > 0:
                b[1] = sy - r
                b[3] = -abs(b[3]) * 0.72
                bounced = True
                on_pile = True
            else:
                gi = int((b[1] - self.gy0) / self.gs)
                gj = int((b[0] - self.gx0) / self.gs)
                near = True
                if 0 <= gi < self.dgrid.shape[0] and 0 <= gj < self.dgrid.shape[1]:
                    near = self.dgrid[gi, gj] < r + 2 * self.gs
                d, n, inside = self.wall_normal(np.array([b[0], b[1]])) if near else (99, None, True)
                if near and (not inside or d < r):
                    nn = n if inside else -n  # n points from wall to ball when inside
                    vn = b[2] * nn[0] + b[3] * nn[1]
                    if vn < 0:
                        b[2] -= 2 * vn * nn[0]
                        b[3] -= 2 * vn * nn[1]
                        bounced = True
                        on_pile = nn[1] < -0.5
                    if not inside:
                        b[0] += nn[0] * (d + r)
                        b[1] += nn[1] * (d + r)
                    else:
                        b[0] += nn[0] * (r - d)
                        b[1] += nn[1] * (r - d)
            if bounced:
                b[4] += 1
                sp = math.hypot(b[2], b[3])
                if sp < 500:
                    b[2] *= 500 / sp
                    b[3] *= 500 / sp
                if b[4] >= self.max_b and on_pile:
                    self.settle(b)
                    self.audio.add(self.t, "hit", self.sfx.note(int(self.settled / self.total * 14) + 2), 0.35,
                                   pan_of(b[0]))
                    continue
                nb = self.split(b)
                if nb is not None:
                    newb.append(nb)
                    self.audio.add(self.t, "double", self.sfx.note(9) * (1 + 0.002 * min(self.made, 200)), 0.35,
                                   pan_of(b[0]))
                else:
                    self.audio.add(self.t, "bounce", self.sfx.note(6), 0.2, pan_of(b[0]))
            out.append(b)
        self.free = out + newb
        if not self.free and self.done_at is None and self.settled + len(self.moving) < self.total:
            a = self.rng.uniform(-2.4, -0.7)
            self.free = [[self.cx, self.poly[:, 1].min() + 120, math.cos(a) * 700, math.sin(a) * 700, 0, self.rng.random()]]
            self.made += 1
        keep = []
        for m in self.moving:
            m[4] += dt / 0.15
            if m[4] >= 1:
                self.settled += 1
                self.new.append(m)
                continue
            keep.append(m)
        self.moving = keep

    def on_finish(self):
        super().on_finish()
        self.free = []

    def draw(self, surf, font):
        if self.layer is None:
            self.layer = pygame.Surface((W, H), pygame.SRCALPHA)
        for m in self.new:
            pygame.draw.circle(self.layer, m[5], (m[2], m[3]), self.br - 1)
            pygame.draw.circle(self.layer, scale_col(m[5], 0.35), (m[2], m[3]), max(1, self.br - 6))
        self.new = []
        pulse = 0
        if self.done_at is not None:
            pulse = 0.5 + 0.5 * math.sin((self.t - self.done_at) * 6)
        hc = self.theme.accent
        pygame.draw.polygon(surf, hc, self.poly.tolist(), 6 + int(4 * pulse))
        surf.blit(self.layer, (0, 0))
        for m in self.moving:
            u = m[4]
            pygame.draw.circle(surf, m[5], (m[0] + (m[2] - m[0]) * u, m[1] + (m[3] - m[1]) * u), self.br - 1)
        for b in self.free:
            draw_ball(surf, (b[0], b[1]), self.br, self.theme.ball(b[5], self.t), self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(90 * (1 + 0.2 * self.pop))
        text(surf, font, f"{self.made}", s, (255, 255, 255), (cx - 170, 375))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx - 170, 445), shadow=False)
        pct = 100 if self.done_at is not None else min(99, int(100 * self.settled / self.total))
        text(surf, font, f"{pct}%", 90, (255, 255, 255), (cx + 170, 375))
        text(surf, font, "FULL", 30, (170, 175, 200), (cx + 170, 445), shadow=False)


# --------------------------------------------------------------------------- laser maze
class LaserScene(Scene):
    """100 balls bounce in an arena while laser beams switch on one by one and
    rotate. Touch a beam = pop. How many survive when the lasers stop?"""
    mode = "laser"
    show_bar = False

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.c = np.array([540.0, 1080.0])
        self.R = 440.0
        self.N = n or 100
        self.br = 11
        self.T = r.uniform(58.0, 62.0)
        nbeams = 5
        iv = r.uniform(11.0, 12.5)
        self.beams = []
        for k in range(nbeams):
            a = r.uniform(0, 6.28)
            rr = r.uniform(0, 250) if k else 0.0
            self.beams.append({
                "start": 0.0 if k == 0 else k * iv,
                "p": self.c + np.array([math.cos(a), math.sin(a)]) * rr,
                "L": r.uniform(115, 150),
                "a0": r.uniform(0, 6.28),
                "w": r.choice([-1, 1]) * r.uniform(0.5, 0.9),
                "col": theme.grad(k / max(1, nbeams - 1)),
            })
        balls = []
        while len(balls) < self.N:
            a = r.uniform(0, 6.28)
            rr = math.sqrt(r.random()) * (self.R - 40)
            x, y = self.c[0] + math.cos(a) * rr, self.c[1] + math.sin(a) * rr
            p0, p1 = self.beam_pts(self.beams[0], 0.0)
            if seg_dist(np.array([[x, y]]), p0, p1)[0] < 70:
                continue
            sp = r.uniform(150, 230)
            b = r.uniform(0, 6.28)
            balls.append([x, y, math.cos(b) * sp, math.sin(b) * sp, r.random()])
        self.B = np.array(balls)
        self.parts = []
        self.popped = 0
        self.counter = self.N
        self.pick_text(self.N)

    def beam_pts(self, bm, t):
        a = bm["a0"] + bm["w"] * t
        tg = np.array([math.cos(a), math.sin(a)])
        return bm["p"] - tg * bm["L"], bm["p"] + tg * bm["L"]

    def progress(self):
        return self.t / self.T

    def finished(self):
        return self.t >= self.T or len(self.B) <= 1

    def on_finish(self):
        super().on_finish()
        n = len(self.B)
        self.win_msg = f"{n} SURVIVED!" if n != 1 else "1 SURVIVOR!"

    def step(self, dt):
        if self.done_at is not None:
            self.parts = step_parts(self.parts, dt, 0, 1.2)
            return
        B = self.B
        B[:, 0] += B[:, 2] * dt
        B[:, 1] += B[:, 3] * dt
        d = B[:, :2] - self.c
        dist = np.sqrt((d ** 2).sum(1)) + 1e-9
        m = dist > self.R - self.br
        if m.any():
            n = d[m] / dist[m][:, None]
            v = B[m, 2:4]
            vn = (v * n).sum(1)
            v = v - 2 * np.maximum(vn, 0)[:, None] * n
            B[m, 2:4] = v
            B[m, :2] = self.c + n * (self.R - self.br)
        kill = np.zeros(len(B), bool)
        for bm in self.beams:
            if self.t < bm["start"]:
                continue
            p0, p1 = self.beam_pts(bm, self.t)
            kill |= seg_dist(B[:, :2], p0, p1) < self.br + 3
        if kill.any():
            for i in np.where(kill)[0]:
                col = self.theme.ball(B[i, 4], self.t)
                self.parts += burst_parts(self.rng, B[i, 0], B[i, 1], col, 10, (100, 380), 0)
                self.popped += 1
                self.audio.add(self.t, "snap", self.sfx.note(14 - min(14, len(B) // 8)), 0.6, pan_of(B[i, 0]))
            self.B = B[~kill]
            self.counter = len(self.B)
            self.pop = 1.0
        self.parts = step_parts(self.parts, dt, 0, 1.2)

    def draw(self, surf, font):
        pygame.draw.circle(surf, (200, 205, 225), self.c, self.R + 8, 4)
        for bm in self.beams:
            p0, p1 = self.beam_pts(bm, self.t)
            if self.done_at is not None:
                continue
            if self.t < bm["start"] - 1.2:
                continue
            if self.t < bm["start"]:  # warning blink
                if int(self.t * 8) % 2 == 0:
                    pygame.draw.line(surf, scale_col(bm["col"], 0.35), p0, p1, 2)
                continue
            pygame.draw.line(surf, scale_col(bm["col"], 0.5), p0, p1, 14)
            pygame.draw.line(surf, bm["col"], p0, p1, 6)
            pygame.draw.line(surf, (255, 255, 255), p0, p1, 2)
            for p in (p0, p1):
                pygame.draw.circle(surf, bm["col"], p, 12)
        for x, y, vx, vy, h in self.B:
            draw_ball(surf, (x, y), self.br, self.theme.ball(h, self.t), self.theme.ball_style)
        draw_parts(surf, self.parts, 4)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 90, self.theme.accent, (cx, 262))
        s = int(110 * (1 + 0.2 * self.pop))
        text(surf, font, f"{len(self.B)}", s, (255, 255, 255), (cx, 390))
        text(surf, font, "STILL ALIVE", 30, (170, 175, 200), (cx, 470), shadow=False)


# --------------------------------------------------------------------------- star cutting
class StarScene(Scene):
    """A ball cuts through a big neon star made of small pieces; the pieces fall away.
    A new ball joins every few seconds. Last piece = star destroyed."""
    mode = "star"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.x0, self.x1 = 130.0, 950.0
        self.y0, self.y1 = 520.0, 1560.0
        self.c = np.array([540.0, 1050.0])
        Ro = 400.0
        Ri = Ro * r.uniform(0.42, 0.47)
        rot = -math.pi / 2
        poly = []
        for k in range(10):
            a = rot + k * math.pi / 5
            rr = Ro if k % 2 == 0 else Ri
            poly.append((self.c[0] + math.cos(a) * rr, self.c[1] + math.sin(a) * rr))
        self.poly = poly
        cs = 12.0
        self.cs = cs
        gx = np.arange(self.c[0] - Ro, self.c[0] + Ro, cs) + cs / 2
        gy = np.arange(self.c[1] - Ro, self.c[1] + Ro, cs) + cs / 2
        X, Y = np.meshgrid(gx, gy)
        X, Y = X.ravel(), Y.ravel()
        ins = in_poly(X, Y, poly)
        self.P = np.stack([X[ins], Y[ins]], 1)
        self.alive = np.ones(len(self.P), bool)
        self.total = len(self.P)
        ang = np.arctan2(self.P[:, 1] - self.c[1], self.P[:, 0] - self.c[0])
        rad = np.hypot(self.P[:, 1] - self.c[1], self.P[:, 0] - self.c[0]) / Ro
        self.pc = [theme.grad(float(v)) for v in (0.5 + 0.5 * np.sin(ang * 2.5 + rad * 3))]
        self.speed = r.uniform(470, 530)
        self.br = 13
        self.add_iv = n or r.uniform(12.0, 14.0)
        self.next_add = self.add_iv
        a = r.uniform(0.6, 1.2) * r.choice([1, -1]) + math.pi / 2
        self.balls = [[r.uniform(250, 830), self.y0 + 40, math.cos(a) * self.speed, abs(math.sin(a)) * self.speed, r.random()]]
        self.trails = [[]]
        self.shards = []  # x y vx vy ang av life col
        self.cut = 0
        self.pick_text(self.total)

    def progress(self):
        return self.cut / self.total

    def finished(self):
        return self.cut >= self.total

    def on_finish(self):
        super().on_finish()
        self.audio.add(self.t, "shatter", self.sfx.note(4), 1.0, 0)

    def step(self, dt):
        r = self.br
        if self.done_at is None and self.t >= self.next_add and len(self.balls) < 14:
            self.next_add += self.add_iv
            a = self.rng.uniform(0.5, 2.6)
            self.balls.append([self.rng.uniform(200, 880), self.y0 + 30, math.cos(a) * self.speed,
                               math.sin(a) * self.speed, self.rng.random()])
            self.trails.append([])
            self.counter = len(self.balls)
            self.pop = 1.0
            self.audio.add(self.t, "double", self.sfx.note(8), 0.5, 0)
        left = self.total - self.cut
        for k, b in enumerate(self.balls):
            idx = np.where(self.alive)[0] if 0 < left < self.total * 0.15 else []
            if len(idx) and self.done_at is None:
                d2 = ((self.P[idx] - (b[0], b[1])) ** 2).sum(1)
                tgt = self.P[idx[d2.argmin()]]
                want = math.atan2(tgt[1] - b[1], tgt[0] - b[0])
                cur = math.atan2(b[3], b[2])
                da = (want - cur + math.pi) % (2 * math.pi) - math.pi
                cur += max(-3.0 * dt, min(3.0 * dt, da))
                b[2], b[3] = math.cos(cur) * self.speed, math.sin(cur) * self.speed
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[0] < self.x0 + r:
                b[0] = self.x0 + r
                b[2] = abs(b[2])
            if b[0] > self.x1 - r:
                b[0] = self.x1 - r
                b[2] = -abs(b[2])
            if b[1] < self.y0 + r:
                b[1] = self.y0 + r
                b[3] = abs(b[3])
            if b[1] > self.y1 - r:
                b[1] = self.y1 - r
                b[3] = -abs(b[3])
            if abs(b[3]) < self.speed * 0.25:
                b[3] = math.copysign(self.speed * 0.25, b[3] or 1)
                b[2] = math.copysign(math.sqrt(self.speed ** 2 - b[3] ** 2), b[2] or 1)
            if self.done_at is None:
                near = np.where(self.alive & (np.abs(self.P[:, 0] - b[0]) < r + 8) & (np.abs(self.P[:, 1] - b[1]) < r + 8))[0]
                if len(near):
                    d2 = ((self.P[near] - (b[0], b[1])) ** 2).sum(1)
                    hit = near[d2 < (r + 5) ** 2]
                    if len(hit):
                        self.alive[hit] = False
                        self.cut += len(hit)
                        for i in hit:
                            s = self.rng.uniform(80, 260)
                            a = math.atan2(b[3], b[2]) + self.rng.choice([1.57, -1.57]) + self.rng.uniform(-0.5, 0.5)
                            self.shards.append([self.P[i, 0], self.P[i, 1], math.cos(a) * s, math.sin(a) * s - 80,
                                                self.rng.uniform(0, 6), self.rng.uniform(-9, 9), 1.0, self.pc[i]])
                        i = hit[0]
                        step = int((self.P[i, 1] - (self.c[1] - 400)) / 800 * 14)
                        self.audio.add(self.t, "hit", self.sfx.note(16 - step), 0.45, pan_of(b[0]))
        if self.done_at is not None and self.cut >= self.total and not getattr(self, "boomed", False):
            self.boomed = True
        for s in self.shards:
            s[3] += 1500 * dt
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] += s[5] * dt
            s[6] -= dt * 0.8
        self.shards = [s for s in self.shards if s[6] > 0 and s[1] < H + 20][-2500:]

    def draw(self, surf, font):
        pygame.draw.rect(surf, (55, 60, 80), (self.x0 - 3, self.y0 - 3, self.x1 - self.x0 + 6, self.y1 - self.y0 + 6), 3,
                         border_radius=6)
        h = self.cs / 2 - 1
        for i in np.where(self.alive)[0]:
            x, y = self.P[i]
            pygame.draw.rect(surf, self.pc[i], (x - h, y - h, 2 * h, 2 * h), border_radius=2)
        pygame.draw.polygon(surf, scale_col(self.theme.accent, 0.5), self.poly, 2)
        for x, y, vx, vy, a, av, life, col in self.shards:
            d = 7
            ca, sa = math.cos(a) * d, math.sin(a) * d
            pts = [(x + ca, y + sa), (x - sa, y + ca), (x - ca, y - sa), (x + sa, y - ca)]
            pygame.draw.polygon(surf, scale_col(col, min(1, life)), pts)
        for k, b in enumerate(self.balls):
            tr = self.trails[k]
            tr.append((b[0], b[1]))
            del tr[:-8]
            col = self.theme.ball(b[4], self.t)
            if len(tr) > 1:
                pygame.draw.lines(surf, scale_col(col, 0.6), False, tr, 6)
            draw_ball(surf, (b[0], b[1]), self.br, col, self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(90 * (1 + 0.15 * self.pop))
        text(surf, font, f"{self.cut}", 90, (255, 255, 255), (cx - 170, 375))
        text(surf, font, "PIECES CUT", 30, (170, 175, 200), (cx - 170, 445), shadow=False)
        text(surf, font, f"{len(self.balls)}", s, (255, 255, 255), (cx + 170, 375))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx + 170, 445), shadow=False)


# --------------------------------------------------------------------------- driver
# --------------------------------------------------------------------------- scissor (circle doubler)
class ScissorScene(Scene):
    """Balls bounce inside a circle while two rods spin through it in opposite
    directions like scissors. A ball squeezed between both rods is caught and comes
    out as 2 balls (x2). A slowly turning gap in the circle lets balls escape (lost).
    Goal: reach the target count (1000)."""
    mode = "scissor"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.c = np.array([540.0, 1075.0])
        self.R = 420.0
        self.hub = 34.0
        self.br = 11
        self.g = r.uniform(650, 850)
        self.target = n or 1000
        self.w = [r.uniform(0.6, 0.75), -r.uniform(0.38, 0.5)]
        self.a0 = [r.random() * math.pi, r.random() * math.pi]
        self.gap_w = r.uniform(0.30, 0.36)        # radians
        self.gap_sp = r.choice([-1, 1]) * r.uniform(0.22, 0.32)
        self.gap_ph = r.random() * 6.28
        ang = r.uniform(0, 6.28)
        self.X = np.array([[self.c[0] + math.cos(ang) * 200, self.c[1] - 250]])
        self.V = np.array([[r.choice([-1, 1]) * r.uniform(250, 400), 200.0]])
        self.cool = np.zeros(1)
        self.hue = np.array([r.random()])
        self.side = np.ones((1, 2))
        self.lost = []   # falling grey balls [x, y, vx, vy]
        self.nlost = 0
        self.best = 1
        self.parts = []
        self.frags = []
        self.trail = [self.X.copy()]
        self.counter = 1
        self.pick_text(self.target)

    def angle(self, k):
        return self.a0[k] + self.w[k] * self.t

    def gap_ang(self):
        return self.gap_ph + self.gap_sp * self.t

    def progress(self):
        return math.log2(max(1, len(self.X))) / math.log2(self.target)

    def finished(self):
        return len(self.X) >= self.target

    def on_finish(self):
        super().on_finish()
        self.audio.add(self.t, "shatter", self.sfx.note(2), 1.1, 0)
        c, R = self.c, self.R
        for k in range(48):
            a = k / 48 * 6.28
            sp = self.rng.uniform(300, 700)
            self.frags.append([c[0] + math.cos(a) * R, c[1] + math.sin(a) * R,
                               math.cos(a) * sp, math.sin(a) * sp - 300, a, self.rng.uniform(-6, 6), 1.0])
        d = self.X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-6
        sp = np.array([self.rng.uniform(500, 1100) for _ in range(len(self.X))])
        self.V = d / dist[:, None] * sp[:, None] + np.array([0, -350.0])
        self.cool[:] = 99

    def step(self, dt):
        X, V, r, c = self.X, self.V, self.br, self.c
        V[:, 1] += self.g * dt
        X += V * dt
        self.cool -= dt
        if self.done_at is not None:   # free fall after the burst
            self.parts = step_parts(self.parts, dt, 1300, 0.7)
            self.step_frags(dt)
            return
        d = X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
        # hub
        m = dist < self.hub + r
        if m.any():
            nrm = d[m] / dist[m, None]
            X[m] = c + nrm * (self.hub + r)
            vn = (V[m] * nrm).sum(1)
            V[m] -= (2 * np.minimum(vn, 0))[:, None] * nrm
        # rods
        contact = np.zeros((len(X), 2), bool)
        for k in (0, 1):
            a = self.angle(k)
            u = np.array([math.cos(a), math.sin(a)])
            nv = np.array([-u[1], u[0]])
            d = X - c
            dn = d @ nv
            al = d @ u
            ghost = self.cool > 0
            self.side[ghost, k] = np.where(dn[ghost] >= 0, 1.0, -1.0)
            s = self.side[:, k]
            hitm = (~ghost) & ((np.abs(dn) < r) | (np.sign(dn) != s))
            if hitm.any():
                idx = np.where(hitm)[0]
                X[idx] += ((s[idx] * r - dn[idx]))[:, None] * nv
                vrod = self.w[k] * al[idx]
                vn = V[idx] @ nv - vrod
                bad = vn * s[idx] < 0
                j = idx[bad]
                V[j] -= ((1.9 * (vn[bad])))[:, None] * nv
                contact[idx, k] = True
        # caught between both rods (squeezed) -> x2
        caught = np.where(contact[:, 0] & contact[:, 1] & (self.cool <= 0))[0]
        # walls + gap
        d = X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
        out = dist > self.R - r
        if out.any():
            ang = np.arctan2(d[:, 1], d[:, 0])
            diff = (ang - self.gap_ang() + math.pi) % (2 * math.pi) - math.pi
            ingap = out & (np.abs(diff) < self.gap_w / 2) & (dist > self.R - r)
            esc = np.where(ingap & (dist > self.R + r))[0]
            wall = np.where(out & ~ingap)[0]
            if len(wall):
                nrm = d[wall] / dist[wall, None]
                X[wall] = c + nrm * (self.R - r)
                vn = (V[wall] * nrm).sum(1)
                V[wall] -= (2 * np.maximum(vn, 0))[:, None] * nrm
                # keep them lively
                sp = np.hypot(V[wall, 0], V[wall, 1])
                low = sp < 520
                if low.any():
                    V[wall[low]] *= (520 / (sp[low] + 1e-6))[:, None]
                for i in wall[:3]:
                    if abs(vn[0]) > 200:
                        self.audio.add(self.t, "bounce", self.sfx.note(4), 0.18, pan_of(X[i, 0]))
            if len(esc):
                for i in esc:
                    self.lost.append([X[i, 0], X[i, 1], V[i, 0], V[i, 1]])
                self.audio.add(self.t, "bounce", self.sfx.note(0), 0.35, pan_of(X[esc[0], 0]))
                self.nlost += len(esc)
                self.remove(esc)
                caught = np.array([i - np.sum(esc < i) for i in caught if i not in set(esc.tolist())], int)
        if len(caught) and len(self.X) < self.target:
            caught = caught[: self.target - len(self.X)]
            self.split(caught)
        for b in self.lost:
            b[3] += 1500 * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
        self.lost = [b for b in self.lost if b[1] < H + 30 and -30 < b[0] < W + 30][-300:]
        self.parts = step_parts(self.parts, dt, 1300, 0.9)
        self.counter = len(self.X)
        self.best = max(self.best, self.counter)

    def step_frags(self, dt):
        for f in self.frags:
            f[3] += 1300 * dt
            f[0] += f[2] * dt
            f[1] += f[3] * dt
            f[4] += f[5] * dt
            f[6] -= dt * 0.6
        self.frags = [f for f in self.frags if f[6] > 0]

    def remove(self, idx):
        keep = np.ones(len(self.X), bool)
        keep[idx] = False
        self.X, self.V, self.cool = self.X[keep], self.V[keep], self.cool[keep]
        self.hue, self.side = self.hue[keep], self.side[keep]
        self.trail = [tr[keep] if len(tr) == len(keep) else tr for tr in self.trail]

    def split(self, idx):
        c = self.c
        d = self.X[idx] - c
        dist = np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-6
        radial = d / dist
        tang = np.stack([-radial[:, 1], radial[:, 0]], 1)
        sp = 380 + 260 * np.array([self.rng.random() for _ in idx])[:, None]
        v1 = (radial * 0.9 + tang * 0.45) * sp
        v2 = (radial * 0.9 - tang * 0.45) * sp
        self.V[idx] = v1
        self.cool[idx] = 0.45
        newX = self.X[idx].copy()
        self.X = np.vstack([self.X, newX])
        self.V = np.vstack([self.V, v2])
        self.cool = np.concatenate([self.cool, np.full(len(idx), 0.45)])
        self.hue = np.concatenate([self.hue, (self.hue[idx] + 0.37) % 1])
        self.side = np.vstack([self.side, self.side[idx]])
        self.trail = [np.vstack([tr, tr[idx]]) if len(tr) + len(idx) == len(self.X) else tr for tr in self.trail]
        self.pop = 1.0
        n = len(self.X)
        k = int(math.log2(max(2, n)) * 1.6)
        self.audio.add(self.t, "double", self.sfx.note(k + 4), 0.6, pan_of(float(newX[0, 0])))
        for i in idx[:4]:
            self.parts += burst_parts(self.rng, self.X[i, 0], self.X[i, 1], self.theme.accent, 5, (120, 320), 0)

    def draw(self, surf, font):
        th = self.theme
        c, R = self.c, self.R
        if self.done_at is None:
            # wall with the gap
            g0 = self.gap_ang()
            col = th.grad(0.15)
            a_start = g0 + self.gap_w / 2
            a_end = g0 - self.gap_w / 2 + 2 * math.pi
            steps = 140
            pts = [(c[0] + math.cos(a_start + (a_end - a_start) * i / steps) * (R + 4),
                    c[1] + math.sin(a_start + (a_end - a_start) * i / steps) * (R + 4)) for i in range(steps + 1)]
            pygame.draw.lines(surf, col, False, pts, 8)
            pts2 = [(c[0] + (x - c[0]) * 1.04, c[1] + (y - c[1]) * 1.04) for x, y in pts]
            pygame.draw.lines(surf, scale_col(col, 0.45), False, pts2, 2)
            for a in (a_start, a_end):
                pygame.draw.circle(surf, (255, 255, 255), (c[0] + math.cos(a) * (R + 4), c[1] + math.sin(a) * (R + 4)), 7)
            # rods
            for k in (0, 1):
                a = self.angle(k)
                u = np.array([math.cos(a), math.sin(a)])
                rc = th.grad(0.25 + 0.6 * k) if not th.rainbow else hue_col(th.h0 + 0.5 * k, 0.7, 1)
                p1, p2 = c - u * (R - 8), c + u * (R - 8)
                pygame.draw.line(surf, scale_col(rc, 0.35), p1, p2, 16)
                pygame.draw.line(surf, rc, p1, p2, 6)
            pygame.draw.circle(surf, scale_col(th.accent, 0.3), c, self.hub)
            pygame.draw.circle(surf, th.accent, c, self.hub, 4)
        for f in self.frags:
            x, y, vx, vy, a, av, life = f
            dd = 24
            pygame.draw.line(surf, scale_col(th.grad(0.15), min(1, life)), (x - math.cos(a + 1.57) * dd, y - math.sin(a + 1.57) * dd),
                             (x + math.cos(a + 1.57) * dd, y + math.sin(a + 1.57) * dd), 8)
        for b in self.lost:
            pygame.draw.circle(surf, (85, 85, 100), (b[0], b[1]), self.br)
        self.trail.append(self.X.copy())
        nt = 5 if len(self.X) < 150 else 2
        self.trail = [tr for tr in self.trail if len(tr) == len(self.X)][-nt:]
        if not self.trail:
            self.trail = [self.X.copy()]
        cols = [th.ball(self.hue[i], self.t) for i in range(len(self.X))]
        draw_balls(surf, self.X, self.trail, cols, self.br, th.ball_style)
        draw_parts(surf, self.parts, 4)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 58, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"{self.counter}", s, (255, 255, 255), (cx - 170, 385))
        text(surf, font, f"BALLS / {self.target}", 30, (170, 175, 200), (cx - 170, 455), shadow=False)
        text(surf, font, f"{self.nlost}", 96, (200, 200, 215), (cx + 170, 385))
        text(surf, font, "ESCAPED", 30, (170, 175, 200), (cx + 170, 455), shadow=False)


# --------------------------------------------------------------------------- bands (box, growing ball)
class BandsScene(Scene):
    """Square-box strings formula with a twist: thick rubber bands (1-3 strands)
    act like trampolines. Every hit breaks a strand; when the last strand snaps the
    band is gone and the ball GROWS. Bigger ball = harder hits = chain snaps."""
    mode = "bands"
    q_y, c_y, l_y = 262, 380, 450

    def __init__(self, seed, theme, sfx, n=None, tall=False):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.x0, self.x1 = 130, 950
        self.y0, self.y1 = (410 if tall else 520), 1560
        if tall:
            self.mode = "tbands"
            self.q_y, self.c_y, self.l_y, self.hook_y = 212, 302, 364, 132
        self.g = r.uniform(2300, 2600)
        self.r0 = 16.0
        self.br = self.r0
        n = n or r.randint(62, 72)
        self.nb = n
        self.by = np.linspace(self.y0 + 300, self.y1 - 40, n)
        self.hp = [r.choice([1, 2, 2, 3, 3, 3, 4]) for _ in range(n)]
        self.hp0 = list(self.hp)
        self.bcol = [theme.grad(i / (n - 1)) for i in range(n)]
        self.wob = [None] * n       # (t0, amp, x)
        self.cur = 0
        self.r_end = r.uniform(118, 135)
        self.dr = (self.r_end - self.r0) / n
        x = r.uniform(self.x0 + 200, self.x1 - 200)
        self.b = [x, self.y0 + 120, r.choice([-1, 1]) * r.uniform(260, 420), 600.0]
        self.trail = []
        self.ropes = Ropes(self.x0, self.x1, self.y0, self.y1, self.g * 0.12)
        self.hue = r.random()
        self.parts = []
        self.shake = 0.0
        self.pick_text(n)

    def progress(self):
        return self.cur / self.nb

    def finished(self):
        return self.cur >= self.nb

    def power(self):
        return 1 + int((self.br - self.r0) / 45)

    def step(self, dt):
        b = self.b
        r = self.br
        b[3] += self.g * dt
        b[0] += b[2] * dt
        b[1] += b[3] * dt
        if b[0] < self.x0 + r:
            b[0] = self.x0 + r
            b[2] = abs(b[2])
        if b[0] > self.x1 - r:
            b[0] = self.x1 - r
            b[2] = -abs(b[2])
        if b[1] < self.y0 + r:
            b[1] = self.y0 + r
            b[3] = abs(b[3])
            self.audio.add(self.t, "bounce", self.sfx.note(9), 0.2, pan_of(b[0]))
        if self.cur < self.nb and b[3] > 0 and b[1] + r >= self.by[self.cur]:
            i = self.cur
            y = self.by[i]
            dmg = self.power()
            self.hp[i] -= dmg
            self.wob[i] = (self.t, min(80, 25 + b[3] * 0.03 + r * 0.25), b[0])
            if self.hp[i] > 0:
                b[1] = y - r
                h = b[1] - (self.y0 + r)
                b[3] = -math.sqrt(2 * self.g * max(h, 1)) * 1.01
                b[2] += self.rng.uniform(-60, 60)
                b[2] = math.copysign(min(max(abs(b[2]), 200), 600), b[2])
                self.audio.add(self.t, "hit", self.sfx.note(3 + self.hp[i]), 0.45, pan_of(b[0]))
                self.parts += burst_parts(self.rng, b[0], y, self.bcol[i], 4, (80, 260), 80)
            else:
                self.snap(i, b[0])
                self.cur += 1
                self.br = min(self.br + self.dr, self.r_end)
                self.pop = 1.0
                b[3] *= 0.8
                if self.cur >= self.nb:
                    b[3] = max(b[3], 600)
        if b[1] > self.y1 - self.br:
            b[1] = self.y1 - self.br
            b[3] = -abs(b[3]) * (0.55 if self.done_at is not None else 1)
            if self.done_at is not None and abs(b[3]) > 150:
                self.shake = 1.0
                self.audio.add(self.t, "hit", self.sfx.note(0), 0.8, 0)
        self.ropes.step(dt)
        self.parts = step_parts(self.parts, dt, 1300, 1.1)
        self.shake = max(0.0, self.shake - dt * 3)

    def snap(self, i, x):
        y = self.by[i]
        col = self.bcol[i]
        x = min(max(x, self.x0 + 20), self.x1 - 20)
        self.ropes.add(self.x0, x, y, col, 900)
        self.ropes.add(self.x1, x, y, col, 900)
        k = int(i / self.nb * 14)
        self.audio.add(self.t, "snap", self.sfx.note(14 - k), 0.85, pan_of(x))
        self.parts += burst_parts(self.rng, x, y, col, 10, (150, 450), 150)

    def band_pts(self, i):
        y = self.by[i]
        w = self.wob[i]
        if w is None:
            return [(self.x0, y), (self.x1, y)]
        t0, amp, hx = w
        tau = self.t - t0
        dip = amp * math.exp(-tau * 6) * math.cos(tau * 26)
        if abs(dip) < 0.5:
            return [(self.x0, y), (self.x1, y)]
        hx = min(max(hx, self.x0 + 60), self.x1 - 60)
        pts = []
        for k in range(17):
            x = self.x0 + (self.x1 - self.x0) * k / 16
            f = (x - self.x0) / (hx - self.x0) if x <= hx else (self.x1 - x) / (self.x1 - hx)
            pts.append((x, y + dip * (f ** 1.4)))
        return pts

    def draw(self, surf, font):
        x0, x1, y0, y1 = self.x0, self.x1, self.y0, self.y1
        for i in range(self.nb - 1, self.cur - 1, -1):
            col = self.bcol[i]
            pts = self.band_pts(i)
            hp = max(self.hp[i], 0)
            f = 1.0 if i == self.cur else 0.55
            for s in range(hp):
                off = (s - (hp - 1) / 2) * 6
                p2 = [(x, y + off) for x, y in pts]
                pygame.draw.lines(surf, scale_col(col, f), False, p2, 3)
        self.ropes.draw(surf, 4)
        pygame.draw.rect(surf, (55, 60, 80), (x0 - 3, y0 - 3, x1 - x0 + 6, y1 - y0 + 6), 3, border_radius=6)
        b = self.b
        col = self.theme.ball(self.hue, self.t)
        self.trail.append((b[0], b[1]))
        self.trail = self.trail[-6:]
        r = int(self.br)
        for k, p in enumerate(self.trail[:-1]):
            ff = (k + 1) / len(self.trail)
            pygame.draw.circle(surf, scale_col(col, ff * 0.6), p, max(2, int(r * ff * 0.9)))
        draw_ball(surf, (b[0], b[1]), r, col, self.theme.ball_style)
        draw_parts(surf, self.parts, 4)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 56, (255, 255, 255), (cx, self.q_y))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, self.q_y))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"x{self.br / self.r0:.1f}", s, (255, 255, 255), (cx - 170, self.c_y))
        text(surf, font, "BALL SIZE", 30, (170, 175, 200), (cx - 170, self.l_y), shadow=False)
        text(surf, font, f"{self.nb - self.cur}", 96, (255, 255, 255), (cx + 170, self.c_y))
        text(surf, font, "BANDS LEFT", 30, (170, 175, 200), (cx + 170, self.l_y), shadow=False)


# --------------------------------------------------------------------------- clash (clock hands doubler)
class ClashScene(Scene):
    """Two toothed blades pinned at the circle centre swing towards each other like
    clock hands (one left, one right), CLASH, bounce back, swing round and clash
    again at the top. Balls trapped between the blades at a clash come out x2;
    balls that slip past the blade tips are missed. Goal: reach the target."""
    mode = "clash"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        self.c = np.array([540.0, 1075.0])
        self.R = 420.0
        self.hub = 46.0
        self.L = self.R - 14.0   # blade tip almost touches the rim
        self.br = 10
        self.g = r.uniform(1300, 1600)
        self.target = n or 1000
        self.phmin = 0.11
        self.ph = self.phmin + 0.9               # open angle from the bottom line
        self.dir = -1                            # closing towards the bottom first
        self.om0 = r.uniform(0.6, 0.68)
        self.pause = 0.0
        self.clashes = 0
        self.caught_total = 0
        self.last_gain = 0
        self.gain_t = -9.0
        self.gain_pos = (540, 1075)
        self.shock = []                          # [x, y, age]
        ang = r.uniform(-2.4, -0.7)
        self.X = np.array([[self.c[0] + math.cos(ang) * 230, self.c[1] + math.sin(ang) * 230]])
        self.V = np.array([[r.uniform(-250, 250), 0.0]])
        self.cool = np.zeros(1)
        self.hue = np.array([r.random()])
        self.side = np.zeros((1, 2))
        self.trap = np.zeros(1, bool)
        self.parts = []
        self.frags = []
        self.trail = [self.X.copy()]
        self.counter = 1
        self.shake = 0.0
        self.pick_text(self.target)

    # blade angles (screen coords, pi/2 = straight down)
    def angles(self):
        return math.pi / 2 + self.ph, math.pi / 2 - self.ph

    def half_w(self, along):
        return 7 + 36 * np.clip(along / self.L, 0, 1) ** 1.3

    def progress(self):
        return math.log2(max(1, len(self.X))) / math.log2(self.target)

    def finished(self):
        return len(self.X) >= self.target

    def omega(self):
        # speed up a little over time and accelerate into every clash
        lim = self.phmin if self.dir < 0 else math.pi - self.phmin
        u = 1 - abs(self.ph - lim) / (math.pi - 2 * self.phmin)
        return self.om0 * (1 + 0.004 * self.t) * (0.55 + 1.1 * u * u)

    def on_finish(self):
        super().on_finish()
        self.audio.add(self.t, "shatter", self.sfx.note(2), 1.1, 0)
        c, R = self.c, self.R
        for k in range(48):
            a = k / 48 * 6.28
            sp = self.rng.uniform(300, 700)
            self.frags.append([c[0] + math.cos(a) * R, c[1] + math.sin(a) * R,
                               math.cos(a) * sp, math.sin(a) * sp - 300, a, self.rng.uniform(-6, 6), 1.0])
        d = self.X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-6
        sp = np.array([self.rng.uniform(500, 1100) for _ in range(len(self.X))])
        self.V = d / dist[:, None] * sp[:, None] + np.array([0, -350.0])
        self.cool[:] = 99

    def between(self, X):
        """balls inside the closing wedge (between the blades, on the clash side)"""
        d = X - self.c
        ang = np.arctan2(d[:, 1], d[:, 0])
        cdir = math.pi / 2 if self.dir < 0 else -math.pi / 2
        diff = np.abs((ang - cdir + math.pi) % (2 * math.pi) - math.pi)
        half = (self.ph if self.dir < 0 else math.pi - self.ph)
        rho = np.hypot(d[:, 0], d[:, 1])
        return (diff < half) & (rho > self.hub) & (rho < self.L + self.br)

    def step(self, dt):
        X, V, r, c = self.X, self.V, self.br, self.c
        V[:, 1] += self.g * dt
        X += V * dt
        self.cool -= dt
        self.shake = max(0.0, self.shake - dt * 4)
        for s in self.shock:
            s[2] += dt
        self.shock = [s for s in self.shock if s[2] < 0.6]
        self.parts = step_parts(self.parts, dt, 1300, 1.0)
        if self.done_at is not None:
            for f in self.frags:
                f[3] += 1300 * dt
                f[0] += f[2] * dt
                f[1] += f[3] * dt
                f[4] += f[5] * dt
                f[6] -= dt * 0.6
            self.frags = [f for f in self.frags if f[6] > 0]
            return
        # ---- blade motion
        om = 0.0
        if self.pause > 0:
            self.pause -= dt
        else:
            om = self.omega() * self.dir
            self.ph += om * dt
            lim_lo, lim_hi = self.phmin, math.pi - self.phmin
            if self.ph <= lim_lo or self.ph >= lim_hi:
                self.ph = min(max(self.ph, lim_lo), lim_hi)
                self.clash()
                self.dir = -self.dir
                self.pause = 0.22
                om = 0.0
                X, V = self.X, self.V
        # trapped: inside the closing wedge when it is nearly shut
        gap = self.ph if self.dir < 0 else math.pi - self.ph
        if gap < 0.42:
            self.trap |= self.between(X) & (self.cool <= 0)
        else:
            self.trap[:] = False
        # ---- hub
        d = X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
        m = dist < self.hub + r
        if m.any():
            nrm = d[m] / dist[m, None]
            X[m] = c + nrm * (self.hub + r)
            vn = (V[m] * nrm).sum(1)
            V[m] -= (1.8 * np.minimum(vn, 0))[:, None] * nrm
        # ---- blades (A turns with +om, B with -om)
        aA, aB = self.angles()
        for k, (a, w) in enumerate(((aA, om), (aB, -om))):
            u = np.array([math.cos(a), math.sin(a)])
            nv = np.array([-u[1], u[0]])
            d = X - c
            dn = d @ nv
            al = d @ u
            free = (self.cool > 0) | self.trap | (al <= 0) | (al > self.L + r)
            self.side[free, k] = np.where(dn[free] >= 0, 1.0, -1.0)
            new = self.side[:, k] == 0
            self.side[new, k] = np.where(dn[new] >= 0, 1.0, -1.0)
            s = self.side[:, k]
            hw = self.half_w(al) + r
            onb = (al > 0) & (al < self.L + r * 0.5)
            hitm = (~free) & onb & ((np.abs(dn) < hw) | (np.sign(dn) != s))
            if hitm.any():
                idx = np.where(hitm)[0]
                X[idx] += (s[idx] * hw[idx] - dn[idx])[:, None] * nv
                vrod = w * al[idx]
                vn = V[idx] @ nv - vrod
                bad = vn * s[idx] < 0
                j = idx[bad]
                V[j] -= (1.6 * vn[bad])[:, None] * nv
        # trapped balls are squeezed with the blades: damp them, keep them inside the wedge
        if self.trap.any():
            V[self.trap] *= 0.9
        # ---- wall
        d = X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
        out = np.where(dist > self.R - r)[0]
        if len(out):
            nrm = d[out] / dist[out, None]
            X[out] = c + nrm * (self.R - r)
            vn = (V[out] * nrm).sum(1)
            V[out] -= (1.85 * np.maximum(vn, 0))[:, None] * nrm
            if len(out) and abs(vn[0]) > 350 and len(X) < 60:
                self.audio.add(self.t, "bounce", self.sfx.note(6), 0.15, pan_of(X[out[0], 0]))
        self.counter = len(self.X)

    def clash(self):
        cdir = math.pi / 2 if self.dir < 0 else -math.pi / 2
        px = self.c[0] + math.cos(cdir) * self.L * 0.6
        py = self.c[1] + math.sin(cdir) * self.L * 0.6
        self.clashes += 1
        self.shake = 1.0
        self.shock.append([px, py, 0.0])
        self.audio.add(self.t, "bang", self.sfx.note(0), 1.0, 0)
        for _ in range(3):
            self.parts += burst_parts(self.rng, px + self.rng.uniform(-30, 30), py + self.rng.uniform(-60, 60),
                                      (255, 240, 200), 6, (200, 600), 0)
        idx = np.where(self.trap)[0]
        self.trap[:] = False
        room = self.target - len(self.X)
        idx = idx[: max(0, room)]
        self.last_gain = len(idx)
        self.gain_t = self.t
        self.gain_pos = (px, py)
        if len(idx) == 0:
            return
        self.caught_total += len(idx)
        out = -np.array([math.cos(cdir), math.sin(cdir)])   # towards the centre
        tang = np.array([-out[1], out[0]])
        n = len(idx)
        sp = np.array([self.rng.uniform(450, 800) for _ in range(n)])[:, None]
        spread = np.array([self.rng.uniform(0.2, 0.9) for _ in range(n)])[:, None]
        v1 = (out + tang * spread) * sp
        v2 = (out - tang * spread) * sp
        self.V[idx] = v1
        self.cool[idx] = 0.3
        self.X = np.vstack([self.X, self.X[idx]])
        self.V = np.vstack([self.V, v2])
        self.cool = np.concatenate([self.cool, np.full(n, 0.3)])
        self.hue = np.concatenate([self.hue, (self.hue[idx] + 0.37) % 1])
        self.side = np.vstack([self.side, np.zeros((n, 2))])
        self.side[idx] = 0
        self.trap = np.concatenate([self.trap, np.zeros(n, bool)])
        self.trail = [self.X.copy()]
        self.pop = 1.0
        k = int(math.log2(max(2, len(self.X))) * 1.4)
        self.audio.add(self.t + 0.05, "double", self.sfx.note(k + 4), 0.7, 0)

    def blade_poly(self, a, scale=1.0, teeth=True):
        c = self.c
        u = np.array([math.cos(a), math.sin(a)])
        nv = np.array([-u[1], u[0]])
        nt = 12
        left, right = [], []
        for i in range(nt * 2 + 1):
            al = self.hub * 0.5 + (self.L - self.hub * 0.5) * i / (nt * 2)
            w = float(self.half_w(al)) * scale
            if teeth and i % 2 == 1 and i > 3:
                w += 6
            left.append(c + u * al + nv * w)
            right.append(c + u * al - nv * w)
        return [tuple(p) for p in left + right[::-1]]

    def draw_blade(self, surf, a, bc):
        c = self.c
        u = np.array([math.cos(a), math.sin(a)])
        nv = np.array([-u[1], u[0]])
        pygame.draw.polygon(surf, scale_col(bc, 0.28), self.blade_poly(a))          # body
        pygame.draw.polygon(surf, scale_col(bc, 0.55), self.blade_poly(a, 0.55, False))  # bevel
        pygame.draw.polygon(surf, scale_col(bc, 0.9), self.blade_poly(a, 0.18, False))   # shine
        pygame.draw.polygon(surf, bc, self.blade_poly(a), 3)
        # heavy end cap at the tip (machine feel)
        w = float(self.half_w(self.L)) + 10
        p0 = c + u * (self.L - 22)
        cap = [p0 + nv * w, p0 + nv * w + u * 20, p0 - nv * w + u * 20, p0 - nv * w]
        pygame.draw.polygon(surf, scale_col(bc, 0.45), [tuple(p) for p in cap])
        pygame.draw.polygon(surf, bc, [tuple(p) for p in cap], 3)
        for f in (0.3, 0.48, 0.66, 0.84):  # bolts
            al = self.L * f
            for sgn in (-1, 1):
                q = c + u * al + nv * sgn * float(self.half_w(al)) * 0.72
                pygame.draw.circle(surf, (235, 235, 245), q, 3)

    def draw(self, surf, font):
        th = self.theme
        c, R = self.c, self.R
        if self.done_at is None:
            sx = self.vrng.uniform(-1, 1) * 10 * self.shake
            col = th.grad(0.15)
            cc = (c[0] + sx, c[1])
            pygame.draw.circle(surf, col, cc, R + 5, 8)
            pygame.draw.circle(surf, scale_col(col, 0.4), cc, R + 18, 2)
            for k in range(72):  # dotted rim like a dial
                a = k / 72 * 6.283
                pygame.draw.circle(surf, scale_col(th.accent, 0.55), (cc[0] + math.cos(a) * (R + 12), cc[1] + math.sin(a) * (R + 12)), 2)
            for s in self.shock:
                rr = 30 + s[2] * 500
                a = max(0.0, 1 - s[2] / 0.6)
                pygame.draw.circle(surf, scale_col((255, 245, 220), a), (s[0], s[1]), rr, 5)
            for k, a in enumerate(self.angles()):
                bc = th.grad(0.3 + 0.5 * k) if not th.rainbow else hue_col(th.h0 + 0.45 * k, 0.6, 1)
                self.draw_blade(surf, a, bc)
            pygame.draw.circle(surf, scale_col(th.accent, 0.25), c, self.hub)
            pygame.draw.circle(surf, th.accent, c, self.hub, 5)
            for k in range(6):
                a = k / 6 * 6.283 + self.ph
                pygame.draw.line(surf, scale_col(th.accent, 0.7), c, (c[0] + math.cos(a) * self.hub * 0.8, c[1] + math.sin(a) * self.hub * 0.8), 3)
            pygame.draw.circle(surf, (255, 255, 255), c, 9)
        for f in self.frags:
            x, y, vx, vy, a, av, life = f
            dd = 24
            pygame.draw.line(surf, scale_col(th.grad(0.15), min(1, life)), (x - math.cos(a + 1.57) * dd, y - math.sin(a + 1.57) * dd),
                             (x + math.cos(a + 1.57) * dd, y + math.sin(a + 1.57) * dd), 8)
        self.trail.append(self.X.copy())
        nt = 5 if len(self.X) < 150 else 2
        self.trail = [tr for tr in self.trail if len(tr) == len(self.X)][-nt:] or [self.X.copy()]
        cols = [th.ball(self.hue[i], self.t) for i in range(len(self.X))]
        draw_balls(surf, self.X, self.trail, cols, self.br, th.ball_style)
        draw_parts(surf, self.parts, 4)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 58, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"{self.counter}", s, (255, 255, 255), (cx - 170, 385))
        text(surf, font, f"BALLS / {self.target}", 30, (170, 175, 200), (cx - 170, 455), shadow=False)
        text(surf, font, f"{self.clashes}", 96, (200, 200, 215), (cx + 170, 385))
        text(surf, font, "CLASHES", 30, (170, 175, 200), (cx + 170, 455), shadow=False)
        age = self.t - self.gain_t
        if self.done_at is None and age < 1.1:
            a = int(255 * min(1, (1.1 - age) / 0.4))
            msg = f"+{self.last_gain}" if self.last_gain else "MISSED!"
            colr = self.theme.accent if self.last_gain else (255, 90, 90)
            text(surf, font, msg, int(70 + 30 * max(0, 1 - age * 4)), colr,
                 (self.gain_pos[0], self.gain_pos[1] - 40 - age * 60 + (0 if self.gain_pos[1] > 1075 else 140)), alpha=a)


# --------------------------------------------------------------------------- hammer (beat clash, circle fills up)
HAMMER_COLS = [(255, 80, 200), (255, 225, 80), (80, 130, 255), (255, 95, 70), (80, 255, 215),
               (255, 200, 60), (255, 165, 135), (190, 110, 255), (255, 110, 220)]


class HammerScene(Scene):
    """Two metal hammers on thin arms, pinned at the circle centre, swing towards
    each other and CLASH on the beat (bass boom), bounce back and meet again on
    the other side. Every clash sprays new balls from the clash point; the balls
    pile up (they collide with each other) and get swept by the hammers until the
    circle is full. Background beat track is generated on the same grid."""
    mode = "hammer"
    show_bar = True

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        from scipy.spatial import cKDTree
        self.KD = cKDTree
        r = self.rng
        theme.bg = (0, 0, 0)
        self.c = np.array([540.0, 1080.0])
        self.R = 425.0
        self.target = n or 4000
        self.bpm = r.uniform(112, 120)
        self.beat = 60.0 / self.bpm
        self.period = self.beat * 2
        self.t0 = 0.7
        self.g = 1500.0
        self.p_prev = r.uniform(0, 6.283)       # last clash angle
        self.dA = 1                             # hammer A direction on this swing
        self.swing = self.new_swing(0)
        self.k = 0
        cols = list(HAMMER_COLS)
        r.shuffle(cols)
        self.stage_cols = cols
        self.stage = 0
        self.rim_col = cols[0]
        self.X = np.array([[self.c[0] + r.uniform(-120, 120), self.c[1] - 150]])
        self.P = self.X.copy()
        self.V = np.array([[r.uniform(-300, 300), 0.0]])
        self.col = np.array([cols[0]], float)
        self.side = np.zeros((1, 2))
        self.queue = []          # pending spawns [count_left, x, y, dirx, diry, col, rate]
        self.parts = []
        self.frags = []
        self.shake = 0.0
        self.flash_rim = 0.0
        self.counter = 1
        self.sched = [(0, 1), (1.6, 2), (2.7, 4), (3.7, 8), (4.8, 16), (7, 40), (11, 150), (17, 500),
                      (26, 1250), (36, 2300), (46, 3300), (56, self.target)]
        self.music()
        self.pick_text(self.target)

    # ---------------- motion
    def new_swing(self, k):
        r = self.rng
        tA = self.t0 + k * self.period
        span = r.uniform(0.75, 1.25) * math.pi       # A's travel; B travels 2pi - span
        return (tA - self.period if k else 0.0, tA, span)

    def angles(self):
        t_start, t_hit, span = self.swing
        if self.done_at is not None or self.t < (self.t0 if self.k == 0 else 0):
            pass
        s = (self.t - t_start) / max(1e-6, t_hit - t_start)
        s = min(max(s, 0.0), 1.0)
        e = s ** 1.7
        if self.k == 0:   # first swing: start open (A at p-1.2, B at p+1.2) and close
            a = self.p_prev + self.dA * (-1.3 + 1.3 * e)
            b = self.p_prev - self.dA * (-1.3 + 1.3 * e)
            return a, b, e, s
        a = self.p_prev + self.dA * span * e
        b = self.p_prev - self.dA * (2 * math.pi - span) * e
        return a, b, e, s

    def omegas(self):
        t_start, t_hit, span = self.swing
        T = t_hit - t_start
        s = min(max((self.t - t_start) / T, 0), 1)
        de = 1.7 * s ** 0.7 / T
        if self.k == 0:
            return self.dA * 1.3 * de, -self.dA * 1.3 * de
        return self.dA * span * de, -self.dA * (2 * math.pi - span) * de

    def radius(self):
        n = max(1, len(self.X))
        return float(np.clip(15 * (n / 30) ** -0.2, 6.4, 15))

    def want(self, t):
        pts = self.sched
        for (t1, n1), (t2, n2) in zip(pts, pts[1:]):
            if t <= t2:
                f = (t - t1) / (t2 - t1)
                return int(round(math.exp(math.log(n1) + f * (math.log(n2) - math.log(n1)))))
        return self.target

    def half_w(self, al):
        h0 = self.R * 0.47
        f = np.clip((al - h0) / (self.R - h0), 0, 1)
        return np.where(al < h0, 2.5, 6 + 22 * f)

    def progress(self):
        return min(1.0, len(self.X) / self.target)

    def finished(self):
        return len(self.X) >= self.target and not self.queue and self.t > getattr(self, "full_t", 1e9) + 1.6

    # ---------------- music (same beat grid as the clashes)
    def music(self):
        sf = self.sfx
        b = self.beat
        T = DURATION_CAP + 8
        n = int((T - self.t0) / (b / 2)) + 1
        for i in range(n):
            t = self.t0 + i * b / 2 - 0.0
            if t < 0:
                continue
            if i % 2 == 0:
                self.audio.add(t, "kick", 55, 0.55 if (i // 2) % 2 else 0.3, 0)
            self.audio.add(t + 0.005, "hat", 8000, 0.16 if i % 2 else 0.09, 0.3 if i % 4 == 1 else -0.3)
            if i % 4 == 3 or (i % 8 == 5):
                step = [0, 2, 4, 2, 5, 4, 7, 4][(i // 4) % 8]
                self.audio.add(t, "bongo", sf.note(step + 5), 0.35, -0.4 if i % 8 == 3 else 0.4)
        bar = b * 4
        for j in range(int(T / bar) + 1):
            root = [0, 0, 3, 4, 0, 0, 5, 4][j % 8]
            self.audio.add(self.t0 + j * bar, "bass", sf.note(root, -1), 0.55, 0)
            self.audio.add(self.t0 + j * bar + b * 2.5, "bass", sf.note(root, -1), 0.35, 0)

    # ---------------- simulation
    def step(self, dt):
        r = self.radius()
        if self.done_at is None:
            t_start, t_hit, span = self.swing
            if self.t >= t_hit:
                self.clash()
        a, b, e, s = self.angles()
        wa, wb = self.omegas()
        if self.done_at is not None:
            wa = wb = 0.0
        self.shake = max(0.0, self.shake - dt * 5)
        self.flash_rim = max(0.0, self.flash_rim - dt * 2.5)
        self.parts = step_parts(self.parts, dt, 900, 1.2)
        # spawn stream
        if self.queue and self.done_at is None:
            q = self.queue[0]
            k = min(q[0], max(1, int(q[6] * dt + self.rng.random())))
            q[0] -= k
            ang = math.atan2(q[4], q[3])
            new = []
            vs = []
            for _ in range(k):
                aa = ang + self.rng.uniform(-0.55, 0.55)
                sp = self.rng.uniform(350, 900)
                new.append([q[1] + self.rng.uniform(-8, 8), q[2] + self.rng.uniform(-8, 8)])
                vs.append([math.cos(aa) * sp, math.sin(aa) * sp])
            new = np.array(new)
            vs = np.array(vs)
            self.X = np.vstack([self.X, new])
            self.P = np.vstack([self.P, new - vs * dt])
            self.V = np.vstack([self.V, vs])
            jit = np.array([[self.rng.uniform(-25, 25) for _ in range(3)] for _ in range(k)])
            self.col = np.vstack([self.col, np.clip(np.array(q[5], float) + jit, 0, 255)])
            self.side = np.vstack([self.side, np.zeros((k, 2))])
            if q[0] <= 0:
                self.queue.pop(0)
            if len(self.X) >= self.target and not hasattr(self, "full_t"):
                self.full_t = self.t
        X = self.X
        if self.done_at is not None:
            self.V[:, 1] += 1300 * dt
            X += self.V * dt
            for f in self.frags:
                f[3] += 1300 * dt
                f[0] += f[2] * dt
                f[1] += f[3] * dt
                f[4] += f[5] * dt
                f[6] -= dt * 0.6
            self.frags = [f for f in self.frags if f[6] > 0]
            return
        # predict
        prev = X.copy()
        X += self.V * dt
        X[:, 1] += self.g * dt * dt
        c = self.c
        # ball-ball
        if len(X) > 1:
            pairs = self.KD(X).query_pairs(2 * r, output_type="ndarray")
            if len(pairs):
                i, j = pairs[:, 0], pairs[:, 1]
                for _ in range(2):
                    d = X[j] - X[i]
                    dist = np.sqrt((d ** 2).sum(1)) + 1e-6
                    ov = (2 * r - dist) / dist * 0.5
                    ov = np.maximum(ov, 0)[:, None] * d * 0.9
                    corr = np.zeros_like(X)
                    np.add.at(corr, i, -ov)
                    np.add.at(corr, j, ov)
                    X += corr
        # hammers
        for k, (ang, w) in enumerate(((a, wa), (b, wb))):
            u = np.array([math.cos(ang), math.sin(ang)])
            nv = np.array([-u[1], u[0]])
            d = X - c
            dn = d @ nv
            al = d @ u
            free = (al <= 0) | (al > self.R + r)
            self.side[free, k] = np.where(dn[free] >= 0, 1.0, -1.0)
            new = self.side[:, k] == 0
            self.side[new, k] = np.where(dn[new] >= 0, 1.0, -1.0)
            sd = self.side[:, k]
            hw = self.half_w(al) + r
            hit = (~free) & ((np.abs(dn) < hw) | (np.sign(dn) != sd))
            if hit.any():
                idx = np.where(hit)[0]
                X[idx] += (sd[idx] * hw[idx] - dn[idx])[:, None] * nv
                # hammer drags the ball along its swing
                X[idx] += (w * al[idx] * dt * 0.15)[:, None] * nv
        # hub + wall
        d = X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
        m = dist > self.R - r
        if m.any():
            X[m] = c + d[m] / dist[m, None] * (self.R - r)
        m = dist < 10 + r
        if m.any():
            X[m] = c + d[m] / dist[m, None] * (10 + r)
        V = (X - prev) / dt
        # bounce off the rim a bit (PBD alone is dead)
        d = X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
        rim = dist > self.R - r - 0.5
        if rim.any():
            nrm = d[rim] / dist[rim, None]
            vn = (self.V[rim] * nrm).sum(1)
            vt = self.V[rim] - vn[:, None] * nrm
            bounce = np.where(vn > 0, -vn * (0.55 if len(X) < 200 else 0.15), (V[rim] * nrm).sum(1))
            V[rim] = vt * 0.995 + bounce[:, None] * nrm
            if len(X) < 40:
                for ii in np.where(rim)[0][:2]:
                    if (self.V[ii] ** 2).sum() > 400 ** 2:
                        self.audio.add(self.t, "bounce", self.sfx.note(7), 0.12, pan_of(X[ii, 0]))
        sp = np.hypot(V[:, 0], V[:, 1])
        fast = sp > 2200
        if fast.any():
            V[fast] *= (2200 / sp[fast])[:, None]
        self.V = V
        # slowly blend everything towards the current stage colour
        if len(self.col) and int(self.t * 120) % 6 == 0:
            self.col += (np.array(self.rim_col, float) - self.col) * 0.004
        self.counter = len(self.X)

    def clash(self):
        a, b, e, s = self.angles()
        p = (a + b) / 2 if self.k else self.p_prev
        p = math.atan2(math.sin(a) + math.sin(b), math.cos(a) + math.cos(b))
        self.k += 1
        self.p_prev = p
        self.dA = -self.dA          # bounce back
        self.swing = self.new_swing(self.k)
        if self.k % 5 == 0:
            self.stage = (self.stage + 1) % len(self.stage_cols)
        self.rim_col = self.stage_cols[self.stage]
        self.shake = 1.0
        self.flash_rim = 1.0
        u = np.array([math.cos(p), math.sin(p)])
        px, py = self.c + u * self.R * 0.72
        self.audio.add(self.t, "bang", self.sfx.note(0), 1.0, pan_of(px))
        for _ in range(2):
            self.parts += burst_parts(self.rng, px, py, (255, 245, 225), 8, (250, 700), 0)
        want = self.want(self.t)
        pending = sum(q[0] for q in self.queue)
        add = max(1 if len(self.X) + pending < self.target else 0, want - len(self.X) - pending)
        add = min(add, self.target - len(self.X) - pending)
        if add > 0:
            rate = max(30, add / 0.35)
            self.queue.append([add, px, py, -u[0], -u[1], self.rim_col, rate])
            self.pop = 1.0
            self.audio.add(self.t + 0.06, "double", self.sfx.note(4 + min(10, int(math.log2(add + 1)))), 0.45, pan_of(px))

    def on_finish(self):
        super().on_finish()
        self.audio.add(self.t, "shatter", self.sfx.note(2), 1.1, 0)
        self.audio.add(self.t, "bang", self.sfx.note(0), 1.0, 0)
        c, R = self.c, self.R
        for k in range(60):
            a = k / 60 * 6.28
            sp = self.rng.uniform(300, 700)
            self.frags.append([c[0] + math.cos(a) * R, c[1] + math.sin(a) * R,
                               math.cos(a) * sp, math.sin(a) * sp - 300, a, self.rng.uniform(-6, 6), 1.0])
        d = self.X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-6
        sp = np.array([self.rng.uniform(400, 1200) for _ in range(len(self.X))])
        self.V = d / dist[:, None] * sp[:, None] + np.array([0, -400.0])

    # ---------------- drawing
    def hammer_strips(self, ang, off):
        """silver cone head as shaded strips (dark edges, bright highlight)"""
        c = self.c + off
        u = np.array([math.cos(ang), math.sin(ang)])
        nv = np.array([-u[1], u[0]])
        h0, h1 = self.R * 0.47, self.R - 5
        out = []
        shades = [0.35, 0.55, 0.8, 1.0, 0.85, 0.6, 0.45, 0.3]
        ns = len(shades)
        for k, sh in enumerate(shades):
            f0, f1 = -1 + 2 * k / ns, -1 + 2 * (k + 1) / ns
            w0, w1 = 6.0, 28.0
            poly = [c + u * h0 + nv * w0 * f0, c + u * h1 + nv * w1 * f0,
                    c + u * h1 + nv * w1 * f1, c + u * h0 + nv * w0 * f1]
            out.append(([tuple(p) for p in poly], sh))
        return out, c, u, nv, h0, h1

    def draw_hammer(self, surf, ang, off):
        strips, c, u, nv, h0, h1 = self.hammer_strips(ang, off)
        pygame.draw.line(surf, (120, 124, 135), c, c + u * h0, 3)        # thin arm
        for poly, sh in strips:
            v = int(45 + 125 * sh)
            pygame.draw.polygon(surf, (v, v, min(255, v + 10)), poly)
        # collar + rim plate
        for al, w, L in ((h0 + 4, 11, 16), (h1 - 6, 30, 10)):
            q = c + u * al
            poly = [q + nv * w - u * L / 2, q + nv * w + u * L / 2, q - nv * w + u * L / 2, q - nv * w - u * L / 2]
            pygame.draw.polygon(surf, (150, 152, 165), [tuple(p) for p in poly])
            pygame.draw.polygon(surf, (225, 228, 238), [tuple(p) for p in poly], 2)
        pygame.draw.line(surf, (40, 40, 48), c + u * h0 + nv * 2, c + u * h1 + nv * 8, 1)

    def draw(self, surf, font):
        sh = self.shake
        off = np.array([self.vrng.uniform(-1, 1) * 9 * sh, self.vrng.uniform(-1, 1) * 9 * sh])
        c = self.c + off
        R = self.R
        if self.done_at is None:
            rc = lerp_col(self.rim_col, (255, 255, 255), 0.55 + 0.45 * (1 - self.flash_rim))
            glow = scale_col(self.rim_col, 0.25 + 0.75 * self.flash_rim)
            pygame.draw.circle(surf, glow, c, R + 10 + 6 * sh, 10)
            pygame.draw.circle(surf, rc, c, R + 3, 4)
        r = self.radius()
        if self.done_at is None or True:
            X = self.X + off
            cols = self.col.astype(int)
            ri = max(2, int(round(r)))
            hl = max(1, int(r * 0.35))
            for i in range(len(X)):
                x, y = X[i]
                cc = cols[i]
                pygame.draw.circle(surf, (int(cc[0]), int(cc[1]), int(cc[2])), (x, y), ri)
                pygame.draw.circle(surf, (255, 255, 255), (x - r * 0.3, y - r * 0.3), hl)
        if self.done_at is None:
            a, b, e, s = self.angles()
            self.draw_hammer(surf, a, off)
            self.draw_hammer(surf, b, off)
            pygame.draw.circle(surf, (20, 20, 24), c, 10)
            pygame.draw.circle(surf, (230, 230, 240), c, 10, 2)
        for f in self.frags:
            x, y, vx, vy, a, av, life = f
            dd = 24
            pygame.draw.line(surf, scale_col(self.rim_col, min(1, life)), (x - math.cos(a + 1.57) * dd, y - math.sin(a + 1.57) * dd),
                             (x + math.cos(a + 1.57) * dd, y + math.sin(a + 1.57) * dd), 6)
        draw_parts(surf, self.parts, 4)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 58, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.rim_col, (cx, 262))
        s = int(96 * (1 + 0.2 * self.pop))
        text(surf, font, f"{len(self.X)}", s, (255, 255, 255), (cx - 170, 385))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx - 170, 455), shadow=False)
        pct = int(100 * min(1, len(self.X) / self.target))
        text(surf, font, f"{pct}%", 96, (255, 255, 255), (cx + 170, 385))
        text(surf, font, "FULL", 30, (170, 175, 200), (cx + 170, 455), shadow=False)


# --------------------------------------------------------------------------- press (2 pistons clap on the beat)
def beat_music(audio, sfx, t0, beat, T):
    """drum + bass bed on a fixed beat grid (kick, hats, bongos, bass)"""
    n = int((T - t0) / (beat / 2)) + 1
    for i in range(n):
        t = t0 + i * beat / 2
        if t < 0:
            continue
        if i % 2 == 0:
            audio.add(t, "kick", 55, 0.55 if (i // 2) % 2 else 0.3, 0)
        audio.add(t + 0.005, "hat", 8000, 0.16 if i % 2 else 0.09, 0.3 if i % 4 == 1 else -0.3)
        if i % 4 == 3 or i % 8 == 5:
            step = [0, 2, 4, 2, 5, 4, 7, 4][(i // 4) % 8]
            audio.add(t, "bongo", sfx.note(step + 5), 0.35, -0.4 if i % 8 == 3 else 0.4)
    bar = beat * 4
    for j in range(int(T / bar) + 1):
        root = [0, 0, 3, 4, 0, 0, 5, 4][j % 8]
        audio.add(t0 + j * bar, "bass", sfx.note(root, -1), 0.55, 0)
        audio.add(t0 + j * bar + beat * 2.5, "bass", sfx.note(root, -1), 0.35, 0)


class PressScene(Scene):
    """Two heavy pistons sit opposite each other on the rim. On every beat they turn
    to a new angle and SLAM into the middle, clapping their pads together (bass boom).
    Balls squeezed between the pads come out x2, shot sideways; the rest are missed."""
    mode = "press"

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx)
        r = self.rng
        theme.bg = (0, 0, 0)
        self.c = np.array([540.0, 1080.0])
        self.R = 420.0
        self.target = n or 1000
        self.br = 11
        self.Lp = r.uniform(125, 145)     # pad length
        self.T = 40.0                     # pad thickness
        self.bpm = r.uniform(64, 70)
        self.beat = 60 / self.bpm
        self.P = self.beat * 2            # one clap every 2 beats
        self.t0 = 1.0
        self.th = r.uniform(0, 3.14)
        self.th_from = self.th
        self.th_to = self.th + r.choice([-1, 1]) * r.uniform(0.6, 1.4)
        self.k = 0
        self.d_out = self.R - 30
        self.d = self.d_out
        self.aim_i = 0
        self.vd = 0.0
        self.claps = 0
        self.last_gain = 0
        self.gain_t = -9
        ang = r.uniform(0, 6.28)
        self.X = np.array([[self.c[0] + math.cos(ang) * 150, self.c[1] + math.sin(ang) * 150]])
        sp = r.uniform(450, 600)
        a2 = r.uniform(0, 6.28)
        self.V = np.array([[math.cos(a2) * sp, math.sin(a2) * sp]])
        self.hue = np.array([r.random()])
        self.cool = np.zeros(1)
        self.trap = np.zeros(1, bool)
        self.parts = []
        self.frags = []
        self.shake = 0.0
        self.flash_rim = 0.0
        self.stage_cols = list(HAMMER_COLS)
        r.shuffle(self.stage_cols)
        self.rim_col = self.stage_cols[0]
        self.trail = [self.X.copy()]
        beat_music(self.audio, sfx, self.t0 - self.P * 0.0, self.beat, DURATION_CAP + 8)
        self.pick_text(self.target)

    def progress(self):
        return math.log2(max(1, len(self.X))) / math.log2(self.target)

    def finished(self):
        return len(self.X) >= self.target

    def phase(self):
        """0..1 inside the current clap cycle; the clap happens at u = 0.78"""
        x = (self.t - self.t0) / self.P + 0.78
        return x - math.floor(x), math.floor(x)

    def pose(self):
        u, k = self.phase()
        d_in = self.T / 2
        if u < 0.42:      # retracted, turning to the next angle
            e = u / 0.42
            e = e * e * (3 - 2 * e)
            th = self.th_from + (self.th_to - self.th_from) * e
            return th, self.d_out, 0.0
        th = self.th_to
        if u < 0.78:      # slam in, accelerating
            e = (u - 0.42) / 0.36
            d = self.d_out - (self.d_out - d_in) * e ** 2.2
            vd = -(self.d_out - d_in) * 2.2 * e ** 1.2 / (0.36 * self.P)
            return th, d, vd
        e = (u - 0.78) / 0.22  # pull back
        e = 1 - (1 - e) ** 2
        return th, d_in + (self.d_out - d_in) * e, (self.d_out - d_in) * 2 * (1 - e) / (0.22 * self.P)

    def step(self, dt):
        r, c = self.br, self.c
        u, k = self.phase()
        if k != self.k and self.done_at is None and self.t > self.t0 - 0.01:
            self.k = k
            self.clap()
        if len(self.X) < 8 and u < 0.40 and self.done_at is None and self.aim_i is not None and self.aim_i < len(self.X):
            # early on the pistons track one ball while they turn, so the start is not slow
            b = self.X[self.aim_i]
            a = math.atan2(b[1] - c[1], b[0] - c[0])
            da = (a - self.th_to + math.pi / 2) % math.pi - math.pi / 2
            self.th_to += da * min(1.0, dt * 6)
        th, d, vd = self.pose()
        self.th, self.d, self.vd = th, d, vd
        self.shake = max(0.0, self.shake - dt * 5)
        self.flash_rim = max(0.0, self.flash_rim - dt * 2.5)
        self.parts = step_parts(self.parts, dt, 900, 1.1)
        X, V = self.X, self.V
        self.cool -= dt
        if self.done_at is not None:
            V[:, 1] += 1300 * dt
            X += V * dt
            for f in self.frags:
                f[3] += 1300 * dt
                f[0] += f[2] * dt
                f[1] += f[3] * dt
                f[4] += f[5] * dt
                f[6] -= dt * 0.6
            self.frags = [f for f in self.frags if f[6] > 0]
            return
        V[:, 1] += 250 * dt
        X += V * dt
        uvec = np.array([math.cos(th), math.sin(th)])
        lvec = np.array([-uvec[1], uvec[0]])
        rel = X - c
        al = rel @ uvec
        lat = rel @ lvec
        inlat = np.abs(lat) < self.Lp / 2 + r * 0.5
        gap = d - self.T / 2
        # trapped: squeezed between the pads just before the clap
        if gap < r + 6 and vd < 0:
            self.trap |= inlat & (np.abs(al) < gap + r + 2) & (self.cool <= 0)
        if self.trap.any():
            tr = self.trap
            X[tr] -= np.outer(al[tr] - np.clip(al[tr], -max(gap, 0), max(gap, 0)), uvec)
            V[tr] *= 0.5
        for sgn in (1, -1):   # pad at +d and at -d along uvec
            a = al * sgn
            hitm = inlat & (~self.trap) & (self.cool <= 0) & (a > d - self.T / 2 - r) & (a < d + self.T / 2 + r)
            if hitm.any():
                idx = np.where(hitm)[0]
                front = a[idx] < d
                newa = np.where(front, d - self.T / 2 - r, d + self.T / 2 + r)
                X[idx] += np.outer((newa - a[idx]) * sgn, uvec)
                va = (V[idx] @ uvec) * sgn
                padv = vd
                appr = np.where(front, va > padv, va < padv)
                j = idx[appr]
                if len(j):
                    vrel = va[appr] - padv
                    # plough: carried along by the pad (a fast pad would fling it through the other one)
                    k_el = np.where(np.abs(padv) > 300, 1.0, 2.0)
                    V[j] -= np.outer((k_el * vrel) * sgn, uvec)
                    if len(self.X) < 50:
                        self.audio.add(self.t, "bounce", self.sfx.note(5), 0.15, pan_of(X[j[0], 0]))
        # wall: elastic, keep speed lively
        rel = X - c
        dist = np.hypot(rel[:, 0], rel[:, 1]) + 1e-9
        out = np.where(dist > self.R - r)[0]
        if len(out):
            nrm = rel[out] / dist[out, None]
            X[out] = c + nrm * (self.R - r)
            vn = (V[out] * nrm).sum(1)
            V[out] -= (2 * np.maximum(vn, 0))[:, None] * nrm
            sp = np.hypot(V[out, 0], V[out, 1])
            V[out] *= (np.clip(sp, 380, 1100 if len(X) >= 8 else 520) / (sp + 1e-6))[:, None]
            if len(self.X) < 30 and abs(vn[0]) > 250:
                self.audio.add(self.t, "bounce", self.sfx.note(8), 0.12, pan_of(X[out[0], 0]))
        self.counter = len(self.X)

    def clap(self):
        th = self.th_to
        self.claps += 1
        self.shake = 1.0
        self.flash_rim = 1.0
        self.audio.add(self.t, "bang", self.sfx.note(0), 1.0, 0)
        c = self.c
        uvec = np.array([math.cos(th), math.sin(th)])
        lvec = np.array([-uvec[1], uvec[0]])
        for s in (-1, 1):
            p = c + lvec * s * self.Lp / 2
            self.parts += burst_parts(self.rng, p[0], p[1], (255, 245, 225), 8, (250, 650), 0)
        idx = np.where(self.trap)[0]
        self.trap[:] = False
        idx = idx[: max(0, self.target - len(self.X))]
        self.last_gain = len(idx)
        self.gain_t = self.t
        if len(idx):
            if self.claps % 4 == 0:
                self.rim_col = self.stage_cols[(self.claps // 4) % len(self.stage_cols)]
            n = len(idx)
            sp = np.array([self.rng.uniform(650, 1000) for _ in range(n)])[:, None]
            jit = np.array([self.rng.uniform(-0.35, 0.35) for _ in range(n)])[:, None]
            v1 = (lvec + uvec * jit) * sp
            v2 = (-lvec - uvec * jit) * sp
            self.X[idx] -= np.outer(self.X[idx] @ uvec - c @ uvec, uvec)
            self.V[idx] = v1
            self.cool[idx] = 0.25
            self.X = np.vstack([self.X, self.X[idx]])
            self.V = np.vstack([self.V, v2])
            self.cool = np.concatenate([self.cool, np.full(n, 0.25)])
            self.hue = np.concatenate([self.hue, (self.hue[idx] + 0.37) % 1])
            self.trap = np.concatenate([self.trap, np.zeros(n, bool)])
            self.trail = [self.X.copy()]
            self.pop = 1.0
            k = int(math.log2(max(2, len(self.X))) * 1.4)
            self.audio.add(self.t + 0.04, "double", self.sfx.note(k + 4), 0.6, 0)
        # next angle
        self.th_from = th
        self.th_to = th + self.rng.choice([-1, 1]) * self.rng.uniform(0.5, 1.5)
        self.aim_i = self.rng.randrange(len(self.X)) if self.rng.random() < 0.75 else None

    def on_finish(self):
        super().on_finish()
        self.audio.add(self.t, "shatter", self.sfx.note(2), 1.1, 0)
        c, R = self.c, self.R
        for k in range(60):
            a = k / 60 * 6.28
            sp = self.rng.uniform(300, 700)
            self.frags.append([c[0] + math.cos(a) * R, c[1] + math.sin(a) * R,
                               math.cos(a) * sp, math.sin(a) * sp - 300, a, self.rng.uniform(-6, 6), 1.0])
        d = self.X - c
        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-6
        sp = np.array([self.rng.uniform(400, 1100) for _ in range(len(self.X))])
        self.V = d / dist[:, None] * sp[:, None] + np.array([0, -400.0])

    def metal_rect(self, surf, ctr, u, lv, half_l, half_t, base=(150, 154, 168)):
        pts = [ctr + lv * half_l + u * half_t, ctr - lv * half_l + u * half_t,
               ctr - lv * half_l - u * half_t, ctr + lv * half_l - u * half_t]
        pygame.draw.polygon(surf, scale_col(base, 0.55), [tuple(p) for p in pts])
        for k, f in enumerate((0.75, 0.45, 0.2)):   # shiny bands across the thickness
            sh = 0.7 + 0.15 * k
            pp = [ctr + lv * half_l * 0.98 + u * half_t * f, ctr - lv * half_l * 0.98 + u * half_t * f,
                  ctr - lv * half_l * 0.98 - u * half_t * f * 0.3, ctr + lv * half_l * 0.98 - u * half_t * f * 0.3]
            pygame.draw.polygon(surf, scale_col(base, sh), [tuple(p) for p in pp])
        pygame.draw.polygon(surf, (215, 220, 235), [tuple(p) for p in pts], 2)

    def draw(self, surf, font):
        sh = self.shake
        off = np.array([self.vrng.uniform(-1, 1) * 8 * sh, self.vrng.uniform(-1, 1) * 8 * sh])
        c = self.c + off
        R = self.R
        th = self.th
        if self.done_at is None:
            glow = scale_col(self.rim_col, 0.3 + 0.7 * self.flash_rim)
            pygame.draw.circle(surf, glow, c, R + 14 + 5 * sh, 8)
            pygame.draw.circle(surf, (120, 124, 140), c, R + 6, 10)
            pygame.draw.circle(surf, (200, 205, 220), c, R + 1, 2)
            for k in range(48):  # bolts on the rim
                a = k / 48 * 6.283
                pygame.draw.circle(surf, (210, 214, 228), (c[0] + math.cos(a) * (R + 6), c[1] + math.sin(a) * (R + 6)), 2)
        self.trail.append(self.X.copy())
        nt = 5 if len(self.X) < 150 else 2
        self.trail = [t for t in self.trail if len(t) == len(self.X)][-nt:] or [self.X.copy()]
        cols = [self.theme.ball(self.hue[i], self.t) for i in range(len(self.X))]
        draw_balls(surf, self.X + off, [t + off for t in self.trail], cols, self.br, self.theme.ball_style)
        if self.done_at is None:
            u = np.array([math.cos(th), math.sin(th)])
            lv = np.array([-u[1], u[0]])
            for sgn in (1, -1):
                uu = u * sgn
                pad_c = c + uu * self.d
                # stem from the rim to the pad, and the motor block on the rim
                p_rim = c + uu * (R + 6)
                pygame.draw.line(surf, (95, 98, 110), p_rim, pad_c + uu * self.T / 2, 16)
                pygame.draw.line(surf, (190, 195, 210), p_rim, pad_c + uu * self.T / 2, 4)
                self.metal_rect(surf, c + uu * (R + 22), uu, lv, 34, 18, (110, 114, 128))
                self.metal_rect(surf, pad_c, uu, lv, self.Lp / 2, self.T / 2)
                for f in (-0.7, -0.35, 0, 0.35, 0.7):
                    q = pad_c + lv * f * self.Lp / 2
                    pygame.draw.circle(surf, (235, 238, 248), q, 3)
        for f in self.frags:
            x, y, vx, vy, a, av, life = f
            dd = 24
            pygame.draw.line(surf, scale_col((170, 175, 190), min(1, life)), (x - math.cos(a + 1.57) * dd, y - math.sin(a + 1.57) * dd),
                             (x + math.cos(a + 1.57) * dd, y + math.sin(a + 1.57) * dd), 8)
        draw_parts(surf, self.parts, 4)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 58, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.rim_col, (cx, 262))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"{len(self.X)}", s, (255, 255, 255), (cx - 170, 385))
        text(surf, font, f"BALLS / {self.target}", 30, (170, 175, 200), (cx - 170, 455), shadow=False)
        text(surf, font, f"{self.claps}", 96, (200, 200, 215), (cx + 170, 385))
        text(surf, font, "CLAPS", 30, (170, 175, 200), (cx + 170, 455), shadow=False)
        age = self.t - self.gain_t
        if self.done_at is None and age < 0.9 and self.claps:
            a = int(255 * min(1, (0.9 - age) / 0.35))
            msg = f"+{self.last_gain}" if self.last_gain else "MISSED!"
            colr = self.rim_col if self.last_gain else (255, 90, 90)
            text(surf, font, msg, int(70 + 30 * max(0, 1 - age * 4)), colr, (cx, 1080 - 520 - age * 40), alpha=a)


# --------------------------------------------------------------------------- box variants (taller box, new twists)
RACE_COLS = [(255, 60, 90), (60, 150, 255)]


class BoxScene(StringsScene):
    """Taller box (top raised, bottom unchanged) + a twist on the proven strings formula.
    variant: tstrings (classic), tclimb (classic climb), boss (last string is a BOSS band
    with lots of HP), climbboss, thick (strings need 1-3 hits), race (red vs blue: who
    snaps more strings)."""
    q_y, c_y, l_y = 212, 302, 364
    hook_y = 132

    def __init__(self, seed, theme, sfx, n=None, variant="tstrings"):
        climb = variant in ("tclimb", "climbboss", "climbrace")
        r0 = random.Random(f"box-{seed}")
        if n is None:
            n = {"tstrings": r0.randint(560, 680), "tclimb": r0.randint(340, 400), "boss": r0.randint(430, 500),
                 "climbboss": r0.randint(260, 300), "thick": r0.randint(150, 180), "race": r0.randint(520, 600),
                 "mega": 1000, "climbrace": r0.randint(340, 400), "twin": 800}[variant]
        super().__init__(seed, theme, sfx, climb=climb, nstr=n, y0=410)
        self.variant = variant
        self.mode = variant
        r = self.rng
        self.shp = np.ones(n, int)
        self.sflash = np.zeros(n)
        self.boss = variant in ("boss", "climbboss")
        if self.boss:
            self.boss_hp0 = r.randint(260, 320) if variant == "boss" else r.randint(140, 170)
            self.shp[-1] = self.boss_hp0
        if variant == "thick":
            self.shp = np.array([r.choice([1, 2, 2, 3, 3]) for _ in range(n)])
        self.shp0 = self.shp.copy()
        self.race = variant in ("race", "climbrace")
        self.mega = None
        if self.race:
            B = self.balls[0].copy()
            B2 = B.copy()
            B[0] = self.x0 + 220
            B2[0] = self.x1 - 220
            B2[2] = -B[2]
            self.balls = np.array([B, B2])
            self.bhue = np.array([0.0, 0.5])
            self.team = np.array([0, 1])
            self.score = [0, 0]
            self.trail = [self.balls[:, :2].copy()]
            self.counter = 2
        self.pick_text(n)

    def split(self, idx):
        n0 = len(self.balls)
        super().split(idx)
        if self.race and len(self.balls) > n0:
            self.team = np.append(self.team, self.team[idx])

    def ball_colors(self):
        if self.race:
            out = []
            for i in range(len(self.balls)):
                c = RACE_COLS[self.team[i]]
                f = 0.85 + 0.15 * math.sin(self.bhue[i] * 20 + self.t * 2)
                out.append(scale_col(c, f))
            return out
        return super().ball_colors()

    def strike(self, bi, x, vy):
        i = self.cur
        if self.boss and i == self.nstr - 1 and getattr(self, "boss_t", None) is None:
            self.boss_t = self.t
        self.shp[i] -= 1
        self.sflash[i] = 1.0
        if self.shp[i] > 0:
            if not self.boss or i != self.nstr - 1 or self.rng.random() < 0.35:
                self.audio.add(self.t, "hit", self.string_note(i), 0.35 if not self.boss else 0.5, pan_of(x))
            if self.boss and i == self.nstr - 1:
                self.pop = max(self.pop, 0.5)
            return
        if self.race:
            self.score[self.team[bi]] += 1
        if self.boss and i == self.nstr - 1:
            self.audio.add(self.t, "bang", self.sfx.note(0), 1.0, 0)
            self.audio.add(self.t, "shatter", self.sfx.note(2), 0.9, 0)
        self.snap(i, x, vy)
        self.cur += 1

    def step_mega(self, dt):
        """at 45% a huge ball drops in and cuts a stack of strings on every hit"""
        if self.mega is None:
            if self.cur < 0.45 * self.nstr:
                return
            self.mega = [(self.x0 + self.x1) / 2, self.y0 + 80, 420.0, 300.0]
            self.mega_t = self.t
            self.mtrail = []
            self.flash = 1.0
            self.audio.add(self.t, "bang", self.sfx.note(0), 1.0, 0)
        m, r = self.mega, 62
        m[3] += self.g * dt
        m[0] += m[2] * dt
        m[1] += m[3] * dt
        if m[0] < self.x0 + r or m[0] > self.x1 - r:
            m[0] = min(max(m[0], self.x0 + r), self.x1 - r)
            m[2] = -m[2]
            self.audio.add(self.t, "bounce", self.sfx.note(2), 0.3, pan_of(m[0]))
        floor = self.sy[self.cur] if self.cur < self.nstr else self.y1
        if m[3] > 0 and m[1] + r >= floor:
            m[1] = floor - r
            if self.cur < self.nstr:
                for _ in range(max(3, self.nstr // 90)):
                    if self.cur < self.nstr:
                        self.snap(self.cur, m[0], m[3])
                        self.cur += 1
                self.audio.add(self.t, "hit", self.sfx.note(0), 0.8, pan_of(m[0]))
                m[3] = -math.sqrt(2 * self.g * max(m[1] - self.y0 - r, 1)) * 0.97
            else:
                m[3] = -abs(m[3]) * 0.8

    def step(self, dt):
        super().step(dt)
        if self.variant == "mega":
            self.step_mega(dt)
        self.sflash = np.maximum(0, self.sflash - dt * 6) if self.t % 0.05 < dt else self.sflash

    def draw(self, surf, font):
        x0, x1 = self.x0, self.x1
        if self.variant == "thick" and self.cur < self.nstr:
            for i in range(self.cur, self.nstr):
                hp = self.shp[i]
                if hp > 1:
                    y = self.sy[i]
                    pygame.draw.line(surf, scale_col(self.scol[i], 0.3 + 0.15 * hp), (x0, y), (x1, y), 1 + hp)
        super().draw(surf, font)
        if self.mega is not None:
            m = self.mega
            c = self.theme.accent
            self.mtrail = (self.mtrail + [(m[0], m[1])])[-8:]
            for k, p in enumerate(self.mtrail[:-1]):
                pygame.draw.circle(surf, scale_col(c, 0.07 * (k + 1)), p, int(62 * (0.5 + 0.06 * k)))
            draw_ball(surf, (m[0], m[1]), 62, c, "solid")
            text(surf, font, "MEGA", 34, (20, 16, 30), (m[0], m[1]), shadow=False)
        if self.boss and self.cur < self.nstr:
            i = self.nstr - 1
            y = self.sy[i]
            f = self.shp[i] / self.boss_hp0
            col = self.theme.accent
            wob = 4 * self.sflash[i] * math.sin(self.t * 70)
            th = int(6 + 12 * f)
            pygame.draw.line(surf, scale_col(col, 0.35), (x0, y + wob), (x1, y + wob), th + 10)
            pygame.draw.line(surf, lerp_col(col, (255, 255, 255), 0.4 * self.sflash[i]), (x0, y + wob), (x1, y + wob), th)
            ly = y + (-34 if not self.climb else 34)
            text(surf, font, f"BOSS  {self.shp[i]}", 34, (255, 255, 255), ((x0 + x1) / 2, ly), shadow=True)

    def left(self):
        return self.nstr - self.cur

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.race:
            if self.done_at is None:
                text(surf, font, self.question, 54, (255, 255, 255), (cx, self.q_y))
            else:
                w = 0 if self.score[0] >= self.score[1] else 1
                text(surf, font, ["RED WINS!", "BLUE WINS!"][w], 88, RACE_COLS[w], (cx, self.q_y))
            for k, sx in ((0, cx - 170), (1, cx + 170)):
                text(surf, font, f"{self.score[k]}", int(96 * (1 + 0.15 * self.pop)), RACE_COLS[k], (sx, self.c_y))
                text(surf, font, ["RED", "BLUE"][k] + " SNAPS", 30, (170, 175, 200), (sx, self.l_y), shadow=False)
            text(surf, font, "VS", 44, (200, 200, 215), (cx, self.c_y))
            return
        if self.mega is not None and self.done_at is None and self.t - self.mega_t < 3:
            q, self.question = self.question, "MEGA BALL DROPPED!"
            super().draw_ui(surf, font)
            self.question = q
            return
        if self.boss and self.cur >= self.nstr - 1 and self.done_at is None:
            text(surf, font, "FINAL BOSS BAND!", 60, self.theme.accent, (cx, self.q_y))
            s = int(96 * (1 + 0.25 * self.pop))
            text(surf, font, f"{self.counter}", s, (255, 255, 255), (cx - 150, self.c_y))
            text(surf, font, "BALLS", 30, (170, 175, 200), (cx - 150, self.l_y), shadow=False)
            text(surf, font, f"{max(0, self.shp[-1])}", 96, (255, 120, 120), (cx + 150, self.c_y))
            text(surf, font, "BOSS HP", 30, (170, 175, 200), (cx + 150, self.l_y), shadow=False)
            return
        super().draw_ui(surf, font)


class TwinScene(BoxScene):
    """Zero gravity: strings above AND below. Balls fly between the two walls of strings;
    x2 zones slide on the side walls. Which side clears first?"""

    def __init__(self, seed, theme, sfx, n=None):
        super().__init__(seed, theme, sfx, n=n, variant="twin")
        r = self.rng
        h = self.nstr // 2
        self.nstr = 2 * h
        mid = (self.y0 + self.y1) / 2
        self.lines = [np.linspace(mid - 150, self.y0 + 8, h), np.linspace(mid + 150, self.y1 - 8, h)]
        self.cols = [[theme.grad(0.45 * (1 - i / h)) for i in range(h)], [theme.grad(0.55 + 0.45 * i / h) for i in range(h)]]
        self.c = [0, 0]
        self.h = h
        self.speed = r.uniform(840, 920)
        a = r.uniform(0.5, 0.9)
        self.balls = np.array([[(self.x0 + self.x1) / 2, mid, self.speed * math.sin(a), self.speed * math.cos(a) * r.choice([-1, 1])]])
        self.trail = [self.balls[:, :2].copy()]
        self.zh = r.randint(62, 78)
        self.first = None

    def finished(self):
        return min(self.c) >= self.h

    def edge(self, k):
        c = self.c[k]
        return self.lines[k][c] if c < self.h else (self.y0 if k == 0 else self.y1)

    def zones(self):
        mid, amp = (self.y0 + self.y1) / 2, 130 + 250 * self.progress()
        a = self.t * self.zone_speed * 1.4 + self.zone_phase
        return mid + amp * math.sin(a), mid + amp * math.sin(a + 2.2)

    def step(self, dt):
        B, r = self.balls, self.br
        B[:, 0] += B[:, 2] * dt
        B[:, 1] += B[:, 3] * dt
        z = self.zones()
        splits = []
        for side, m in ((0, B[:, 0] < self.x0 + r), (1, B[:, 0] > self.x1 - r)):
            for i in np.where(m)[0]:
                B[i, 0] = self.x0 + r if side == 0 else self.x1 - r
                B[i, 2] = abs(B[i, 2]) * (1 if side == 0 else -1)
                if abs(B[i, 1] - z[side]) < self.zh / 2:
                    splits.append(i)
                elif self.rng.random() < 0.5:
                    self.audio.add(self.t, "bounce", self.sfx.note(8), 0.2, pan_of(B[i, 0]))
        for k, sg in ((0, -1), (1, 1)):
            for i in np.where((B[:, 3] * sg > 0) & ((B[:, 1] + sg * r - self.edge(k)) * sg >= 0))[0]:
                e = self.edge(k)
                if (B[i, 1] + sg * r - e) * sg < 0:   # the edge moved away: next ball needs to fly on
                    continue
                if self.c[k] < self.h:
                    j = self.c[k]
                    x = min(max(B[i, 0], self.x0 + 20), self.x1 - 20)
                    col = self.cols[k][j]
                    self.ropes.add(self.x0, x, e, col, sg * 700)
                    self.ropes.add(self.x1, x, e, col, sg * 700)
                    q = int(j / self.h * self.steps)
                    self.audio.add(self.t, "snap", self.sfx.note(q if k == 0 else self.steps - q), 0.8, pan_of(x))
                    self.c[k] += 1
                    self.cur = sum(self.c)
                    if self.c[k] == self.h and self.first is None:
                        self.first = k
                        self.flash = 0.8
                        self.audio.add(self.t, "bang", self.sfx.note(2), 0.8, 0)
                B[i, 1] = e - sg * r
                a = math.atan2(B[i, 2], abs(B[i, 3])) + self.rng.uniform(-0.18, 0.18)
                a = math.copysign(min(max(abs(a), 0.35), 1.0), a)
                B[i, 2], B[i, 3] = self.speed * math.sin(a), -sg * self.speed * math.cos(a)
        for i in splits:
            if len(self.balls) < 256:
                b = self.balls[i].copy()
                b[3] = -b[3]
                self.balls = np.vstack([self.balls, b])
                self.bhue = np.append(self.bhue, (self.bhue[i] + 0.37) % 1)
                self.trail = [np.vstack([tr, tr[i:i + 1]]) for tr in self.trail]
                self.zone_hits += 1
        if splits:
            self.counter = len(self.balls)
            self.pop = 1.0
            self.audio.add(self.t, "double", self.sfx.note(10) * (1 + 0.06 * min(self.zone_hits, 12)), 0.65, 0)
        self.ropes.step(dt)

    def draw(self, surf, font):
        x0, x1 = self.x0, self.x1
        for k in (0, 1):
            for i in range(self.c[k], self.h):
                y = self.lines[k][i]
                top = i == self.c[k]
                pygame.draw.line(surf, scale_col(self.cols[k][i], 1 if top else string_shade(y)), (x0, y), (x1, y), 3 if top else 1)
        self.ropes.draw(surf, 3)
        self.draw_frame(surf)
        acc = self.theme.accent
        for zy, x, s in zip(self.zones(), (x0 - 2, x1 + 2), (1, -1)):
            pygame.draw.line(surf, acc, (x, zy - self.zh / 2), (x, zy + self.zh / 2), 10)
            text(surf, font, "x2", 38, acc, (x + s * 38, zy), shadow=False)
        self.trail = (self.trail + [self.balls[:, :2].copy()])[-(7 if len(self.balls) < 120 else 3):]
        draw_balls(surf, self.balls, self.trail, self.ball_colors(), self.br, self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is not None:
            text(surf, font, ["TOP", "BOTTOM"][self.first] + " CLEARED FIRST!", 74, self.theme.accent, (cx, self.q_y))
        else:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, self.q_y))
        for x, v, l, c in ((cx - 290, self.h - self.c[0], "TOP LEFT", self.cols[0][0]), (cx, self.counter, "BALLS", (255, 255, 255)),
                           (cx + 290, self.h - self.c[1], "BOTTOM LEFT", self.cols[1][-1])):
            text(surf, font, f"{v}", int(90 * (1 + (0.25 * self.pop if x == cx else 0))), c, (x, self.c_y))
            text(surf, font, l, 30, (170, 175, 200), (x, self.l_y), shadow=False)


BOX_VARIANTS = ("mega", "climbrace", "tstrings", "tclimb", "boss", "climbboss", "thick", "race")
NEW_SCENES = {"press": "PressScene", "hammer": "HammerScene", "clash": "ClashScene", "scissor": "ScissorScene", "bands": "BandsScene", "gears": "GearsScene", "galton": "GaltonScene", "planets": "PlanetsScene", "harp": "HarpScene",
              "battle": "BattleScene", "heart": "HeartScene", "laser": "LaserScene", "star": "StarScene"}


def make_scene(mode, seed, palette=None, instrument=None, scale=None, n=None):
    theme = Theme(seed, palette)
    sfx = SoundStyle(seed, instrument, scale)
    if BRAND == "gravity":
        r = random.Random(f"gt-{seed}")
        theme.ball_style = r.choice(["comet", "comet", "solid", "core"])
    if mode == "twin":
        return TwinScene(seed, theme, sfx, n=n)
    if mode in BOX_VARIANTS:
        return BoxScene(seed, theme, sfx, n=n, variant=mode)
    if mode == "tbands":
        return BandsScene(seed, theme, sfx, n=n, tall=True)
    if mode in NEW_SCENES:
        return globals()[NEW_SCENES[mode]](seed, theme, sfx, n=n)
    if mode == "strings":
        return StringsScene(seed, theme, sfx, nstr=n)
    if mode == "climb":
        return StringsScene(seed, theme, sfx, climb=True)
    if mode == "rings":
        return RingsScene(seed, theme, sfx)
    if mode == "grow":
        return GrowScene(seed, theme, sfx)
    if mode == "bricks":
        return BricksScene(seed, theme, sfx)
    if mode == "wave":
        return WaveScene(seed, theme, sfx)
    raise SystemExit("unknown mode " + mode)


def dry_run(mode, seed, n=None, palette=None, scene=False):
    """simulate without drawing; returns finish time or None (and the scene if asked)"""
    sc = make_scene(mode, seed, palette, n=n)
    if isinstance(sc, WaveScene):
        return (sc.T, sc) if scene else sc.T
    while sc.done_at is None and sc.t < DURATION_CAP:
        sc.run_frame()
    return (sc.done_at, sc) if scene else sc.done_at


def good_ending(mode, sc):
    """extra checks so the ending is worth waiting for"""
    if mode == "battle":  # a clear winner, and the lead changed at least once
        return abs(sc.pct() - 0.5) >= 0.05
    if mode == "twin":  # decided late: the second side falls well after the first ball-boom, but close
        return sc.first is not None
    if mode in ("race", "climbrace"):   # close but clear winner
        a, b = sc.score
        return 0.04 <= abs(a - b) / max(1, a + b) <= 0.3
    if mode in ("boss", "climbboss"):  # the boss fight lasts a few seconds
        return getattr(sc, "boss_t", None) is not None and sc.done_at - sc.boss_t >= 5
    if mode == "laser":  # a handful survive
        return 2 <= len(sc.B) <= 12
    return True


def pick_seed(mode, lo=FINISH_LO, hi=FINISH_HI, tries=80, verbose=True, n=None, palette=None):
    rnd = random.Random()
    for k in range(tries):
        s = rnd.randint(1, 10 ** 6)
        t, sc = dry_run(mode, s, n, palette, scene=True)
        ok = t is not None and lo <= t <= hi and good_ending(mode, sc)
        if verbose:
            print(f"  try {k + 1}: seed {s} -> " + (f"{t:.1f}s" if t else "no finish") + ("" if ok else " (skip)"),
                  flush=True)
        if ok:
            return s, t
    raise SystemExit("no good seed found")


def bloom(surf):
    small = pygame.transform.smoothscale(surf, (W // 6, H // 6))
    small = pygame.transform.smoothscale(small, (W // 24, H // 24))
    wide = pygame.transform.smoothscale(small, (W, H))
    mid = pygame.transform.smoothscale(pygame.transform.smoothscale(surf, (W // 4, H // 4)), (W, H))
    mid.fill((150, 150, 150), special_flags=pygame.BLEND_MULT)
    wide.fill((190, 190, 190), special_flags=pygame.BLEND_MULT)
    out = surf.copy()
    out.blit(mid, (0, 0), special_flags=pygame.BLEND_ADD)
    out.blit(wide, (0, 0), special_flags=pygame.BLEND_ADD)
    return out


def load_logo(size=300):
    if not os.path.exists(LOGO_PATH):
        return None
    try:
        img = pygame.transform.smoothscale(pygame.image.load(LOGO_PATH), (size, size))
    except pygame.error:
        return None
    # crop to a circle so the square dark background never shows
    out = pygame.Surface((size, size), pygame.SRCALPHA)
    mask = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (size // 2, size // 2), int(size * 0.435))
    out.blit(img, (0, 0))
    out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return out


def render(sc, out_path, watermark=None, preset="medium"):
    pygame.font.init()
    ft.init()
    font = ft.Font(find_font(), 40)
    logo = load_logo()
    tmpd = tempfile.mkdtemp()
    vid = os.path.join(tmpd, "v.mp4")
    wav = os.path.join(tmpd, "a.wav")
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-preset", preset, "-crf", str(CRF), "-profile:v", "high", "-pix_fmt", "yuv420p", vid],
                          stdin=subprocess.PIPE)
    frame = 0
    back = sc.theme.backdrop(sc.seed) if BRAND == "gravity" else None
    while not sc.over():
        sc.run_frame()
        surf = pygame.Surface((W, H))
        surf.fill(sc.theme.bg)
        if back is not None:
            surf.blit(back, (0, 0))
        sc.draw(surf, font)
        surf = bloom(surf)
        sc.draw_veil(surf)
        sc.draw_ui(surf, font)
        sc.draw_overlay(surf, font, logo)
        if watermark:
            text(surf, font, watermark, 30, (90, 92, 110), (W // 2, WM_Y), shadow=False)
        if sc.flash > 0:
            fl = pygame.Surface((W, H))
            v = int(70 * sc.flash)
            fl.fill((v, v, v))
            surf.blit(fl, (0, 0), special_flags=pygame.BLEND_ADD)
        ff.stdin.write(pygame.image.tobytes(surf, "RGB"))
        frame += 1
    ff.stdin.close()
    ff.wait()
    dur = frame / FPS
    sc.audio.render(dur, wav)
    # loudness-normalise to -14 LUFS (what YouTube/TikTok/IG play at)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", wav, "-c:v", "copy",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR), "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path], check=True)
    return dur


def main():
    ap = argparse.ArgumentParser(description="Chill Pill satisfying video generator")
    ap.add_argument("--mode", default="random", choices=MODES + ["random"])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--out")
    ap.add_argument("--watermark", default="Chill Pill", help='text at the bottom; "" for none')
    ap.add_argument("--palette", choices=list(PALETTES), help="force a colour palette")
    ap.add_argument("--instrument", choices=INSTRUMENTS, help="force a sound instrument")
    ap.add_argument("--scale", choices=list(SCALES), help="force a musical scale")
    ap.add_argument("--meta", help="write a JSON file with the video's details (default: next to --out)")
    ap.add_argument("--preset", default="medium", help="x264 preset (ultrafast for quick tests)")
    ap.add_argument("--n", type=int, help="main count: strings, balls, ring size... (mode specific)")
    ap.add_argument("--question", help="force the on-screen question")
    ap.add_argument("--hook", help="force the opening hook")
    ap.add_argument("--brand", default="chillpill", choices=["chillpill", "gravity"])
    ap.add_argument("--hint", help="force the rule hint")
    ap.add_argument("--fps", type=int, default=30, choices=[30, 60], help="60 = smoother motion (2x render time)")
    ap.add_argument("--crf", type=int, default=19, help="x264 quality (lower = sharper, bigger file)")
    ap.add_argument("--list", action="store_true", help="list modes, palettes, instruments, scales")
    a = ap.parse_args()
    if a.list:
        print("modes:      ", ", ".join(MODES))
        print("palettes:   ", ", ".join(PALETTES))
        print("instruments:", ", ".join(INSTRUMENTS))
        print("scales:     ", ", ".join(SCALES))
        return
    if not a.out:
        ap.error("--out is required")
    global FPS, SUB, CRF, BRAND
    BRAND = a.brand
    if BRAND == "gravity" and a.watermark == "Chill Pill":
        a.watermark = "Gravity Teaser"
    CRF = a.crf
    if a.fps == 60:  # same physics step (1/120 s), twice the frames
        FPS, SUB = 60, 2
    mode = a.mode if a.mode != "random" else random.choice(MODES)
    seed = a.seed
    if seed is None:
        print(f"mode {mode}: searching for a seed that finishes in {FINISH_LO:.0f}-{FINISH_HI:.0f}s")
        seed, t = pick_seed(mode, n=a.n, palette=a.palette)
        print(f"picked seed {seed}: finishes at {t:.1f}s")
    sc = make_scene(mode, seed, a.palette, a.instrument, a.scale, n=a.n)
    if a.question:
        sc.question = a.question
    if a.hint:
        sc.hint = a.hint
    if a.hook:
        sc.hook = a.hook
    dur = render(sc, a.out, a.watermark or None, a.preset)
    meta = {
        "mode": mode, "seed": seed, "duration": round(dur, 2), "fps": FPS,
        "finish": round(sc.done_at, 2) if sc.done_at else None,
        "palette": sc.theme.name, "background": sc.theme.bg, "ball_style": sc.theme.ball_style,
        "sound": sc.sfx.describe(), "hook": sc.hook, "question": sc.question, "hint": sc.hint,
        "win": sc.win_msg,
        "remake": f"python3 code/satisfy.py --mode {mode} --seed {seed}" + (f" --n {a.n}" if a.n else "")
                  + (f" --palette {a.palette}" if a.palette else "")
                  + (f" --fps {a.fps}" if a.fps != 30 else "") + (f" --crf {a.crf}" if a.crf != 19 else "")
                  + (f' --question "{a.question}"' if a.question else "")
                  + (f' --hint "{a.hint}"' if a.hint else "") + (f' --hook "{a.hook}"' if a.hook else "") + (f" --brand {a.brand}" if a.brand != "chillpill" else "")
                  + f" --out {os.path.basename(a.out)}",
    }
    meta_path = a.meta or os.path.splitext(a.out)[0] + ".json"
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)
    print(f"done {a.out}  mode={mode} seed={seed} duration={dur:.1f}s  palette={sc.theme.name}  "
          f"sound={sc.sfx.describe()}")
    print(f'  hook="{sc.hook}"  question="{sc.question}"')
    if dur < 61.0:
        print("WARNING: video is shorter than 61 s", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
