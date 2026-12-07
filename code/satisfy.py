#!/usr/bin/env python3
"""
Satisfying neon physics video generator (1080x1920, 30fps, with synthesized sound).

Modes:
  strings  - balls fall into a box of neon strings and snap them; balls that touch
             the glowing x2 zone on the ceiling split in two.
  climb    - "Can it touch the top?" ball gains energy on each floor bounce and
             snaps strings hanging at the top; floor has the x2 zone.
  grow     - one ball grows on every bounce inside a circle until it fills it.
  rings    - one ball trapped inside rotating rainbow rings with gaps; each ring it
             escapes shatters and adds a new ball.

Usage:
  python3 satisfy.py --mode strings --seed 7 --out out.mp4
  python3 satisfy.py --mode random --out today.mp4      # picks mode+seed that fits 40-58s
Requirements: python3, numpy, pygame, ffmpeg.
"""
import argparse, colorsys, math, os, random, subprocess, sys, tempfile, wave

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import numpy as np
import pygame

W, H, FPS = 1080, 1920, 30
SR = 44100
FONT_PATHS = [
    "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

PALETTES = {
    # name: (top colour, bottom colour) for strings, plus ball saturation hint
    "ice":     ((60, 240, 255), (150, 70, 255)),
    "sunset":  ((255, 200, 60), (255, 40, 130)),
    "toxic":   ((180, 255, 60), (20, 160, 255)),
    "candy":   ((255, 110, 220), (90, 120, 255)),
    "ember":   ((255, 120, 30), (200, 20, 60)),
}

PENTA = [0, 2, 4, 7, 9]  # major pentatonic


def note_freq(step, base=261.63):
    """step 0 = base note, counts up the pentatonic scale"""
    octv, idx = divmod(step, len(PENTA))
    return base * 2 ** (octv + PENTA[idx] / 12)


def lerp_col(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def hue_col(h, s=0.85, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


def find_font():
    for p in FONT_PATHS:
        if os.path.exists(p):
            return p
    return None


# --------------------------------------------------------------------------- audio
class Audio:
    def __init__(self):
        self.events = []  # (time, kind, freq, gain)
        self.cache = {}

    def add(self, t, kind, freq=440.0, gain=1.0):
        self.events.append((t, kind, round(freq, 2), gain))

    def _snd(self, kind, f):
        key = (kind, f)
        if key in self.cache:
            return self.cache[key]
        rng = np.random.default_rng(int(f * 10) % 9999)
        if kind == "snap":  # rubbery pluck + click
            n = int(SR * 0.22)
            t = np.arange(n) / SR
            inst = f * (1 + 1.4 * np.exp(-t / 0.006))
            ph = 2 * np.pi * np.cumsum(inst) / SR
            tone = np.sin(ph) * np.exp(-t / 0.045) + 0.35 * np.sin(2 * ph) * np.exp(-t / 0.02)
            noise = rng.standard_normal(n)
            click = np.diff(noise, prepend=0) * np.exp(-t / 0.0025) * 0.35
            s = 0.7 * tone + click
        elif kind == "bounce":  # soft glassy tick
            n = int(SR * 0.35)
            t = np.arange(n) / SR
            s = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.09)
                 + 0.3 * np.sin(2 * np.pi * f * 3 * t) * np.exp(-t / 0.03)) * 0.6
        elif kind == "double":  # bright rising chime
            n = int(SR * 0.6)
            t = np.arange(n) / SR
            inst = f * (1 + 0.5 * (1 - np.exp(-t / 0.05)))
            ph = 2 * np.pi * np.cumsum(inst) / SR
            s = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)) * np.exp(-t / 0.18) * 0.55
        elif kind == "shatter":  # glass break burst + low thump
            n = int(SR * 0.9)
            t = np.arange(n) / SR
            noise = rng.standard_normal(n)
            hp = np.diff(noise, prepend=0)
            s = hp * np.exp(-t / 0.08) * 0.35
            for k, m in enumerate([1, 1.5, 2, 3]):
                s += np.sin(2 * np.pi * f * m * t + k) * np.exp(-t / (0.35 / m)) * 0.3
            s += np.sin(2 * np.pi * 70 * t) * np.exp(-t / 0.12) * 0.8
        elif kind == "win":
            n = int(SR * 2.2)
            t = np.arange(n) / SR
            s = np.zeros(n)
            for k, step in enumerate([0, 2, 4, 5, 7]):
                fk = note_freq(step + 5, f)
                st = int(k * 0.09 * SR)
                tt = t[: n - st]
                s[st:] += np.sin(2 * np.pi * fk * tt) * np.exp(-tt / 0.6) * 0.35
        else:
            s = np.zeros(10)
        s = s.astype(np.float32)
        self.cache[key] = s
        return s

    def render(self, duration, path):
        n = int(duration * SR) + SR
        out = np.zeros(n, np.float32)
        # limit how many snaps per 1/30s bucket so swarms don't turn into noise
        buckets = {}
        for ev in self.events:
            buckets.setdefault((int(ev[0] * FPS), ev[1]), []).append(ev)
        for (_, kind), evs in buckets.items():
            if len(evs) > 6:
                evs = random.Random(len(evs)).sample(evs, 6)
            g = 1.0 / math.sqrt(len(evs))
            for t, k, f, gain in evs:
                s = self._snd(k, f)
                i = int(t * SR)
                if i >= n:
                    continue
                j = min(n, i + len(s))
                out[i:j] += s[: j - i] * gain * g
        # gentle reverb-ish echo
        d = int(0.11 * SR)
        out[d:] += out[:-d] * 0.18
        out = np.tanh(out * 0.9)
        peak = np.abs(out).max() or 1
        out = out / peak * 0.89
        pcm = (out * 32767).astype(np.int16)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())


# --------------------------------------------------------------------------- ropes
class Ropes:
    """Verlet chains for snapped strings (vectorised with numpy)."""

    def __init__(self, xmin, xmax, ymin, ymax, gravity):
        self.P = np.zeros((0, 2))
        self.Q = np.zeros((0, 2))
        self.pin = np.zeros(0, bool)
        self.ci = np.zeros(0, int)
        self.cj = np.zeros(0, int)
        self.rest = np.zeros(0)
        self.ropes = []  # (start, count, colour)
        self.box = (xmin, xmax, ymin, ymax)
        self.g = gravity

    def add(self, x_pin, x_free, y, colour, kick_vy, shrink=0.5):
        L = abs(x_free - x_pin)
        n = int(max(3, min(10, L / 60)))
        xs = np.linspace(x_pin, x_free, n)
        pts = np.stack([xs, np.full(n, y)], 1)
        start = len(self.P)
        prev = pts.copy()
        # give the free end a kick (vel*dt as verlet displacement), fading to the pin
        w = np.linspace(0, 1, n) ** 1.5
        prev[:, 1] -= kick_vy * w / (FPS * SUB)
        self.P = np.vstack([self.P, pts])
        self.Q = np.vstack([self.Q, prev])
        pin = np.zeros(n, bool)
        pin[0] = True
        self.pin = np.concatenate([self.pin, pin])
        seg = L / (n - 1) * shrink  # rubber band: rest length shorter -> recoil
        seg = max(seg, 6.0)
        # neighbour links + skip-one links (bending stiffness -> springy curls, not limp rope)
        ci = [np.arange(start, start + n - 1), np.arange(start, start + n - 2)]
        cj = [np.arange(start + 1, start + n), np.arange(start + 2, start + n)]
        rs = [np.full(n - 1, seg), np.full(n - 2, seg * 1.9)]
        self.ci = np.concatenate([self.ci] + ci)
        self.cj = np.concatenate([self.cj] + cj)
        self.rest = np.concatenate([self.rest] + rs)
        self.deg = np.maximum(np.bincount(np.concatenate([self.ci, self.cj]), minlength=len(self.P)), 1) * 0.6
        self.ropes.append([start, n, colour, 0.0])

    LIFE = 2.6

    def compact(self):
        keep = [r for r in self.ropes if r[3] < self.LIFE]
        P, Q, pin, ci, cj, rest, ropes = [], [], [], [], [], [], []
        off = 0
        for s, n, col, age in keep:
            P.append(self.P[s:s + n]); Q.append(self.Q[s:s + n]); pin.append(self.pin[s:s + n])
            m = (self.ci >= s) & (self.ci < s + n)
            ci.append(self.ci[m] - s + off); cj.append(self.cj[m] - s + off); rest.append(self.rest[m])
            ropes.append([off, n, col, age])
            off += n
        if not keep:
            self.__init__(*self.box, self.g)
            return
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
            c = (int(col[0] * f), int(col[1] * f), int(col[2] * f))
            pygame.draw.lines(surf, c, False, self.P[s:s + n].tolist(), width)


SUB = 4  # physics substeps per frame


# --------------------------------------------------------------------------- base
class Scene:
    duration_cap = 58.0
    outro = 3.0

    def __init__(self, seed):
        self.seed = seed
        self.rng = random.Random(seed)
        self.audio = Audio()
        self.t = 0.0
        self.done_at = None
        self.flash = 0.0
        self.pop = 0.0  # counter pop animation

    # subclasses: step(dt), draw(surf, fonts), finished()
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

    def total_time(self):
        return (self.done_at if self.done_at is not None else self.duration_cap) + self.outro

    def over(self):
        if self.done_at is not None:
            return self.t >= self.done_at + self.outro
        return self.t >= self.duration_cap + self.outro


def text(surf, font, s, size, col, center, alpha=255, shadow=True):
    img, rect = font.render(s, col, size=size)
    rect.center = center
    if shadow:
        sh, r2 = font.render(s, (0, 0, 0), size=size)
        r2.center = (center[0] + 3, center[1] + 4)
        surf.blit(sh, r2)
    if alpha < 255:
        img.set_alpha(alpha)
    surf.blit(img, rect)
    return rect


# --------------------------------------------------------------------------- strings / climb
class StringsScene(Scene):
    def __init__(self, seed, climb=False):
        super().__init__(seed)
        r = self.rng
        self.climb = climb
        self.pal_name = r.choice(list(PALETTES))
        self.pal = PALETTES[self.pal_name]
        self.x0, self.x1 = 130, 950
        self.y0, self.y1 = 430, 1650
        self.g = 2300.0
        self.br = 15
        n = r.randint(400, 460) if not climb else r.randint(260, 310)
        self.nstr = n
        if not climb:
            ys = np.linspace(self.y0 + 520, self.y1 - 8, n)
        else:
            ys = np.linspace(self.y0 + 8, self.y0 + 470, n)[::-1]  # bottom-most first
        self.sy = ys
        self.scol = [lerp_col(self.pal[0], self.pal[1], i / (n - 1)) for i in range(n)]
        if climb:
            self.scol = self.scol[::-1]
        self.cur = 0  # index of next intact string (top-most for strings, bottom-most for climb)
        self.zone_w = r.randint(120, 150)
        self.zone_phase = r.random() * 6.28
        self.zone_speed = r.uniform(0.35, 0.6)
        self.ropes = Ropes(self.x0, self.x1, self.y0, self.y1, self.g * 0.12)
        self.max_balls = 1024
        b0x = r.uniform(self.x0 + 150, self.x1 - 150)
        if climb:
            self.balls = np.array([[b0x, self.y1 - 200, r.choice([-1, 1]) * r.uniform(280, 420), -1400.0]])
        else:
            self.balls = np.array([[b0x, self.y0 + 60, r.choice([-1, 1]) * r.uniform(300, 520), 0.0]])
        self.bhue = np.array([r.random()])
        self.trail = [self.balls[:, :2].copy()]
        self.counter = 1
        self.hint = "Touch the x2 zone = DOUBLE" if not climb else "Every bounce = higher"
        self.question = f"Can they snap all {n} strings?" if not climb else "Can it touch the top?"
        self.zone_hits = 0
        self.snd_base = note_freq(0, 196.0)

    def zone_x(self):
        cx = (self.x0 + self.x1) / 2 + math.sin(self.t * self.zone_speed + self.zone_phase) * (
            (self.x1 - self.x0) / 2 - self.zone_w / 2 - 10)
        return cx - self.zone_w / 2, cx + self.zone_w / 2

    def left(self):
        return self.nstr - self.cur

    def finished(self):
        return self.cur >= self.nstr

    def on_finish(self):
        self.audio.add(self.t, "win", 261.63, 1.2)
        self.flash = 1.0

    def string_note(self, i):
        steps = 15
        k = int(i / self.nstr * steps)
        return note_freq(steps - k, 196.0) if not self.climb else note_freq(k, 196.0)

    def split(self, idx):
        if len(self.balls) >= self.max_balls:
            return
        b = self.balls[idx].copy()
        b[2] = -b[2] + self.rng.uniform(-80, 80)
        self.balls = np.vstack([self.balls, b])
        self.bhue = np.append(self.bhue, (self.bhue[idx] + 0.5) % 1)
        self.trail = [np.vstack([tr, tr[idx:idx + 1]]) for tr in self.trail]

    def step(self, dt):
        B = self.balls
        r = self.br
        B[:, 3] += self.g * dt
        B[:, 0] += B[:, 2] * dt
        B[:, 1] += B[:, 3] * dt
        # side walls
        m = B[:, 0] < self.x0 + r
        B[m, 0] = self.x0 + r
        B[m, 2] = np.abs(B[m, 2])
        m = B[:, 0] > self.x1 - r
        B[m, 0] = self.x1 - r
        B[m, 2] = -np.abs(B[m, 2])
        zx0, zx1 = self.zone_x()
        splits = []
        if not self.climb:
            # ceiling + x2 zone
            m = np.where(B[:, 1] < self.y0 + r)[0]
            for i in m:
                B[i, 1] = self.y0 + r
                B[i, 3] = abs(B[i, 3])
                if zx0 <= B[i, 0] <= zx1:
                    splits.append(i)
                else:
                    self.audio.add(self.t, "bounce", note_freq(10, 196.0), 0.25)
            # strings: top-most intact string is the only obstacle
            if self.cur < self.nstr:
                hit = np.where((B[:, 3] > 0) & (B[:, 1] + r >= self.sy[self.cur]))[0]
                for i in hit:
                    if self.cur >= self.nstr:
                        break
                    y = self.sy[self.cur]
                    self.snap(self.cur, B[i, 0], B[i, 3])
                    self.cur += 1
                    B[i, 1] = y - r
                    # bounce back with exactly enough energy to reach the ceiling
                    h = B[i, 1] - (self.y0 + r)
                    B[i, 3] = -math.sqrt(2 * self.g * max(h, 1)) * 1.01
                    B[i, 2] += self.rng.uniform(-70, 70)
                    B[i, 2] = math.copysign(min(max(abs(B[i, 2]), 220), 650), B[i, 2])
            # floor (after clear)
            m = B[:, 1] > self.y1 - r
            B[m, 1] = self.y1 - r
            B[m, 3] = -np.abs(B[m, 3])
        else:
            # ceiling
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
            # floor with energy boost + x2 zone
            m = np.where(B[:, 1] > self.y1 - r)[0]
            vmax = math.sqrt(2 * self.g * (self.y1 - self.y0 - 2 * r)) * 1.02
            for i in m:
                B[i, 1] = self.y1 - r
                B[i, 3] = -min(abs(B[i, 3]) * 1.03 + 15, vmax)
                if zx0 <= B[i, 0] <= zx1:
                    splits.append(i)
                else:
                    self.audio.add(self.t, "bounce", note_freq(3, 196.0), 0.3)
        for i in splits:
            if len(self.balls) < self.max_balls:
                self.split(i)
                self.zone_hits += 1
        if splits:
            self.counter = len(self.balls)
            self.pop = 1.0
            self.audio.add(self.t, "double", 523.25 * (1 + 0.06 * min(self.zone_hits, 12)), 0.7)
        self.ropes.step(dt)

    def snap(self, i, x, vy):
        y = self.sy[i]
        col = self.scol[i]
        x = min(max(x, self.x0 + 20), self.x1 - 20)
        kick = vy * 0.6
        self.ropes.add(self.x0, x, y, col, kick)
        self.ropes.add(self.x1, x, y, col, kick)
        self.audio.add(self.t, "snap", self.string_note(i), 0.8)

    # -------------------------------------------------- draw
    def draw(self, surf, font):
        x0, x1, y0, y1 = self.x0, self.x1, self.y0, self.y1
        # faint fill below/above strings
        if self.cur < self.nstr:
            if not self.climb:
                top = int(self.sy[self.cur])
                fill = pygame.Surface((x1 - x0, y1 - top), pygame.SRCALPHA)
                fill.fill((*self.pal[1], 14))
                surf.blit(fill, (x0, top))
            else:
                bot = int(self.sy[self.cur])
                fill = pygame.Surface((x1 - x0, bot - y0), pygame.SRCALPHA)
                fill.fill((*self.pal[0], 14))
                surf.blit(fill, (x0, y0))
        for i in range(self.cur, self.nstr):
            y = self.sy[i]
            c = self.scol[i]
            pygame.draw.line(surf, (c[0] * 2 // 5, c[1] * 2 // 5, c[2] * 2 // 5), (x0, y), (x1, y), 1)
        if self.cur < self.nstr:  # bright edge on the current layer
            y = self.sy[self.cur]
            pygame.draw.line(surf, self.scol[self.cur], (x0, y), (x1, y), 3)
        self.ropes.draw(surf, 3)
        # box
        pygame.draw.rect(surf, (55, 60, 80), (x0 - 3, y0 - 3, x1 - x0 + 6, y1 - y0 + 6), 3, border_radius=6)
        # x2 zone
        zx0, zx1 = self.zone_x()
        zy = y0 - 2 if not self.climb else y1 + 2
        zc = (255, 230, 90)
        pygame.draw.line(surf, zc, (zx0, zy), (zx1, zy), 9)
        lbl_y = zy - 34 if not self.climb else zy + 36
        text(surf, font, "x2", 40, zc, ((zx0 + zx1) / 2, lbl_y), shadow=False)
        # balls with comet trails
        self.trail.append(self.balls[:, :2].copy())
        nt = 7 if len(self.balls) < 120 else 3
        self.trail = self.trail[-nt:]
        n = len(self.balls)
        cols = [hue_col(self.bhue[i] + self.t * 0.05) for i in range(n)]
        r = self.br
        for k, tr in enumerate(self.trail[:-1]):
            f = (k + 1) / len(self.trail)
            rr = max(2, int(r * f * 0.85))
            for i in range(min(n, len(tr))):
                c = cols[i]
                pygame.draw.circle(surf, (int(c[0] * f), int(c[1] * f), int(c[2] * f)), tr[i], rr)
        for i in range(n):
            pygame.draw.circle(surf, cols[i], self.balls[i, :2], r)
            pygame.draw.circle(surf, (255, 255, 255), self.balls[i, :2], int(r * 0.5))

    def draw_ui(self, surf, font):
        cx = W // 2
        s = int(150 * (1 + 0.25 * self.pop))
        text(surf, font, f"{self.counter}", s, (255, 255, 255), (cx, 250))
        text(surf, font, "BALLS", 34, (170, 175, 200), (cx, 350), shadow=False)
        if self.t < 4.0:
            a = int(255 * min(1, (4.0 - self.t) / 0.6))
            text(surf, font, self.hint, 50, (255, 230, 90), (cx, 120), alpha=a)
        if self.done_at is None:
            text(surf, font, self.question, 52, (255, 255, 255), (cx, 1745))
            text(surf, font, f"{self.left()} left", 40, (170, 175, 200), (cx, 1815), shadow=False)
        else:
            msg = "ALL SNAPPED!" if not self.climb else "IT TOUCHED THE TOP!"
            text(surf, font, msg, 80, (255, 230, 90), (cx, 1770))


# --------------------------------------------------------------------------- rings
class RingsScene(Scene):
    def __init__(self, seed):
        super().__init__(seed)
        r = self.rng
        self.c = np.array([540.0, 1040.0])
        self.nr = r.randint(20, 24)
        self.radii = np.linspace(120, 500, self.nr)
        self.gap = np.array([max(math.radians(r.uniform(24, 32)), 2.4 * 18 / R) for R in self.radii])
        self.rot0 = np.array([r.random() * 6.28 for _ in range(self.nr)])
        sp = r.uniform(0.6, 1.0)
        self.rspeed = np.array([(sp + 0.25 * r.random()) * (1 if k % 2 == 0 else -1) for k in range(self.nr)])
        self.h0 = r.random()
        self.cur = 0
        self.g = 1500.0
        self.br = 16
        ang = r.random() * 6.28
        self.balls = np.array([[self.c[0], self.c[1] - 40, math.cos(ang) * 700, math.sin(ang) * 700]])
        self.bhue = np.array([r.random()])
        self.trail = [self.balls[:, :2].copy()]
        self.frags = []  # [x,y,vx,vy,ang,angv,len,col,life]
        self.counter = 1
        self.question = f"Can it escape all {self.nr} rings?"
        self.hint = "Every ring broken = +1 ball"
        self.duration_cap = 58.0

    def ring_col(self, k):
        return hue_col(self.h0 + k / self.nr * 0.85, 0.8, 1.0)

    def finished(self):
        return self.cur >= self.nr

    def on_finish(self):
        self.audio.add(self.t, "win", 261.63, 1.2)
        self.flash = 1.0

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
                # ball fits through the gap?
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
                    # tiny tangential nudge so it never gets stuck in a loop
                    tng = np.array([-n[1], n[0]])
                    v += tng * self.rng.uniform(-30, 30)
                    sp = np.linalg.norm(v)
                    target = min(max(sp * 1.01, 650), 1400)
                    v *= target / sp
                    B[i, 2:4] = v
                    self.audio.add(self.t, "bounce", note_freq(self.cur % 10 + 5, 196.0), 0.5)
                B[i, :2] = self.c + n * (R - r - 0.5)
        else:
            # free: bounce off screen edges
            m = (B[:, 0] < r) | (B[:, 0] > W - r)
            B[m, 2] *= -1
            B[:, 0] = np.clip(B[:, 0], r, W - r)
            m = B[:, 1] > H - r
            B[m, 3] = -np.abs(B[m, 3])
        if broke and self.cur < self.nr + 1:
            # +1 ball spawned at centre-ish
            ang = self.rng.random() * 6.28
            nb = np.array([[self.c[0], self.c[1], math.cos(ang) * 800, math.sin(ang) * 800]])
            self.balls = np.vstack([self.balls, nb])
            self.bhue = np.append(self.bhue, self.rng.random())
            self.trail = [np.vstack([tr, nb[:, :2]]) for tr in self.trail]
            self.counter = len(self.balls)
            self.pop = 1.0
        # fragments
        for f in self.frags:
            f[3] += self.g * dt
            f[0] += f[2] * dt
            f[1] += f[3] * dt
            f[4] += f[5] * dt
            f[8] -= dt
        if len(self.frags) > 0 and self.frags[0][8] <= 0:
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
        self.audio.add(self.t, "shatter", note_freq(k % 10 + 3, 196.0), 1.0)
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
                col = tuple(int(c * 0.75) for c in col)
            pygame.draw.lines(surf, col, False, pts.tolist(), 9 if k == self.cur else 7)
        for f in self.frags:
            life = max(0.0, min(1.0, f[8]))
            c = tuple(int(v * life) for v in f[7])
            dx, dy = math.cos(f[4]) * f[6] / 2, math.sin(f[4]) * f[6] / 2
            pygame.draw.line(surf, c, (f[0] - dx, f[1] - dy), (f[0] + dx, f[1] + dy), 7)
        # balls
        self.trail.append(self.balls[:, :2].copy())
        self.trail = self.trail[-8:]
        n = len(self.balls)
        cols = [hue_col(self.bhue[i] + self.t * 0.08) for i in range(n)]
        r = self.br
        for k, tr in enumerate(self.trail[:-1]):
            f = (k + 1) / len(self.trail)
            rr = max(2, int(r * f * 0.85))
            for i in range(min(n, len(tr))):
                c = cols[i]
                pygame.draw.circle(surf, (int(c[0] * f), int(c[1] * f), int(c[2] * f)), tr[i], rr)
        for i in range(n):
            pygame.draw.circle(surf, cols[i], self.balls[i, :2], r)
            pygame.draw.circle(surf, (255, 255, 255), self.balls[i, :2], int(r * 0.5))

    def draw_ui(self, surf, font):
        cx = W // 2
        left = self.nr - self.cur
        if self.done_at is None:
            s = int(110 * (1 + 0.3 * self.pop))
            text(surf, font, f"{left}", s, (255, 255, 255), tuple(self.c))
            text(surf, font, self.question, 56, (255, 255, 255), (cx, 330))
            text(surf, font, f"{self.counter} ball" + ("s" if self.counter > 1 else ""), 42,
                 (170, 175, 200), (cx, 1690), shadow=False)
        else:
            text(surf, font, "ESCAPED!", 120, (255, 230, 90), (cx, 330))
        if self.t < 4.0:
            a = int(255 * min(1, (4.0 - self.t) / 0.6))
            text(surf, font, self.hint, 46, (255, 230, 90), (cx, 200), alpha=a)



# --------------------------------------------------------------------------- grow
class GrowScene(Scene):
    """A ball bouncing inside a circle grows a little on every bounce, painting
    a fading rainbow trail, until it fills the circle."""

    def __init__(self, seed):
        super().__init__(seed)
        r = self.rng
        self.c = np.array([540.0, 1060.0])
        self.R = 470.0
        self.br = 14.0
        self.grow = r.uniform(1.013, 1.018)
        self.g = 1700.0
        ang = r.uniform(0, 6.28)
        self.b = np.array([self.c[0] + 60, self.c[1] - 100, math.cos(ang) * 650, math.sin(ang) * 650])
        self.h0 = r.random()
        self.hue_speed = r.uniform(0.08, 0.14)
        self.bounces = 0
        self.layer = None
        self.question = "Can it fill the circle?"
        self.hint = "Every bounce = it grows"
        self.counter = 0

    def finished(self):
        return self.br >= self.R - 3

    def on_finish(self):
        self.br = self.R - 3
        self.b[:2] = self.c
        self.b[2:] = 0
        self.audio.add(self.t, "win", 261.63, 1.2)
        self.flash = 1.0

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
                self.br = min(self.br * self.grow + 2.2, self.R - 3)
                self.bounces += 1
                self.pop = 1.0
                self.audio.add(self.t, "snap", note_freq(self.bounces % 20 + 2, 130.81), 0.9)
            room = self.R - self.br
            b[:2] = self.c + n * max(room - 0.5, 0)

    def col(self):
        return hue_col(self.h0 + self.t * self.hue_speed, 0.8, 1.0)

    def draw(self, surf, font):
        if self.layer is None:
            self.layer = pygame.Surface((W, H))
        self.layer.fill((247, 247, 247), special_flags=pygame.BLEND_MULT)
        c = self.col()
        pygame.draw.circle(self.layer, c, self.b[:2], self.br, 3)
        surf.blit(self.layer, (0, 0), special_flags=pygame.BLEND_ADD)
        pygame.draw.circle(surf, (230, 230, 245), self.c, self.R + 6, 5)
        pygame.draw.circle(surf, c, self.b[:2], self.br)
        inner = tuple(int(v * 0.35) for v in c)
        if self.br > 10:
            pygame.draw.circle(surf, inner, self.b[:2], self.br - 6)

    def draw_ui(self, surf, font):
        cx = W // 2
        s = int(130 * (1 + 0.15 * self.pop))
        text(surf, font, f"{self.pct()}%", s, (255, 255, 255), (cx, 410))
        if self.done_at is None:
            text(surf, font, self.question, 60, (255, 255, 255), (cx, 250))
            text(surf, font, f"{self.bounces} bounces", 42, (170, 175, 200), (cx, 1640), shadow=False)
        else:
            text(surf, font, "FILLED!", 120, (255, 230, 90), (cx, 250))
        if self.t < 4.0:
            a = int(255 * min(1, (4.0 - self.t) / 0.6))
            text(surf, font, self.hint, 46, (255, 230, 90), (cx, 140), alpha=a)


# --------------------------------------------------------------------------- driver
def make_scene(mode, seed):
    if mode == "strings":
        return StringsScene(seed)
    if mode == "climb":
        return StringsScene(seed, climb=True)
    if mode == "rings":
        return RingsScene(seed)
    if mode == "grow":
        return GrowScene(seed)
    raise SystemExit("unknown mode " + mode)


def dry_run(mode, seed):
    """simulate without drawing; returns (finish_time or None, final counter)"""
    sc = make_scene(mode, seed)
    while sc.done_at is None and sc.t < sc.duration_cap:
        sc.run_frame()
        if isinstance(sc, StringsScene):
            sc.trail = sc.trail[-1:]
    return sc.done_at, sc.counter


def pick_seed(mode, lo=38.0, hi=56.0, start=None, tries=60):
    rnd = random.Random(start)
    for _ in range(tries):
        s = rnd.randint(1, 10 ** 6)
        t, c = dry_run(mode, s)
        if t is not None and lo <= t <= hi:
            return s, t, c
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


def render(mode, seed, out_path, watermark=None):
    pygame.init()
    font = pygame.freetype.Font(find_font(), 40) if hasattr(pygame, "freetype") else None
    import pygame.freetype as ft
    font = ft.Font(find_font(), 40)
    sc = make_scene(mode, seed)
    tmpd = tempfile.mkdtemp()
    vid = os.path.join(tmpd, "v.mp4")
    wav = os.path.join(tmpd, "a.wav")
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", vid],
                          stdin=subprocess.PIPE)
    bg = (4, 4, 9)
    frame = 0
    while not sc.over():
        sc.run_frame()
        surf = pygame.Surface((W, H))
        surf.fill(bg)
        sc.draw(surf, font)
        surf = bloom(surf)
        sc.draw_ui(surf, font)
        if watermark:
            text(surf, font, watermark, 30, (90, 92, 110), (W // 2, H - 50), shadow=False)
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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path], check=True)
    return dur, sc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="random", choices=["strings", "climb", "rings", "grow", "random"])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--out", required=True)
    ap.add_argument("--watermark", default=None, help="e.g. @youraccount")
    a = ap.parse_args()
    mode = a.mode if a.mode != "random" else random.choice(["strings", "rings", "grow", "climb"])
    seed = a.seed
    if seed is None:
        seed, t, c = pick_seed(mode)
        print(f"picked seed {seed}: finishes at {t:.1f}s, counter {c}")
    dur, sc = render(mode, seed, a.out, a.watermark)
    print(f"done {a.out}  mode={mode} seed={seed} duration={dur:.1f}s")


if __name__ == "__main__":
    main()
