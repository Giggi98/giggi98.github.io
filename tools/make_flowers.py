#!/usr/bin/env python3
"""Disegna le decorazioni floreali (girasoli, margherite, nontiscordardime) in SVG.

Uso: python tools/make_flowers.py   (servono Pillow e Google Chrome)
Disegna in SVG con un filtro ad acquerello e salva come immagini trasparenti:
assets/fiori-angolo.webp (parte dall'angolo in alto a sinistra)
e assets/fiori-ramo.webp (esce dal bordo sinistro).
"""
import math
import random
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent / "assets"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def noise(freq, octaves, seed, result):
    return (f'<feTurbulence type="fractalNoise" baseFrequency="{freq}" numOctaves="{octaves}" '
            f'seed="{seed}" result="{result}"/>')


def tone(source, rgb, gain, offset, result):
    """Macchia di colore la cui trasparenza segue il rumore."""
    r, g, b = rgb
    return (f'<feColorMatrix in="{source}" type="matrix" values="0 0 0 0 {r} 0 0 0 0 {g} 0 0 0 0 {b} '
            f'{gain} 0 0 0 {offset}" result="{result}"/>')


# Acquerello: contorno mosso, pigmento che si accumula sui bordi, chiazze e grana della carta.
WATERCOLOR = (
    '<filter id="wc" x="-30%" y="-30%" width="160%" height="160%" color-interpolation-filters="sRGB">'
    + noise(.05, 3, 4, "n1")
    + '<feDisplacementMap in="SourceGraphic" in2="n1" scale="6" xChannelSelector="R" yChannelSelector="G"/>'
    + '<feGaussianBlur stdDeviation=".45" result="shape"/>'
    + noise(.022, 2, 11, "n2") + tone("n2", (1, 1, .97), .9, -.4, "light")
    + '<feComposite in="light" in2="shape" operator="atop" result="a"/>'
    # pigmento accumulato: lo stesso colore del fiore, piu' intenso
    + '<feColorMatrix in="shape" type="matrix" values=".87 0 0 0 0 0 .86 0 0 0 0 0 .93 0 0 0 0 0 1 0" result="deep"/>'
    + noise(.03, 3, 23, "n3") + tone("n3", (0, 0, 0), 3.2, -1.5, "pools")
    + '<feComposite in="deep" in2="pools" operator="in" result="dark"/>'
    + '<feComposite in="dark" in2="a" operator="atop" result="b"/>'
    + '<feMorphology in="shape" operator="erode" radius="1.6" result="inner"/>'
    + '<feGaussianBlur in="inner" stdDeviation="1.2" result="soft"/>'
    + '<feComposite in="shape" in2="soft" operator="out" result="rim"/>'
    + '<feColorMatrix in="rim" type="matrix" values=".62 0 0 0 0 0 .62 0 0 0 0 0 .7 0 0 0 0 0 .8 0" result="edge"/>'
    + '<feMerge result="c"><feMergeNode in="b"/><feMergeNode in="edge"/></feMerge>'
    + noise(.55, 2, 5, "n4") + tone("n4", (0, 0, 0), -.45, 1.17, "grain")
    + '<feComposite in="c" in2="grain" operator="in"/>'
    + '</filter>'
)
# Girasole: come sopra ma senza chiazze chiare, che sembravano un alone bianco.
NO_LIGHT = (WATERCOLOR.replace('id="wc"', 'id="wcs"')
            .replace('<feComposite in="light" in2="shape" operator="atop" result="a"/>',
                     '<feOffset in="shape" result="a"/>'))
# Centri dei fiori: solo la grana della carta, il bordo resta tondo e intero.
CENTER = ('<filter id="wcc" x="-20%" y="-20%" width="140%" height="140%" color-interpolation-filters="sRGB">'
          + noise(.55, 2, 5, "n4") + tone("n4", (0, 0, 0), -.35, 1.14, "grain")
          + '<feComposite in="SourceGraphic" in2="grain" operator="in"/></filter>')
# Sfumature d'acqua dietro ai fiori.
WASH = (
    '<filter id="wash" x="-60%" y="-60%" width="220%" height="220%" color-interpolation-filters="sRGB">'
    + noise(.022, 4, 8, "n")
    + '<feDisplacementMap in="SourceGraphic" in2="n" scale="46" xChannelSelector="R" yChannelSelector="G"/>'
    + '<feGaussianBlur stdDeviation="3"/></filter>'
)


def wash(x, y, rx, ry, color, opacity=.2):
    return (f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{color}" opacity="{opacity}" '
            f'filter="url(#wash)"/>')


def grad(gid, stops, radial=False):
    tag = "radialGradient" if radial else "linearGradient"
    extra = "" if radial else ' x1="0" y1="0" x2="1" y2="0"'
    body = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
    return f'<{tag} id="{gid}"{extra}>{body}</{tag}>'


DEFS = "<defs>" + "".join([
    grad("sun1", [(0, "#d98a06"), (.45, "#f6b81a"), (1, "#ffd448")]),
    grad("sun2", [(0, "#e39b0c"), (.5, "#ffcb2e"), (1, "#ffe374")]),
    grad("core", [(0, "#4a2b10"), (.65, "#6b3f14"), (1, "#8a5518")], True),
    grad("dai", [(0, "#d6e6f2"), (.45, "#fbfdff"), (1, "#ffffff")]),
    grad("dai0", [(0, "#b7cfe2"), (.5, "#e4eef6"), (1, "#f6fafd")]),
    grad("blue", [(0, "#5f8fd0"), (.5, "#84b2e6"), (1, "#a9cdf2")]),
    grad("yolk", [(0, "#ffd84a"), (1, "#e89a07")], True),
    grad("leaf", [(0, "#5f7f52"), (1, "#93ac7c")]),
]) + WATERCOLOR + NO_LIGHT + CENTER + WASH + "</defs>"


def f(v):
    return f"{v:.1f}"


def petal(angle, inner, length, width, fill, stroke, vein=None, tip=.55):
    """Petalo lungo l'asse x, poi ruotato. tip alto = punta arrotondata."""
    a, b, w = inner, inner + length, width / 2
    d = (f"M{f(a)} 0C{f(a + length * .25)} {f(-w * 1.15)} {f(a + length * .72)} {f(-w * 1.2)} "
         f"{f(b)} {f(-w * tip * .25)}Q{f(b + width * tip * .18)} 0 {f(b)} {f(w * tip * .25)}"
         f"C{f(a + length * .72)} {f(w * 1.2)} {f(a + length * .25)} {f(w * 1.15)} {f(a)} 0Z")
    out = (f'<path d="{d}" fill="url(#{fill})" fill-opacity=".9" stroke="{stroke}" '
           f'stroke-width=".8" stroke-opacity=".55"/>')
    if vein:
        out += (f'<path d="M{f(a + length * .15)} 0Q{f(a + length * .5)} {f(w * .18)} {f(a + length * .82)} 0" '
                f'fill="none" stroke="{vein}" stroke-width=".9" stroke-linecap="round" opacity=".55"/>')
    return f'<g transform="rotate({f(angle)})">{out}</g>'


def place(x, y, body, rot=0, center="", look="wc"):
    middle = f'<g filter="url(#wcc)">{center}</g>' if center else ""
    return (f'<g transform="translate({f(x)} {f(y)}) rotate({f(rot)})">'
            f'<g filter="url(#{look})">{body}</g>{middle}</g>')


def sunflower(x, y, r, rng):
    body = ""
    for layer, (n, fill, scale) in enumerate([(17, "sun1", 1.0), (15, "sun2", .86)]):
        for i in range(n):
            ang = i * 360 / n + layer * 11 + rng.uniform(-4, 4)
            body += petal(ang, r * .3, r * .7 * scale * rng.uniform(.93, 1.05), r * .27,
                          fill, "#c98407", "#b87605", .35)
    mid = f'<circle r="{f(r * .4)}" fill="url(#core)"/>'
    for i in range(1, 120):                      # semi a spirale
        d = r * .38 * math.sqrt(i / 120)
        a = i * 2.39996
        tone = "#2f1a08" if i < 60 else "#a8691c" if i % 2 else "#3d230b"
        mid += f'<circle cx="{f(d * math.cos(a))}" cy="{f(d * math.sin(a))}" r="{f(r * .019)}" fill="{tone}"/>'
    return place(x, y, body, center=mid, look="wcs")


def daisy(x, y, r, rng):
    """Dodici petali larghi e tondi, con un secondo giro sfalsato dietro."""
    body = ""
    for layer, (fill, long) in enumerate([("dai0", .84), ("dai", .8)]):
        for i in range(12):
            ang = i * 30 + layer * 15 + rng.uniform(-3, 3)
            body += petal(ang, r * .16, r * long * rng.uniform(.95, 1.04), r * .36,
                          fill, "#9db9d0", "#c3d6e6", .95)
    mid = f'<circle r="{f(r * .33)}" fill="url(#yolk)" stroke="#d58f05" stroke-width=".8"/>'
    for i in range(1, 36):
        d = r * .29 * math.sqrt(i / 36)
        a = i * 2.39996
        mid += f'<circle cx="{f(d * math.cos(a))}" cy="{f(d * math.sin(a))}" r="{f(r * .03)}" fill="#c47c04" opacity=".65"/>'
    return place(x, y, body, rng.uniform(0, 30), mid)


def forget(x, y, r, rng):
    body = ""
    for i in range(5):
        a, b = r * .1, r
        d = (f"M{f(a)} 0C{f(r * .3)} {f(-r * .42)} {f(r * .8)} {f(-r * .62)} {f(b * .96)} {f(-r * .24)}"
             f"Q{f(b * 1.06)} 0 {f(b * .96)} {f(r * .24)}C{f(r * .8)} {f(r * .62)} {f(r * .3)} {f(r * .42)} {f(a)} 0Z")
        body += (f'<g transform="rotate({i * 72})"><path d="{d}" fill="url(#blue)" stroke="#5580bb" stroke-width=".7"/>'
                 f'<path d="M{f(r * .25)} 0H{f(r * .68)}" stroke="#5c8ac6" stroke-width=".8" opacity=".6"/></g>')
    body += f'<circle r="{f(r * .27)}" fill="#fff"/><circle r="{f(r * .19)}" fill="url(#yolk)"/><circle r="{f(r * .06)}" fill="#7a4a0c"/>'
    return place(x, y, body, rng.uniform(0, 70))


def bud(x, y, r, rot):
    return place(x, y,
                 f'<ellipse cx="{f(r * .35)}" rx="{f(r)}" ry="{f(r * .6)}" fill="url(#blue)" stroke="#5580bb" stroke-width=".6"/>'
                 f'<path d="M{f(-r)} 0Q{f(-r * .2)} {f(-r * .8)} {f(r * .3)} {f(-r * .45)}Q{f(-r * .3)} 0 {f(r * .3)} {f(r * .45)}'
                 f'Q{f(-r * .2)} {f(r * .8)} {f(-r)} 0Z" fill="#6f8f5c"/>', rot)


def leaf(x, y, length, rot):
    w = length * .24
    return place(x, y,
                 f'<path d="M0 0C{f(length * .3)} {f(-w * 1.3)} {f(length * .7)} {f(-w)} {f(length)} 0'
                 f'C{f(length * .7)} {f(w)} {f(length * .3)} {f(w * 1.3)} 0 0Z" fill="url(#leaf)"/>'
                 f'<path d="M0 0Q{f(length * .5)} {f(-w * .18)} {f(length * .9)} 0" fill="none" stroke="#dbe6cf" '
                 f'stroke-width=".9" opacity=".7"/>', rot)


def stem(d, width=2.4):
    return (f'<path d="{d}" fill="none" stroke="#6f8a5a" stroke-width="{width}" stroke-linecap="round" '
            f'opacity=".85"/>')


def save(name, w, h, parts, scale):
    """Chrome disegna l'SVG su fondo trasparente, Pillow lo salva in WebP."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w * scale}" '
           f'height="{h * scale}" style="display:block">{DEFS}{"".join(parts)}</svg>')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page, shot = Path(tmp) / "a.html", Path(tmp) / "a.png"
        page.write_text(f'<body style="margin:0">{svg}', encoding="utf-8")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        f"--user-data-dir={tmp}/profilo", "--default-background-color=00000000",
                        f"--window-size={w * scale},{h * scale}", f"--screenshot={shot}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
        out = ASSETS / f"{name}.webp"
        with Image.open(shot) as im:
            im.save(out, quality=86, method=6)
    print(out.name, im.size, f"{out.stat().st_size // 1024} KB")


def corner():
    """Il girasole sta nell'angolo, tagliato dai bordi; due tralci corrono lungo i lati."""
    rng = random.Random(7)
    p = [
        wash(205, 60, 80, 42, "#7fa9dc"), wash(62, 220, 45, 80, "#7fa9dc"),
        wash(130, 118, 55, 40, "#93ac7c"),
        stem("M40 50C130 55 200 25 300 22", 3), stem("M190 40Q225 70 262 66"), stem("M250 24Q285 6 330 12", 1.8),
        stem("M40 55C55 150 18 220 30 320", 3), stem("M44 170Q75 200 82 238"), stem("M27 280Q10 320 18 362", 1.8),
        leaf(70, 80, 105, 38), leaf(150, 38, 78, 24), leaf(60, 130, 90, 68), leaf(28, 235, 62, 52),
        leaf(232, 27, 50, -28), leaf(30, 300, 46, 120),
        sunflower(50, 52, 108, rng),
        daisy(190, 42, 40, rng), forget(251, 62, 19, rng), forget(228, 27, 14, rng), daisy(279, 24, 24, rng),
        forget(316, 14, 11, rng), bud(340, 14, 7, 10), bud(326, 32, 5.5, 35),
        daisy(46, 188, 40, rng), forget(85, 232, 20, rng), forget(22, 244, 16, rng), daisy(34, 296, 25, rng),
        forget(22, 340, 12, rng), bud(17, 366, 7, 95), bud(38, 352, 5.5, 60),
        forget(143, 130, 22, rng), forget(174, 108, 13, rng), bud(188, 125, 6, 40),
    ]
    save("fiori-angolo", 360, 390, p, 3)


def branch():
    """Ramo orizzontale che esce dal bordo sinistro."""
    rng = random.Random(21)
    p = [
        wash(178, 62, 70, 38, "#7fa9dc"), wash(120, 110, 55, 32, "#93ac7c"),
        stem("M-10 95C70 92 140 70 240 58", 3), stem("M70 88Q100 130 150 134"), stem("M140 74Q160 30 200 24", 2),
        leaf(30, 94, 88, -38), leaf(45, 96, 80, 30), leaf(150, 75, 66, 22), leaf(180, 66, 50, -30),
        sunflower(38, 90, 66, rng),
        daisy(128, 70, 35, rng), forget(148, 128, 19, rng), forget(119, 119, 12, rng), forget(179, 55, 17, rng),
        daisy(213, 66, 23, rng), forget(199, 25, 13, rng), forget(244, 52, 11, rng),
        bud(262, 54, 6.5, -15), bud(219, 17, 5.5, -20), bud(173, 140, 6, 15),
    ]
    save("fiori-ramo", 272, 170, p, 3)


if __name__ == "__main__":
    corner()
    branch()
