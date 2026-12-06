#!/usr/bin/env python3
"""THE WORLD DISPATCH -- Sunday 6 December 2026.

One newspaper page summing up the day's world news, drawn in pure
standard-library Python. The bitmap, the serif/sans type (a minimal
TrueType rasterizer written for this program over the bundled
Liberation fonts) and the PNG writer are all hand-built, so two runs
of the program produce byte-identical output. 35 stories, 11 regions,
13 drawn scenes. Every number verified against a named wire source
(see SOURCES.md); claims are labelled CLAIM, never shown as fact.
"""
import math
import os
import struct
import zlib

W, H = 1024, 1024

PAPER = (253, 252, 247)
INK = (22, 22, 22)
SOFT = (94, 92, 84)
RED = (176, 30, 36)
DARKRED = (140, 20, 26)
BLUE = (28, 68, 138)
NAVY = (24, 34, 56)
SKY = (212, 229, 238)
LAND = (216, 212, 196)
GOLD = (198, 148, 32)
GREEN = (38, 120, 70)
ORANGE = (214, 110, 30)
RULE = (180, 176, 166)
DARK = (32, 34, 44)
CREAM = (245, 240, 224)
LIGHT = (238, 234, 222)
TEAL = (22, 96, 96)

buf = bytearray(W * H * 3)
_row = bytes(PAPER) * W
for _yy in range(H):
    buf[_yy * W * 3:(_yy + 1) * W * 3] = _row


def put(x, y, c):
    if 0 <= x < W and 0 <= y < H:
        o = (y * W + x) * 3
        buf[o] = c[0]
        buf[o + 1] = c[1]
        buf[o + 2] = c[2]


def fill(x, y, w, h, c):
    x0 = max(0, int(x))
    y0 = max(0, int(y))
    x1 = min(W, int(x + w))
    y1 = min(H, int(y + h))
    if x1 <= x0 or y1 <= y0:
        return
    row = bytes(c) * (x1 - x0)
    for yy in range(y0, y1):
        o = (yy * W + x0) * 3
        buf[o:o + len(row)] = row


def hline(x, y, w, c, t=1):
    fill(x, y, w, t, c)


def vline(x, y, h, c, t=1):
    fill(x, y, t, h, c)


def rect(x, y, w, h, c, t=1):
    hline(x, y, w, c, t)
    hline(x, y + h - t, w, c, t)
    vline(x, y, h, c, t)
    vline(x + w - t, y, h, c, t)


def line(x0, y0, x1, y1, c):
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        put(x0, y0, c)
        if x0 == x1 and y0 == y1:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def circle(cx, cy, r, c, filled=True):
    if r <= 0:
        return
    if filled:
        for yy in range(-r, r + 1):
            half = int(math.sqrt(r * r - yy * yy))
            fill(cx - half, cy + yy, half * 2 + 1, 1, c)
    else:
        steps = max(24, int(2 * math.pi * r))
        for i in range(steps):
            a = 2 * math.pi * i / steps
            put(int(cx + r * math.cos(a)), int(cy + r * math.sin(a)), c)


def polyfill(points, c):
    """Even-odd scanline fill of a polygon given as [(x, y), ...]."""
    if len(points) < 3:
        return
    edges = []
    n = len(points)
    for i in range(n):
        ax, ay = points[i]
        bx, by = points[(i + 1) % n]
        if ay != by:
            edges.append((ax, ay, bx, by))
    if not edges:
        return
    y0 = max(0, int(math.floor(min(p[1] for p in points))))
    y1 = min(H, int(math.ceil(max(p[1] for p in points))))
    for yy in range(y0, y1):
        yc = yy + 0.5
        xs = []
        for (ax, ay, bx, by) in edges:
            if (ay <= yc < by) or (by <= yc < ay):
                t = (yc - ay) / (by - ay)
                xs.append(ax + t * (bx - ax))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = max(0, int(math.ceil(xs[k])))
            xb = min(W, int(math.floor(xs[k + 1])))
            if xb > xa:
                fill(xa, yy, xb - xa, 1, c)


def vgrad(x, y, w, h, c0, c1):
    """Vertical gradient in h strips."""
    for i in range(h):
        t = i / max(1, h - 1)
        c = (int(c0[0] + (c1[0] - c0[0]) * t),
             int(c0[1] + (c1[1] - c0[1]) * t),
             int(c0[2] + (c1[2] - c0[2]) * t))
        fill(x, y + i, w, 1, c)


def blend(dst, src, a):
    """Blend src colour over dst colour, a in 0..255."""
    if a <= 0:
        return dst
    if a >= 255:
        return src
    return (dst[0] + (src[0] - dst[0]) * a // 255,
            dst[1] + (src[1] - dst[1]) * a // 255,
            dst[2] + (src[2] - dst[2]) * a // 255)


# ---------------------------------------------------------------- TTF font

def _flatten_contour(cont):
    """Expand a TrueType contour (quadratic outlines) to a polygon."""
    if not cont:
        return []
    pts = []
    n = len(cont)
    for i in range(n):
        x, y, on = cont[i]
        pts.append((x, y, on))
        if not on:
            nx, ny, non = cont[(i + 1) % n]
            if not non:
                pts.append(((x + nx) / 2.0, (y + ny) / 2.0, True))
    si = 0
    while si < len(pts) and not pts[si][2]:
        si += 1
    if si >= len(pts):
        return []
    pts = pts[si:] + pts[:si]
    out = [(pts[0][0], pts[0][1])]
    cx, cy = pts[0][0], pts[0][1]
    i = 1
    while i < len(pts):
        x, y, on = pts[i]
        if on:
            out.append((x, y))
            cx, cy = x, y
            i += 1
        else:
            nx, ny, _ = pts[(i + 1) % len(pts)]
            for t in range(1, 9):
                tt = t / 8.0
                u = 1.0 - tt
                out.append((u * u * cx + 2 * u * tt * x + tt * tt * nx,
                            u * u * cy + 2 * u * tt * y + tt * tt * ny))
            cx, cy = nx, ny
            i += 2
    return out


class TTFont:
    """Minimal TrueType reader: cmap fmt4, simple + composite glyf."""

    def __init__(self, path):
        d = open(path, 'rb').read()
        self.d = d
        ntab = struct.unpack('>H', d[4:6])[0]
        tables = {}
        for i in range(ntab):
            off = 12 + i * 16
            tag = d[off:off + 4].decode('latin1')
            toff, tlen = struct.unpack('>II', d[off + 8:off + 16])
            tables[tag] = (toff, tlen)
        self.tables = tables
        head = tables['head'][0]
        self.upm = struct.unpack('>H', d[head + 18:head + 20])[0]
        self.locfmt = struct.unpack('>h', d[head + 50:head + 52])[0]
        maxp = tables['maxp'][0]
        self.nglyphs = struct.unpack('>H', d[maxp + 4:maxp + 6])[0]
        hhea = tables['hhea'][0]
        self.asc = struct.unpack('>h', d[hhea + 4:hhea + 6])[0]
        self.desc = struct.unpack('>h', d[hhea + 6:hhea + 8])[0]
        self.nhm = struct.unpack('>H', d[hhea + 34:hhea + 36])[0]
        self.cmap = {}
        cmap = tables['cmap'][0]
        nsub = struct.unpack('>H', d[cmap + 2:cmap + 4])[0]
        sub = None
        for i in range(nsub):
            plat, enc, so = struct.unpack('>HHI', d[cmap + 4 + i * 8:cmap + 12 + i * 8])
            if (plat, enc) in ((3, 1), (0, 3), (0, 4), (3, 10)):
                sub = cmap + so
                break
        if sub is None:
            sub = cmap + struct.unpack('>I', d[cmap + 8:cmap + 12])[0]
        fmt = struct.unpack('>H', d[sub:sub + 2])[0]
        if fmt == 4:
            seg = struct.unpack('>H', d[sub + 6:sub + 8])[0] // 2
            end_off = sub + 14
            start_off = end_off + 2 * seg + 2
            delta_off = start_off + 2 * seg
            range_off = delta_off + 2 * seg
            for i in range(seg):
                end = struct.unpack('>H', d[end_off + 2 * i:end_off + 2 * i + 2])[0]
                start = struct.unpack('>H', d[start_off + 2 * i:start_off + 2 * i + 2])[0]
                delta = struct.unpack('>h', d[delta_off + 2 * i:delta_off + 2 * i + 2])[0]
                ro = struct.unpack('>H', d[range_off + 2 * i:range_off + 2 * i + 2])[0]
                if end == 0xFFFF and start == 0xFFFF:
                    continue
                for cp in range(start, end + 1):
                    if ro == 0:
                        gid = (cp + delta) % 65536
                    else:
                        addr = range_off + 2 * i + ro + 2 * (cp - start)
                        gid = struct.unpack('>H', d[addr:addr + 2])[0]
                        if gid:
                            gid = (gid + delta) % 65536
                    if gid:
                        self.cmap[cp] = gid
        hmtx = tables['hmtx'][0]
        self.adv = []
        for i in range(self.nglyphs):
            if i < self.nhm:
                a = struct.unpack('>H', d[hmtx + 4 * i:hmtx + 4 * i + 2])[0]
            else:
                a = self.adv[-1] if self.adv else 0
            self.adv.append(a)
        self._glyph_cache = {}
        self._bmp_cache = {}

    def _glyph_points(self, gid):
        if gid in self._glyph_cache:
            return self._glyph_cache[gid]
        d = self.d
        loca_off = self.tables['loca'][0]
        glyf_off = self.tables['glyf'][0]
        if self.locfmt == 0:
            g0 = struct.unpack('>H', d[loca_off + 2 * gid:loca_off + 2 * gid + 2])[0] * 2
            g1 = struct.unpack('>H', d[loca_off + 2 * gid + 2:loca_off + 2 * gid + 4])[0] * 2
        else:
            g0 = struct.unpack('>I', d[loca_off + 4 * gid:loca_off + 4 * gid + 4])[0]
            g1 = struct.unpack('>I', d[loca_off + 4 * gid + 4:loca_off + 4 * gid + 8])[0]
        if g0 == g1:
            self._glyph_cache[gid] = []
            return []
        o = glyf_off + g0
        ncont = struct.unpack('>h', d[o:o + 2])[0]
        if ncont < 0:
            contours = []
            p = o + 10
            while True:
                flags, cgid = struct.unpack('>HH', d[p:p + 4])
                p += 4
                if flags & 0x0001:
                    ax, ay = struct.unpack('>hh', d[p:p + 4])
                    p += 4
                else:
                    ax, ay = struct.unpack('>bb', d[p:p + 2])
                    p += 2
                sx = sy = 1.0
                x01 = y10 = 0.0
                if flags & 0x0008:
                    s = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    sx = sy = s
                elif flags & 0x0040:
                    sx = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    sy = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                elif flags & 0x0080:
                    sx = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    x01 = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    y10 = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                for cont in self._glyph_points(cgid):
                    nc = []
                    for (x, y, on) in cont:
                        nc.append((x * sx + y * x01 + ax,
                                   x * y10 + y * sy + ay, on))
                    contours.append(nc)
                if not (flags & 0x0020):
                    break
            self._glyph_cache[gid] = contours
            return contours
        ends = [struct.unpack('>H', d[o + 10 + 2 * i:o + 12 + 2 * i])[0]
                for i in range(ncont)]
        npts = ends[-1] + 1 if ends else 0
        ilen = struct.unpack('>H', d[o + 10 + 2 * ncont:o + 12 + 2 * ncont])[0]
        p = o + 12 + 2 * ncont + ilen
        flags = []
        while len(flags) < npts:
            f = d[p]
            p += 1
            flags.append(f)
            if f & 0x08:
                rep = d[p]
                p += 1
                flags.extend([f] * rep)
        xs = []
        x = 0
        for f in flags:
            if f & 0x02:
                dx = d[p]
                p += 1
                if not (f & 0x10):
                    dx = -dx
            elif f & 0x10:
                dx = 0
            else:
                dx = struct.unpack('>h', d[p:p + 2])[0]
                p += 2
            x += dx
            xs.append(x)
        ys = []
        y = 0
        for f in flags:
            if f & 0x04:
                dy = d[p]
                p += 1
                if not (f & 0x20):
                    dy = -dy
            elif f & 0x20:
                dy = 0
            else:
                dy = struct.unpack('>h', d[p:p + 2])[0]
                p += 2
            y += dy
            ys.append(y)
        contours = []
        start = 0
        for e in ends:
            contours.append([(xs[i], ys[i], bool(flags[i] & 0x01))
                             for i in range(start, e + 1)])
            start = e + 1
        self._glyph_cache[gid] = contours
        return contours

    def _raster(self, gid, px):
        """Return (w, h, xoff, yoff, alpha bytes) for glyph at pixel size px."""
        key = (gid, px)
        if key in self._bmp_cache:
            return self._bmp_cache[key]
        contours = self._glyph_points(gid)
        scale = px / self.upm
        polys = []
        for cont in contours:
            poly = _flatten_contour(cont)
            if len(poly) >= 3:
                polys.append([(x * scale, -y * scale) for (x, y) in poly])
        if not polys:
            self._bmp_cache[key] = (0, 0, 0, 0, b'')
            return (0, 0, 0, 0, b'')
        allx = [p[0] for poly in polys for p in poly]
        ally = [p[1] for poly in polys for p in poly]
        x0 = math.floor(min(allx))
        x1 = math.ceil(max(allx))
        y0 = math.floor(min(ally))
        y1 = math.ceil(max(ally))
        w = max(1, x1 - x0)
        h = max(1, y1 - y0)
        SS = 2
        sw = w * SS
        sh = h * SS
        cov = bytearray(sw * sh)
        # Even-odd fill over ALL contours at once: collect every edge first,
        # then pair crossings globally per scanline. Pairing per contour
        # filled glyph holes (O/D/P/B/R/A/a/b/d/e/g/o/p/q/0/4/6/8/9/%):
        # a hole contour's crossings were paired with each other instead
        # of with the outer contour's, so the hole got painted solid.
        edges = []
        for poly in polys:
            n = len(poly)
            for i in range(n):
                ax, ay = poly[i]
                bx, by = poly[(i + 1) % n]
                if ay != by:
                    edges.append((ax, ay, bx, by))
        for sy in range(sh):
            yc = y0 + (sy + 0.5) / SS
            xs = []
            for (ax, ay, bx, by) in edges:
                if (ay <= yc < by) or (by <= yc < ay):
                    t = (yc - ay) / (by - ay)
                    xs.append(ax + t * (bx - ax))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                sxa = max(0, int(math.ceil((xs[k] - x0) * SS)))
                sxb = min(sw, int(math.floor((xs[k + 1] - x0) * SS)))
                base = sy * sw
                for sx in range(sxa, sxb):
                    cov[base + sx] = 1
        out = bytearray(w * h)
        for yy in range(h):
            for xx in range(w):
                s = 0
                for dy in range(SS):
                    b = (yy * SS + dy) * sw + xx * SS
                    s += cov[b] + cov[b + 1]
                out[yy * w + xx] = (s * 255) // 4
        res = (w, h, x0, y0, bytes(out))
        self._bmp_cache[key] = res
        return res

    def advance(self, ch, px):
        gid = self.cmap.get(ord(ch), 0)
        return self.adv[gid] * px / self.upm if gid < len(self.adv) else 0

    def text_width(self, s, px):
        return sum(self.advance(ch, px) for ch in s)

    def draw(self, s, px, x, ybase, color):
        """Draw string s at pixel size px; (x, ybase) = left, baseline."""
        pen = x
        for ch in s:
            if ch == ' ':
                pen += self.advance(' ', px)
                continue
            gid = self.cmap.get(ord(ch), 0)
            if gid == 0:
                pen += self.advance(ch, px)
                continue
            w, h, x0, y0, data = self._raster(gid, px)
            dx = int(round(pen)) + x0
            dy = int(round(ybase)) + y0
            for yy in range(h):
                row = yy * w
                for xx in range(w):
                    a = data[row + xx]
                    if a:
                        px2, py2 = dx + xx, dy + yy
                        if 0 <= px2 < W and 0 <= py2 < H:
                            o = (py2 * W + px2) * 3
                            old = (buf[o], buf[o + 1], buf[o + 2])
                            nc = blend(old, color, a)
                            buf[o] = nc[0]
                            buf[o + 1] = nc[1]
                            buf[o + 2] = nc[2]
            pen += self.advance(ch, px)
        return pen


_HERE = os.path.dirname(os.path.abspath(__file__))
SERIF = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSerif-Regular.ttf'))
SERIFB = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSerif-Bold.ttf'))
SANS = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSans-Regular.ttf'))
SANSB = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSans-Bold.ttf'))


def tw(font, px, s):
    return font.text_width(s, px)


def txt(font, px, x, y, s, color=INK, align='l'):
    if align == 'c':
        x -= tw(font, px, s) / 2
    elif align == 'r':
        x -= tw(font, px, s)
    return font.draw(s, px, x, y, color)


def wrap(font, px, s, maxw):
    words = s.split(' ')
    lines = []
    cur = ''
    for wrd in words:
        trial = (cur + ' ' + wrd).strip()
        if tw(font, px, trial) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wrd
    if cur:
        lines.append(cur)
    return lines


def para(font, px, x, y, s, maxw, color=INK, leading=None):
    if leading is None:
        leading = int(px * 1.18)
    for ln in wrap(font, px, s, maxw):
        txt(font, px, x, y, ln, color)
        y += leading
    return y


# ---------------------------------------------------------------- scenes

# ---------------------------------------------------------------- scenes (6 Dec)

def _sky(x, y, w, h, c0, c1):
    vgrad(x, y, w, h, c0, c1)


def scene_tunnel(x, y, w, h):
    _sky(x, y, w, h, (12, 12, 18), (40, 26, 22))
    # tunnel mouth
    fill(x, y, w, h, (18, 18, 24))
    polyfill([(x + int(w * 0.10), y + h), (x + int(w * 0.18), y + int(h * 0.25)),
              (x + int(w * 0.82), y + int(h * 0.25)), (x + int(w * 0.90), y + h)], (58, 52, 46))
    # road markings leading into the tunnel
    for i in range(5):
        fill(x + int(w * (0.46 + (i % 2) * 0.02)), y + int(h * (0.82 + i * 0.035)),
             int(w * 0.03), int(h * 0.02), (210, 200, 170))
    # flames
    polyfill([(x + int(w * 0.38), y + h), (x + int(w * 0.46), y + int(h * 0.10)),
              (x + int(w * 0.54), y + h)], (232, 110, 20))
    polyfill([(x + int(w * 0.46), y + h), (x + int(w * 0.50), y + int(h * 0.35)),
              (x + int(w * 0.56), y + h)], (255, 190, 60))
    # second flame tongue, smaller, to the left
    polyfill([(x + int(w * 0.30), y + h), (x + int(w * 0.34), y + int(h * 0.45)),
              (x + int(w * 0.39), y + h)], (220, 90, 24))
    # bus behind the blaze
    fill(x + int(w * 0.62), y + int(h * 0.55), int(w * 0.24), int(h * 0.30), (198, 160, 40))
    for i in range(4):
        fill(x + int(w * (0.64 + i * 0.05)), y + int(h * 0.60), int(w * 0.03), int(h * 0.12), (20, 20, 26))
    # bus roof line and wheels
    hline(x + int(w * 0.62), y + int(h * 0.55), int(w * 0.24), (140, 110, 26), 2)
    circle(x + int(w * 0.67), y + int(h * 0.86), max(2, h // 16), (16, 16, 20))
    circle(x + int(w * 0.81), y + int(h * 0.86), max(2, h // 16), (16, 16, 20))
    # emergency beacon glow on the tunnel wall
    circle(x + int(w * 0.14), y + int(h * 0.30), max(3, h // 11), (255, 60, 40))
    circle(x + int(w * 0.14), y + int(h * 0.30), max(2, h // 18), (255, 180, 120))
    # smoke
    circle(x + int(w * 0.30), y + int(h * 0.30), max(3, h // 10), (120, 118, 112))
    circle(x + int(w * 0.70), y + int(h * 0.22), max(3, h // 12), (140, 138, 130))
    circle(x + int(w * 0.55), y + int(h * 0.14), max(3, h // 13), (100, 98, 94))
    # heat shimmer dots above the flames
    for i in range(4):
        circle(x + int(w * (0.44 + i * 0.03)), y + int(h * (0.08 + (i % 2) * 0.06)),
               1, (255, 200, 120))


def scene_rekodiq(x, y, w, h):
    _sky(x, y, w, h, (64, 48, 28), (150, 108, 58))
    fill(x, y + int(h * 0.62), w, int(h * 0.38), (120, 84, 44))
    # mine headframe
    line(x + int(w * 0.30), y + h, x + int(w * 0.36), y + int(h * 0.15), (30, 26, 20))
    line(x + int(w * 0.44), y + h, x + int(w * 0.36), y + int(h * 0.15), (30, 26, 20))
    line(x + int(w * 0.30), y + int(h * 0.72), x + int(w * 0.44), y + int(h * 0.72), (30, 26, 20))
    fill(x + int(w * 0.33), y + int(h * 0.10), int(w * 0.07), int(h * 0.10), (30, 26, 20))
    # blast starburst
    cx, cy = x + int(w * 0.68), y + int(h * 0.42)
    for (dx, dy) in ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)):
        line(cx, cy, cx + dx * int(w * 0.14), cy + dy * int(h * 0.45), (255, 200, 60))
    circle(cx, cy, max(3, h // 8), (232, 60, 30))
    circle(cx, cy, max(2, h // 16), (255, 220, 120))
    # smoke column
    circle(x + int(w * 0.68), y + int(h * 0.18), max(3, h // 10), (70, 64, 56))


def scene_f16(x, y, w, h):
    _sky(x, y, w, h, (18, 34, 64), (120, 160, 200))
    fill(x, y + int(h * 0.62), w, int(h * 0.38), (24, 68, 110))
    # sun glare
    circle(x + int(w * 0.82), y + int(h * 0.22), max(4, h // 12), (255, 230, 170))
    # thin clouds
    for (cfx, cfy, cfw) in ((0.08, 0.16, 0.20), (0.44, 0.10, 0.16), (0.66, 0.34, 0.18)):
        fill(x + int(w * cfx), y + int(h * cfy), int(w * cfw), max(2, h // 18), (200, 214, 228))
    # jet silhouette diving
    polyfill([(x + int(w * 0.30), y + int(h * 0.30)), (x + int(w * 0.52), y + int(h * 0.52)),
              (x + int(w * 0.40), y + int(h * 0.44))], (20, 22, 30))
    polyfill([(x + int(w * 0.40), y + int(h * 0.44)), (x + int(w * 0.52), y + int(h * 0.52)),
              (x + int(w * 0.58), y + int(h * 0.62))], (20, 22, 30))
    # ejection smoke trail
    for i in range(5):
        circle(x + int(w * (0.24 - i * 0.02)), y + int(h * (0.26 + i * 0.02)), max(2, h // 14 - i), (220, 222, 226))
    # parachute canopy above the pilot
    polyfill([(x + int(w * 0.18), y + int(h * 0.34)), (x + int(w * 0.24), y + int(h * 0.22)),
              (x + int(w * 0.30), y + int(h * 0.34))], (240, 120, 60))
    line(x + int(w * 0.24), y + int(h * 0.34), x + int(w * 0.24), y + int(h * 0.44), (240, 240, 240))
    # wave crests on the sea
    for i in range(4):
        wx = x + int(w * (0.06 + i * 0.22))
        line(wx, y + int(h * 0.72), wx + int(w * 0.08), y + int(h * 0.72), (160, 200, 230))
        line(wx + int(w * 0.04), y + int(h * 0.86), wx + int(w * 0.12), y + int(h * 0.86), (140, 185, 220))
    # drone boat on the water
    fill(x + int(w * 0.62), y + int(h * 0.72), int(w * 0.20), int(h * 0.14), (240, 242, 244))
    vline(x + int(w * 0.72), y + int(h * 0.55), int(h * 0.18), (240, 242, 244), 2)
    circle(x + int(w * 0.72), y + int(h * 0.52), 2, (232, 60, 30))
    line(x + int(w * 0.58), y + int(h * 0.80), x + int(w * 0.86), y + int(h * 0.80), (255, 255, 255))
    # rescue wake behind the boat
    for i in range(3):
        line(x + int(w * (0.50 - i * 0.04)), y + int(h * (0.78 + i * 0.03)),
             x + int(w * (0.58 - i * 0.04)), y + int(h * (0.78 + i * 0.03)), (220, 235, 245))


def scene_ukraine(x, y, w, h):
    _sky(x, y, w, h, (14, 18, 38), (60, 52, 70))
    # city skyline behind the dam
    for (fx, fw, fh) in ((0.04, 0.07, 0.30), (0.13, 0.05, 0.42), (0.20, 0.08, 0.26),
                         (0.84, 0.06, 0.36), (0.92, 0.05, 0.28)):
        fill(x + int(w * fx), y + int(h * (0.55 - fh)), int(w * fw), int(h * fh), (40, 42, 58))
    # lit windows in the skyline
    for (wx, wy) in ((0.06, 0.34), (0.15, 0.26), (0.22, 0.38), (0.86, 0.30), (0.93, 0.36)):
        fill(x + int(w * wx), y + int(h * wy), 2, 2, (255, 210, 120))
    # dam wall
    fill(x + int(w * 0.08), y + int(h * 0.55), int(w * 0.84), int(h * 0.30), (120, 122, 128))
    for i in range(5):
        fill(x + int(w * (0.14 + i * 0.15)), y + int(h * 0.62), int(w * 0.07), int(h * 0.23), (70, 72, 80))
    # water below
    fill(x, y + int(h * 0.85), w, int(h * 0.15), (40, 90, 130))
    for i in range(3):
        line(x + int(w * (0.10 + i * 0.30)), y + int(h * 0.92),
             x + int(w * (0.22 + i * 0.30)), y + int(h * 0.92), (140, 180, 210))
    # explosion over the dam
    cx, cy = x + int(w * 0.72), y + int(h * 0.38)
    for (dx, dy) in ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)):
        line(cx, cy, cx + dx * int(w * 0.12), cy + dy * int(h * 0.40), (255, 180, 60))
    circle(cx, cy, max(3, h // 8), (255, 120, 30))
    # secondary fire on the far bank
    circle(x + int(w * 0.16), y + int(h * 0.50), max(2, h // 12), (255, 140, 40))
    # missile trails
    line(x + int(w * 0.10), y + int(h * 0.10), x + int(w * 0.30), y + int(h * 0.35), (255, 220, 150))
    line(x + int(w * 0.22), y + int(h * 0.05), x + int(w * 0.42), y + int(h * 0.30), (255, 220, 150))
    # interceptor burst, upper right
    for (dx, dy) in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        line(x + int(w * 0.88), y + int(h * 0.16),
             x + int(w * 0.88) + dx * 6, y + int(h * 0.16) + dy * 4, (255, 255, 255))


def scene_gaza(x, y, w, h):
    _sky(x, y, w, h, (90, 100, 112), (150, 158, 164))
    fill(x, y + int(h * 0.68), w, int(h * 0.32), (70, 110, 140))
    # flooded tents
    for i, fx in enumerate((0.12, 0.38, 0.64, 0.86)):
        tx = x + int(w * fx)
        ty = y + int(h * 0.62)
        polyfill([(tx - int(w * 0.09), ty), (tx, ty - int(h * 0.42)),
                  (tx + int(w * 0.09), ty)], (232, 230, 222) if i % 2 == 0 else (200, 198, 188))
        line(tx, ty - int(h * 0.42), tx, ty, (120, 116, 108))
    # a leaning tent, half-collapsed in the water
    lx, ly = x + int(w * 0.50), y + int(h * 0.64)
    polyfill([(lx - int(w * 0.08), ly), (lx + int(w * 0.02), ly - int(h * 0.26)),
              (lx + int(w * 0.10), ly)], (180, 176, 166))
    # rain streaks
    for i in range(8):
        rx = x + int(w * (0.06 + i * 0.12))
        line(rx, y + int(h * 0.08), rx - 3, y + int(h * 0.30), (210, 220, 228))
    # second, fainter rain layer
    for i in range(6):
        rx = x + int(w * (0.12 + i * 0.15))
        line(rx, y + int(h * 0.34), rx - 2, y + int(h * 0.50), (190, 200, 210))
    # waterline
    line(x, y + int(h * 0.68), x + w, y + int(h * 0.68), (220, 230, 238))
    # ripples around the tents
    for (rx, ry) in ((0.12, 0.74), (0.38, 0.78), (0.64, 0.74), (0.86, 0.78)):
        line(x + int(w * rx) - 8, y + int(h * ry), x + int(w * rx) + 8, y + int(h * ry),
             (200, 220, 232))
    # distant ruined wall on the horizon
    fill(x + int(w * 0.70), y + int(h * 0.52), int(w * 0.22), int(h * 0.10), (110, 108, 100))


def scene_forthood(x, y, w, h):
    fill(x, y, w, h, (24, 34, 66))
    # stars
    for r in range(2):
        for c in range(6):
            sx = x + int(w * (0.08 + c * 0.06))
            sy = y + int(h * (0.22 + r * 0.28))
            circle(sx, sy, 2, (255, 255, 255))
    # stripes
    for i in range(3):
        fill(x + int(w * 0.45), y + int(h * (0.15 + i * 0.28)), int(w * 0.50), int(h * 0.14), (176, 30, 36))
    # 13 markers
    for i in range(13):
        mx = x + int(w * (0.50 + (i % 7) * 0.065))
        my = y + int(h * (0.62 + (i // 7) * 0.22))
        fill(mx, my, 4, 6, (232, 220, 180))


def scene_doha(x, y, w, h):
    _sky(x, y, w, h, (200, 160, 100), (240, 210, 160))
    fill(x, y + int(h * 0.70), w, int(h * 0.30), (150, 110, 60))
    # crescent moon (pale disc with sky-toned bite taken out)
    mx, my = x + int(w * 0.94), y + int(h * 0.12)
    mr = max(6, h // 7)
    circle(mx, my, mr, (255, 244, 210))
    circle(mx + mr // 2, my - mr // 4, mr - 1, (205, 166, 107))
    # stars
    for (sx, sy) in ((0.10, 0.10), (0.22, 0.06), (0.45, 0.08), (0.62, 0.12), (0.94, 0.08)):
        fill(x + int(w * sx), y + int(h * sy), 2, 2, (255, 244, 210))
    # Doha towers, varied heights
    towers = ((0.04, 0.08, 0.42), (0.13, 0.09, 0.58), (0.24, 0.08, 0.70),
              (0.34, 0.07, 0.48), (0.43, 0.11, 0.60), (0.56, 0.09, 0.62),
              (0.67, 0.08, 0.44), (0.77, 0.10, 0.55), (0.89, 0.07, 0.38))
    for (fx, fw, fh) in towers:
        fill(x + int(w * fx), y + int(h * (0.70 - fh)), int(w * fw), int(h * fh), (52, 44, 60))
    # lit windows on the towers
    for (fx, fw, fh) in towers:
        for wy in (0.18, 0.34, 0.50):
            if wy < fh:
                fill(x + int(w * (fx + fw * 0.25)), y + int(h * (0.70 - wy)),
                     max(2, int(w * 0.02)), max(2, int(h * 0.04)), (255, 220, 130))
                fill(x + int(w * (fx + fw * 0.60)), y + int(h * (0.70 - wy - 0.06)),
                     max(2, int(w * 0.02)), max(2, int(h * 0.04)), (255, 220, 130))
    # maroon band (Qatar)
    fill(x, y + int(h * 0.70), w, int(h * 0.08), (128, 30, 52))
    # dhow boat silhouette on the water
    bx, by = x + int(w * 0.60), y + int(h * 0.84)
    line(bx + int(w * 0.06), by - int(h * 0.10), bx + int(w * 0.06), by, (30, 24, 34))
    polyfill([(bx + int(w * 0.06), by - int(h * 0.10)), (bx + int(w * 0.14), by - int(h * 0.02)),
              (bx + int(w * 0.06), by - int(h * 0.02))], (40, 32, 44))
    polyfill([(bx, by), (bx + int(w * 0.16), by), (bx + int(w * 0.13), by + int(h * 0.05)),
              (bx + int(w * 0.03), by + int(h * 0.05))], (30, 24, 34))
    hline(bx - int(w * 0.02), by + int(h * 0.07), int(w * 0.20), (240, 210, 160), 1)


def scene_farasan(x, y, w, h):
    _sky(x, y, w, h, (20, 50, 80), (90, 130, 170))
    fill(x, y + int(h * 0.60), w, int(h * 0.40), (26, 80, 120))
    # waves on the water
    for (wx, wy, wl) in ((0.05, 0.72, 0.12), (0.30, 0.80, 0.16), (0.55, 0.74, 0.12),
                         (0.75, 0.86, 0.14), (0.15, 0.90, 0.12), (0.45, 0.92, 0.16)):
        hline(x + int(w * wx), y + int(h * wy), int(w * wl), (120, 180, 210), 1)
        hline(x + int(w * (wx + 0.03)), y + int(h * (wy + 0.03)), int(w * (wl * 0.6)),
              (90, 150, 190), 1)
    # floating pier
    fill(x + int(w * 0.10), y + int(h * 0.58), int(w * 0.55), int(h * 0.12), (90, 88, 80))
    for i in range(4):
        vline(x + int(w * (0.16 + i * 0.12)), y + int(h * 0.70), int(h * 0.14), (70, 68, 60), 2)
    # Saudi-flag-colored marker on the pier (green flag on a pole)
    px = x + int(w * 0.60)
    vline(px, y + int(h * 0.40), int(h * 0.18), (220, 220, 210), 2)
    fill(px + 2, y + int(h * 0.40), int(w * 0.09), int(h * 0.09), (0, 110, 60))
    hline(px + 4, y + int(h * 0.44), int(w * 0.06), (255, 255, 255), 1)
    # missile arc + impact (denser trail)
    for i in range(11):
        circle(x + int(w * (0.74 + i * 0.016)), y + int(h * (0.58 - i * 0.045)), 2, (255, 220, 150))
    for i in range(5):
        circle(x + int(w * (0.70 + i * 0.012)), y + int(h * (0.62 - i * 0.03)), 1, (255, 180, 100))
    cx, cy = x + int(w * 0.38), y + int(h * 0.50)
    for (dx, dy) in ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)):
        line(cx, cy, cx + dx * int(w * 0.10), cy + dy * int(h * 0.35), (255, 170, 60))
    circle(cx, cy, max(3, h // 8), (255, 110, 30))
    # islands: main + second smaller one
    fill(x + int(w * 0.78), y + int(h * 0.66), int(w * 0.18), int(h * 0.10), (120, 110, 84))
    fill(x + int(w * 0.02), y + int(h * 0.70), int(w * 0.12), int(h * 0.07), (110, 102, 78))
    fill(x + int(w * 0.05), y + int(h * 0.66), int(w * 0.05), int(h * 0.04), (90, 84, 64))


def scene_nasdaq(x, y, w, h):
    fill(x, y, w, h, (248, 246, 240))
    # grid with tick marks
    for i in range(1, 4):
        gy = y + int(h * i / 4)
        hline(x + int(w * 0.06), gy, int(w * 0.88), (220, 218, 210), 1)
        for tx in (0.06, 0.28, 0.50, 0.72, 0.94):
            vline(x + int(w * tx), gy - 2, 5, (200, 198, 190), 1)
    # S&P 500 second line (fainter, shallower fall)
    sp = [(0.08, 0.30), (0.25, 0.34), (0.42, 0.44), (0.58, 0.42), (0.74, 0.58), (0.92, 0.68)]
    for (fx0, fy0), (fx1, fy1) in zip(sp, sp[1:]):
        line(x + int(w * fx0), y + int(h * fy0), x + int(w * fx1), y + int(h * fy1), (110, 130, 120))
    # falling line (Nasdaq)
    pts = [(0.08, 0.25), (0.25, 0.30), (0.42, 0.48), (0.58, 0.42), (0.74, 0.68), (0.92, 0.82)]
    for (fx0, fy0), (fx1, fy1) in zip(pts, pts[1:]):
        line(x + int(w * fx0), y + int(h * fy0), x + int(w * fx1), y + int(h * fy1), (176, 30, 36))
    # arrow head
    polyfill([(x + int(w * 0.92), y + int(h * 0.82)), (x + int(w * 0.84), y + int(h * 0.76)),
              (x + int(w * 0.88), y + int(h * 0.90))], (176, 30, 36))
    txt(SANSB, 12, x + int(w * 0.08), y + int(h * 0.22), "-2.37%", (176, 30, 36))
    # axis labels
    txt(SANSB, 10, x + int(w * 0.08), y + int(h * 0.90), "NOV", (120, 118, 110))
    txt(SANSB, 10, x + int(w * 0.74), y + int(h * 0.90), "DEC", (120, 118, 110))


def scene_nvidia(x, y, w, h):
    fill(x, y, w, h, (16, 40, 26))
    # chip
    fill(x + int(w * 0.30), y + int(h * 0.18), int(w * 0.40), int(h * 0.64), (38, 120, 70))
    fill(x + int(w * 0.38), y + int(h * 0.34), int(w * 0.24), int(h * 0.32), (22, 80, 46))
    for i in range(4):
        hline(x + int(w * 0.22), y + int(h * (0.30 + i * 0.14)), int(w * 0.08), (120, 200, 140), 2)
        hline(x + int(w * 0.70), y + int(h * (0.30 + i * 0.14)), int(w * 0.08), (120, 200, 140), 2)
    # red down arrow
    line(x + int(w * 0.86), y + int(h * 0.20), x + int(w * 0.86), y + int(h * 0.70), (232, 60, 40))
    polyfill([(x + int(w * 0.86), y + int(h * 0.78)), (x + int(w * 0.80), y + int(h * 0.64)),
              (x + int(w * 0.92), y + int(h * 0.64))], (232, 60, 40))
    txt(SANSB, 11, x + int(w * 0.06), y + int(h * 0.24), "-7.8%", (255, 255, 255))


def scene_chess(x, y, w, h):
    fill(x, y, w, h, (238, 230, 210))
    # full 8x8 board, small but legible
    bs = int(h * 0.78)
    bx, by = x + int(w * 0.06), y + int(h * 0.11)
    cell = bs // 8
    for r in range(8):
        for c in range(8):
            if (r + c) % 2 == 1:
                fill(bx + c * cell, by + r * cell, cell + 1, cell + 1, (60, 48, 36))
    # board frame
    rect(bx - 1, by - 1, bs + 2, bs + 2, (40, 32, 22), 1)
    # pieces: white king and black queen on their squares
    circle(bx + 3 * cell + cell // 2, by + 7 * cell + cell // 2, max(2, cell // 2), (245, 245, 240))
    circle(bx + 4 * cell + cell // 2, by + 0 * cell + cell // 2, max(2, cell // 2), (30, 30, 34))
    # a white pawn mid-board, a black knight beside it
    circle(bx + 4 * cell + cell // 2, by + 4 * cell + cell // 2, max(2, cell // 3), (245, 245, 240))
    fill(bx + 5 * cell + 1, by + 3 * cell + 1, cell - 2, cell - 2, (30, 30, 34))
    # last-move highlight on two squares
    rect(bx + 4 * cell, by + 4 * cell, cell, cell, (200, 170, 60), 1)
    rect(bx + 4 * cell, by + 5 * cell, cell, cell, (200, 170, 60), 1)
    txt(SERIFB, 13, x + int(w * 0.62), y + int(h * 0.55), "5.5-3.5", INK)


def scene_football(x, y, w, h):
    fill(x, y, w, h, (38, 120, 70))
    for i in range(4):
        fill(x + int(w * i / 4), y, int(w * 0.12), h, (46, 132, 78))
    hline(x, y + h // 2, w, (255, 255, 255), 1)
    circle(x + w // 2, y + h // 2, max(4, h // 6), (255, 255, 255), filled=False)
    circle(x + int(w * 0.78), y + int(h * 0.30), max(3, h // 10), (255, 255, 255))
    txt(SANSB, 12, x + int(w * 0.06), y + int(h * 0.30), "3-0", (255, 255, 255))


def scene_swim(x, y, w, h):
    _sky(x, y, w, h, (30, 110, 180), (90, 170, 220))
    # lane ropes (5 lanes)
    for i in range(5):
        ly = y + int(h * (0.24 + i * 0.15))
        for lx in range(0, w, 14):
            fill(x + lx, ly, 7, 2, (255, 220, 60) if i == 2 else (255, 255, 255))
    # scoreboard wall with the record time (drawn after ropes so it covers them)
    fill(x + int(w * 0.68), y + int(h * 0.02), int(w * 0.30), int(h * 0.30), (20, 40, 70))
    rect(x + int(w * 0.68), y + int(h * 0.02), int(w * 0.30), int(h * 0.30), (255, 255, 255), 1)
    txt(SANSB, 10, x + int(w * 0.71), y + int(h * 0.07), "3:52.23", (255, 220, 60))
    # swimmer 1: cap + arm
    circle(x + int(w * 0.30), y + int(h * 0.42), max(3, h // 9), (240, 200, 160))
    line(x + int(w * 0.30), y + int(h * 0.42), x + int(w * 0.55), y + int(h * 0.55), (240, 200, 160))
    line(x + int(w * 0.55), y + int(h * 0.55), x + int(w * 0.78), y + int(h * 0.48), (240, 200, 160))
    # swimmer 2 (lower lane, dark cap)
    circle(x + int(w * 0.24), y + int(h * 0.68), max(3, h // 10), (40, 60, 90))
    line(x + int(w * 0.24), y + int(h * 0.68), x + int(w * 0.48), y + int(h * 0.80), (40, 60, 90))
    line(x + int(w * 0.48), y + int(h * 0.80), x + int(w * 0.72), y + int(h * 0.72), (40, 60, 90))
    # splash droplets around both swimmers
    for (dx, dy, r) in ((0.34, 0.36, 2), (0.52, 0.50, 1), (0.60, 0.60, 2), (0.74, 0.44, 1),
                        (0.28, 0.62, 2), (0.46, 0.76, 1), (0.68, 0.68, 2), (0.20, 0.72, 1)):
        circle(x + int(w * dx), y + int(h * dy), r, (255, 255, 255))
    txt(SANSB, 11, x + int(w * 0.62), y + int(h * 0.28), "WR", (255, 255, 255))

MAP_LAND = [
    [(0.03, 0.20), (0.08, 0.08), (0.16, 0.06), (0.24, 0.10), (0.27, 0.20),
     (0.21, 0.27), (0.17, 0.38), (0.12, 0.36), (0.06, 0.28)],          # N America
    [(0.20, 0.43), (0.27, 0.40), (0.30, 0.50), (0.26, 0.63), (0.22, 0.55)],  # S America
    [(0.45, 0.13), (0.51, 0.09), (0.56, 0.15), (0.53, 0.22), (0.47, 0.20)],  # Europe
    [(0.46, 0.30), (0.54, 0.28), (0.58, 0.37), (0.55, 0.48), (0.50, 0.50),
     (0.47, 0.40)],                                                       # Africa
    [(0.56, 0.07), (0.72, 0.05), (0.86, 0.09), (0.93, 0.17), (0.87, 0.26),
     (0.77, 0.30), (0.66, 0.26), (0.58, 0.19)],                          # Asia
    [(0.80, 0.47), (0.88, 0.45), (0.92, 0.51), (0.87, 0.56), (0.80, 0.54)],  # Australia
]


def draw_map(x, y, w, h, pins):
    fill(x, y, w, h, NAVY)
    for cont in MAP_LAND:
        pts = [(x + int(fx * w), y + int(fy * h)) for (fx, fy) in cont]
        polyfill(pts, LAND)
    # SE Asia dots
    for (fx, fy) in ((0.76, 0.36), (0.79, 0.39), (0.82, 0.34)):
        circle(x + int(fx * w), y + int(fy * h), 3, LAND)
    # graticule
    for i in range(1, 4):
        vline(x + int(w * i / 4), y, h, (52, 62, 86), 1)
    for i in range(1, 3):
        hline(x, y + int(h * i / 3), w, (52, 62, 86), 1)
    for (fx, fy, num) in pins:
        px = x + int(fx * w)
        py = y + int(fy * h)
        circle(px, py, 8, RED)
        circle(px, py, 8, (245, 245, 240), filled=False)
        txt(SANSB, 8, px, py + 3, str(num), (245, 245, 240), 'c')

def draw_map(x, y, w, h, pins):
    fill(x, y, w, h, NAVY)
    for cont in MAP_LAND:
        pts = [(x + int(fx * w), y + int(fy * h)) for (fx, fy) in cont]
        polyfill(pts, LAND)
    # SE Asia dots
    for (fx, fy) in ((0.76, 0.36), (0.79, 0.39), (0.82, 0.34)):
        circle(x + int(fx * w), y + int(fy * h), 3, LAND)
    # graticule
    for i in range(1, 4):
        vline(x + int(w * i / 4), y, h, (52, 62, 86), 1)
    for i in range(1, 3):
        hline(x, y + int(h * i / 3), w, (52, 62, 86), 1)
    for (fx, fy, num) in pins:
        px = x + int(fx * w)
        py = y + int(fy * h)
        circle(px, py, 8, RED)
        circle(px, py, 8, (245, 245, 240), filled=False)
        txt(SANSB, 8, px, py + 3, str(num), (245, 245, 240), 'c')

# ================= CHUNK 3: STORY DATA =================
# Every number verified to a source (see SOURCES.md). Status:
# OFFICIAL = primary source (KRX, BLS, FIDE, Premier League)
# CONFIRMED = Reuters / AP / Yonhap
# REPORTED = single wire / named outlet, not independently confirmed
# CLAIM = asserted by one party, explicitly unverified

HEROES = [
 dict(n=1, place="FUJIAN", region="CHINA", field="DISASTER", badge="26 DEAD",
      status="CONFIRMED", src="CCTV \u00b7 Xinhua \u00b7 AFP",
      title="Tunnel fire kills 26 in China",
      body="A truck's tyres catch fire in the 2.4 km Jikeng Tunnel late Friday; smoke traps a bus of ~40 behind it. 22 dead at the scene, 4 in hospital.",
      why="WHY IT MATTERS: The deadliest road tunnel fire anywhere in years.",
      scene=scene_tunnel),
 dict(n=2, place="REKO DIQ", region="PAKISTAN", field="CONFLICT", badge="8 HOSTAGES",
      status="CONFIRMED", src="Reuters \u00b7 AP \u00b7 CNN",
      title="Mine raid kills 8 hostages",
      body="Baloch separatists ram an explosives truck into Barrick's copper-gold camp, seize ~30 hostages and execute 8: 1 Australian, 2 South Africans, 5 Pakistanis.",
      why="WHY IT MATTERS: One of the world's biggest undeveloped copper mines, shut.",
      scene=scene_rekodiq),
 dict(n=3, place="STRAIT OF HORMUZ", region="MIDDLE EAST", field="WAR", badge="PILOT SAFE",
      status="CONFIRMED", src="CENTCOM \u00b7 CNN \u00b7 WSJ",
      title="F-16 down, drone boat saves pilot",
      body="A US F-16 goes down Friday near the strait; the pilot ejects off Oman and climbs aboard a Saronic Corsair drone boat. Cause still under investigation.",
      why="WHY IT MATTERS: The US is probing friendly fire; Iran claims a missile hit.",
      scene=scene_f16),
 dict(n=4, place="KYIV", region="RUSSIA-UKRAINE", field="WAR", badge="12 DEAD",
      status="CONFIRMED", src="Reuters \u00b7 Zelenskyy",
      title="Strikes kill 12, dam targeted",
      body="Russia fires 25 cruise missiles and 123 drones overnight; ballistic missiles hit Kyiv and the Kaniv hydro dam, closing its road across the Dnipro.",
      why="WHY IT MATTERS: Winter's campaign turns to the dams that light Ukraine.",
      scene=scene_ukraine),
 dict(n=5, place="GAZA", region="MIDDLE EAST", field="CLIMATE", badge="103,630 TENTS",
      status="CONFIRMED", src="Gaza Govt \u00b7 UN",
      title="Storms drown Gaza's tents",
      body="Three weather waves since 7 Nov flood 103,630 tents; 36,816 families, 220,000+ people hit. A boy of five drowned; a baby died of cold.",
      why="WHY IT MATTERS: The fourth winter in tents, sewage in the water.",
      scene=scene_gaza),
 dict(n=6, place="FORT HOOD", region="N. AMERICA", field="JUSTICE", badge="1ST SINCE 1945",
      status="CONFIRMED", src="US Army \u00b7 AP",
      title="Firing squad executes Hasan",
      body="Nidal Hasan, 56, is shot by a 14-soldier squad at Fort Hood \u2014 the first US military firing-squad execution since WWII. He killed 13 in 2009.",
      why="WHY IT MATTERS: 81 years without a military execution, ended in a minute.",
      scene=scene_forthood),
 dict(n=7, place="DOHA", region="MIDDLE EAST", field="DIPLOMACY", badge="STALEMATE",
      status="CONFIRMED", src="AP \u00b7 Al Jazeera",
      title="US-Iran talks stuck in Doha",
      body="Qatar's PM says mediation faces 'a lot of challenges' and 'sometimes we get into a stalemate'; Iran's FM warns things 'can go out of control'.",
      why="WHY IT MATTERS: The war is nine months old and the off-ramp is jammed.",
      scene=scene_doha),
 dict(n=8, place="RED SEA", region="MIDDLE EAST", field="WAR", badge="0 HURT",
      status="CONFIRMED", src="Reuters \u00b7 Saudi Command",
      title="Houthi missile hits Red Sea pier",
      body="A ballistic missile strikes a floating pier at Farasan Islands port off Jizan; limited damage, no casualties. A second shot at Riyadh is intercepted.",
      why="WHY IT MATTERS: The war at sea reaches Saudi Arabia's Red Sea coast.",
      scene=scene_farasan),
 dict(n=9, place="NEW YORK", region="N. AMERICA", field="MARKETS", badge="\u22122.37%",
      status="CONFIRMED", src="AP \u00b7 CNBC",
      title="AI rout sinks Wall Street",
      body="Nasdaq falls 2.37% and the S&P 500 1.47% on Friday as the OpenAI and Nvidia news hits AI shares; the VIX jumps 17% and the 10-year nears 5%.",
      why="WHY IT MATTERS: The AI trade's wildest day ends the week in the red.",
      scene=scene_nasdaq),
 dict(n=10, place="SANTA CLARA", region="N. AMERICA", field="TECH", badge="\u22127.8%",
      status="REPORTED", src="CNBC \u00b7 Dow Jones",
      title="Nvidia delays its 10-Q",
      body="Nvidia postpones its quarterly filing \u2014 a first since 2006 \u2014 citing a material weakness in internal controls; shares fall 7.8% on Friday.",
      why="WHY IT MATTERS: The chip king's books, questioned in public.",
      scene=scene_nvidia),
 dict(n=11, place="GENEVA", region="EUROPE", field="SPORT", badge="5.5\u20133.5",
      status="OFFICIAL", src="FIDE \u00b7 Chess.com",
      title="Sindarov still leads Gukesh",
      body="Game 9 ends in a 41-move draw in Geneva; the challenger leads the world title match 5.5\u20133.5 with five games left. Game 10 is today.",
      why="WHY IT MATTERS: The champion missed a win in time trouble.",
      scene=scene_chess),
 dict(n=12, place="LONDON", region="EUROPE", field="SPORT", badge="3\u20130",
      status="CONFIRMED", src="Sportradar \u00b7 Premier League",
      title="Chelsea rout Liverpool 3-0",
      body="Caicedo, Emegha and Estevao score as Chelsea end Liverpool's week 3-0 at Stamford Bridge; Villa fight back from 0-3 to draw 3-3 with Palace.",
      why="WHY IT MATTERS: The champions-elect, humbled on a Saturday.",
      scene=scene_football),
 dict(n=13, place="BEIJING", region="EUROPE", field="SPORT", badge="3:52.23",
      status="CONFIRMED", src="Reuters",
      title="Marchand smashes swim record",
      body="L\u00e9on Marchand cuts 2.10s off the men's 400m medley world record in Beijing \u2014 3:52.23, his fourth world record of the week.",
      why="WHY IT MATTERS: The fastest medley ever swum, by two seconds.",
      scene=scene_swim),
]

# Small stories: (n, place, region, field, badge, headline, source, status)
SMALL = [
 (14, "TOKYO", "E. ASIA", "MARKETS", "\u22122.70%", "Nikkei falls below 60,000 in AI rout", "Yahoo Finance", "CONFIRMED"),
 (15, "WASHINGTON", "N. AMERICA", "ECONOMY", "\u22126,000", "US payrolls fall in Nov; jobless 4.0%", "BLS", "OFFICIAL"),
 (16, "SAN FRANCISCO", "N. AMERICA", "TECH", "~$50BN", "OpenAI revenue ~20% below Q4 target", "WSJ", "REPORTED"),
 (17, "GLOBAL", "GLOBAL", "MARKETS", "\u221227%", "Bitcoin crashes to ~$45,000 in a week", "CoinMarketCap", "REPORTED"),
 (18, "ABU DHABI", "MIDDLE EAST", "SPORT", "1:23.956", "Hadjar takes maiden F1 pole in finale", "Reuters", "CONFIRMED"),
 (19, "ADELAIDE", "OCEANIA", "SPORT", "213\u20138", "Ashes: England trail by 158 at Adelaide", "BBC Sport", "CONFIRMED"),
 (20, "FRANKFURT", "EUROPE", "ECONOMY", "WEF", "Lagarde to chair World Economic Forum", "Politico", "CONFIRMED"),
 (21, "GREENBELT", "N. AMERICA", "JUSTICE", "6 MO", "Bolton gets 6 months in secrets case", "WSJ", "CONFIRMED"),
 (22, "WASHINGTON", "N. AMERICA", "POLITICS", "JAN 1", "Waltz named press secretary, starts Jan 1", "AP", "CONFIRMED"),
 (23, "KINSHASA", "SUB-SAHARAN", "HEALTH", "12,484", "Ebola cases pass 12,400 in DR Congo", "DRC Ministry", "CONFIRMED"),
 (24, "KHARTOUM", "SUB-SAHARAN", "CONFLICT", "QUAD", "UAE quits Sudan mediation Quad", "Argus", "CONFIRMED"),
 (25, "HAVANA", "LATIN AMERICA", "POLITICS", "LEAFLETS", "Leaflet plane flies over Havana from Florida", "AP", "CONFIRMED"),
 (26, "CALIFORNIA", "N. AMERICA", "WEATHER", "4+ DEAD", "Storm kills 4+; 263mm rain in Thousand Oaks", "NWS", "REPORTED"),
 (27, "BANJUL", "SUB-SAHARAN", "POLITICS", "VOTES", "Gambia votes in presidential election", "Reuters", "REPORTED"),
 (28, "QUITO", "LATIN AMERICA", "WEATHER", "34 DEAD", "Ecuador floods kill 34 since August", "SNGR", "CONFIRMED"),
 (29, "VANDENBERG", "N. AMERICA", "SPACE", "NROL-132", "SpaceX launches NRO batch, 133rd of year", "SpaceX", "CONFIRMED"),
 (30, "GLOBAL", "GLOBAL", "SCIENCE", "343", "Pain study finds 343 risk loci in 1.2m people", "Nature Neurosci.", "CONFIRMED"),
 (31, "DENVER", "N. AMERICA", "HEALTH", "62%", "HPV shots at 9\u201310 finish 62% by age 13", "JAMA", "CONFIRMED"),
 (32, "LOS ANGELES", "N. AMERICA", "CULTURE", "~$22M", "Hunger Games tops box office 3rd week", "Variety", "CONFIRMED"),
 (33, "CHICAGO", "N. AMERICA", "CULTURE", "48", "Chicago Med star Marlyne Barrett dies at 48", "People", "CONFIRMED"),
 (34, "BEIJING", "E. ASIA", "DIPLOMACY", "44 YRS", "Kim\u2013Xi summit: first state visit in 44 years", "PRC MFA", "CONFIRMED"),
 (35, "FUJAIRAH", "MIDDLE EAST", "ENERGY", "3 HITS", "Tankers hit off UAE; crews safe, no blame yet", "UKMTO", "CONFIRMED"),
]

# Stat strip: (big number, superscript story n, label)
STRIP = [
 ("26", "1", "FUJIAN DEAD"),
 ("8", "2", "REKO DIQ HOSTAGES"),
 ("103,630", "5", "GAZA TENTS"),
 ("\u22122.37%", "9", "NASDAQ"),
 ("5.5\u20133.5", "11", "CHESS LEAD"),
 ("3:52.23", "13", "SWIM WR"),
]
# UTC timeline: (time, text)
TIMELINE = [
 ("06:30", "KOSPI closes 5,241.55, \u22125.01% (4 Dec)"),
 ("13:30", "US jobs: \u22126,000, jobless 4.0% (4 Dec)"),
 ("15:50", "Fujian tunnel fire (4 Dec)"),
 ("09:59", "Reuters: 12 killed in Ukraine (5 Dec)"),
 ("21:00", "SpaceX NROL-132 launch"),
]

# ================= CHUNK 4: LAYOUT (real API) =================
M = 14
WHITE = (255, 255, 255)
LTXT = (200, 205, 225)
SALMON = (255, 120, 90)

# Map pins as fractions of the stylised map in draw_map()
PINS = [(0.88, 0.24, 1), (0.76, 0.30, 2), (0.66, 0.24, 3), (0.54, 0.10, 4),
        (0.60, 0.32, 5), (0.14, 0.30, 6), (0.70, 0.34, 7), (0.56, 0.44, 8),
        (0.22, 0.24, 9), (0.50, 0.18, 11), (0.45, 0.10, 12), (0.84, 0.16, 13),
        (0.08, 0.34, 26)]


def trunc_ell(font, px, s, maxw):
    """Return s if it fits maxw, else s cut + '\u2026' so the RESULT fits maxw."""
    if tw(font, px, s) <= maxw:
        return s
    ell = tw(font, px, '\u2026')
    while s and tw(font, px, s) + ell > maxw:
        s = s[:-1]
    return s + '\u2026'


def _trunc(font, px, s, maxw):
    while tw(font, px, s) > maxw and len(s) > 4:
        s = s[:-1]
    return s


def hero_card(x, y, w, h, hd, big=False):
    x, y, w, h = int(x), int(y), int(w), int(h)
    fill(x, y, w, h, PAPER)
    rect(x, y, w, h, RULE, 1)
    if big:
        sh, kb, tb, b1, b2, wb = 34, 45, 63, 77, 89, 101
        tsz = 15
    else:
        sh, kb, tb, b1, b2, wb = 30, 41, 56, 70, 82, 93
        tsz = 12
    hd['scene'](x + 1, y + 1, w - 2, sh)
    kick = f"{hd['n']} \u00b7 {hd['place']} \u00b7 {hd['region']} \u00b7 {hd['field']}"
    txt(SANSB, 10, x + 6, y + kb, kick, RED)
    bw = tw(SANSB, 9, hd['badge']) + 10
    stw = tw(SANSB, 10, hd['status'])
    if tw(SANSB, 10, kick) + 6 + stw + bw + 16 <= w - 12:
        stcol = DARKRED if hd['status'] == 'CLAIM' else NAVY
        txt(SANSB, 10, x + 6 + tw(SANSB, 10, kick) + 6, y + kb, hd['status'], stcol)
    fill(x + w - bw - 5, y + kb - 8, bw, 10, RED)
    txt(SANSB, 9, x + w - bw - 5 + bw / 2, y + kb, hd['badge'], WHITE, 'c')
    title = trunc_ell(SERIFB, tsz, hd['title'], w - 12)
    txt(SERIFB, tsz, x + 6, y + tb, title, INK)
    bsz = 10
    lines = wrap(SANS, bsz, hd['body'], w - 12)[:2]
    for i, ln in enumerate(lines):
        txt(SANS, bsz, x + 6, y + (b1 if i == 0 else b2), ln, INK)
    why = trunc_ell(SANS, 10, hd['why'], w - 12)
    txt(SANS, 10, x + 6, y + wb, why, NAVY)
    txt(SANS, 10, x + w - 6, y + h - 6, hd['src'], SOFT, 'r')


def write_png(path):
    raw = bytearray()
    for yy in range(H):
        raw.append(0)
        raw += buf[yy * W * 3:(yy + 1) * W * 3]

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    ihdr = struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', ihdr)
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)


def main():
    fill(0, 0, W, H, CREAM)
    n_stories = len(HEROES) + len(SMALL)
    regions = sorted({h['region'] for h in HEROES} | {s[2] for s in SMALL})
    fields = sorted({h['field'] for h in HEROES} | {s[3] for s in SMALL})
    # ---- masthead ----
    txt(SANSB, 10, M, 26, "SUNDAY", INK)
    txt(SANSB, 10, W - M, 26, "PRICE $2", INK, 'r')
    txt(SERIFB, 58, W / 2, 66, "THE WORLD", INK, 'c')
    hline(M, 80, W - 2 * M, DARKRED, 2)
    spec = (f"{n_stories} STORIES \u00b7 {len(regions)} REGIONS \u00b7 {len(fields)} FIELDS "
            f"\u00b7 ALL DATED 4\u20136 DEC 2026")
    txt(SANSB, 11, W / 2, 94, spec, DARKRED, 'c')
    meta = ("SUNDAY, 6 DECEMBER 2026 \u00b7 EDITION No. 340 \u00b7 FUJIAN \u00b7 REKO DIQ "
            "\u00b7 HORMUZ \u00b7 KYIV")
    txt(SANS, 10, W / 2, 108, meta, SOFT, 'c')
    # ---- stat strip ----
    sy, sh2 = 118, 40
    fill(M, sy, W - 2 * M, sh2, NAVY)
    cw = (W - 2 * M) / len(STRIP)
    for i, (num, sup, lab) in enumerate(STRIP):
        cx = M + i * cw
        txt(SERIFB, 20, cx + 8, sy + 26, num, WHITE)
        txt(SANSB, 9, cx + 8 + tw(SERIFB, 20, num) + 1, sy + 18, sup, SALMON)
        txt(SANSB, 10, cx + 8, sy + 37, lab, LTXT)
        if i:
            vline(cx, sy + 5, sh2 - 10, (90, 100, 140), 1)
    # ---- UTC timeline ----
    ty = 170
    txt(SANSB, 10, M, ty, "UTC", RED)
    tx = M + 26
    for t, s in TIMELINE:
        txt(SANSB, 10, tx, ty, t, INK)
        tx += tw(SANSB, 10, t) + 4
        txt(SANS, 10, tx, ty, s, SOFT)
        tx += tw(SANS, 10, s) + 14
        if tx > W - M - 60:
            break
    # ---- heroes ----
    hy = 178
    hero_card(M, hy, 490, 118, HEROES[0], big=True)
    hero_card(M + 506, hy, 490, 118, HEROES[1], big=True)
    hy += 122
    hero_card(M, hy, 490, 118, HEROES[2], big=True)
    hero_card(M + 506, hy, 490, 118, HEROES[3], big=True)
    hy += 122
    colw = 320
    gap = (W - 2 * M - 3 * colw) / 2
    for row in range(3):
        for col in range(3):
            hd = HEROES[4 + row * 3 + col]
            hero_card(M + col * (colw + gap), hy, colw, 110, hd)
        hy += 114
    # ---- map + checks ----
    my = hy + 4
    draw_map(M, my, 620, 82, PINS)
    txt(SANSB, 9, M + 4, my + 79, "THE WORLD \u00b7 PINS MATCH STORY NUMBERS", LTXT)
    bx = M + 636
    bw = W - M - bx
    fill(bx, my, bw, 40, PAPER)
    rect(bx, my, bw, 40, RULE, 1)
    txt(SANSB, 10, bx + 6, my + 13, "DATE CHECK", DARKRED)
    para(SANS, 9, bx + 6, my + 25,
         "Every story dated 4\u20136 Dec 2026. NOT YET: F1 race, Sunday football. "
         "EXCLUDED: Spain vote, Prabowo $200bn claim.",
         bw - 12, INK, leading=11)
    fill(bx, my + 42, bw, 40, PAPER)
    rect(bx, my + 42, bw, 40, RULE, 1)
    txt(SANSB, 10, bx + 6, my + 55, "HOW SURE", DARKRED)
    para(SANS, 9, bx + 6, my + 66,
         "OFFICIAL: KRX \u00b7 BLS \u00b7 FIDE. CONFIRMED: Reuters \u00b7 AP \u00b7 "
         "Yonhap. REPORTED: single wire. CLAIM: one party, unverified.",
         bw - 12, INK, leading=11)
    # ---- ALSO ON list ----
    ay = my + 86
    txt(SANSB, 10, M, ay + 10, "ALSO ON THIS DAY \u2014 22 MORE STORIES", DARKRED)
    srcs = ("Sources: Reuters \u00b7 AP \u00b7 Yonhap \u00b7 CCTV \u00b7 Xinhua \u00b7 BLS \u00b7 FIDE "
            "\u00b7 UKMTO")
    txt(SANS, 10, W - M, ay + 11, srcs, SOFT, 'r')
    hline(M, ay + 14, W - 2 * M, DARKRED, 1)
    ly = ay + 22
    colw2 = 480
    gap2 = (W - 2 * M - 2 * colw2) / 1
    for i, s in enumerate(SMALL):
        col = i // 11
        row = i % 11
        x = int(M + col * (colw2 + gap2))
        y = ly + row * 13
        n, place, region, field, badge, head, src, status = s
        fill(x, y, 15, 12, RED)
        txt(SANSB, 9, x + 7.5, y + 10, str(n), WHITE, 'c')
        tx2 = x + 19
        bw2 = tw(SANSB, 10, badge)
        txt(SANSB, 10, tx2, y + 10, badge, DARKRED)
        avail = colw2 - 19 - bw2 - 4 - tw(SANS, 10, src) - 8
        hh = trunc_ell(SANS, 10, head, avail)
        txt(SANS, 10, tx2 + bw2 + 4, y + 10, hh, INK)
        txt(SANS, 10, x + colw2, y + 10, src, SOFT, 'r')
    out = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    write_png(os.path.join(out, "entry.png"))
    print(f"wrote {os.path.join(out, 'entry.png')}  stories={n_stories} "
          f"regions={len(regions)} fields={len(fields)}")


if __name__ == "__main__":
    main()
