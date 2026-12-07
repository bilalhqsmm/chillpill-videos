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

# ---- length rules (TikTok Creator Rewards needs > 60 s) ----
MIN_TOTAL = 61.5          # hard floor for every video, including the outro
OUTRO_MIN = 4.0           # celebration + follow card after the finish
FINISH_LO, FINISH_HI = 57.0, 68.0   # --mode random only accepts seeds finishing here
DURATION_CAP = 70.0       # stop waiting for a finish after this

# ---- layout: keep text out of the bottom ~280 px (Shorts/TikTok captions) ----
HOOK_Y = 165
BAR_Y = 1622
WM_Y = 1665

MODES = ["strings", "climb", "rings", "grow", "bricks", "wave"]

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
    "rainbow": (None, None, (255, 230, 90)),
}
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
}
HINTS = {
    "strings": ["Touch the x2 zone = DOUBLE", "x2 zone = 2 balls", "Every x2 = twice the power"],
    "climb":   ["Every bounce = higher", "Each bounce gains height", "Floor x2 = DOUBLE"],
    "rings":   ["Every ring broken = +1 ball", "Find the gap = +1 ball", "Each escape adds a ball"],
    "grow":    ["Every bounce = it grows", "Each hit makes it bigger", "Bigger on every bounce"],
    "bricks":  ["Floor x2 zone = DOUBLE", "Hit the x2 zone = 2 balls", "Every x2 = more balls"],
    "wave":    ["Each row swings a bit faster", "Same start. Different speeds.", "Listen to the patterns"],
}
WINS = {
    "strings": ["ALL SNAPPED!", "CLEAN SWEEP!", "ALL GONE!"],
    "climb":   ["IT TOUCHED THE TOP!", "TOP REACHED!", "IT MADE IT!"],
    "rings":   ["ESCAPED!", "FREEDOM!", "ALL RINGS BROKEN!"],
    "grow":    ["FILLED!", "100%!", "PERFECT FIT!"],
    "bricks":  ["WALL DESTROYED!", "ALL BRICKS GONE!", "CLEARED!"],
    "wave":    ["PERFECT SYNC!", "LINED UP!", "IN SYNC!"],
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
            pygame.draw.lines(surf, scale_col(col, f), False, self.P[s:s + n].tolist(), width)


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
    if style == "ring":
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
                if logo is not None:
                    lg = logo.copy()
                    lg.set_alpha(int(255 * a))
                    s = 1 + 0.04 * math.sin((t - self.done_at) * 3)
                    lg2 = pygame.transform.smoothscale(lg, (int(lg.get_width() * s), int(lg.get_height() * s)))
                    lg2.set_alpha(int(255 * a))
                    surf.blit(lg2, lg2.get_rect(center=(cx, 1000)))
                text(surf, font, self.follow, 52, (255, 255, 255), (cx, 1200), alpha=int(255 * a))


# --------------------------------------------------------------------------- strings / climb
class StringsScene(Scene):
    def __init__(self, seed, theme, sfx, climb=False):
        super().__init__(seed, theme, sfx)
        self.mode = "climb" if climb else "strings"
        r = self.rng
        self.climb = climb
        self.x0, self.x1 = 130, 950
        self.y0, self.y1 = 500, 1560
        self.g = r.uniform(2100, 2500)
        self.br = r.randint(13, 17)
        n = r.randint(520, 640) if not climb else r.randint(330, 400)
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
                    self.snap(self.cur, B[i, 0], B[i, 3])
                    self.cur += 1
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
                    self.snap(self.cur, B[i, 0], B[i, 3])
                    self.cur += 1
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
            pygame.draw.line(surf, scale_col(self.scol[i], 0.4), (x0, y), (x1, y), 1)
        if self.cur < self.nstr:
            y = self.sy[self.cur]
            pygame.draw.line(surf, self.scol[self.cur], (x0, y), (x1, y), 3)
        self.ropes.draw(surf, 3)
        pygame.draw.rect(surf, (55, 60, 80), (x0 - 3, y0 - 3, x1 - x0 + 6, y1 - y0 + 6), 3, border_radius=6)
        zx0, zx1 = self.zone_x()
        zy = y0 - 2 if not self.climb else y1 + 2
        zc = self.theme.accent
        pygame.draw.line(surf, zc, (zx0, zy), (zx1, zy), 9)
        lbl_y = zy + 32 if not self.climb else zy - 32
        text(surf, font, "x2", 38, zc, ((zx0 + zx1) / 2, lbl_y), shadow=False)
        self.trail.append(self.balls[:, :2].copy())
        nt = 7 if len(self.balls) < 120 else 3
        self.trail = self.trail[-nt:]
        cols = [self.theme.ball(self.bhue[i], self.t) for i in range(len(self.balls))]
        draw_balls(surf, self.balls, self.trail, cols, self.br, self.theme.ball_style)

    def draw_ui(self, surf, font):
        cx = W // 2
        if self.done_at is None:
            text(surf, font, self.question, 54, (255, 255, 255), (cx, 262))
        else:
            text(surf, font, self.win_msg, 84, self.theme.accent, (cx, 262))
        s = int(96 * (1 + 0.25 * self.pop))
        text(surf, font, f"{self.counter}", s, (255, 255, 255), (cx - 150, 375))
        text(surf, font, "BALLS", 30, (170, 175, 200), (cx - 150, 445), shadow=False)
        text(surf, font, f"{self.left()}", 96, (255, 255, 255), (cx + 150, 375))
        text(surf, font, "STRINGS LEFT", 30, (170, 175, 200), (cx + 150, 445), shadow=False)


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


# --------------------------------------------------------------------------- driver
def make_scene(mode, seed, palette=None, instrument=None, scale=None):
    theme = Theme(seed, palette)
    sfx = SoundStyle(seed, instrument, scale)
    if mode == "strings":
        return StringsScene(seed, theme, sfx)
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


def dry_run(mode, seed):
    """simulate without drawing; returns finish time or None"""
    sc = make_scene(mode, seed)
    if isinstance(sc, WaveScene):
        return sc.T
    while sc.done_at is None and sc.t < DURATION_CAP:
        sc.run_frame()
    return sc.done_at


def pick_seed(mode, lo=FINISH_LO, hi=FINISH_HI, tries=80, verbose=True):
    rnd = random.Random()
    for k in range(tries):
        s = rnd.randint(1, 10 ** 6)
        t = dry_run(mode, s)
        if verbose:
            print(f"  try {k + 1}: seed {s} -> " + (f"{t:.1f}s" if t else "no finish"), flush=True)
        if t is not None and lo <= t <= hi:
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
                           "-preset", preset, "-crf", "19", "-pix_fmt", "yuv420p", vid],
                          stdin=subprocess.PIPE)
    frame = 0
    while not sc.over():
        sc.run_frame()
        surf = pygame.Surface((W, H))
        surf.fill(sc.theme.bg)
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
    mode = a.mode if a.mode != "random" else random.choice(MODES)
    seed = a.seed
    if seed is None:
        print(f"mode {mode}: searching for a seed that finishes in {FINISH_LO:.0f}-{FINISH_HI:.0f}s")
        seed, t = pick_seed(mode)
        print(f"picked seed {seed}: finishes at {t:.1f}s")
    sc = make_scene(mode, seed, a.palette, a.instrument, a.scale)
    dur = render(sc, a.out, a.watermark or None, a.preset)
    meta = {
        "mode": mode, "seed": seed, "duration": round(dur, 2),
        "finish": round(sc.done_at, 2) if sc.done_at else None,
        "palette": sc.theme.name, "background": sc.theme.bg, "ball_style": sc.theme.ball_style,
        "sound": sc.sfx.describe(), "hook": sc.hook, "question": sc.question, "hint": sc.hint,
        "win": sc.win_msg,
        "remake": f"python3 code/satisfy.py --mode {mode} --seed {seed} --out {os.path.basename(a.out)}",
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
