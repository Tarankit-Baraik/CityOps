"""Original soundtrack + sound design for the two videos, synthesised from scratch (no samples, no licences).

    python music.py promo   -> out/promo.wav   128 BPM house: filtered intro, riser, drop, montage, breakdown, outro
    python music.py walk    -> out/walk.wav    120 BPM airy city house with electric piano, paced for the walkthrough

The beat grid matches stage.js, and every SFX cue the stage emits (whoosh, click, impact...) is placed from
out/<video>_cues.json, so the sound lands exactly on the picture.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48_000
OUT = Path(__file__).parent / "out"
rng = np.random.default_rng(311)


def hz(m):
    return 440.0 * 2 ** ((np.asarray(m, dtype=float) - 69) / 12)


def t_(n):
    return np.arange(n) / SR


def lp(x, f, order=2):
    return sosfilt(butter(order, min(f, SR / 2 - 100), "low", fs=SR, output="sos"), x, axis=0)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, "high", fs=SR, output="sos"), x, axis=0)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, min(hi, SR / 2 - 100)], "band", fs=SR, output="sos"), x, axis=0)


def saw(f, n, harmonics=28, phase=0.0):
    """Band-limited sawtooth by additive synthesis (no aliasing)."""
    tt = t_(n)
    out = np.zeros(n)
    for k in range(1, harmonics + 1):
        if f * k > SR / 2.2:
            break
        out += np.sin(2 * np.pi * f * k * tt + phase * k) / k
    return out * 0.6


def env_adsr(n, a=0.01, d=0.1, s=0.7, r=0.2, hold=None):
    tt = t_(n)
    hold = n / SR - r if hold is None else hold
    e = np.where(tt < a, tt / max(a, 1e-4), s + (1 - s) * np.exp(-(tt - a) / max(d, 1e-4)))
    rel = np.clip((tt - hold) / max(r, 1e-4), 0, 1)
    return e * (1 - rel)


class Mix:
    def __init__(self, seconds):
        self.n = int(seconds * SR) + SR * 3
        self.buses = {}

    def add(self, bus, start, sig, gain=1.0, pan=0.0):
        b = self.buses.setdefault(bus, np.zeros((self.n, 2)))
        i = int(start * SR)
        if i >= self.n or i + len(sig) <= 0:
            return
        sig = sig[: self.n - i]
        if sig.ndim == 1:
            left, right = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
            sig = np.stack([sig * left * 1.414, sig * right * 1.414], axis=1)
        b[i: i + len(sig)] += sig * gain

    def bus(self, name):
        return self.buses.get(name, np.zeros((self.n, 2)))


# ---------------------------------------------------------------- instruments
def kick(level=1.0):
    n = int(0.42 * SR)
    tt = t_(n)
    f = 44 + 110 * np.exp(-tt / 0.035)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / 0.16)
    click = hp(rng.standard_normal(n), 2500) * np.exp(-tt / 0.004) * 0.25
    return np.tanh((body + click) * 1.6) * level


def clap():
    n = int(0.35 * SR)
    tt = t_(n)
    noise = bp(rng.standard_normal(n), 900, 3200)
    e = np.zeros(n)
    for k, off in enumerate([0, 0.011, 0.022]):
        e += np.where(tt >= off, np.exp(-(tt - off) / 0.006), 0) * (0.8 if k < 2 else 1)
    e += np.where(tt >= 0.022, 0.35 * np.exp(-(tt - 0.022) / 0.09), 0)
    return noise * e * 0.9


def hat(open_=False):
    n = int((0.28 if open_ else 0.06) * SR)
    tt = t_(n)
    return hp(rng.standard_normal(n), 7500, 3) * np.exp(-tt / (0.09 if open_ else 0.014)) * 0.5


def shaker():
    n = int(0.07 * SR)
    tt = t_(n)
    return bp(rng.standard_normal(n), 5000, 11000) * np.sin(np.pi * np.clip(tt / 0.07, 0, 1)) ** 2 * 0.25


def pad(notes, dur, bright=1.0):
    n = int(dur * SR)
    out = np.zeros((n, 2))
    for m in notes:
        for det, side in [(-0.11, 0), (0.0, None), (0.12, 1)]:
            s = saw(hz(m + det), n, harmonics=int(10 + 16 * bright), phase=rng.uniform(0, 6.28))
            if side is None:
                out += np.stack([s, s], axis=1) * 0.5
            else:
                out[:, side] += s * 0.7
    out = lp(out, 900 + 2600 * bright)
    return out * env_adsr(n, a=0.35, d=0.6, s=0.85, r=0.5)[:, None] * 0.11


def pluck(m, dur=0.32, bright=1.0):
    n = int(dur * SR)
    tt = t_(n)
    s = saw(hz(m), n, harmonics=18) + 0.5 * np.sin(2 * np.pi * hz(m + 12) * tt)
    s = lp(s, 1800 + 5000 * bright) * np.exp(-tt / 0.11)
    return s * 0.32


def epiano(m, dur):
    """FM electric piano: bell-like attack that mellows."""
    n = int(dur * SR)
    tt = t_(n)
    f = hz(m)
    idx = 1.8 * np.exp(-tt / 0.25) + 0.25
    s = np.sin(2 * np.pi * f * tt + idx * np.sin(2 * np.pi * f * tt))
    s += 0.25 * np.sin(2 * np.pi * f * 4 * tt) * np.exp(-tt / 0.05)
    return s * np.exp(-tt / 1.4) * env_adsr(n, a=0.003, d=0.5, s=1, r=0.25) * 0.22


def bass(m, dur, style="house"):
    n = int(dur * SR)
    tt = t_(n)
    f = hz(m)
    sub = np.sin(2 * np.pi * f * tt)
    mid = lp(saw(f, n, harmonics=10), 520 if style == "house" else 380)
    return np.tanh((sub * 0.9 + mid * 0.5) * 1.3) * env_adsr(n, a=0.004, d=0.12, s=0.8, r=0.05) * 0.42


def noise_sweep(dur, lo=300, hi=7000, up=True):
    n = int(dur * SR)
    tt = t_(n)
    x = rng.standard_normal(n)
    a, b = bp(x, lo, lo * 3), bp(x, hi / 3, hi)
    u = tt / dur if up else 1 - tt / dur
    return a * (1 - u) + b * u


# ---------------------------------------------------------------- sound effects at cues
def sfx(kind, gain, cues_dur=None):
    if kind == "key":
        n = int(0.05 * SR); tt = t_(n)
        s = bp(rng.standard_normal(n), 1500, 6000) * np.exp(-tt / 0.006) + 0.3 * np.sin(2 * np.pi * 2300 * tt) * np.exp(-tt / 0.01)
        return s * 0.35 * gain, rng.uniform(-0.3, 0.3)
    if kind in ("tick", "click"):
        n = int(0.12 * SR); tt = t_(n)
        s = np.sin(2 * np.pi * (1900 if kind == "tick" else 1300) * tt) * np.exp(-tt / 0.018)
        s += bp(rng.standard_normal(n), 2000, 9000) * np.exp(-tt / 0.003) * 0.6
        if kind == "click":
            s += np.roll(s, int(0.045 * SR)) * 0.5 * (t_(n) > 0.045)
        return s * 0.45 * gain, 0.15
    if kind in ("whoosh", "swoosh"):
        d = 0.75 if kind == "whoosh" else 0.5
        n = int(d * SR); tt = t_(n)
        s = noise_sweep(d, 200, 6000, up=True)
        e = np.sin(np.pi * np.clip(tt / d, 0, 1)) ** 2 * np.exp(-tt / (d * 0.9))
        s = s * e
        st = np.stack([s * np.linspace(1.2, 0.5, n), s * np.linspace(0.5, 1.2, n)], axis=1)
        return st * (0.55 if kind == "whoosh" else 0.32) * gain, None
    if kind == "riser":
        d = cues_dur or 1.875
        n = int(d * SR); tt = t_(n)
        s = hp(noise_sweep(d, 600, 9000), 900) * (tt / d) ** 2.5 * 0.3
        s += np.sin(2 * np.pi * np.cumsum(200 + 900 * (tt / d) ** 2) / SR) * (tt / d) ** 3 * 0.25
        return s * gain, 0
    if kind == "impact":
        n = int(2.2 * SR); tt = t_(n)
        s = np.sin(2 * np.pi * np.cumsum(38 + 60 * np.exp(-tt / 0.08)) / SR) * np.exp(-tt / 0.7)
        s += lp(rng.standard_normal(n), 1800) * np.exp(-tt / 0.12) * 0.5
        return np.tanh(s * 1.5) * 0.8 * gain, 0
    if kind == "hit":
        n = int(0.9 * SR); tt = t_(n)
        s = np.sin(2 * np.pi * np.cumsum(50 + 90 * np.exp(-tt / 0.04)) / SR) * np.exp(-tt / 0.3)
        s += bp(rng.standard_normal(n), 1500, 8000) * np.exp(-tt / 0.03) * 0.4
        return s * 0.6 * gain, 0
    if kind == "swell":
        n = int(1.6 * SR); tt = t_(n)
        s = noise_sweep(1.6, 400, 8000) * (tt / 1.6) ** 2 * np.exp(-np.clip(tt - 1.4, 0, None) / 0.05) * 0.35
        return s * gain, 0
    if kind == "kick":
        return kick(0.8) * gain, 0
    return None, None


def reverb(x, seconds=2.4, wet=0.25):
    n = int(seconds * SR)
    tt = t_(n)
    ir = rng.standard_normal((n, 2)) * np.exp(-tt / (seconds / 5))[:, None]
    ir = lp(ir, 6000)
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    wetsig = np.stack([fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in range(2)], axis=1)
    return wetsig * wet


def delay(x, seconds, feedback=0.35, repeats=4):
    out = np.zeros_like(x)
    d = int(seconds * SR)
    for k in range(1, repeats + 1):
        g = feedback ** k
        out[d * k:] += x[: len(x) - d * k][:, ::-1 if k % 2 else 1] * g
    return out


# ---------------------------------------------------------------- arrangements
def build(video):
    cues = json.loads((OUT / f"{video}_cues.json").read_text())
    dur = cues["duration"]
    bpm = 128 if video == "promo" else 120
    beat = 60 / bpm
    bar = beat * 4
    nbars = round(dur / bar)
    mix = Mix(dur)
    if video == "promo":
        prog = [([53, 57, 60, 64], 41), ([55, 59, 62, 64], 43), ([52, 55, 59, 62], 40), ([57, 60, 64, 67], 45)]
    else:
        prog = [([50, 53, 57, 60, 64], 38), ([53, 57, 59, 64], 43), ([52, 55, 59, 62], 36), ([55, 59, 60, 64], 45)]

    def level(b):
        """Section intensity per bar: which instruments play and how bright."""
        if video == "promo":
            return {"pad": 1, "arp": b < 2 or 6 <= b < 19 or b >= 22, "kick": 2 <= b < 5 or 6 <= b < 19, "clap": 6 <= b < 19,
                    "hat": 3 <= b < 5 or 6 <= b < 19, "bass": 6 <= b < 19, "shaker": 13 <= b < 19, "bright": 0.25 if b < 2 else 0.5 if b < 6 else 1.0,
                    "roll": b == 5, "end": b >= 22}
        return {"pad": 1, "arp": 8 <= b < 38 or 43 <= b < 53, "kick": 3 <= b < 38 or 43 <= b < 53, "clap": 8 <= b < 38 or 45 <= b < 53,
                "hat": 3 <= b < 38 or 43 <= b < 53, "bass": 8 <= b < 38 or 43 <= b < 53, "shaker": 15 <= b < 38 or 45 <= b < 53,
                "keys": True, "bright": 0.35 if b < 3 else 0.75 if b < 8 else 0.9, "roll": b in (7, 42), "end": b >= 53}

    kicks = []
    for b in range(nbars + 1):
        L = level(b)
        t0 = b * bar
        notes, root = prog[b % 4]
        if L["end"] and b > nbars - 1:
            break
        hold = bar * (2.4 if L["end"] and b == nbars - 1 else 1.02)
        mix.add("pad", t0, pad(notes, hold + 0.4, L["bright"]), 1.0)
        if video == "walk" and L.get("keys"):
            for k, off in enumerate([0, 1.5, 2.5] if b % 2 else [0, 2, 3.5]):
                for m in notes:
                    mix.add("keys", t0 + off * beat + 0.012 * notes.index(m), epiano(m + 12, beat * 2.2), 0.55 if off else 0.8, pan=0.2 * (k - 1))
        if L["arp"]:
            seq = [notes[i % len(notes)] + 12 * (i // len(notes) % 2) for i in range(16)]
            order = [0, 2, 1, 3, 4, 2, 5, 3, 6, 4, 2, 5, 3, 1, 4, 2]
            for s in range(16):
                if video == "walk" and s % 2:
                    continue
                m = seq[order[s] % len(seq)] + 12
                mix.add("arp", t0 + s * beat / 4, pluck(m, 0.3, L["bright"]), 0.55 if s % 4 else 0.75, pan=0.35 * np.sin(s * 1.3))
        for q in range(4):
            tq = t0 + q * beat
            if L["kick"]:
                mix.add("drums", tq, kick(0.95 if video == "promo" else 0.8))
                kicks.append(tq)
            if L["clap"] and q in (1, 3):
                mix.add("drums", tq, clap(), 0.55 if video == "promo" else 0.42)
            if L["hat"]:
                mix.add("drums", tq + beat / 2, hat(open_=video == "promo" and L["clap"]), 0.5, pan=0.25)
                if video == "walk":
                    mix.add("drums", tq + beat * 0.75, hat(), 0.25, pan=-0.2)
            if L["shaker"]:
                for s in range(4):
                    mix.add("drums", tq + s * beat / 4, shaker(), 0.6 if s % 2 else 0.35, pan=-0.3)
            if L["bass"]:
                if video == "promo":
                    mix.add("bass", tq + beat / 2, bass(root, beat * 0.45), 1.0)
                else:
                    pattern = [(0, 0.9, root), (1.5, 0.4, root + 12), (2.5, 0.45, root), (3.5, 0.4, root + 7)]
                    if q == 0:
                        for off, ln, m in pattern:
                            mix.add("bass", t0 + off * beat, bass(m, beat * ln, "walk"), 0.95)
        if L["roll"]:
            for s in range(16):
                mix.add("drums", t0 + s * beat / 4, clap(), 0.12 + 0.35 * (s / 16) ** 2)

    for c in cues["cues"]:
        nxt = [x["t"] for x in cues["cues"] if x["t"] > c["t"] and x["type"] == "impact"]
        sig, pan = sfx(c["type"], c["gain"], (nxt[0] - c["t"]) if c["type"] == "riser" and nxt else None)
        if sig is not None:
            mix.add("sfx", c["t"], sig, 1.0, pan=pan or 0.0)
            if c["type"] in ("impact", "hit"):
                kicks.append(c["t"])

    # sidechain: pads, keys, arp and bass duck under every kick and impact
    n = mix.n
    duck = np.ones(n)
    tt = np.arange(int(0.3 * SR)) / SR
    shape = 1 - 0.65 * np.exp(-tt / 0.09)
    for k in kicks:
        i = int(k * SR)
        seg = shape[: max(0, min(len(shape), n - i))]
        duck[i: i + len(seg)] = np.minimum(duck[i: i + len(seg)], seg)
    duck = duck[:, None]
    music = mix.bus("pad") * duck + mix.bus("arp") * duck + mix.bus("keys") * (0.5 + 0.5 * duck) + mix.bus("bass") * duck
    music += reverb(mix.bus("pad") + mix.bus("arp") * 0.7 + mix.bus("keys") * 0.8, 2.8, 0.28)
    music += delay(mix.bus("arp"), beat * 0.75, 0.32) * 0.5
    drums = mix.bus("drums")
    fx = mix.bus("sfx") + reverb(mix.bus("sfx"), 2.0, 0.22)

    # filtered intro (promo bars 0-5) opens up at the drop; walkthrough breakdown gets a softer filter
    tt = np.arange(n) / SR
    if video == "promo":
        a = np.clip((tt - 0) / (6 * bar), 0, 1) ** 2
        a = np.where(tt >= 6 * bar, 1.0, a * 0.7)
    else:
        a = np.clip(tt / (3 * bar), 0, 1) ** 1.5
        a = np.minimum(a, np.where((tt >= 38 * bar) & (tt < 43 * bar), 0.35, 1.0))
    a = a[:, None]
    music = music * a + lp(music, 700) * (1 - a)

    out = music * 0.9 + drums * 0.85 + fx * 0.9
    out = hp(out, 28)
    end = dur
    fade = np.clip((end - tt) / 1.2, 0, 1)[:, None]
    fade_in = np.clip(tt / 0.15, 0, 1)[:, None]
    out = out * fade * fade_in
    out = out[: int(end * SR)]
    out = np.tanh(out * 1.6) / np.tanh(1.6)  # soft limiter
    out *= 0.89 / np.max(np.abs(out))  # about -1 dBFS peak
    return out


if __name__ == "__main__":
    video = sys.argv[1] if len(sys.argv) > 1 else "promo"
    audio = build(video)
    wavfile.write(OUT / f"{video}.wav", SR, (audio * 32767).astype(np.int16))
    print("wrote", OUT / f"{video}.wav", f"{len(audio) / SR:.1f} s")
