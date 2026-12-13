#!/usr/bin/env python3
# ***** BEGIN LICENSE BLOCK *****
# This file is part of openfx-misc <https://github.com/NatronGitHub/openfx-misc>,
# (C) 2018-2026 The Natron Developers
#
# openfx-misc is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# openfx-misc is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with openfx-misc.  If not, see <http://www.gnu.org/licenses/gpl-2.0.html>
# ***** END LICENSE BLOCK *****
"""Makes the figures of PIK.md (the SVG files next to this script, and
the PNG files rendered from them, which the document shows).

Python 3 standard library plus rsvg-convert (librsvg), which renders each SVG file to a PNG
file at twice its size; the SVG files are deterministic, and the PNG files are for a given
rsvg-convert and set of fonts:

    python3 PIK/doc/figures.py

The key profile reimplements the default PIK stages on one row of a synthetic bluescreen image (the
colour-difference key, the screen subtraction, RGBA Legal), and the clean plate profile the
normalized blur of PIKColor: they show the method, they are not tests of the plug-ins.
"""

import math
import os
import struct
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
COLORS = ("#d62728", "#2ca02c", "#1f77b4", "#000000")  # red, green, blue, alpha


class Plot:
    """A minimal SVG line plot: axes, ticks, polylines and a legend."""

    def __init__(self, width, height, xr, yr, title, xlabel="", ylabel=""):
        self.w, self.h = width, height
        self.x0, self.x1 = xr
        self.y0, self.y1 = yr
        self.ml, self.mr, self.mt, self.mb = 50, 15, 30, 40
        self.items = []
        self.legend = []
        self.legend_x = None  # the left of the legend, in pixels (default: at the left of the plot)
        self.title, self.xlabel, self.ylabel = title, xlabel, ylabel

    def px(self, x):
        """The horizontal pixel coordinate of the abscissa x."""
        return self.ml + (x - self.x0) / (self.x1 - self.x0) * (self.w - self.ml - self.mr)

    def py(self, y):
        """The vertical pixel coordinate of the ordinate y."""
        return self.h - self.mb - (y - self.y0) / (self.y1 - self.y0) * (self.h - self.mt - self.mb)

    def line(self, xs, ys, color, label=None, dash=None, width=1.5):
        """Adds the polyline of the points (xs, ys), and its label to the legend if given."""
        pts = " ".join("%.1f,%.1f" % (self.px(x), self.py(y)) for x, y in zip(xs, ys))
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        self.items.append('<polyline fill="none" stroke="%s" stroke-width="%s"%s points="%s"/>'
                          % (color, width, d, pts))
        if label:
            self.legend.append((label, color, dash))

    def svg(self, xticks, yticks):
        """The SVG document of the plot, with grid lines and labels at xticks and yticks."""
        out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
               'font-family="sans-serif">' % (self.w, self.h),
               '<rect width="100%" height="100%" fill="white"/>',
               '<text x="%d" y="18" font-size="13" text-anchor="middle">%s</text>'
               % (self.w // 2, self.title)]
        for x in xticks:
            out.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#ddd"/>'
                       % (self.px(x), self.mt, self.px(x), self.h - self.mb))
            out.append('<text x="%.1f" y="%d" font-size="10" text-anchor="middle">%g</text>'
                       % (self.px(x), self.h - self.mb + 14, x))
        for y in yticks:
            out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#ddd"/>'
                       % (self.ml, self.py(y), self.w - self.mr, self.py(y)))
            out.append('<text x="%d" y="%.1f" font-size="10" text-anchor="end">%g</text>'
                       % (self.ml - 4, self.py(y) + 3, y))
        out.append('<text x="%d" y="%d" font-size="11" text-anchor="middle">%s</text>'
                   % ((self.ml + self.w - self.mr) // 2, self.h - 6, self.xlabel))
        out.append('<text x="12" y="%d" font-size="11" text-anchor="middle" '
                   'transform="rotate(-90 12 %d)">%s</text>'
                   % (self.h // 2, self.h // 2, self.ylabel))
        out += self.items
        lx = self.ml + 8 if self.legend_x is None else self.legend_x
        for i, (label, color, dash) in enumerate(self.legend):
            y = self.mt + 8 + 15 * i
            d = ' stroke-dasharray="%s"' % dash if dash else ""
            out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="2"%s/>'
                       % (lx, y, lx + 20, y, color, d))
            out.append('<text x="%d" y="%d" font-size="11">%s</text>' % (lx + 24, y + 4, label))
        out.append("</svg>")
        return "\n".join(out) + "\n"


def png_without_metadata(data):
    """The PNG data with only its critical chunks (IHDR, PLTE, IDAT, IEND), so that the file holds
    no metadata."""
    out, pos = [data[:8]], 8
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        end = pos + 12 + length
        if data[pos + 4:pos + 8] in (b"IHDR", b"PLTE", b"IDAT", b"IEND"):
            out.append(data[pos:end])
        pos = end
    return b"".join(out)


def save(name, svg):
    """Writes the SVG document svg to the file name next to this script, and renders it at twice
    its size to the PNG file of the same name."""
    with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
        f.write(svg)
    png = subprocess.run(["rsvg-convert", "--zoom", "2", "--format", "png"], input=svg.encode("utf-8"),
                         stdout=subprocess.PIPE, check=True).stdout
    with open(os.path.join(HERE, os.path.splitext(name)[0] + ".png"), "wb") as f:
        f.write(png_without_metadata(png))


def screen_clip():
    """The screen matte clip (Clip Black 0.2, Clip White 0.8)."""
    lo, hi = 0.2, 0.8
    p = Plot(420, 320, (0, 1), (-0.05, 1.05), "Screen matte clip (Clip Black 0.2, Clip White 0.8)",
             "matte before the clip", "matte after the clip")
    xs = [i / 200. for i in range(201)]
    p.line(xs, xs, "#999", "unchanged", dash="4 3", width=1)
    p.line(xs, [0. if a <= lo else 1. if a >= hi else (a - lo) / (hi - lo) for a in xs], COLORS[2],
           "clipped")
    save("clip.svg", p.svg([0, 0.2, 0.4, 0.6, 0.8, 1], [0, 0.25, 0.5, 0.75, 1]))


# a reddish subject (a disc of radius 14 at x = 32, soft over 4 pixels) on a blue screen with a
# vertical gradient, row y = 24 of a 64x48 image (the rendertest images, without their noise)
SUBJECT = (0.8, 0.35, 0.25)


def screen(c):
    return (0.1, 0.2, 0.7)[c] + 0.1 * 24 / 47.


def coverage(x):
    return min(1., max(0., (14. - abs(x - 32)) / 4.))


def key_profile():
    """The default PIK on the row: blue screen, weights 0.5, biases 0.5, RGBA Legal and Clamp on."""
    xs = [x / 4. for x in range(64 * 4)]
    curves = [[], [], [], [], []]
    for x in xs:
        a = coverage(x)
        fg = [a * SUBJECT[c] + (1 - a) * screen(c) for c in range(3)]
        cs = [screen(c) for c in range(3)]

        def key(v):  # blue screen: b - r * redWeight - g * blueGreenWeight
            return v[2] - 0.5 * v[0] - 0.5 * v[1]

        alpha_key = 1. if key(fg) <= 0 or key(cs) <= 0 else 1. - key(fg) / key(cs)
        despilled = [max(0., fg[c] + cs[c] * (alpha_key - 1.)) if alpha_key < 1 else fg[c] for c in range(3)]
        y709 = 0.2126 * despilled[0] + 0.7152 * despilled[1] + 0.0722 * despilled[2]
        alpha = min(1., max(0., max(alpha_key, y709)))  # RGBA Legal, then Clamp
        for c in range(3):
            curves[c].append(despilled[c])
        curves[3].append(alpha)
        curves[4].append(a)
    p = Plot(560, 360, (0, 64), (-0.05, 1.45), "PIK on one row: a red subject on a blue screen",
             "pixel", "value")
    p.legend_x = 330
    names = ("output R", "output G", "output B", "alpha")
    for c in range(4):
        p.line(xs, curves[c], COLORS[c], names[c])
    p.line(xs, curves[4], "#999", "true coverage", dash="4 3", width=1)
    save("key-profile.svg", p.svg(range(0, 65, 8), [0, 0.25, 0.5, 0.75, 1]))


def gaussian_blur(v, size):
    """The FIR Gaussian blur of PIKColor on the list v: full width at half maximum `size`, cropped at
    a radius of 1.5 size, nearest-pixel boundary."""
    sigma = size / 2.3548
    r = int(1.5 * size)
    w = [math.exp(-0.5 * (i / sigma) ** 2) for i in range(-r, r + 1)]
    s = sum(w)
    n = len(v)
    return [sum(w[i + r] * v[min(n - 1, max(0, x + i))] for i in range(-r, r + 1)) / s for x in range(n)]


def clean_plate():
    """PIKColor's clean plate on the blue channel of one row: the screen colour around a subject
    is spread into the hole the subject leaves (a blur of the premultiplied screen, unpremultiplied)."""
    n = 128
    xs = list(range(n))
    scr = [0.6 + 0.2 * x / n for x in xs]  # a screen with a horizontal gradient
    hole = [abs(x - 64) < 20 for x in xs]
    fg = [0.25 if h else s for h, s in zip(hole, scr)]
    matte = [0. if h else 1. for h in hole]  # the screen matte (1 on the screen)
    size = 10.  # the default Size
    num = gaussian_blur([f * m for f, m in zip(fg, matte)], size)
    den = gaussian_blur(matte, size)
    plate = [a / d if d > 0. else 0. for a, d in zip(num, den)]  # Unpremult: 0 where alpha is 0
    p = Plot(560, 360, (0, n), (-0.05, 1.45), "PIKColor on one row (blue channel)", "pixel", "value")
    p.legend_x = 330
    p.line(xs, fg, "#999", "Source (subject in the middle)", width=1)
    p.line(xs, matte, COLORS[3], "screen matte", dash="4 3", width=1)
    p.line(xs, plate, COLORS[2], "clean plate")
    p.line(xs, scr, COLORS[2], "true screen", dash="2 2", width=1)
    save("clean-plate.svg", p.svg(range(0, n + 1, 16), [0, 0.25, 0.5, 0.75, 1]))


if __name__ == "__main__":
    screen_clip()
    key_profile()
    clean_plate()
