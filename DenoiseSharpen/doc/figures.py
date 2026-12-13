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
"""Makes the figures of DenoiseSharpen.md (the SVG files next to this script, and
the PNG files rendered from them, which the document shows).

Python 3 standard library plus rsvg-convert (librsvg), which renders each SVG file to a PNG
file at twice its size; the SVG files are deterministic (fixed random seed), and the PNG files are
for a given rsvg-convert and set of fonts:

    python3 DenoiseSharpen/doc/figures.py

The 1D illustration reimplements the stages of DenoiseSharpen.cpp on one row (the a trous B3
spline wavelet, the BayesShrink soft threshold, the reconstruction): it shows the method, it is
not a test of the plug-in.
"""

import math
import os
import random
import struct
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
COLORS = ("#1f77b4", "#d62728", "#2ca02c", "#9467bd")


class Plot:
    """A minimal SVG line plot: axes, ticks, polylines, stems and a legend."""

    def __init__(self, width, height, xr, yr, title, xlabel="", ylabel=""):
        self.w, self.h = width, height
        self.x0, self.x1 = xr
        self.y0, self.y1 = yr
        self.ml, self.mr, self.mt, self.mb = 50, 15, 30, 40
        self.items = []
        self.legend = []
        self.title, self.xlabel, self.ylabel = title, xlabel, ylabel
        self.legend_x = None  # the left of the legend, in pixels (default: at the left of the plot)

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

    def stems(self, xs, ys, color, label=None):
        """Adds a stem (a vertical line from 0 and a dot) at each point (xs, ys)."""
        for x, y in zip(xs, ys):
            self.items.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s"/>'
                              % (self.px(x), self.py(0), self.px(x), self.py(y), color))
            self.items.append('<circle cx="%.1f" cy="%.1f" r="3" fill="%s" stroke="%s"/>'
                              % (self.px(x), self.py(y), color, color))
        if label:
            self.legend.append((label, color, None))

    def text(self, x, y, s, anchor="middle", size=11):
        """Adds the text s at the point (x, y)."""
        self.items.append('<text x="%.1f" y="%.1f" font-size="%d" text-anchor="%s">%s</text>'
                          % (self.px(x), self.py(y), size, anchor, s))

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


def atrous_taps():
    """The B3 spline filter of levels 0, 1 and 2: the same five taps, 2^level pixels apart."""
    p = Plot(600, 300, (-9, 9), (-0.05, 1.25), "B3 spline filter h at levels 0, 1 and 2 (a trous)",
             "pixel offset", "")
    p.ml = 90
    weights = {0: 6 / 16, 1: 4 / 16, 2: 1 / 16}
    for lev in range(3):
        sc = 1 << lev
        base = 0.85 - 0.4 * lev
        xs = list(range(-8, 9))
        ys = [weights.get(abs(x) // sc, 0.) if x % sc == 0 and abs(x) <= 2 * sc else 0. for x in xs]
        for x, y in zip(xs, ys):
            if y > 0:
                p.items.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s"/>'
                               % (p.px(x), p.py(base), p.px(x), p.py(base + y), COLORS[lev]))
                p.items.append('<circle cx="%.1f" cy="%.1f" r="3" fill="%s"/>'
                               % (p.px(x), p.py(base + y), COLORS[lev]))
            else:
                p.items.append('<circle cx="%.1f" cy="%.1f" r="2" fill="white" stroke="#999"/>'
                               % (p.px(x), p.py(base)))
        p.items.append('<text x="%d" y="%.1f" font-size="11" text-anchor="end">level %d</text>'
                       % (p.ml - 8, p.py(base) + 4, lev))
    save("atrous.svg", p.svg(range(-8, 9, 2), []))


def shrink_curves():
    """What one detail coefficient d contributes to the result, for a threshold T = 1."""
    p = Plot(560, 360, (-3, 3), (-3.2, 3.2), "Contribution of a detail coefficient d (threshold T = 1)",
             "detail coefficient d", "contribution to the result")
    xs = [i / 50. - 3 for i in range(301)]

    def soft(d):
        return math.copysign(max(abs(d) - 1., 0.), d)

    def partial(d, amount):
        return d - math.copysign(amount, d) if abs(d) > 1 else d * (1 - amount)

    p.line(xs, xs, "#999", "unchanged (d)", dash="4 3", width=1)
    p.line(xs, [soft(d) for d in xs], COLORS[0], "Denoise Amount 1 (soft threshold)")
    p.line(xs, [partial(d, 0.5) for d in xs], COLORS[2], "Denoise Amount 0.5")
    p.line(xs, [partial(d, 1.) + 0.5 * soft(d) for d in xs], COLORS[1],
           "Denoise Amount 1, sharpen weight 0.5")
    save("shrink.svg", p.svg(range(-3, 4), range(-3, 4)))


def sharpen_weights():
    """The sharpen weight beta / amount of each level, for three Sharpen Sizes."""
    p = Plot(560, 320, (-0.2, 4.2), (-0.05, 1.1), "Sharpen weight of each level (divided by the amount)",
             "level at full resolution", "beta / Sharpen Amount")
    p.legend_x = 330
    for i, size in enumerate((4., 10., 32.)):
        radius = math.log2(size) - 3.
        xs = [t / 20. for t in range(85)]
        p.line(xs, [math.exp(-(x - radius) ** 2 / 1.5) for x in xs], COLORS[i],
               "Sharpen Size %g (radius %.2f)" % (size, radius), dash="3 3", width=1)
        levels = list(range(5))
        offset = 0.06 * (i - 1)  # side by side
        p.stems([lv + offset for lv in levels], [math.exp(-(lv - radius) ** 2 / 1.5) for lv in levels],
                COLORS[i])
    save("sharpen-weight.svg", p.svg(range(5), [0, 0.25, 0.5, 0.75, 1]))


def hat_b3(v, sc):
    """One B3 a trous smoothing of the list v at scale sc, with mirrored edges (hat_transform_b3)."""
    n = len(v)

    def at(i):
        if i < 0:
            i = -i
        if i >= n:
            i = 2 * n - 2 - i
        return v[i]

    return [(6 * at(i) + 4 * at(i - sc) + 4 * at(i + sc) + at(i - 2 * sc) + at(i + 2 * sc)) / 16.
            for i in range(n)]


def decompose(v, levels):
    """The detail coefficients of each level and the last smoothed signal."""
    details = []
    for lev in range(levels):
        s = hat_b3(v, 1 << lev)
        details.append([a - b for a, b in zip(v, s)])
        v = s
    return details, v


def denoise_1d():
    """A noisy step and ramp, denoised as in the plug-in (B3 spline, five levels, global threshold)."""
    rnd = random.Random(1)
    n, sigma, levels = 256, 0.05, 5
    clean = [(0.3 if i < 96 else 0.7) + (0.2 * (i - 160) / 96. if i >= 160 else 0.) for i in range(n)]
    noisy = [c + rnd.gauss(0., sigma) for c in clean]
    # the response of each level to a unit Gaussian noise (the plug-in's noise[] tables are
    # measured the same way, in 2D)
    unit = [rnd.gauss(0., 1.) for _ in range(1 << 14)]
    response = [math.sqrt(sum(d * d for d in det) / len(det)) for det in decompose(unit, levels)[0]]
    details, low = decompose(noisy, levels)
    result = list(low)
    for lev, det in enumerate(details):
        noise_var = (sigma * response[lev]) ** 2  # the noise of the high frequency band only
        signal_var = sum(d * d for d in det) / n
        t = noise_var / math.sqrt(max(1e-30, signal_var - noise_var))
        for i, d in enumerate(det):
            result[i] += math.copysign(max(abs(d) - t, 0.), d)
    p = Plot(560, 320, (0, n), (0.1, 1.0), "One row: noisy (sigma 0.05), denoised, and the clean signal",
             "pixel", "value")
    xs = list(range(n))
    p.line(xs, noisy, "#bbb", "noisy", width=1)
    p.line(xs, result, COLORS[0], "denoised")
    p.line(xs, clean, COLORS[1], "clean", dash="4 3", width=1)
    save("denoise-1d.svg", p.svg(range(0, n + 1, 32), [0.2, 0.4, 0.6, 0.8, 1.0]))


if __name__ == "__main__":
    atrous_taps()
    shrink_curves()
    sharpen_weights()
    denoise_1d()
