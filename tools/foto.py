#!/usr/bin/env python3
"""
Foto: buat set gambar bergaya "foto produk studio" (SVG) sebagai alternatif ilustrasi datar di assets/images/.

Tiap gambar adalah mockup produk cetak (banner, brosur, buku, kartu nama, dst.) yang digambar dengan
ketebalan nyata (sisi kertas, punggung buku), bayangan kontak yang lembut, kilap halus, dan latar studio
berpinggiran gelap tipis (vinyet). Tidak ada raster, font eksternal, maupun skrip. Warna produk sengaja bebas
dari palet merek karena set ini dipakai bersama semua template dan palet.

Nama dan path relatif berkas sama persis dengan assets/images/ (tanpa logo/ dan gallery/):
    services/*.svg (13), portfolio/*.svg (8), articles/*.svg (6), general/*.svg (3)

Deterministik: tidak ada waktu/acak sungguhan (random.Random dengan seed tetap), jadi dijalankan ulang
menghasilkan berkas identik. Hanya stdlib Python.

Pakai:  python3 tools/foto.py              # tulis semua ke assets/images-foto/
        python3 tools/foto.py cetak-banner # hanya berkas yang namanya memuat teks itu
"""
import math
import random
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'assets' / 'images-foto'
FONT = "'Helvetica Neue',Helvetica,Arial,sans-serif"

# palet produk (bebas, bukan palet merek)
BLUE, NAVY, SKY = '#2f6aa8', '#173B63', '#9fc3e6'
ORANGE, AMBER = '#F28C28', '#f4b942'
TEAL, MINT = '#1b9aa0', '#8fd3c8'
YELLOW = '#f6c935'
BRICK, ROSE = '#b8472f', '#e07a5f'
GREEN, LEAF = '#3f9b5a', '#a8d08d'
PAPER, INK, GRAYL = '#fbfaf6', '#1e2733', '#c9d0d8'


# ---------------------------------------------------------------------------------------------------------
# util dasar
# ---------------------------------------------------------------------------------------------------------
def f(v):
    t = ('%.1f' % v)
    if t.endswith('.0'):
        t = t[:-2]
    return '0' if t == '-0' else t


def pt(points):
    return ' '.join('%s,%s' % (f(x), f(y)) for x, y in points)


def rgb(c):
    c = c.lstrip('#')
    if len(c) == 3:
        c = ''.join(ch * 2 for ch in c)
    return [int(c[i:i + 2], 16) for i in (0, 2, 4)]


def hexc(v):
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(round(x)))) for x in v)


def mix(a, b, t):
    ra, rb = rgb(a), rgb(b)
    return hexc([ra[i] + (rb[i] - ra[i]) * t for i in range(3)])


def lighten(c, t):
    return mix(c, '#ffffff', t)


def darken(c, t):
    return mix(c, '#000000', t)


def hull(points):
    pts = sorted(set((round(x, 2), round(y, 2)) for x, y in points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def rot_pts(cx, cy, w, h, rot):
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    out = []
    for lx, ly in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        out.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return out


_CW = {'i': .3, 'l': .3, 'j': .3, 't': .38, 'f': .38, 'r': .42, ' ': .3, '.': .3, ',': .3, '!': .3, '1': .5,
       'm': .85, 'w': .78, 'M': .92, 'W': 1.0}


def tw(text, size, bold=True):
    """Perkiraan lebar teks agar textLength konsisten di semua font."""
    t = 0.0
    for ch in text:
        if ch in _CW:
            t += _CW[ch]
        elif ch.isupper():
            t += .70
        else:
            t += .56
    return t * size * (1.04 if bold else 1.0)


def T(x, y, text, size, fill, weight='700', anchor='start', ls=0, op=1, fit=True, rot=None):
    """Teks sans-serif generik dengan lebar terkunci (textLength)."""
    w = tw(text, size, weight in ('700', '800', '900', 'bold')) + ls * len(text)
    a = ' text-anchor="%s"' % anchor if anchor != 'start' else ''
    o = ' opacity="%s"' % op if op < 1 else ''
    l = ' letter-spacing="%s"' % f(ls) if ls else ''
    tl = ' textLength="%s" lengthAdjust="spacingAndGlyphs"' % f(w) if fit else ''
    tr = ' transform="rotate(%s %s %s)"' % (f(rot), f(x), f(y)) if rot else ''
    text = text.replace('&', '&amp;').replace('<', '&lt;')
    return ('<text x="%s" y="%s" font-family="%s" font-size="%s" font-weight="%s" fill="%s"%s%s%s%s%s>%s</text>'
            % (f(x), f(y), FONT, f(size), weight, fill, a, l, o, tl, tr, text))


# ---------------------------------------------------------------------------------------------------------
# kanvas SVG
# ---------------------------------------------------------------------------------------------------------
class Svg:
    def __init__(s, key, title, w=800, h=600, seed=1, shadow='#1c2433'):
        s.key, s.title, s.w, s.h = key, title, w, h
        s.defs, s.body, s.post = [], [], []
        s.k = 0
        s.cache = {}
        s.shc = shadow
        s.rng = random.Random(zlib.crc32(key.encode()) + seed)

    def uid(s, hint='x'):
        s.k += 1
        return '%s-%s%d' % (s.key, hint, s.k)

    def define(s, tpl, hint='d'):
        """Daftarkan elemen <defs> ber-id; template memakai {id}. Duplikat dipakai ulang."""
        if tpl in s.cache:
            return s.cache[tpl]
        i = s.uid(hint)
        s.defs.append(tpl.replace('{id}', i))
        s.cache[tpl] = i
        return i

    def add(s, x):
        s.body.append(x)

    @staticmethod
    def _stops(stops):
        out = []
        for st in stops:
            off, col = st[0], st[1]
            op = st[2] if len(st) > 2 else 1
            o = ' stop-opacity="%s"' % ('%g' % round(op, 3)) if op < 1 else ''
            out.append('<stop offset="%s" stop-color="%s"%s/>' % ('%g' % round(off, 3), col, o))
        return ''.join(out)

    def lg(s, stops, x1=0, y1=0, x2=0, y2=1, user=False):
        u = ' gradientUnits="userSpaceOnUse"' if user else ''
        t = '<linearGradient id="{id}" x1="%s" y1="%s" x2="%s" y2="%s"%s>%s</linearGradient>' % (
            f(x1) if user else '%g' % round(x1, 3), f(y1) if user else '%g' % round(y1, 3),
            f(x2) if user else '%g' % round(x2, 3), f(y2) if user else '%g' % round(y2, 3), u, s._stops(stops))
        return 'url(#%s)' % s.define(t, 'g')

    def rg(s, stops, cx=.5, cy=.5, r=.5, fx=None, fy=None, user=False, tr=None):
        u = ' gradientUnits="userSpaceOnUse"' if user else ''
        g = '%s' if user else '%g'
        fa = ''
        if fx is not None:
            fa = ' fx="%s" fy="%s"' % ((f(fx), f(fy)) if user else ('%g' % fx, '%g' % fy))
        t = '<radialGradient id="{id}" cx="%s" cy="%s" r="%s"%s%s%s>%s</radialGradient>' % (
            f(cx) if user else '%g' % cx, f(cy) if user else '%g' % cy, f(r) if user else '%g' % r, fa, u,
            ' gradientTransform="%s"' % tr if tr else '', s._stops(stops))
        return 'url(#%s)' % s.define(t, 'r')

    def blur(s, sd):
        t = ('<filter id="{id}" filterUnits="userSpaceOnUse" x="-80" y="-80" width="%d" height="%d">'
             '<feGaussianBlur stdDeviation="%s"/></filter>') % (s.w + 160, s.h + 160, f(sd))
        return 'url(#%s)' % s.define(t, 'b')

    def clip(s, x, y, w, h, r=0):
        rr = ' rx="%s"' % f(r) if r else ''
        t = '<clipPath id="{id}"><rect x="%s" y="%s" width="%s" height="%s"%s/></clipPath>' % (f(x), f(y), f(w), f(h), rr)
        return 'url(#%s)' % s.define(t, 'c')

    def clip_path(s, d):
        return 'url(#%s)' % s.define('<clipPath id="{id}"><path d="%s"/></clipPath>' % d, 'c')

    def pattern(s, w, h, inner, tr=None):
        t = '<pattern id="{id}" patternUnits="userSpaceOnUse" width="%s" height="%s"%s>%s</pattern>' % (
            f(w), f(h), ' patternTransform="%s"' % tr if tr else '', inner)
        return 'url(#%s)' % s.define(t, 'p')

    def paper_edge(s, base='#f7f5ef', line=None, h=2.2):
        """Sisi tumpukan kertas: garis-garis halus lembar."""
        line = line or darken(base, .13)
        return s.pattern(8, h, '<rect width="8" height="%s" fill="%s"/><rect y="%s" width="8" height="%s" fill="%s"/>' % (
            f(h), base, f(h * .58), f(h * .42), line))

    def group(s, inner):
        """Simpan grup di <defs> agar bisa dipakai lagi (mis. untuk pantulan)."""
        i = s.uid('o')
        s.defs.append('<g id="%s">%s</g>' % (i, inner))
        return i

    def render(s):
        head = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" '
                'aria-labelledby="%s-t">\n<title id="%s-t">%s</title>\n') % (s.w, s.h, s.w, s.h, s.key, s.key, s.title)
        return head + '<defs>\n' + '\n'.join(s.defs) + '\n</defs>\n' + '\n'.join(s.body + s.post) + '\n</svg>\n'

    # ---- bayangan ----
    def shadow(s, points, sd, op, dx=0, dy=0, color=None):
        s.add('<polygon points="%s" fill="%s" opacity="%s" filter="%s"/>' % (
            pt([(x + dx, y + dy) for x, y in points]), color or s.shc, '%g' % round(op, 3), s.blur(sd)))

    def ellipse_shadow(s, cx, cy, rx, ry, sd, op, color=None):
        s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s" opacity="%s" filter="%s"/>' % (
            f(cx), f(cy), f(rx), f(ry), color or s.shc, '%g' % round(op, 3), s.blur(sd)))

    # ---- latar & pencahayaan ----
    def sweep(s, stops, spot=(400, 250), spot_r=460, spot_op=.5, spot_color='#ffffff'):
        """Latar seamless: gradasi vertikal halus + kolam cahaya lembut."""
        s.add('<rect width="%d" height="%d" fill="%s"/>' % (s.w, s.h, s.lg(stops)))
        s.add('<rect width="%d" height="%d" fill="%s"/>' % (
            s.w, s.h, s.rg([(0, spot_color, spot_op), (.55, spot_color, spot_op * .35), (1, spot_color, 0)],
                           spot[0], spot[1], spot_r, user=True)))

    def finish(s, vig=.26, grain=.055, warm=None):
        """Vinyet tipis + butiran halus di atas seluruh adegan."""
        if warm:
            s.post.append('<rect width="%d" height="%d" fill="%s" opacity="%s"/>' % (s.w, s.h, warm[0], warm[1]))
        s.post.append('<rect width="%d" height="%d" fill="%s"/>' % (
            s.w, s.h, s.rg([(.5, '#0b1220', 0), (1, '#0b1220', vig)], .5, .5, .78)))
        if grain:
            fl = s.define('<filter id="{id}" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" '
                          'baseFrequency=".85" numOctaves="2" seed="4" stitchTiles="stitch"/><feColorMatrix type="saturate" '
                          'values="0"/></filter>', 'n')
            s.post.append('<rect width="%d" height="%d" filter="url(#%s)" opacity="%s" style="mix-blend-mode:multiply"/>' % (
                s.w, s.h, fl, '%g' % grain))

    def reflect(s, gid, y_base, fade=90, op=.32):
        """Pantulan lantai/meja mengilap dari grup <defs> (dipanggil sebelum menggambar objek aslinya)."""
        m = s.define('<mask id="{id}" maskUnits="userSpaceOnUse" x="0" y="%s" width="%d" height="%s"><rect x="0" y="%s" '
                     'width="%d" height="%s" fill="%s"/></mask>' % (
                         f(y_base), s.w, f(fade), f(y_base), s.w, f(fade),
                         s.lg([(0, '#fff', op), (1, '#fff', 0)], 0, y_base, 0, y_base + fade, user=True)), 'm')
        s.add('<g mask="url(#%s)"><g transform="translate(0,%s) scale(1,-1)"><use href="#%s"/></g></g>' % (
            m, f(2 * y_base), gid))


# ---------------------------------------------------------------------------------------------------------
# potongan desain kecil (koordinat lokal)
# ---------------------------------------------------------------------------------------------------------
_VAR = (1, .94, 1, .88, .97, 1, .92, .98)


def lines(x, y, w, n, gap, col='#c3cad3', th=3, last=.6, op=1, skip_last=False):
    d = ''
    for i in range(n):
        ww = w * (last if i == n - 1 else _VAR[i % len(_VAR)])
        d += 'M%s %sh%s' % (f(x), f(y + i * gap), f(ww))
    o = ' opacity="%s"' % op if op < 1 else ''
    return '<path d="%s" stroke="%s" stroke-width="%s" stroke-linecap="round" fill="none"%s/>' % (d, col, f(th), o)


def photo(s, x, y, w, h, c1='#d5dbe2', c2='#a9b4c0', ink='#8794a3', r=2):
    g = s.lg([(0, c1), (1, c2)], 0, 0, 1, 1)
    return ('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>'
            '<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".55"/>'
            '<polygon points="%s" fill="%s" opacity=".55"/><polygon points="%s" fill="%s" opacity=".75"/>') % (
        f(x), f(y), f(w), f(h), f(r), g, f(x + w * .74), f(y + h * .28), f(min(w, h) * .11),
        pt([(x, y + h), (x, y + h * .72), (x + w * .26, y + h * .46), (x + w * .5, y + h * .74), (x + w * .72, y + h * .55),
            (x + w, y + h * .78), (x + w, y + h)]), ink,
        pt([(x, y + h), (x, y + h * .88), (x + w * .3, y + h * .66), (x + w * .58, y + h * .9), (x + w * .8, y + h * .74),
            (x + w, y + h * .9), (x + w, y + h)]), darken(ink, .12))


def sheen(s, w, h, op=.32, angle=0):
    """Pita kilap putih transparan diagonal di atas permukaan mengilap."""
    g = s.lg([(0, '#fff', 0), (.5, '#fff', op), (1, '#fff', 0)], 0, 0, 1, 0)
    a = w * .22
    return '<polygon points="%s" fill="%s"/>' % (pt([(w * .18, 0), (w * .18 + a, 0), (w * .18 + a - h * .35, h), (w * .18 - h * .35, h)]), g)


def doc_page(s, w, h, acc=ORANGE, dark=NAVY, style=0):
    """Isi halaman dokumen berwarna sederhana (blok warna, foto abu, baris teks, grafik)."""
    m = w * .08
    o = ''
    if style == 0:   # laporan: kepala berwarna, foto, teks
        o += '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h * .13), dark)
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="1.5" fill="%s"/>' % (f(m), f(h * .045), f(w * .34), f(h * .04), acc)
        o += photo(s, m, h * .19, w - 2 * m, h * .26)
        o += lines(m, h * .52, w - 2 * m, 4, h * .042, th=max(2, h * .018))
        o += lines(m, h * .72, w - 2 * m, 3, h * .042, th=max(2, h * .018))
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s" opacity=".9"/>' % (f(m), f(h * .88), f(w * .3), f(h * .05), acc)
    elif style == 1:  # grafik: batang + lingkaran
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/>' % (f(m), f(h * .06), f(w * .4), f(h * .045), dark)
        o += lines(m, h * .15, w - 2 * m, 2, h * .04, th=max(2, h * .016))
        bw = (w - 2 * m) / 9
        for i, v in enumerate((.35, .55, .42, .8, .65)):
            c = acc if i == 3 else mix(dark, '#fff', .15 * i)
            o += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (f(m + i * bw * 1.8), f(h * .62 - h * .36 * v), f(bw), f(h * .36 * v), c)
        o += '<path d="M%s %sH%s" stroke="%s" stroke-width="1.2"/>' % (f(m), f(h * .62), f(w - m), '#9aa4b0')
        o += lines(m, h * .70, w - 2 * m, 4, h * .045, th=max(2, h * .016))
    elif style == 2:  # tabel
        o += '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h * .1), acc)
        rows = 8
        for i in range(rows):
            y = h * .14 + i * h * .105
            if i % 2 == 0:
                o += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s" opacity=".7"/>' % (f(m), f(y), f(w - 2 * m), f(h * .09), '#e9eef4')
            o += '<path d="M%s %sh%s M%s %sh%s" stroke="%s" stroke-width="%s" stroke-linecap="round"/>' % (
                f(m + 4), f(y + h * .045), f(w * .22), f(m + w * .38), f(y + h * .045), f(w * .3), '#aab4c0', f(max(2, h * .016)))
    else:  # teks padat
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/>' % (f(m), f(h * .07), f(w * .5), f(h * .05), dark)
        o += lines(m, h * .17, w - 2 * m, 5, h * .045, th=max(2, h * .017))
        o += photo(s, m, h * .42, (w - 2 * m) * .46, h * .22)
        o += lines(m + (w - 2 * m) * .52, h * .44, (w - 2 * m) * .48, 4, h * .05, th=max(2, h * .017))
        o += lines(m, h * .72, w - 2 * m, 4, h * .045, th=max(2, h * .017))
    return o


def cover_art(s, w, h, c1=NAVY, c2=ORANGE, title='LAPORAN', style=0, ink='#fff'):
    """Sampul buku/laporan berdesain geometris sederhana."""
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), c1)
    if style == 0:   # pita warna + judul
        o += '<rect y="%s" width="%s" height="%s" fill="%s"/>' % (f(h * .62), f(w), f(h * .06), c2)
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".22"/>' % (f(w * .78), f(h * .24), f(w * .26), '#fff')
        o += T(w * .1, h * .4, title, min(w * .15, h * .1), ink, ls=1)
        o += lines(w * .1, h * .46, w * .5, 2, h * .035, th=max(2, h * .012), col='#ffffff', op=.55)
    elif style == 1:  # lingkaran besar + judul bawah
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".9"/>' % (f(w * .5), f(h * .36), f(w * .3), c2)
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".25"/>' % (f(w * .5), f(h * .36), f(w * .17), '#fff')
        o += T(w * .5, h * .8, title, min(w * .14, h * .09), ink, anchor='middle', ls=1)
    elif style == 2:  # garis-garis diagonal
        for i in range(5):
            o += '<polygon points="%s" fill="%s" opacity="%s"/>' % (
                pt([(w * (.1 + i * .17), 0), (w * (.2 + i * .17), 0), (w * (.2 + i * .17) - h * .45, h * .6), (w * (.1 + i * .17) - h * .45, h * .6)]),
                c2 if i % 2 == 0 else '#fff', .85 if i % 2 == 0 else .18)
        o += '<rect y="%s" width="%s" height="%s" fill="%s" opacity=".92"/>' % (f(h * .62), f(w), f(h * .38), darken(c1, .18))
        o += T(w * .1, h * .78, title, min(w * .14, h * .09), ink, ls=1)
    else:  # bingkai emas
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="%s"/>' % (
            f(w * .08), f(w * .08), f(w * .84), f(h - w * .16), c2, f(max(1.5, w * .012)))
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="%s" opacity=".6"/>' % (
            f(w * .12), f(w * .12), f(w * .76), f(h - w * .24), c2, f(max(1, w * .006)))
        o += '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="%s"/>' % (f(w * .5), f(h * .36), f(w * .17), c2, f(max(1.5, w * .012)))
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".9"/>' % (f(w * .5), f(h * .36), f(w * .07), c2)
        o += T(w * .5, h * .72, title, min(w * .13, h * .085), c2, anchor='middle', ls=2)
        o += '<path d="M%s %sh%s" stroke="%s" stroke-width="%s"/>' % (f(w * .32), f(h * .78), f(w * .36), c2, f(max(1, w * .006)))
    return o


def card_art(s, w, h, c1=NAVY, c2=ORANGE, name='Nama Usaha', style=0):
    """Muka kartu nama: blok warna, tanda geometri, nama, baris kontak."""
    if style == 0:
        o = '<rect width="%s" height="%s" fill="#fff"/>' % (f(w), f(h))
        o += '<rect width="%s" height="%s" fill="%s"/>' % (f(w * .32), f(h), c1)
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(w * .16), f(h * .36), f(w * .07), c2)
        o += '<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".3"/>' % (f(w * .16), f(h * .36), f(w * .034))
        o += T(w * .39, h * .34, name, h * .15, c1, ls=0)
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="1" fill="%s"/>' % (f(w * .39), f(h * .43), f(w * .16), f(h * .035), c2)
        o += lines(w * .39, h * .62, w * .5, 3, h * .09, th=max(1.6, h * .03), col='#aab4c0')
    elif style == 1:
        o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), c1)
        o += '<polygon points="%s" fill="%s"/>' % (pt([(w * .62, 0), (w, 0), (w, h), (w * .42, h)]), c2)
        o += '<polygon points="%s" fill="#fff" opacity=".14"/>' % pt([(w * .62, 0), (w * .72, 0), (w * .52, h), (w * .42, h)])
        o += T(w * .08, h * .4, name, h * .15, '#fff', ls=0)
        o += lines(w * .08, h * .64, w * .36, 3, h * .09, th=max(1.6, h * .03), col='#ffffff', op=.6)
    else:
        o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), lighten(c2, .86))
        o += '<rect y="%s" width="%s" height="%s" fill="%s"/>' % (f(h * .8), f(w), f(h * .2), c1)
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>' % (f(w * .08), f(h * .14), f(h * .24), f(h * .24), f(h * .06), c2)
        o += T(w * .08, h * .62, name, h * .15, c1)
        o += lines(w * .6, h * .22, w * .32, 3, h * .09, th=max(1.6, h * .03), col=c1, op=.4)
    return o


def banner_art(s, w, h, c1=BLUE, c2=ORANGE, text='PROMO', sub='Nama Usaha', style=0):
    """Desain roll-up banner/spanduk: blok warna, bentuk, judul besar."""
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), s.lg([(0, lighten(c1, .12)), (1, darken(c1, .22))], 0, 0, 1, 1))
    if style == 0:  # vertikal (roll-up)
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".95"/>' % (f(w * .72), f(h * .3), f(w * .36), c2)
        o += '<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".22"/>' % (f(w * .72), f(h * .3), f(w * .2))
        o += '<rect y="%s" width="%s" height="%s" fill="#fff" opacity=".96"/>' % (f(h * .62), f(w), f(h * .38))
        o += T(w * .09, h * .1, sub, w * .09, '#fff', ls=1, op=.9)
        o += T(w * .09, h * .5, text, w * .2, '#fff', ls=1)
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>' % (f(w * .09), f(h * .535), f(w * .3), f(h * .018), f(h * .009), c2)
        o += lines(w * .09, h * .69, w * .8, 3, h * .035, th=max(2.5, w * .02), col='#b5bfcb')
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>' % (f(w * .09), f(h * .86), f(w * .5), f(h * .06), f(h * .03), c2)
    else:  # horizontal (spanduk)
        fs = min(h * .22, w * .8 / (len(text) * .75 + .5))
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".9"/>' % (f(w * .97), f(h * .08), f(h * .42), c2)
        o += '<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".18"/>' % (f(w * .97), f(h * .08), f(h * .25))
        o += '<rect y="%s" width="%s" height="%s" fill="#fff" opacity=".12"/>' % (f(h * .7), f(w), f(h * .3))
        o += T(w * .06, h * .5, text, fs, '#fff', ls=2)
        o += T(w * .06, h * .8, sub, h * .12, '#fff', ls=1, op=.85)
    return o


# ---------------------------------------------------------------------------------------------------------
# objek tampak atas (flat-lay)
# ---------------------------------------------------------------------------------------------------------
def flat(s, cx, cy, w, h, rot=0, art='', fill=PAPER, thick=1.6, sh=(5, 9, 5.5, .30), r=1.2, edge=None, light=.2, gloss=None, stroke=None):
    """Lembar datar: bayangan jatuh + kontak, tepi tebal, muka ber-art (koordinat lokal 0..w, 0..h)."""
    edge = edge or darken(fill if fill.startswith('#') else '#e8e4da', .2)
    if sh:
        dx, dy, sd, op = sh
        pts_ = rot_pts(cx, cy, w, h, rot)
        s.shadow(pts_, sd * 2.4, op * .42, dx * 1.9, dy * 1.9)
        s.shadow(pts_, sd, op, dx, dy)
        s.shadow(pts_, 1.3, min(.7, op * 1.5), dx * .1, dy * .1 + .6)
    tr = 'translate(%s %s) rotate(%s)' % (f(cx), f(cy), f(rot))
    s.add('<g transform="translate(%s,%s)"><g transform="%s"><rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/></g></g>' % (
        f(thick * .35), f(thick), tr, f(-w / 2), f(-h / 2), f(w), f(h), f(r), edge))
    face = '<rect width="%s" height="%s" rx="%s" fill="%s"%s/>' % (
        f(w), f(h), f(r), fill, ' stroke="%s" stroke-width="1"' % stroke if stroke else '')
    ov = ''
    if light:
        ov = '<rect width="%s" height="%s" rx="%s" fill="%s"/>' % (
            f(w), f(h), f(r), s.lg([(0, '#fff', light), (.55, '#fff', 0), (1, '#0a1020', light * .45)], 0, 0, 1, 1))
    if gloss:
        ov += sheen(s, w, h, gloss)
    ca = '<g clip-path="%s">%s</g>' % (s.clip(0, 0, w, h, r), art) if art else ''
    s.add('<g transform="%s"><g transform="translate(%s,%s)">%s%s%s</g></g>' % (tr, f(-w / 2), f(-h / 2), face, ca, ov))


def overlay(s, cx, cy, w, h, rot, inner):
    """Gambar sesuatu di atas lembar (koordinat lokal 0..w, 0..h) dengan putaran yang sama."""
    s.add('<g transform="translate(%s %s) rotate(%s) translate(%s %s)">%s</g>' % (f(cx), f(cy), f(rot), f(-w / 2), f(-h / 2), inner))


def flat_stack(s, cx, cy, w, h, rot, n, art='', fill=PAPER, step=.9, jitter=.7, sh=(6, 10, 6, .32), top_fill=None, edge=None):
    """Tumpukan lembar tampak atas: sisi menebal, lembar atas ber-art."""
    ed = edge or darken(fill, .16)
    for i in range(n):
        j = (s.rng.random() - .5) * 2 * jitter
        last = (i == n - 1)
        flat(s, cx - .25 * i * step, cy - i * step, w, h, rot + (0 if last else j), art if last else '',
             fill=top_fill or fill if last else fill, thick=1.2, sh=sh if i == 0 else None, edge=ed, light=.2 if last else .06)


def pen(s, x, y, ln, rot, c=NAVY, th=7):
    """Pulpen tampak atas dengan bayangan lembut."""
    pts_ = rot_pts(x, y, ln, th, rot)
    s.shadow(pts_, 3.5, .28, 5, 8)
    s.shadow(pts_, 1.2, .4, 1, 2)
    gr = s.lg([(0, lighten(c, .4)), (.35, c), (1, darken(c, .4))], 0, 0, 0, 1)
    silver = s.lg([(0, '#fafbfc'), (.45, '#aeb6c0'), (1, '#6f7a88')], 0, 0, 0, 1)
    h2 = th / 2
    s.add('<g transform="translate(%s %s) rotate(%s)"><rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>'
          '<polygon points="%s" fill="%s"/><rect x="%s" y="%s" width="%s" height="2.4" rx="1" fill="%s"/>'
          '<rect x="%s" y="%s" width="%s" height="1.6" rx=".8" fill="#fff" opacity=".4"/></g>' % (
              f(x), f(y), f(rot), f(-ln / 2), f(-h2), f(ln * .84), f(th), f(h2), gr,
              pt([(ln / 2 - ln * .18, -h2 * .8), (ln / 2, 0), (ln / 2 - ln * .18, h2 * .8)]), silver,
              f(-ln / 2 + ln * .08), f(-h2 - 1.4), f(ln * .3), silver,
              f(-ln / 2 + 5), f(-h2 + 1.2), f(ln * .66)))


def paperclip(s, x, y, rot=0, sc=1.0):
    s.add('<g transform="translate(%s %s) rotate(%s) scale(%s)"><path d="M-10 6V-8a5 5 0 0 1 10 0V10a8 8 0 0 1-16 0V-6" fill="none" stroke="#000" stroke-width="2.2" '
          'opacity=".25" transform="translate(2.5 3.5)" filter="%s"/><path d="M-10 6V-8a5 5 0 0 1 10 0V10a8 8 0 0 1-16 0V-6" fill="none" stroke="#98a2b0" stroke-width="2.2" stroke-linecap="round"/>'
          '<path d="M-10 6V-8a5 5 0 0 1 10 0" fill="none" stroke="#fff" stroke-width=".8" opacity=".8"/></g>' % (
              f(x), f(y), f(rot), f(sc), s.blur(1.5)))


def ruler(s, x, y, ln, rot, c='#e9d9a8', th=34):
    pts_ = rot_pts(x, y, ln, th, rot)
    s.shadow(pts_, 6, .22, 5, 8)
    s.shadow(pts_, 1.2, .35, 1, 2)
    d = ''
    for i in range(0, int(ln // 8)):
        l = 11 if i % 5 == 0 else 6
        d += 'M%s %sv%s' % (f(-ln / 2 + 6 + i * 8), f(-th / 2 + 1), f(l))
    s.add('<g transform="translate(%s %s) rotate(%s)"><rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/>'
          '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/><path d="%s" stroke="%s" stroke-width="1" fill="none"/></g>' % (
              f(x), f(y), f(rot), f(-ln / 2), f(-th / 2 + 1.4), f(ln), f(th), darken(c, .18),
              f(-ln / 2), f(-th / 2), f(ln), f(th), s.lg([(0, lighten(c, .35)), (1, c)], 0, 0, 0, 1), d, darken(c, .5)))


def tube(s, x1, y1, x2, y2, r, c='#f1eee6', inner='#d8d2c4', cap=None, shadow=True, stripe=None):
    """Gulungan/pipa panjang miring (poster, denah, label) dengan penampang ujung."""
    L = math.hypot(x2 - x1, y2 - y1)
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
    if shadow:
        a = math.radians(ang)
        poly = [(x1 + math.sin(a) * r, y1 - math.cos(a) * r), (x2 + math.sin(a) * r, y2 - math.cos(a) * r),
                (x2 - math.sin(a) * r, y2 + math.cos(a) * r), (x1 - math.sin(a) * r, y1 + math.cos(a) * r)]
        s.shadow(poly, r * .9, .3, r * .55, r * .95)
        s.shadow(poly, 1.5, .4, r * .08, r * .16 + .5)
    body = s.lg([(0, darken(c, .22)), (.18, lighten(c, .06)), (.34, lighten(c, .38)), (.6, c), (1, darken(c, .3))], 0, 0, 0, 1)
    cap = cap or lighten(c, .15)
    g = '<rect x="0" y="%s" width="%s" height="%s" fill="%s"/>' % (f(-r), f(L), f(2 * r), body)
    if stripe:
        g += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s" opacity=".9"/>' % (f(L * .12), f(-r), f(L * .07), f(2 * r), stripe)
    g += '<ellipse cx="%s" cy="0" rx="%s" ry="%s" fill="%s"/>' % (f(L), f(r * .36), f(r), cap)
    g += '<ellipse cx="%s" cy="0" rx="%s" ry="%s" fill="none" stroke="%s" stroke-width="1" opacity=".7"/>' % (f(L), f(r * .27), f(r * .74), inner)
    g += '<ellipse cx="%s" cy="0" rx="%s" ry="%s" fill="none" stroke="%s" stroke-width="1" opacity=".6"/>' % (f(L), f(r * .17), f(r * .46), inner)
    g += '<ellipse cx="%s" cy="0" rx="%s" ry="%s" fill="%s" opacity=".85"/>' % (f(L), f(r * .07), f(r * .2), darken(inner, .35))
    s.add('<g transform="translate(%s %s) rotate(%s)">%s</g>' % (f(x1), f(y1), f(ang), g))


def cyl(s, cx, yb, rx, ry, h, c, top=None, hole=None, shadow=True, body_fill=None, stripe=None):
    """Silinder tegak (gulungan label, koin, pot) dengan tutup elips."""
    top = top or lighten(c, .22)
    if shadow:
        s.ellipse_shadow(cx + rx * .35, yb + ry * .35, rx * 1.15, ry * 1.1, rx * .18, .32)
        s.ellipse_shadow(cx, yb + ry * .2, rx * 1.02, ry * 1.0, 1.6, .38)
    gr = body_fill or s.lg([(0, darken(c, .3)), (.22, lighten(c, .12)), (.4, lighten(c, .3)), (.7, c), (1, darken(c, .38))], 0, 0, 1, 0)
    s.add('<path d="M%s %sL%s %sA%s %s 0 0 0 %s %sL%s %sZ" fill="%s"/>' % (
        f(cx - rx), f(yb - h), f(cx - rx), f(yb), f(rx), f(ry), f(cx + rx), f(yb), f(cx + rx), f(yb - h), gr))
    if stripe:
        s.add(stripe)
    s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s"/>' % (f(cx), f(yb - h), f(rx), f(ry), top))
    if hole:
        s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s"/>' % (f(cx), f(yb - h), f(rx * hole), f(ry * hole), darken(c, .45)))
        s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s"/>' % (f(cx), f(yb - h + ry * hole * .22), f(rx * hole * .82), f(ry * hole * .7), darken(c, .62)))


# ---------------------------------------------------------------------------------------------------------
# kamera 3/4 (proyeksi aksonometri) dan balok
# ---------------------------------------------------------------------------------------------------------
class Cam:
    """x ke kanan, y ke dalam (menjauh), z ke atas. ey[0] > 0 -> sisi kanan tampak; ey[0] < 0 -> sisi kiri tampak."""

    def __init__(s, ox=0, oy=0, ex=(.97, .12), ey=(.50, -.34), ez=(0, -1), sc=1.0):
        s.ox, s.oy, s.ex, s.ey, s.ez, s.sc = ox, oy, ex, ey, ez, sc
        s.rot = 0

    def P(s, x, y, z=0):
        return (s.ox + (x * s.ex[0] + y * s.ey[0] + z * s.ez[0]) * s.sc, s.oy + (x * s.ex[1] + y * s.ey[1] + z * s.ez[1]) * s.sc)

    def zv(s, h):
        return (s.ez[0] * h * s.sc, s.ez[1] * h * s.sc)

    def fit(s, wx0, wy0, wx1, wy1, zmax, rect=(40, 40, 760, 560), bias=(0, 0)):
        """Skala dan geser kamera agar kotak dunia (x0,y0)-(x1,y1) setinggi zmax pas mengisi rect layar."""
        s.sc, s.ox, s.oy = 1.0, 0.0, 0.0
        ps = [s.P(x, y, z) for x in (wx0, wx1) for y in (wy0, wy1) for z in (0, zmax)]
        x0, x1 = min(p[0] for p in ps), max(p[0] for p in ps)
        y0, y1 = min(p[1] for p in ps), max(p[1] for p in ps)
        tx0, ty0, tx1, ty1 = rect
        sc = min((tx1 - tx0) / (x1 - x0), (ty1 - ty0) / (y1 - y0))
        s.sc = sc
        s.ox = tx0 + ((tx1 - tx0) - (x1 - x0) * sc) / 2 - x0 * sc + bias[0]
        s.oy = ty0 + ((ty1 - ty0) - (y1 - y0) * sc) / 2 - y0 * sc + bias[1]
        return s

    def turned(s, cx, cy, deg):
        return RCam(s, cx, cy, deg)


class RCam:
    """Kamera dengan dunia diputar deg derajat di sekitar (cx, cy): untuk benda yang miring di atas meja."""

    def __init__(s, base, cx, cy, deg):
        s.base, s.cx, s.cy, s.deg = base, cx, cy, deg
        s.rot = deg + base.rot
        s.ez, s.sc = base.ez, base.sc

    def zv(s, h):
        return s.base.zv(h)

    def P(s, x, y, z=0):
        a = math.radians(s.deg)
        dx, dy = x - s.cx, y - s.cy
        return s.base.P(s.cx + dx * math.cos(a) - dy * math.sin(a), s.cy + dx * math.sin(a) + dy * math.cos(a), z)


def _mat(o, u, v, lu=1.0, lv=1.0):
    """Matriks affine: koordinat lokal (0..lu, 0..lv) -> bidang layar dengan sudut o, u, v (titik layar)."""
    return ((u[0] - o[0]) / lu, (u[1] - o[1]) / lu, (v[0] - o[0]) / lv, (v[1] - o[1]) / lv, o[0], o[1])


def face_group(inner, m):
    return '<g transform="matrix(%s)">%s</g>' % (' '.join('%.4g' % v for v in m), inner)


def _clipped(s, art, w, h):
    if not art:
        return ''
    return '<g clip-path="%s">%s</g>' % (s.clip(0, 0, w, h), art)


def bbox_pts(x0, y0, x1, y1, zmax):
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (0, zmax)]


def box(s, cam, x, y, z, w, d, h, color=PAPER, top=None, front=None, side=None, art_top='', art_front='', art_side='',
        art_right=None, art_left=None, art_back=None, edge=None, hl=.5, shade_top=.0):
    """Balok 3D: sisi tampak dihitung dari kamera. (x, y) = sudut kiri-depan; fill = warna, url(#..) atau pola."""
    zt = z + h
    top = top or color
    front = front or color
    side = side or color
    edge = edge or darken(color if color.startswith('#') else '#cccccc', .35)
    corners = [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]
    allp = [cam.P(a, b, zz) for a, b in corners for zz in (z, zt)]
    s.add('<polygon points="%s" fill="%s"/>' % (pt(hull(allp)), edge))
    # tiap sisi: (a, b, panjang, nama, normal luar di dunia lokal)
    sides = [(corners[0], corners[1], w, 'front', (0, -1)), (corners[1], corners[2], d, 'right', (1, 0)),
             (corners[2], corners[3], w, 'back', (0, 1)), (corners[3], corners[0], d, 'left', (-1, 0))]
    a_rot = math.radians(cam.rot)
    out = ''
    for a, b, ln, nm, nrm in sides:
        pa, pb = cam.P(a[0], a[1], zt), cam.P(b[0], b[1], zt)
        qa, qb = cam.P(a[0], a[1], z), cam.P(b[0], b[1], z)
        quad = [qa, qb, pb, pa]
        area = sum(quad[i][0] * quad[(i + 1) % 4][1] - quad[(i + 1) % 4][0] * quad[i][1] for i in range(4))
        if area >= 0:
            continue
        # arah cahaya (dari kiri-depan) terhadap normal sisi di dunia global
        nx = nrm[0] * math.cos(a_rot) - nrm[1] * math.sin(a_rot)
        ny = nrm[0] * math.sin(a_rot) + nrm[1] * math.cos(a_rot)
        dot = nx * -.55 + ny * -.83
        dark = max(0, min(.42, .17 - .22 * dot))
        fill = front if nm == 'front' else side
        art = art_front if nm == 'front' else {'right': art_right, 'left': art_left, 'back': art_back}[nm]
        if art is None:
            art = art_side
        zv = cam.zv(h)
        m = _mat(pa, pb, (pa[0] - zv[0], pa[1] - zv[1]), ln, h)
        if dark < .1:
            ov = '<rect width="%s" height="%s" fill="%s"/>' % (f(ln), f(h), s.lg(
                [(0, '#fff', .12 + (.1 if nm == 'front' else 0)), (.5, '#fff', 0), (1, '#0a1020', dark + .05)], 0, 0, 0, 1))
        else:
            ov = '<rect width="%s" height="%s" fill="#0a1020" opacity="%s"/>' % (f(ln), f(h), '%g' % round(dark, 2))
        out += face_group('<rect width="%s" height="%s" fill="%s"/>%s%s' % (f(ln), f(h), fill, _clipped(s, art, ln, h), ov), m)
        if hl and dot > -.3:
            out += '<path d="M%s %sL%s %s" stroke="#fff" stroke-width="1" opacity="%s" fill="none"/>' % (
                f(pa[0]), f(pa[1]), f(pb[0]), f(pb[1]), '%g' % round(hl * max(0, dot + .35), 2))
    # muka atas: asal di sudut kiri-belakang, u ke kanan, v ke arah penonton
    c3, c2, c0 = cam.P(x, y + d, zt), cam.P(x + w, y + d, zt), cam.P(x, y, zt)
    m = _mat(c3, c2, c0, w, d)
    out += face_group('<rect width="%s" height="%s" fill="%s"/>%s<rect width="%s" height="%s" fill="%s"/>' % (
        f(w), f(d), top, _clipped(s, art_top, w, d), f(w), f(d),
        s.lg([(0, '#fff', .24), (.5, '#fff', .02), (1, '#0a1020', .07 + shade_top)], 0, 0, 1, 1)), m)
    s.add(out)


def box_shadow(s, cam, x, y, w, d, h, z0=0, k=(.55, .28), sd=7, op=.34):
    """Bayangan jatuh lembut + bayangan kontak untuk balok di permukaan z0."""
    a = math.radians(-cam.rot)
    k = (k[0] * math.cos(a) - k[1] * math.sin(a), k[0] * math.sin(a) + k[1] * math.cos(a))
    base = [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]
    sh = [(p + k[0] * h + 2.5, q + k[1] * h + 1) for p, q in base]
    poly = [cam.P(p, q, z0) for p, q in hull(base + sh)]
    s.shadow(poly, sd * 2.2, op * .5)
    s.shadow(poly, sd, op * .9)
    e = 1.5
    con = [cam.P(p, q, z0) for p, q in [(x - e, y - e), (x + w + e, y - e), (x + w + e, y + d + e), (x - e, y + d + e)]]
    s.shadow(con, 1.6, min(.75, op * 1.7), 0, .6)


def paper_box(s, cam, x, y, z, w, d, h, art_top='', color=PAPER, edge_base=None, shadow=True, k=(.55, .28), sd=6, op=.32, top=None, hl=.45):
    """Tumpukan kertas bersisi garis-garis lembar."""
    if shadow:
        box_shadow(s, cam, x, y, w, d, h, z, k, sd, op)
    pe = s.paper_edge(edge_base or '#f6f4ee')
    box(s, cam, x, y, z, w, d, h, color=color, top=top or color, front=pe, side=pe, art_top=art_top, hl=hl)


def book_flat(s, cam, x, y, z, w, d, h, cover, art='', spine_art='', pages='#f3efe4', bt=2.6, spine=3.4, shadow=True, k=(.5, .26), sd=7, op=.36):
    """Buku bersampul keras tergeletak, punggung di kiri (pakai cam dengan ey[0] < 0)."""
    if shadow:
        box_shadow(s, cam, x, y, w, d, h, z, k, sd, op)
    cd = darken(cover, .2)
    box(s, cam, x, y, z, w, d, bt, color=cover, edge=cd, hl=0)
    pe = s.paper_edge(pages)
    box(s, cam, x + spine * .5, y + 1.6, z + bt, w - spine * .5 - 2.6, d - 3.4, h - 2 * bt, color=pages, front=pe, side=pe, edge=darken(pages, .3), hl=0)
    box(s, cam, x, y, z, spine, d, h, color=cover, side=cover, art_side=spine_art, art_left=spine_art, edge=cd, hl=.3)
    box(s, cam, x, y, z + h - bt, w, d, bt, color=cover, top=cover, art_top=art, edge=cd, hl=.5)


def book_stand(s, cam, x, y, z, w, d, h, cover, art='', spine_art='', pages='#f3efe4', shadow=True, k=(.3, .2), sd=6, op=.3):
    """Buku berdiri: sampul menghadap depan, punggung di kiri (cam ey[0] < 0), tepi halaman di atas."""
    if shadow:
        box_shadow(s, cam, x, y, w, d, h, z, k, sd, op)
    pt_ = s.pattern(8, 2.2, '<rect width="8" height="2.2" fill="%s"/><rect y="1.3" width="8" height=".9" fill="%s"/>' % (pages, darken(pages, .14)))
    box(s, cam, x, y, z, w, d, h, color=cover, top=pt_, front=cover, side=cover, art_front=art, art_left=spine_art, art_right=spine_art,
        hl=.45, edge=darken(cover, .3))


def label_tag(s, x, y, w, h, text, c='#fff', ink=INK, rot=0, size=None):
    size = size or h * .55
    return ('<g transform="rotate(%s %s %s)"><rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>%s</g>' % (
        f(rot), f(x + w / 2), f(y + h / 2), f(x), f(y), f(w), f(h), f(h * .22), c,
        T(x + w / 2, y + h * .5 + size * .35, text, size, ink, anchor='middle')))


# ---------------------------------------------------------------------------------------------------------
# daftar adegan
# ---------------------------------------------------------------------------------------------------------
SCENES = []
PREFIX = {'services': 'sv', 'portfolio': 'pf', 'articles': 'ar', 'general': 'gn'}


def scene(path, title, w=800, h=600):
    def deco(fn):
        SCENES.append((path, title, w, h, fn))
        return fn
    return deco


# ---------------------------------------------------------------------------------------------------------
# latar studio dan benda bersama
# ---------------------------------------------------------------------------------------------------------
STUDIO = {   # (gradasi vertikal, warna bayangan)
    'hangat': ([(0, '#f6f3ed'), (.5, '#e7e2d8'), (1, '#d4cec2')], '#2a2118'),
    'dingin': ([(0, '#f0f4f8'), (.5, '#dde5ec'), (1, '#c9d4de')], '#1b2535'),
    'pasir': ([(0, '#f5eee4'), (.5, '#e8dccb'), (1, '#d6c6b0')], '#33261a'),
    'mint': ([(0, '#eef5f3'), (.5, '#d9e8e4'), (1, '#c3d6d1')], '#17302c'),
    'persik': ([(0, '#f9efe7'), (.5, '#f0dccd'), (1, '#e0c6b2')], '#3a2418'),
    'lavender': ([(0, '#f2f0f7'), (.5, '#e1deec'), (1, '#cdc9dc')], '#25203a'),
    'abu': ([(0, '#f2f2f1'), (.5, '#e0dfdd'), (1, '#cbcac6')], '#202020'),
}


def studio(s, name='hangat', spot=(400, 250), spot_r=470, spot_op=.55, stops=None):
    st, shc = STUDIO[name]
    s.shc = shc
    s.sweep(stops or st, spot, spot_r, spot_op)


METAL = [(0, '#f4f6f8'), (.28, '#c3cad2'), (.5, '#e9edf0'), (.78, '#a3acb7'), (1, '#8a939f')]


def rollup(s, cam, x, y, w, h, c1, c2, text, style=0, sub='Nama Usaha', op=.26):
    """Roll-up banner: kaset aluminium bertutup hitam, kain cetak tegak, batang atas."""
    metal = s.lg(METAL, 0, 0, 0, 1)
    box_shadow(s, cam, x - 18, y - 6, w + 36, 30, h + 22, 0, (.22, .12), 12, op)
    box(s, cam, x - 17, y - 6, 0, w + 34, 30, 15, color='#b7bec7', top=s.lg(METAL, 0, 0, 0, 1), front=metal, side='#8f98a3', hl=.6)
    box(s, cam, x - 20, y - 8, 0, 9, 34, 17, color='#272c33', hl=.3)
    box(s, cam, x + w + 11, y - 8, 0, 9, 34, 17, color='#272c33', hl=.3)
    box(s, cam, x, y + 6, 15, w, 1.8, h, color='#fff', art_front=banner_art(s, w, h, c1, c2, text, sub, 0), hl=.25)
    box(s, cam, x - 2, y + 4, 15 + h, w + 4, 5, 6, color='#c9d0d8', front=metal, top=s.lg(METAL, 0, 0, 0, 1), hl=.5)



# ---------------------------------------------------------------------------------------------------------
# desain tambahan pada produk
# ---------------------------------------------------------------------------------------------------------
def fold_shade(s, w, h, n=3):
    """Bayangan lipatan vertikal (n panel) di atas lembar yang dilipat."""
    o = ''
    for i in range(1, n):
        x = w * i / n
        o += '<rect x="%s" y="0" width="16" height="%s" fill="%s"/>' % (f(x - 16), f(h), s.lg([(0, '#0a1020', 0), (1, '#0a1020', .11)], 0, 0, 1, 0))
        o += '<rect x="%s" y="0" width="16" height="%s" fill="%s"/>' % (f(x), f(h), s.lg([(0, '#fff', .55), (1, '#fff', 0)], 0, 0, 1, 0))
        o += '<path d="M%s 0V%s" stroke="#0a1020" stroke-width=".7" opacity=".18"/>' % (f(x), f(h))
    return o


def qr_like(s, x, y, size, n=7, c=INK):
    cell = size / n
    o = ''
    for i in range(n):
        for j in range(n):
            corner = (i < 2 and j < 2) or (i < 2 and j > n - 3) or (i > n - 3 and j < 2)
            if corner or s.rng.random() > .52:
                o += 'M%s %sh%sv%sh-%sz' % (f(x + j * cell), f(y + i * cell), f(cell), f(cell), f(cell))
    return '<path d="%s" fill="%s"/>' % (o, c)


def bro_inside(s, pw, h, c1, c2):
    o = ''
    # panel 1: foto + judul
    o += photo(s, 0, 0, pw, h * .46, r=0)
    o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/>' % (f(pw * .1), f(h * .54), f(pw * .55), f(h * .045), c1)
    o += lines(pw * .1, h * .64, pw * .8, 5, h * .06, th=4)
    # panel 2: tiga baris ikon
    for i in range(3):
        y = h * (.1 + i * .29)
        o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/><circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".6"/>' % (
            f(pw * 1.2), f(y + h * .06), f(pw * .11), (c1, c2, TEAL)[i], f(pw * 1.2), f(y + h * .06), f(pw * .045))
        o += lines(pw * 1.38, y + h * .03, pw * .5, 3, h * .05, th=4, last=.6)
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s" opacity=".85"/>' % (f(pw * 1.1), f(y + h * .16), f(pw * .8), f(h * .012), '#dfe5ec')
    # panel 3: blok warna + ajakan
    o += '<rect x="%s" width="%s" height="%s" fill="%s"/>' % (f(pw * 2), f(pw), f(h), c1)
    o += '<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".12"/>' % (f(pw * 2.8), f(h * .1), f(pw * .5))
    o += T(pw * 2.1, h * .24, 'Hubungi', h * .075, '#fff', ls=.5)
    o += lines(pw * 2.1, h * .34, pw * .75, 4, h * .06, th=4, col='#ffffff', op=.55)
    o += '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>' % (f(pw * 2.1), f(h * .72), f(pw * .62), f(h * .13), f(h * .065), c2)
    return o


def bro_outside(s, pw, h, c1, c2):
    o = ''
    # panel 1 (lipatan dalam): teks
    o += T(pw * .1, h * .16, 'Layanan', min(h * .07, pw * .13), c1, ls=.5)
    o += lines(pw * .1, h * .26, pw * .8, 6, h * .06, th=4)
    o += photo(s, pw * .1, h * .66, pw * .8, h * .26, r=2)
    # panel 2 (belakang): alamat + kode
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(pw * 1.5), f(h * .2), f(pw * .1), c2)
    o += lines(pw * 1.2, h * .38, pw * .6, 4, h * .055, th=4, col='#b6c0cc')
    o += qr_like(s, pw * 1.32, h * .66, pw * .36, 7)
    # panel 3 (sampul)
    o += '<rect x="%s" width="%s" height="%s" fill="%s"/>' % (f(pw * 2), f(pw), f(h), s.lg([(0, lighten(c1, .1)), (1, darken(c1, .25))], 0, 0, 1, 1))
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/><circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".2"/>' % (
        f(pw * 2.68), f(h * .3), f(pw * .42), c2, f(pw * 2.68), f(h * .3), f(pw * .24))
    o += T(pw * 2.1, h * .7, 'BROSUR', min(h * .11, pw * .19), '#fff', ls=1)
    o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/>' % (f(pw * 2.1), f(h * .75), f(pw * .4), f(h * .02), c2)
    o += lines(pw * 2.1, h * .85, pw * .6, 2, h * .05, th=3.4, col='#ffffff', op=.6)
    return o


def art_print(s, w, h, c1=BLUE, c2=TEAL):
    """Hasil cetak full color: gradasi, lingkaran warna, gelombang putih, batang kontrol CMYK."""
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), s.lg([(0, c1), (1, c2)], 0, 0, 1, 1))
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(w * .72), f(h * .34), f(h * .3), ORANGE)
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".9"/>' % (f(w * .58), f(h * .5), f(h * .16), YELLOW)
    o += '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="#fff" stroke-width="%s" opacity=".5"/>' % (f(w * .72), f(h * .34), f(h * .38), f(h * .02))
    o += '<path d="M0 %sC%s %s %s %s %s %sV%sH0z" fill="#fff" opacity=".95"/>' % (f(h * .72), f(w * .25), f(h * .6), f(w * .6), f(h * .86), f(w), f(h * .7), f(h))
    o += T(w * .07, h * .2, 'FULL', h * .12, '#fff', ls=2)
    o += T(w * .07, h * .34, 'COLOR', h * .12, '#fff', ls=2)
    for i, c in enumerate(('#00AEEF', '#EC008C', '#FFF200', '#222222')):
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (f(w * (.08 + i * .09)), f(h * .88), f(w * .08), f(h * .06), c)
    o += lines(w * .6, h * .9, w * .3, 2, h * .04, th=3, col='#9aa6b4')
    return o


def art_poster(s, w, h, c1=NAVY, c2=ORANGE):
    """Poster/infografis: kepala berwarna, donat, batang, foto abu."""
    o = '<rect width="%s" height="%s" fill="#fbfbf9"/>' % (f(w), f(h))
    o += '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h * .24), c1)
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".95"/>' % (f(w * .88), f(h * .08), f(h * .2), c2)
    o += T(w * .06, h * .13, 'INFO', h * .09, '#fff', ls=2)
    o += lines(w * .06, h * .19, w * .4, 1, 1, th=h * .012, col='#fff', op=.6, last=1)
    r = h * .13
    cx, cy = w * .24, h * .5
    circ = 2 * math.pi * r
    for i, (frac, c) in enumerate(((.42, c2), (.28, BLUE), (.18, TEAL), (.12, YELLOW))):
        off = sum(x for x in (.42, .28, .18, .12)[:i]) * circ
        o += '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="%s" stroke-dasharray="%s %s" stroke-dashoffset="%s" transform="rotate(-90 %s %s)"/>' % (
            f(cx), f(cy), f(r), c, f(h * .07), f(frac * circ - 1), f(circ - frac * circ + 1), f(-off), f(cx), f(cy))
    bw = w * .055
    for i, v in enumerate((.5, .8, .6, .95, .7)):
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (f(w * .5 + i * bw * 1.5), f(h * .67 - h * .3 * v), f(bw), f(h * .3 * v), c2 if i == 3 else c1)
    o += '<path d="M%s %sH%s" stroke="#9aa4b0" stroke-width="1.2"/>' % (f(w * .5), f(h * .67), f(w * .94))
    o += photo(s, w * .06, h * .74, w * .4, h * .2)
    o += lines(w * .52, h * .76, w * .42, 5, h * .045, th=h * .016)
    return o


def report_cover(s, w, h, c1=NAVY, c2=ORANGE, title='LAPORAN'):
    o = '<rect width="%s" height="%s" fill="#fff"/>' % (f(w), f(h))
    o += '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h * .3), c1)
    o += '<rect y="%s" width="%s" height="%s" fill="%s"/>' % (f(h * .3), f(w), f(h * .025), c2)
    o += T(w * .1, h * .19, title, min(w * .14, h * .1), '#fff', ls=1)
    o += photo(s, w * .1, h * .42, w * .8, h * .26)
    o += lines(w * .1, h * .76, w * .8, 3, h * .05, th=max(3, h * .016))
    return o


def sprig(s, x, y, rot, n=7, c=GREEN, ln=120, mono=None):
    """Ranting daun kecil sebagai properti flat-lay."""
    cc = mono or c
    o = '<path d="M0 0Q%s %s %s %s" fill="none" stroke="%s" stroke-width="2.2" stroke-linecap="round"/>' % (f(ln * .3), f(-ln * .1), f(ln), f(-ln * .05), mono or darken(c, .25))
    for i in range(n):
        u = (i + 1) / (n + 1)
        px, py = ln * u, -ln * .05 * u - ln * .09 * u * (1 - u)
        sgn = 1 if i % 2 == 0 else -1
        L = ln * .16 * (1.2 - u * .5)
        col = cc if mono else (c if i % 2 == 0 else lighten(c, .18))
        o += '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s" transform="rotate(%s %s %s)"/>' % (
            f(px + L * .5), f(py - sgn * L * .5), f(L), f(L * .36), col, f(-sgn * 40), f(px), f(py))
    return '<g transform="translate(%s %s) rotate(%s)">%s</g>' % (f(x), f(y), f(rot), o)


def spiral_coils(s, cam, x, y, z, d, step=15, c='#2b3038'):
    """Kawat spiral di tepi kiri dokumen berjilid (x, z = tepi punggung atas)."""
    i = 0
    yy = 16
    while yy < d - 10:
        px, py = cam.P(x, y + yy, z)
        sc = cam.sc
        s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="none" stroke="#000" stroke-width="%s" opacity=".25" transform="rotate(-18 %s %s) translate(1.5 2.5)"/>' % (
            f(px - 1.5 * sc), f(py), f(8 * sc), f(3.8 * sc), f(2.6 * sc), f(px), f(py)))
        s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="none" stroke="%s" stroke-width="%s" transform="rotate(-18 %s %s)"/>' % (
            f(px - 1.5 * sc), f(py), f(8 * sc), f(3.8 * sc), c, f(2.3 * sc), f(px), f(py)))
        s.add('<path d="M%s %sq%s %s %s %s" stroke="#fff" stroke-width="%s" opacity=".5" fill="none" stroke-linecap="round"/>' % (
            f(px - 7 * sc), f(py - 2 * sc), f(2 * sc), f(-2.5 * sc), f(5 * sc), f(-2 * sc), f(.9 * sc)))
        yy += step


# ==== ADEGAN ====

@scene('services/cetak-banner', 'Foto produk: tiga roll-up banner cetak berdiri di studio')
def _(s):
    studio(s, 'dingin', (400, 300), 520)
    cam = Cam(ey=(.5, -.32)).fit(-20, -8, 640, 44, 450, (60, 50, 740, 565))
    rollup(s, cam, 225, 38, 170, 400, TEAL, YELLOW, 'SALE')
    rollup(s, cam, 0, 0, 170, 420, BLUE, ORANGE, 'PROMO')
    rollup(s, cam, 450, 6, 170, 430, BRICK, NAVY, 'OPEN')
    s.finish()


@scene('services/kartu-nama', 'Foto produk: tumpukan kartu nama dan holder kartu')
def _(s):
    studio(s, 'hangat', (400, 300), 500)
    cam = Cam(ey=(.42, -.52)).fit(-40, -100, 340, 300, 90, (30, 40, 770, 570))
    metal = s.lg(METAL, 0, 0, 0, 1)
    # holder kartu (belakang)
    hx, hy = 60, 215
    box_shadow(s, cam, hx, hy, 240, 80, 36, 0, (.5, .3), 8, .36)
    box(s, cam, hx, hy, 0, 240, 80, 36, color='#b6bdc6', top='#2a2f36', front=metal, side='#8c95a1', hl=.7)
    for i in range(5, -1, -1):
        c1, c2, st = (BLUE, ORANGE, 1) if i == 0 else (NAVY, ORANGE, 0)
        box(s, cam, hx + 24, hy + 14 + i * 6, 6, 192, 1.6, 68, color='#fff', art_front=card_art(s, 192, 68, c1, c2, 'Nama Usaha', st) if i == 0 else '', edge='#cfc9bd', hl=.3)
    box(s, cam, hx, hy, 0, 240, 5, 36, color='#b6bdc6', top=metal, front=metal, side='#8c95a1', hl=.7)
    # tumpukan kartu
    pe = s.paper_edge('#f8f6f1')
    box_shadow(s, cam, -30, 40, 230, 138, 34, 0, (.9, .35), 7, .32)
    box(s, cam, -30, 40, 0, 230, 138, 34, color='#fff', front=pe, side=pe, top='#fff', art_top=card_art(s, 230, 138, NAVY, ORANGE, 'Nama Usaha', 0), hl=.5)
    # kartu lepas di depan
    for cx, cy, deg, st, c1, c2 in ((120, -30, -12, 1, TEAL, YELLOW), (215, -45, 10, 2, BRICK, AMBER)):
        rc = cam.turned(cx, cy, deg)
        box_shadow(s, rc, cx - 95, cy - 57, 190, 114, 1.6, 0, (.9, .35), 4, .3)
        box(s, rc, cx - 95, cy - 57, 0, 190, 114, 1.6, color='#fff', art_top=card_art(s, 190, 114, c1, c2, 'Nama Usaha', st), edge='#d8d3c8', hl=.4)
    s.finish()


@scene('services/fotocopy', 'Foto produk: rim kertas HVS dan lembar hasil fotocopy')
def _(s):
    studio(s, 'abu', (400, 300), 500)
    cam = Cam(ey=(.42, -.5)).fit(-30, -110, 440, 340, 90, (30, 40, 770, 570))
    # rim kertas bersampul biru (belakang)
    box_shadow(s, cam, 170, 160, 260, 180, 80, 0, (.5, .3), 9, .34)
    wrap = s.lg([(0, '#4b86c4'), (1, '#2f6aa8')], 0, 0, 1, 1)
    pe = s.paper_edge('#f4f2ec')
    box(s, cam, 170, 160, 0, 260, 180, 80, color=BLUE, top=wrap, front=pe, side=pe,
        art_top='<rect x="0" y="0" width="260" height="180" fill="#ffffff" opacity=".08"/><rect x="26" y="42" width="208" height="96" rx="6" fill="#fff"/>'
                + T(130, 106, 'HVS A4', 36, BLUE, anchor='middle', ls=1) + '<rect x="42" y="114" width="176" height="5" rx="2.5" fill="#F28C28"/>'
                + '<rect x="0" y="0" width="260" height="18" fill="%s"/><rect x="0" y="162" width="260" height="18" fill="%s"/>' % (NAVY, NAVY), hl=.5)
    # tumpukan hasil fotocopy
    pe2 = s.paper_edge('#fbfaf7')
    box_shadow(s, cam, -30, 40, 240, 170, 42, 0, (.7, .3), 8, .32)
    box(s, cam, -30, 40, 0, 240, 170, 42, color='#fff', front=pe2, side=pe2, top='#fcfcfb', art_top=doc_page(s, 240, 170, '#777', '#444', 3), hl=.5)
    # lembar fotocopy tersebar di depan
    for cx, cy, z, deg, st in ((100, -50, 0, 7, 0), (215, -62, 0, -8, 1)):
        rc = cam.turned(cx, cy, deg)
        box_shadow(s, rc, cx - 95, cy - 66, 190, 132, .8, z, (.9, .35), 4, .28)
        box(s, rc, cx - 95, cy - 66, z, 190, 132, .8, color='#fff', art_top=doc_page(s, 190, 132, '#777', '#444', st), edge='#d5d1c6', hl=.3)
    s.finish()


@scene('services/cetak-buku', 'Foto produk: tumpukan buku hardcover dan buku berdiri')
def _(s):
    studio(s, 'pasir', (380, 320), 500)
    cam = Cam(ey=(-.3, -.46)).fit(-15, -10, 560, 290, 215, (30, 40, 770, 570))
    # tumpukan tiga buku
    spec = ((NAVY, ORANGE, 'BUKU', 0, 0, 36, 190, 270, 0), (BRICK, AMBER, 'PANDUAN', 2, 36, 30, 170, 250, 4), (TEAL, YELLOW, 'NOVEL', 1, 66, 26, 155, 232, -5))
    for cov, acc, ttl, st, z, h, w, d, deg in spec:
        cx, cy = w / 2, d / 2 + 10
        rc = cam.turned(cx, cy, deg) if deg else cam
        book_flat(s, rc, cx - w / 2, cy - d / 2, z, w, d, h, cov, art=cover_art(s, w, d, cov, acc, ttl, st),
                  spine_art='<rect width="%s" height="%s" fill="%s" opacity=".9"/>' % (f(d), f(h * .3), acc), shadow=(z == 0))
    # buku berdiri
    for x, y, w, d, h, cov, acc, ttl, st in ((222, 20, 116, 24, 178, BLUE, ORANGE, 'SAINS', 2), (338, 40, 122, 26, 196, BRICK, AMBER, 'ATLAS', 0), (462, 62, 130, 28, 215, GREEN, YELLOW, 'KAMUS', 3)):
        book_stand(s, cam, x, y, 0, w, d, h, cov, art=cover_art(s, w, h, cov, acc, ttl, st),
                   spine_art='<rect y="%s" width="%s" height="%s" fill="%s"/><rect y="%s" width="%s" height="%s" fill="%s"/>' % (
                       f(h * .12), f(d), f(h * .05), acc, f(h * .8), f(d), f(h * .05), acc))
    s.finish()


@scene('services/cetak-brosur', 'Foto produk: brosur lipat tiga, sisi dalam dan sisi luar')
def _(s):
    studio(s, 'dingin', (400, 300), 520)
    pw, h = 182, 250
    w = pw * 3
    flat(s, 395, 158, w, h, -2.2, art=bro_inside(s, pw, h, BLUE, ORANGE) + fold_shade(s, w, h), thick=1.8, sh=(6, 10, 6, .3))
    flat(s, 408, 430, w, h, 2.2, art=bro_outside(s, pw, h, TEAL, YELLOW) + fold_shade(s, w, h), thick=1.8, sh=(6, 10, 6, .3))
    s.finish()


def sticker_die(s, shape, color):
    """Stiker potong kontur: garis potong tipis, tepi putih, warna cetak."""
    return ('<g stroke-linejoin="round" stroke-linecap="round">'
            + shape.replace('{S}', 'fill="#cdd5de" stroke="#cdd5de" stroke-width="13"')
            + shape.replace('{S}', 'fill="#fff" stroke="#fff" stroke-width="10"')
            + shape.replace('{S}', 'fill="%s"' % color) + '</g>')


def sticker_sheet_art(s, W_, D_):
    art = '<rect width="%d" height="%d" fill="#eef1f5"/>' % (W_, D_)
    art += '<path d="M0 0H%d" stroke="#fff" stroke-width="3"/>' % W_
    art += sticker_die(s, '<circle cx="70" cy="68" r="44" {S}/>', NAVY)
    art += '<circle cx="70" cy="68" r="27" fill="none" stroke="#fff" stroke-width="3.5" opacity=".9"/><circle cx="70" cy="68" r="11" fill="%s"/>' % ORANGE
    art += sticker_die(s, '<rect x="146" y="26" width="88" height="88" rx="22" {S}/>', ORANGE)
    art += T(190, 82, 'SALE', 25, '#fff', anchor='middle', ls=1)
    art += '<polygon points="234,90 234,114 210,114" fill="#eef1f5"/><polygon points="210,114 234,90 205,95" fill="%s"/><path d="M234 90L205 95L210 114" fill="none" stroke="#c4ccd6" stroke-width="1"/>' % s.lg([(0, '#fff'), (1, '#d3dae3')], 0, 0, 1, 1)
    star = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = 46 if i % 2 == 0 else 21
        star.append((300 + r * math.cos(ang), 72 + r * math.sin(ang)))
    art += sticker_die(s, '<polygon points="%s" {S}/>' % pt(star), YELLOW)
    art += sticker_die(s, '<rect x="28" y="152" width="118" height="82" rx="14" {S}/>', TEAL)
    art += '<circle cx="62" cy="193" r="15" fill="#fff" opacity=".9"/>' + lines(86, 182, 46, 2, 16, col='#ffffff', th=5, last=.7)
    art += sticker_die(s, '<circle cx="212" cy="196" r="42" {S}/>', BRICK)
    art += '<circle cx="212" cy="196" r="28" fill="none" stroke="#fff" stroke-width="3" opacity=".85"/>' + T(212, 205, 'OK', 24, '#fff', anchor='middle')
    art += sticker_die(s, '<path d="M286 152h54a12 12 0 0 1 12 12v58a12 12 0 0 1-12 12h-54a12 12 0 0 1-12-12v-58a12 12 0 0 1 12-12z" {S}/>', GREEN)
    art += '<circle cx="313" cy="192" r="13" fill="none" stroke="#fff" stroke-width="4"/><path d="M306 193l5 5 10-11" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
    return art


def label_roll(s, cam, wx, wy, r_w, h_w, shadow=True):
    """Gulungan label berdiri (silinder) dengan stiker tercetak di sisinya."""
    px, py = cam.P(wx, wy, 0)
    sc = cam.sc
    rx, ry, hh = r_w * sc * 1.07, r_w * sc * .54, h_w * sc
    band = ''
    for i, (c, shp) in enumerate(((NAVY, 0), (ORANGE, 1), (TEAL, 0), (YELLOW, 1), (BRICK, 0))):
        dx = -rx * .78 + i * rx * .39
        curve = ry * math.sqrt(max(0, 1 - (dx / rx) ** 2))
        wd = rx * .34 * math.sqrt(max(.2, 1 - (dx / rx) ** 2))
        yy = py - hh * .78 + curve
        band += '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>' % (f(px + dx - wd / 2), f(yy), f(wd), f(hh * .5), f(wd * (.5 if shp else .16)), c)
    cyl(s, px, py, rx, ry, hh, '#f4f1ea', top='#fbfaf6', hole=.34, shadow=shadow, stripe=band)


@scene('services/cetak-sticker', 'Foto produk: lembar stiker potong kontur dan gulungan label')
def _(s):
    studio(s, 'persik', (400, 300), 500)
    cam = Cam(ey=(.4, -.55)).fit(-30, -20, 560, 285, 110, (30, 50, 770, 560))
    W_, D_ = 360, 270
    rc = cam.turned(W_ / 2, D_ / 2, -5)
    box_shadow(s, rc, 0, 0, W_, D_, 1.4, 0, (.9, .35), 5, .3)
    box(s, rc, 0, 0, 0, W_, D_, 1.4, color='#eef1f5', top='#eef1f5', art_top=sticker_sheet_art(s, W_, D_), edge='#c9d0d9', hl=.4)
    label_roll(s, cam, 470, 175, 74, 108)
    s.finish()


def envelope_art(s, w, h, c, flapc):
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), c)
    o += '<polygon points="0,0 %s,%s 0,%s" fill="%s"/>' % (f(w * .52), f(h * .55), f(h), darken(c, .06))
    o += '<polygon points="%s,0 %s,%s %s,%s" fill="%s"/>' % (f(w), f(w * .48), f(h * .55), f(w), f(h), darken(c, .09))
    o += '<polygon points="0,%s %s,%s %s,%s %s,%s" fill="%s"/>' % (f(h), f(w * .5), f(h * .42), f(w), f(h), f(w), f(h), lighten(c, .12))
    fl = [(0, 0), (w, 0), (w / 2, h * .62)]
    o += '<polygon points="%s" fill="#000" opacity=".3" filter="%s" transform="translate(0 4)"/>' % (pt(fl), s.blur(4))
    o += '<polygon points="%s" fill="%s"/>' % (pt(fl), s.lg([(0, lighten(flapc, .12)), (1, darken(flapc, .08))], 0, 0, 0, 1))
    return o


def invite_art(s, w, h, accent=TEAL, gold='#c4a14e', title='Undangan', sub='Nama & Nama'):
    o = '<rect width="%s" height="%s" fill="#fffdf8"/>' % (f(w), f(h))
    o += '<rect x="12" y="12" width="%s" height="%s" fill="none" stroke="%s" stroke-width="2"/>' % (f(w - 24), f(h - 24), gold)
    o += '<rect x="18" y="18" width="%s" height="%s" fill="none" stroke="%s" stroke-width=".8" opacity=".7"/>' % (f(w - 36), f(h - 36), gold)
    o += '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="1.6"/>' % (f(w / 2), f(h * .27), f(w * .13), gold)
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(w / 2), f(h * .27), f(w * .075), accent)
    for sg in (-1, 1):
        o += '<path d="M%s %sq%s %s %s %s" fill="none" stroke="%s" stroke-width="1.6" stroke-linecap="round"/>' % (
            f(w / 2 + sg * w * .15), f(h * .27), f(sg * w * .1), f(-h * .05), f(sg * w * .2), f(h * .02), gold)
    o += T(w / 2, h * .53, title, w * .12, accent, anchor='middle', ls=2)
    o += T(w / 2, h * .62, sub, w * .075, INK, weight='400', anchor='middle', ls=.5, fit=True)
    o += '<path d="M%s %sh%s" stroke="%s" stroke-width="1.4"/>' % (f(w * .32), f(h * .67), f(w * .36), gold)
    o += lines(w * .24, h * .74, w * .52, 3, h * .05, col='#b9c1cc', th=3.4)
    return o


@scene('services/cetak-undangan', 'Foto produk: kartu undangan dan amplop dengan ranting daun')
def _(s):
    studio(s, 'persik', (400, 300), 500)
    # kartu undangan (belakang)
    flat(s, 585, 262, 250, 345, 6, art=invite_art(s, 250, 345, TEAL), thick=2.2, sh=(7, 11, 7, .3))
    # kartu RSVP kecil
    flat(s, 655, 478, 190, 118, -9, art=card_art(s, 190, 118, TEAL, YELLOW, 'RSVP', 2), thick=1.6)
    # amplop
    flat(s, 265, 410, 400, 260, -5, art=envelope_art(s, 400, 260, '#f0e0c8', '#e9d4b4'), fill='#f0e0c8', thick=2.4, sh=(7, 11, 7, .3), r=2)
    overlay(s, 265, 410, 400, 260, -5, '<circle cx="200" cy="161" r="23" fill="%s"/>' % s.rg([(0, lighten(BRICK, .25)), (.6, BRICK), (1, darken(BRICK, .35))], .38, .35, .7)
            + '<circle cx="200" cy="161" r="14" fill="none" stroke="%s" stroke-width="2" opacity=".5"/>' % lighten(BRICK, .45)
            + '<ellipse cx="192" cy="152" rx="7" ry="4" fill="#fff" opacity=".3" transform="rotate(-30 192 152)"/>')
    # ranting daun
    s.add(sprig(s, 55, 190, -25, 8, GREEN, 150, mono='#1c2433').replace('<g ', '<g opacity=".25" filter="%s" ' % s.blur(3.5), 1).replace('transform="', 'transform="translate(7 10) ', 1))
    s.add(sprig(s, 55, 190, -25, 8, GREEN, 150))
    s.finish()


@scene('services/digital-printing', 'Foto produk: tumpukan hasil cetak full color, kipas sampel kertas, dan kartu warna')
def _(s):
    studio(s, 'lavender', (380, 330), 520)
    flat_stack(s, 320, 335, 410, 295, -4, 7, art=art_print(s, 410, 295), fill='#fff', step=1.3, jitter=.9, sh=(7, 11, 7, .32))
    # kartu warna
    chips = ''
    cols = [TEAL, BLUE, ORANGE, YELLOW, BRICK, GREEN, NAVY, ROSE, LEAF, AMBER, SKY, MINT]
    for i, c in enumerate(cols):
        chips += '<rect x="%s" y="%s" width="52" height="48" rx="3" fill="%s"/>' % (f(16 + (i % 3) * 58), f(34 + (i // 3) * 54), c)
    chips += '<rect width="182" height="24" fill="%s"/>' % NAVY + T(14, 17, 'WARNA', 14, '#fff', ls=1)
    flat(s, 655, 462, 190, 252, 8, art=chips, thick=2, sh=(6, 10, 6, .3))
    # kipas sampel kertas
    pvx, pvy = 640, 232
    for ang, c in zip((-52, -36, -20, -4, 12, 28), (TEAL, BLUE, GREEN, YELLOW, ORANGE, BRICK)):
        a = math.radians(ang)
        cx, cy = pvx + math.sin(a) * 88, pvy - math.cos(a) * 88
        flat(s, cx, cy, 64, 205, ang, art='<circle cx="32" cy="188" r="4" fill="#000" opacity=".25"/>', fill=c, thick=1.6, sh=(4, 6, 4, .26), r=2.5, light=.18)
    s.add('<circle cx="%s" cy="%s" r="10" fill="#000" opacity=".3" filter="%s"/><circle cx="%s" cy="%s" r="9" fill="%s"/><circle cx="%s" cy="%s" r="3.5" fill="#6f7a88"/>' % (
        f(pvx + 2), f(pvy + 4), s.blur(2.5), f(pvx), f(pvy), s.rg([(0, '#fff'), (.6, '#b3bcc7'), (1, '#7d8794')], .35, .3, .7), f(pvx), f(pvy)))
    s.finish()


@scene('services/jilid-buku', 'Foto produk: laporan berjilid spiral di atas skripsi hardcover')
def _(s):
    studio(s, 'dingin', (400, 300), 520)
    cam = Cam(ey=(-.3, -.5)).fit(-30, -30, 520, 330, 70, (30, 50, 770, 570))
    # hardcover (bawah)
    W1, D1, H1 = 250, 330, 36
    book_flat(s, cam, 0, 0, 0, W1, D1, H1, NAVY, art=cover_art(s, W1, D1, NAVY, '#d9b45a', 'SKRIPSI', 3, ink='#d9b45a'),
              spine_art='<rect width="%s" height="%s" fill="#d9b45a" opacity=".9"/>' % (f(D1), f(H1 * .25)))
    # laporan spiral (atas, miring)
    cx, cy = 130, 175
    rc = cam.turned(cx, cy, 5)
    W2, D2, H2 = 214, 290, 14
    pe = s.paper_edge('#f6f4ee')
    x2, y2, z2 = cx - W2 / 2 + 6, cy - D2 / 2 - 6, H1
    box_shadow(s, rc, x2, y2, W2, D2, H2, z2, (.4, .2), 5, .3)
    box(s, rc, x2, y2, z2, W2, D2, H2, color='#fff', top='#fff', front=pe, side=pe, art_top=report_cover(s, W2, D2, ORANGE, NAVY, 'LAPORAN') + sheen(s, W2, D2, .38), hl=.5)
    spiral_coils(s, rc, x2, y2, z2 + H2, D2)
    # laporan spiral kedua di samping
    cx2, cy2 = 400, 165
    rc2 = cam.turned(cx2, cy2, -7)
    W3, D3, H3 = 200, 275, 20
    x3, y3 = cx2 - W3 / 2, cy2 - D3 / 2
    box_shadow(s, rc2, x3, y3, W3, D3, H3, 0, (.5, .25), 6, .32)
    box(s, rc2, x3, y3, 0, W3, D3, H3, color='#fff', front=pe, side=pe, art_top=report_cover(s, W3, D3, TEAL, YELLOW, 'MAKALAH') + sheen(s, W3, D3, .3), hl=.5)
    spiral_coils(s, rc2, x3, y3, H3, D3)
    s.finish()


def gloss_film(s, W, H, r=12, strong=1.0):
    """Lapisan film laminasi: pita kilap diagonal, garis segel, tepi bening."""
    cl = s.clip(0, 0, W, H, r)
    g1 = s.lg([(0, '#fff', 0), (.5, '#fff', .5 * strong), (1, '#fff', 0)], 0, 0, 1, 0)
    g2 = s.lg([(0, '#fff', 0), (.5, '#fff', .75 * strong), (1, '#fff', 0)], 0, 0, 1, 0)
    sl = H * .55
    o = '<g clip-path="%s">' % cl
    o += '<polygon points="%s" fill="%s"/>' % (pt([(W * .10, 0), (W * .46, 0), (W * .46 - sl, H), (W * .10 - sl, H)]), g1)
    o += '<polygon points="%s" fill="%s"/>' % (pt([(W * .52, 0), (W * .575, 0), (W * .575 - sl, H), (W * .52 - sl, H)]), g2)
    o += '<polygon points="%s" fill="%s"/>' % (pt([(W * .94, 0), (W, 0), (W, H * .2), (W * .8, H)]), g1)
    o += '</g>'
    o += '<rect x="1" y="1" width="%s" height="%s" rx="%s" fill="none" stroke="#fff" stroke-width="2" opacity=".9"/>' % (f(W - 2), f(H - 2), f(r))
    o += '<rect x="9" y="9" width="%s" height="%s" rx="%s" fill="none" stroke="#9fb7cb" stroke-width=".8" opacity=".7"/>' % (f(W - 18), f(H - 18), f(r * .6))
    return o


def laminated(s, cx, cy, w, h, rot, art, pad=11, r=12, sh=(8, 13, 8, .3), strong=1.0):
    W, H = w + 2 * pad, h + 2 * pad
    flat(s, cx, cy, W, H, rot, fill='#f2f8fc', edge='#a9c0d1', thick=2.6, r=r, sh=sh, light=.12)
    flat(s, cx, cy, w, h, rot, art=art, thick=.2, sh=None, r=2, light=0)
    overlay(s, cx, cy, W, H, rot, gloss_film(s, W, H, r, strong))


def id_card_art(s, w, h, c1=NAVY, c2=ORANGE, title='KARTU'):
    o = '<rect width="%s" height="%s" fill="#fff"/><rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), f(w), f(h * .24), c1)
    o += T(w * .06, h * .17, title, h * .13, '#fff', ls=1) + '<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(w * .9), f(h * .12), f(h * .06), c2)
    o += photo(s, w * .06, h * .34, w * .3, h * .5, r=2)
    o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/>' % (f(w * .44), f(h * .36), f(w * .3), f(h * .07), c2)
    o += lines(w * .44, h * .56, w * .48, 3, h * .1, th=max(2.5, h * .04), col='#b4bdc9')
    return o


@scene('services/laminating', 'Foto produk: dokumen dan kartu yang dilaminasi mengilap dengan gulungan film')
def _(s):
    studio(s, 'mint', (380, 300), 520)
    laminated(s, 285, 300, 320, 440, -5, doc_page(s, 320, 440, ORANGE, NAVY, 0), strong=1.1)
    laminated(s, 625, 165, 210, 132, 8, id_card_art(s, 210, 132, NAVY, ORANGE), pad=9, r=11)
    laminated(s, 650, 335, 210, 132, -6, id_card_art(s, 210, 132, TEAL, YELLOW, 'ID'), pad=9, r=11)
    tube(s, 500, 520, 745, 488, 27, c='#e6f1f8', inner='#a9c3d6', stripe=BLUE)
    s.finish()


def art_blueprint(s, w, h):
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), s.lg([(0, '#2a62a0'), (1, '#173B63')], 0, 0, 1, 1))
    d = ''
    for x in range(0, int(w), 24):
        d += 'M%d 0V%s' % (x, f(h))
    for y in range(0, int(h), 24):
        d += 'M0 %dH%s' % (y, f(w))
    o += '<path d="%s" stroke="#fff" stroke-width=".7" opacity=".16" fill="none"/>' % d
    o += '<path d="M40 40H%s V%s H40Z M%s 40V%s M40 %s H%s M%s %sV%s M%s %s H%s" fill="none" stroke="#fff" stroke-width="4" stroke-linejoin="round"/>' % (
        f(w * .74), f(h * .74), f(w * .36), f(h * .74), f(h * .42), f(w * .36), f(w * .56), f(h * .42), f(h * .74), f(w * .56), f(h * .58), f(w * .74))
    o += '<path d="M%s %sa30 30 0 0 1 30 -30 M%s %sa28 28 0 0 0 -28 -28" fill="none" stroke="#fff" stroke-width="1.6" opacity=".85"/>' % (f(w * .36 - 30), f(h * .42), f(w * .56), f(h * .42 + 2))
    o += '<path d="M40 %sH%s M40 %sv10 M%s %sv10" stroke="#f6c935" stroke-width="1.6"/>' % (f(h * .82), f(w * .74), f(h * .82 - 5), f(w * .74), f(h * .82 - 5))
    o += '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="3"/>' % (f(w * .2), f(h * .26), f(h * .09), ORANGE)
    o += '<rect x="%s" y="%s" width="%s" height="%s" fill="#fff" opacity=".92"/>' % (f(w * .78), f(h * .66), f(w * .19), f(h * .28))
    o += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (f(w * .78), f(h * .66), f(w * .19), f(h * .07), ORANGE)
    o += lines(w * .8, h * .79, w * .15, 4, h * .035, col='#8a9bb0', th=2.6)
    return o


@scene('services/print-a0', 'Foto produk: gulungan poster A0 dan denah biru yang dibuka di atas meja')
def _(s):
    studio(s, 'dingin', (420, 300), 540)
    w, h = 480, 340
    flat(s, 175 + w / 2, 250, w, h, -1.2, art=art_blueprint(s, w, h)
         + '<rect width="70" height="%d" fill="%s"/>' % (h, s.lg([(0, '#000', .4), (1, '#000', 0)], 0, 0, 1, 0))
         + '<rect x="70" width="8" height="%d" fill="%s"/>' % (h, s.lg([(0, '#fff', .18), (1, '#fff', 0)], 0, 0, 1, 0)), fill='#173B63', thick=1.2, sh=(7, 11, 7, .3), light=.1, edge='#10294a')
    tube(s, 175, 70, 175, 432, 31, c='#f0ede5', inner='#c9c3b3', stripe=ORANGE)
    tube(s, 90, 520, 560, 486, 25, c='#f4f2ea', inner='#cfc8b6', stripe=BLUE)
    tube(s, 250, 570, 725, 540, 22, c='#d9c3a0', inner='#a78d63', stripe=NAVY)
    s.finish()


@scene('services/print-a3', 'Foto produk: poster A3 berwarna di meja dengan penggaris, pulpen, dan lembar A4')
def _(s):
    studio(s, 'pasir', (400, 280), 520)
    flat(s, 385, 250, 520, 368, -3, art=art_poster(s, 520, 368, NAVY, ORANGE), thick=2, sh=(8, 13, 8, .3))
    flat(s, 612, 408, 210, 297, 6, art=doc_page(s, 210, 297, TEAL, NAVY, 3), thick=1.6, sh=(6, 10, 6, .3))
    ruler(s, 265, 553, 410, -1.5)
    pen(s, 120, 470, 200, -34, c=BLUE, th=9)
    s.finish()


@scene('services/print-a4', 'Foto produk: tiga lembar dokumen A4 berwarna dengan klip kertas dan pulpen')
def _(s):
    studio(s, 'persik', (400, 300), 520)
    flat_stack(s, 400, 305, 262, 370, 0, 5, fill='#fff', step=1.5, jitter=1.2, sh=(7, 11, 7, .3))
    flat(s, 235, 300, 262, 370, -9, art=doc_page(s, 262, 370, BLUE, NAVY, 1), thick=1.8, sh=(7, 11, 7, .3))
    flat(s, 565, 300, 262, 370, 10, art=doc_page(s, 262, 370, ORANGE, NAVY, 2), thick=1.8, sh=(7, 11, 7, .3))
    flat(s, 400, 285, 262, 370, 1.5, art=doc_page(s, 262, 370, TEAL, NAVY, 0), thick=1.8, sh=(7, 11, 7, .3))
    paperclip(s, 462, 128, 4, 1.7)
    pen(s, 410, 548, 230, 3, c=ORANGE, th=10)
    s.finish()


# ---------------------------------------------------------------------------------------------------------
# PORTOFOLIO
# ---------------------------------------------------------------------------------------------------------
def wall_floor(s, name='abu', y_floor=505, spot=(400, 250)):
    """Latar dinding polos + lantai lembut dengan plint, untuk benda yang digantung/bersandar."""
    studio(s, name, spot, 560, .6)
    s.add('<rect y="%s" width="%d" height="%s" fill="%s"/>' % (f(y_floor), s.w, f(s.h - y_floor), s.lg([(0, '#000', .10), (.25, '#000', .05), (1, '#000', .16)], 0, 0, 0, 1)))
    s.add('<rect y="%s" width="%d" height="9" fill="%s"/>' % (f(y_floor - 9), s.w, s.lg([(0, '#fff', .35), (1, '#000', .06)], 0, 0, 0, 1)))
    s.add('<rect y="%s" width="%d" height="14" fill="%s" filter="%s"/>' % (f(y_floor), s.w, '#000', s.blur(7)) if False else '')
    s.add('<rect y="%s" width="%d" height="22" fill="%s"/>' % (f(y_floor), s.w, s.lg([(0, '#000', .18), (1, '#000', 0)], 0, 0, 0, 1)))


def grommet(s, x, y, r=7):
    return ('<circle cx="%s" cy="%s" r="%s" fill="#000" opacity=".28" filter="%s" transform="translate(1.5 2.5)"/>'
            '<circle cx="%s" cy="%s" r="%s" fill="%s"/><circle cx="%s" cy="%s" r="%s" fill="#3a4049"/><circle cx="%s" cy="%s" r="%s" fill="#000" opacity=".35"/>') % (
        f(x), f(y), f(r), s.blur(1.6), f(x), f(y), f(r), s.rg([(0, '#fff'), (.55, '#b8c0ca'), (1, '#7c8591')], .35, .3, .75),
        f(x), f(y), f(r * .46), f(x + .8), f(y + 1), f(r * .3))


@scene('portfolio/banner-grand-opening', 'Foto produk: spanduk vinyl grand opening tergantung di dinding dengan mata ayam dan tali')
def _(s):
    wall_floor(s, 'dingin', 515, (400, 250))
    bx, by, bw, bh = 62, 170, 676, 270
    d = 'M%s %sQ%s %s %s %sL%s %sQ%s %s %s %sZ' % (bx, by + 2, bx + bw / 2, by + 11, bx + bw, by + 2, bx + bw, by + bh - 4, bx + bw / 2, by + bh + 7, bx, by + bh - 4)
    poly = [(bx, by), (bx + bw, by), (bx + bw, by + bh), (bx, by + bh)]
    s.shadow(poly, 24, .2, 12, 24)
    s.shadow(poly, 9, .3, 7, 14)
    s.shadow(poly, 2, .35, 1, 2)
    wave = s.lg([(0, '#000', .03), (.1, '#fff', .07), (.22, '#000', .07), (.36, '#fff', .07), (.5, '#000', .05), (.64, '#fff', .07), (.78, '#000', .07), (.9, '#fff', .06), (1, '#000', .04)], 0, 0, 1, .1)
    shade = s.lg([(0, '#fff', .16), (.15, '#fff', 0), (.8, '#000', 0), (1, '#000', .16)], 0, 0, 0, 1)
    s.add('<g clip-path="%s"><g transform="translate(%s %s)">%s<rect width="%s" height="%s" fill="%s"/><rect width="%s" height="%s" fill="%s"/>'
          '<path d="M10 11H%s M10 %sH%s" stroke="#fff" stroke-width="1.2" stroke-dasharray="5 4" opacity=".6" fill="none"/></g></g>' % (
              s.clip_path(d), bx, by, banner_art(s, bw, bh + 8, BRICK, YELLOW, 'GRAND OPENING', 'Nama Usaha', 1), f(bw), f(bh + 8), wave, f(bw), f(bh + 8), shade, f(bw - 10), f(bh - 8), f(bw - 10)))
    s.add('<path d="%s" fill="none" stroke="#fff" stroke-width="1" opacity=".35"/>' % d)
    for gx, gy in ((bx + 15, by + 16), (bx + bw - 15, by + 16), (bx + 15, by + bh - 14), (bx + bw - 15, by + bh - 14)):
        s.add(grommet(s, gx, gy))
    for gx in (bx + 15, bx + bw - 15):
        s.add('<path d="M%s %sQ%s %s %s %s" fill="none" stroke="#000" stroke-width="3" opacity=".22" transform="translate(3 4)" filter="%s"/>' % (f(gx), f(by + 12), f(gx + 8), f(by - 40), f(gx), f(by - 100), s.blur(2)))
        s.add('<path d="M%s %sQ%s %s %s %s" fill="none" stroke="#efe6d2" stroke-width="3" stroke-linecap="round"/>' % (f(gx), f(by + 12), f(gx + 8), f(by - 40), f(gx), f(by - 100)))
        s.add(grommet(s, gx, by - 100, 5))
    s.finish()


def clinic_art(s, w, h, c1=TEAL, c2=BLUE, variant=0):
    inv = variant == 1
    bg = c1 if inv else '#fff'
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), s.lg([(0, lighten(c1, .08)), (1, darken(c1, .2))], 0, 0, 1, 1) if inv else bg)
    if not inv:
        o += '<rect width="%s" height="%s" fill="%s"/><circle cx="%s" cy="0" r="%s" fill="#fff" opacity=".12"/>' % (f(w), f(h * .4), s.lg([(0, lighten(c1, .08)), (1, darken(c1, .12))], 0, 0, 1, 1), f(w * .9), f(w * .55))
    ink = '#fff' if inv else c1
    cy = h * .19
    o += '<circle cx="%s" cy="%s" r="%s" fill="#fff"/>' % (f(w / 2), f(cy), f(w * .17))
    o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/><rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s"/>' % (
        f(w / 2 - w * .12), f(cy - w * .035), f(w * .24), f(w * .07), c1 if not inv else darken(c1, .1),
        f(w / 2 - w * .035), f(cy - w * .12), f(w * .07), f(w * .24), c1 if not inv else darken(c1, .1))
    o += T(w / 2, h * .52, 'KLINIK', w * .17, ink, anchor='middle', ls=2)
    o += T(w / 2, h * .6, 'Sehat Sentosa', w * .1, c2 if not inv else '#fff', anchor='middle', weight='500', op=.95)
    if not inv:
        o += photo(s, w * .1, h * .66, w * .8, h * .17, r=2)
        o += '<rect x="0" y="%s" width="%s" height="%s" fill="%s"/>' % (f(h * .91), f(w), f(h * .09), c2)
    else:
        o += lines(w * .12, h * .7, w * .76, 4, h * .05, col='#ffffff', th=3.4, op=.6)
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"/>' % (f(w * .12), f(h * .9), f(w * .5), f(h * .05), f(h * .025), YELLOW)
    return o


def glass_panel(s, cam, x, y, z, w, h, op=.22):
    """Panel akrilik bening tegak (tampak depan)."""
    P_ = [cam.P(x, y, z), cam.P(x + w, y, z), cam.P(x + w, y, z + h), cam.P(x, y, z + h)]
    g = s.lg([(0, '#fff', .55), (.5, '#fff', op), (1, '#fff', .08)], 0, 0, 1, 1)
    s.add('<polygon points="%s" fill="%s" stroke="#fff" stroke-opacity=".8" stroke-width="1.3"/>' % (pt(P_), g))
    s.add('<path d="M%s %sL%s %s" stroke="#fff" stroke-width="2.4" opacity=".85" fill="none"/>' % (f(P_[3][0]), f(P_[3][1]), f(P_[2][0]), f(P_[2][1])))
    s.add('<path d="M%s %sL%s %s" stroke="#7b94a8" stroke-width="1" opacity=".5" fill="none"/>' % (f(P_[0][0]), f(P_[0][1]), f(P_[1][0]), f(P_[1][1])))


@scene('portfolio/brosur-klinik', 'Foto produk: brosur klinik bernuansa hijau-biru di dudukan akrilik dan brosur lipat dua')
def _(s):
    studio(s, 'mint', (400, 280), 520)
    cam = Cam(ey=(.5, -.36)).fit(-40, -190, 540, 70, 255, (30, 30, 770, 570), bias=(0, 8))
    # brosur lipat dua tergeletak di depan
    rc = cam.turned(150, -100, -7)
    box_shadow(s, rc, 0, -190, 300, 180, 1.6, 0, (.9, .3), 5, .3)
    pe = s.paper_edge('#f4f2ec')
    art = '<rect width="300" height="180" fill="#fff"/>' + '<rect width="150" height="180" fill="%s"/>' % TEAL + '<circle cx="75" cy="64" r="34" fill="#fff"/>' + \
        '<rect x="57" y="58" width="36" height="12" rx="2" fill="%s"/><rect x="69" y="46" width="12" height="36" rx="2" fill="%s"/>' % (TEAL, TEAL) + \
        T(75, 134, 'KLINIK', 26, '#fff', anchor='middle', ls=2) + photo(s, 164, 14, 122, 70, r=2) + '<rect x="166" y="98" width="72" height="9" rx="2" fill="%s"/>' % BLUE + \
        lines(166, 120, 120, 4, 15, th=4.2) + fold_shade(s, 300, 180, 2)
    box(s, rc, 0, -190, 0, 300, 180, 1.6, color='#fff', art_top=art, edge='#d3cfc3', hl=.4)
    # dudukan akrilik + tiga brosur berdiri
    base = s.lg([(0, '#eef4f8'), (1, '#c9d7e2')], 0, 0, 1, 1)
    box_shadow(s, cam, -14, -12, 552, 80, 8, 0, (.4, .3), 8, .3)
    box(s, cam, -14, -12, 0, 552, 80, 8, color='#dfe9f1', top=base, front='#d4e0ea', side='#b9c9d7', hl=.6)
    for i, (c1, c2, v) in enumerate(((TEAL, BLUE, 0), (BLUE, TEAL, 1), (TEAL, ORANGE, 0))):
        x = i * 182
        box(s, cam, x, 20, 8, 156, 2.2, 244, color='#fff', art_front=clinic_art(s, 156, 244, c1, c2, v), hl=.3, edge='#c9ced6')
    for i in range(3):
        glass_panel(s, cam, i * 182 - 8, -10, 8, 172, 62)
    s.finish()


def yasin_cover(s, w, h, c=None):
    c = c or '#1f6b45'
    gold = '#d9b45a'
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), s.lg([(0, lighten(c, .1)), (1, darken(c, .25))], 0, 0, 1, 1))
    o += '<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="2"/>' % (f(w * .07), f(w * .07), f(w * .86), f(h - w * .14), gold)
    o += '<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="1" opacity=".7"/>' % (f(w * .1), f(w * .1), f(w * .8), f(h - w * .2), gold)
    cx, cy, r = w / 2, h * .38, w * .27
    for a in (0, 45):
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="2" transform="rotate(%s %s %s)"/>' % (f(cx - r * .72), f(cy - r * .72), f(r * 1.44), f(r * 1.44), gold, a, f(cx), f(cy))
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".95"/><circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(cx), f(cy), f(r * .32), gold, f(cx), f(cy), f(r * .16), darken(c, .3))
    o += T(cx, h * .76, 'YASIN', w * .17, gold, anchor='middle', ls=3)
    o += '<path d="M%s %sH%s" stroke="%s" stroke-width="1.6"/>' % (f(w * .3), f(h * .82), f(w * .7), gold)
    return o


@scene('portfolio/buku-yasin', 'Foto produk: buku Yasin sampul hijau berhias emas, bertumpuk dan berdiri, dengan untaian manik')
def _(s):
    studio(s, 'pasir', (380, 310), 520)
    cam = Cam(ey=(-.3, -.46)).fit(-30, -125, 450, 250, 165, (30, 30, 770, 570))
    gold = '#d9b45a'
    sp = lambda wd, hh: '<rect width="%s" height="%s" fill="%s" opacity=".9"/>' % (f(wd), f(hh * .32), gold)
    for (z, deg, w, d, h, c) in ((0, 0, 150, 212, 24, '#1f6b45'), (24, 5, 146, 206, 22, '#25805a'), (46, -4, 142, 202, 22, '#1d5f45')):
        cx, cy = 90, 120
        rc = cam.turned(cx, cy, deg) if deg else cam
        book_flat(s, rc, cx - w / 2, cy - d / 2, z, w, d, h, c, art=yasin_cover(s, w, d, c), spine_art=sp(d, h), shadow=(z == 0), bt=2.2)
    for x, y in ((205, 40), (322, 70)):
        book_stand(s, cam, x, y, 0, 112, 25, 158, '#1f6b45', art=yasin_cover(s, 112, 158),
                   spine_art='<rect y="%s" width="25" height="7" fill="%s"/><rect y="%s" width="25" height="7" fill="%s"/>' % (f(158 * .14), gold, f(158 * .78), gold))
    # untaian manik
    pts_ = []
    for i in range(33):
        u = i / 32
        pts_.append((cam.P(120 + u * 270, -70 - 40 * math.sin(u * math.pi), 1.6)))
    s.shadow([(x, y + 3) for x, y in pts_] + [(x + 1, y + 6) for x, y in reversed(pts_)], 3, .28)
    for i, (x, y) in enumerate(pts_):
        s.add('<circle cx="%s" cy="%s" r="5.6" fill="%s"/>' % (f(x), f(y - 4), s.rg([(0, lighten('#a8672b', .55)), (.5, '#8a4f1e'), (1, '#4d2a0e')], .35, .3, .75)))
    s.finish()


@scene('portfolio/jilid-skripsi', 'Foto produk: tiga skripsi hardcover berhuruf emas berdiri dan satu tergeletak')
def _(s):
    studio(s, 'dingin', (400, 300), 520)
    cam = Cam(ey=(-.3, -.46)).fit(-20, -270, 600, 170, 250, (30, 30, 770, 570))
    gold = '#d9b45a'
    spine = lambda d, h: ('<rect y="%s" width="%s" height="%s" fill="%s"/><rect y="%s" width="%s" height="%s" fill="%s"/><g transform="translate(%s %s) rotate(90)">%s</g>' % (
        f(h * .08), f(d), f(h * .03), gold, f(h * .89), f(d), f(h * .03), gold, f(d / 2), f(h * .5), T(0, d * .18, 'SKRIPSI', d * .46, gold, anchor='middle', ls=1)))
    for x, y, c in ((410, 80, '#1f5d3d'), (205, 60, '#7a2a2a'), (0, 40, NAVY)):
        book_stand(s, cam, x, y, 0, 176, 36, 238, c, art=cover_art(s, 176, 238, c, gold, 'SKRIPSI', 3, ink=gold), spine_art=spine(36, 238))
    # satu tergeletak di depan
    cx, cy = 300, -105
    rc = cam.turned(cx, cy, -6)
    w, d, h = 180, 240, 30
    book_flat(s, rc, cx - w / 2, cy - d / 2, 0, w, d, h, NAVY, art=cover_art(s, w, d, NAVY, gold, 'SKRIPSI', 3, ink=gold),
              spine_art='<rect width="%s" height="%s" fill="%s" opacity=".9"/>' % (f(d), f(h * .28), gold), bt=3)
    s.finish()


def card_back(s, w, h, c1=NAVY, c2=ORANGE):
    o = '<rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), s.lg([(0, lighten(c1, .1)), (1, darken(c1, .2))], 0, 0, 1, 1))
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/><circle cx="%s" cy="%s" r="%s" fill="#fff" opacity=".85"/>' % (f(w / 2), f(h * .42), f(h * .2), c2, f(w / 2), f(h * .42), f(h * .09))
    o += lines(w * .36, h * .78, w * .28, 2, h * .08, col='#ffffff', th=max(2, h * .028), op=.55)
    return o


@scene('portfolio/kartu-nama-korporat', 'Foto produk: kartu nama korporat tersusun berundak dengan tumpukan kartu dan pulpen')
def _(s):
    studio(s, 'dingin', (400, 290), 520)
    cw, ch = 262, 156
    spec = ((175, 120, -6, 'b', NAVY, ORANGE, 0), (255, 233, 4, 'f', NAVY, ORANGE, 1), (335, 346, -4, 'f', TEAL, YELLOW, 2), (415, 459, 6, 'f', NAVY, ORANGE, 0))
    for cx, cy, rot, side, c1, c2, st in spec:
        art = card_back(s, cw, ch, c1, c2) if side == 'b' else card_art(s, cw, ch, c1, c2, 'Nama Usaha', st)
        flat(s, cx, cy, cw, ch, rot, art=art, fill='#fff', thick=2.2, sh=(6, 11, 6, .3), light=.16, gloss=.0)
    flat_stack(s, 625, 175, 232, 138, 5, 12, art=card_art(s, 232, 138, TEAL, YELLOW, 'Nama Usaha', 2), fill='#fff', step=1.4, jitter=.6, sh=(6, 10, 6, .3))
    pen(s, 640, 430, 220, -48, c=NAVY, th=9)
    s.finish()


def art_floorplan(s, w, h):
    o = '<rect width="%s" height="%s" fill="#f8fafc"/><rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), f(w), f(h * .12), NAVY)
    o += T(w * .04, h * .085, 'DENAH', h * .065, '#fff', ls=3) + '<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(w * .95), f(h * .06), f(h * .04), ORANGE)
    x0, y0, x1, y1 = w * .05, h * .2, w * .72, h * .93
    xa, xb, ya = w * .30, w * .52, y0 + (y1 - y0) * .46
    rooms = ((x0, y0, xa, ya, '#dbe8f5'), (xa, y0, x1, ya, '#fbe9d0'), (x0, ya, xb, y1, '#d9efe5'), (xb, ya, x1, y1, '#f3ded8'))
    for a, b, c, d, col in rooms:
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (f(a), f(b), f(c - a), f(d - b), col)
    o += '<path d="M%s %sH%s V%s H%s Z M%s %sV%s M%s %sH%s M%s %sV%s" fill="none" stroke="%s" stroke-width="5" stroke-linejoin="round"/>' % (
        f(x0), f(y0), f(x1), f(y1), f(x0), f(xa), f(y0), f(ya - 40), f(x0), f(ya), f(xb - 36), f(xb), f(ya + 40), f(y1), NAVY)
    o += '<path d="M%s %sa34 34 0 0 1 34 34" fill="none" stroke="%s" stroke-width="1.6"/>' % (f(xa - 0), f(ya - 40 + 0), BLUE)
    for x, y, ww, hh in ((x0 + 18, y0 + 20, 70, 44), (x1 - 100, y0 + 24, 70, 40), (x0 + 24, y1 - 70, 80, 46)):
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="3" fill="#fff" stroke="%s" stroke-width="1.6"/>' % (f(x), f(y), f(ww), f(hh), '#8aa0b8')
    o += '<circle cx="%s" cy="%s" r="%s" fill="#fff" stroke="%s" stroke-width="1.6"/>' % (f(x1 - 70), f(y1 - 60), f(h * .06), '#8aa0b8')
    for i, c in enumerate(('#dbe8f5', '#fbe9d0', '#d9efe5', '#f3ded8')):
        yy = h * (.24 + i * .1)
        o += '<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="%s" stroke="#9db0c4" stroke-width="1"/>' % (f(w * .77), f(yy), f(w * .05), f(h * .05), c)
        o += lines(w * .84, yy + h * .025, w * .12, 1, 1, th=h * .016, col='#9aa8b8', last=1)
    o += '<polygon points="%s" fill="%s"/>' % (pt([(w * .87, h * .8), (w * .9, h * .9), (w * .87, h * .87), (w * .84, h * .9)]), ORANGE)
    return o


@scene('portfolio/poster-denah-a0', 'Foto produk: poster denah A0 terpasang di dinding dengan gulungan poster bersandar')
def _(s):
    wall_floor(s, 'hangat', 520, (330, 250))
    bx, by, bw, bh = 62, 78, 560, 396
    poly = [(bx, by), (bx + bw, by), (bx + bw, by + bh), (bx, by + bh)]
    s.shadow(poly, 22, .2, 12, 22)
    s.shadow(poly, 8, .3, 6, 12)
    s.shadow(poly, 1.8, .4, 1, 1.5)
    s.add('<rect x="%s" y="%s" width="%s" height="%s" fill="#fff"/>' % (f(bx), f(by), f(bw), f(bh)))
    s.add('<g transform="translate(%s %s)">%s<rect width="%s" height="%s" fill="%s"/></g>' % (
        bx, by, art_floorplan(s, bw, bh), f(bw), f(bh), s.lg([(0, '#fff', .16), (.4, '#fff', 0), (1, '#000', .1)], 0, 0, 1, 1)))
    s.add('<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="#fff" stroke-width="1.4" opacity=".7"/>' % (f(bx), f(by), f(bw), f(bh)))
    for px, py in ((bx + 14, by + 14), (bx + bw - 14, by + 14), (bx + 14, by + bh - 14), (bx + bw - 14, by + bh - 14)):
        s.add('<circle cx="%s" cy="%s" r="6" fill="#000" opacity=".3" filter="%s" transform="translate(2 3)"/><circle cx="%s" cy="%s" r="6" fill="%s"/>' % (
            f(px), f(py), s.blur(1.5), f(px), f(py), s.rg([(0, lighten(ORANGE, .6)), (.55, ORANGE), (1, darken(ORANGE, .35))], .35, .3, .75)))
    for x1, y1, x2, y2, r, c, st in ((648, 574, 664, 282, 20, '#f4f2ea', ORANGE), (692, 578, 708, 306, 18, '#d9c3a0', NAVY), (738, 572, 748, 330, 17, '#f4f2ea', BLUE)):
        s.ellipse_shadow(x1 + 5, y1 + 3, r * 1.3, r * .3, 5, .35)
        tube(s, x1, y1, x2, y2, r, c=c, inner=darken(c, .12), stripe=st, shadow=False)
    s.finish()


def kraft_gradient(s):
    return s.lg([(0, '#d6ae7c'), (1, '#bb915e')], 0, 0, 1, 1)


def round_sticker(s, r, c1, c2, text='ASLI'):
    o = '<circle r="%s" fill="#cdd5de"/><circle r="%s" fill="#fff"/><circle r="%s" fill="%s"/>' % (f(r + 4.5), f(r + 3), f(r), c1)
    o += '<circle r="%s" fill="none" stroke="#fff" stroke-width="%s" opacity=".85"/>' % (f(r * .72), f(max(1.2, r * .05)))
    o += T(0, r * .16, text, r * .38, '#fff', anchor='middle', ls=.5)
    o += '<circle cy="%s" r="%s" fill="%s"/>' % (f(-r * .42), f(r * .1), c2)
    return o


@scene('portfolio/sticker-kemasan', 'Foto produk: stiker label pada kotak kraft, kantong kraft, dan toples')
def _(s):
    studio(s, 'persik', (380, 300), 520)
    cam = Cam(ey=(.45, -.4)).fit(-20, -70, 560, 215, 200, (30, 40, 770, 560))
    kr = kraft_gradient(s)
    # kotak kraft
    box_shadow(s, cam, 0, 40, 235, 170, 122, 0, (.5, .3), 10, .34)
    top_art = '<rect x="96" width="44" height="170" fill="#ead9b4"/><rect x="96" width="44" height="170" fill="%s"/><path d="M0 85H235" stroke="#000" stroke-width="1.2" opacity=".18"/>' % s.lg([(0, '#fff', .4), (1, '#fff', 0)], 0, 0, 1, 1)
    front_art = '<g transform="translate(117 60)">%s</g>' % round_sticker(s, 38, NAVY, ORANGE) + lines(50, 108, 135, 1, 1, th=3, col='#8a6a42', last=1) + \
                '<rect x="196" y="102" width="26" height="9" rx="2" fill="#8a6a42" opacity=".5"/>'
    box(s, cam, 0, 40, 0, 235, 170, 122, color='#c9a272', top=kr, front=kr, side='#a9804d', art_top=top_art, art_front=front_art, hl=.5)
    # kantong kraft
    box_shadow(s, cam, 290, 70, 142, 46, 196, 0, (.4, .25), 10, .3)
    pouch = '<rect y="0" width="142" height="26" fill="#a9804d" opacity=".55"/><path d="M0 36H142" stroke="#fff" stroke-width="1.6" opacity=".6" stroke-dasharray="3 3"/>' + \
            '<rect x="22" y="84" width="98" height="78" rx="9" fill="#fff"/><circle cx="71" cy="112" r="15" fill="%s"/><circle cx="71" cy="112" r="6" fill="#fff" opacity=".85"/>' % TEAL + \
            T(71, 148, 'Nama Usaha', 15, INK, anchor='middle') + lines(34, 156, 74, 1, 1, col='#c3cad3', th=2.4, last=1)
    box(s, cam, 290, 70, 0, 142, 46, 196, color='#c9a272', top=kr, front=kr, side='#a9804d', art_front=pouch, hl=.5)
    # toples
    jx, jy = cam.P(505, 105, 0)
    sc = cam.sc
    rx, ry, hh = 62 * sc * 1.07, 62 * sc * .5, 128 * sc
    cyl(s, jx, jy, rx, ry, hh, '#e9eef2', top='#f7fafc', shadow=True)
    s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff" opacity=".35"/>' % (f(jx - rx * .55), f(jy - hh * .55), f(rx * .08), f(hh * .35)))
    s.add('<g transform="translate(%s %s) scale(1 .9)">%s</g>' % (f(jx), f(jy - hh * .46 + ry * .5), round_sticker(s, 42 * sc, ORANGE, NAVY, 'ASLI')))
    cyl(s, jx, jy - hh + ry * .2, rx * 1.02, ry * 1.02, 22 * sc, '#2d3b4d', top='#3e4e63', shadow=False)
    # stiker lepas di lantai
    for wx, wy, c1, c2 in ((170, -35, TEAL, YELLOW), (255, -52, BRICK, NAVY)):
        ox, oy = cam.P(wx, wy, 0)
        m = (cam.ex[0] * sc, cam.ex[1] * sc, -cam.ey[0] * sc, -cam.ey[1] * sc, ox, oy)
        s.add('<g transform="matrix(%s)" opacity=".95"><circle r="40" fill="#000" opacity=".3" filter="%s" transform="translate(4 -5)"/>%s</g>' % (
            ' '.join('%.4g' % v for v in m), s.blur(4), round_sticker(s, 34, c1, c2, 'ASLI')))
    s.finish()


@scene('portfolio/undangan-pernikahan', 'Foto produk: set undangan pernikahan krem berbingkai emas dengan amplop bersegel dan ranting daun')
def _(s):
    studio(s, 'hangat', (400, 290), 520)
    gold = '#c4a14e'
    # amplop (belakang)
    flat(s, 535, 405, 390, 255, 7, art=envelope_art(s, 390, 255, '#f4ead8', '#ece0c8'), fill='#f4ead8', thick=2.4, sh=(7, 12, 7, .3), r=2)
    overlay(s, 535, 405, 390, 255, 7, '<circle cx="195" cy="158" r="22" fill="%s"/><circle cx="195" cy="158" r="13" fill="none" stroke="%s" stroke-width="2" opacity=".5"/>'
            '<ellipse cx="188" cy="150" rx="7" ry="4" fill="#fff" opacity=".3" transform="rotate(-30 188 150)"/>' % (
                s.rg([(0, lighten('#8b2c3a', .3)), (.6, '#8b2c3a'), (1, darken('#8b2c3a', .4))], .38, .35, .7), lighten('#8b2c3a', .5)))
    # kartu undangan utama
    flat(s, 280, 290, 280, 392, -5, art=invite_art(s, 280, 392, '#2f6b4a', gold, 'Undangan', 'Nama & Nama'), thick=2.4, sh=(8, 13, 8, .3))
    # kartu RSVP
    flat(s, 585, 515, 170, 100, -8, art='<rect width="170" height="100" fill="#fffdf8"/><rect x="8" y="8" width="154" height="84" fill="none" stroke="%s" stroke-width="1.4"/>' % gold
         + T(85, 50, 'RSVP', 22, '#2f6b4a', anchor='middle', ls=2) + lines(40, 68, 90, 1, 1, col='#c8cfd8', th=3, last=1), thick=1.6)
    s.add(sprig(s, 60, 120, -18, 8, '#4b8a5c', 160, mono='#1c2433').replace('<g ', '<g opacity=".22" filter="%s" ' % s.blur(3.5), 1).replace('transform="', 'transform="translate(7 10) ', 1))
    s.add(sprig(s, 60, 120, -18, 8, '#4b8a5c', 160))
    s.add(sprig(s, 700, 595, 200, 6, '#6aa06a', 120, mono='#1c2433').replace('<g ', '<g opacity=".22" filter="%s" ' % s.blur(3.5), 1).replace('transform="', 'transform="translate(6 8) ', 1))
    s.add(sprig(s, 700, 595, 200, 6, '#6aa06a', 120))
    s.finish()


# ---------------------------------------------------------------------------------------------------------
# ARTIKEL
# ---------------------------------------------------------------------------------------------------------
def tag_flat(s, cx, cy, w, h, text, size=22, rot=0):
    flat(s, cx, cy, w, h, rot, art=T(w / 2, h / 2 + size * .35, text, size, INK, anchor='middle', ls=.5), fill='#fff', r=7, thick=1.4, sh=(3, 5, 3, .24))


def coil_flat(s, x, y0, y1, step=17):
    o = ''
    yy = y0
    while yy < y1:
        o += '<rect x="%s" y="%s" width="24" height="5" rx="2.5" fill="#000" opacity=".25" transform="translate(2 3)"/>' % (f(x - 12), f(yy - 2.5))
        o += '<rect x="%s" y="%s" width="24" height="5" rx="2.5" fill="#2b3038"/><rect x="%s" y="%s" width="16" height="1.3" rx=".6" fill="#fff" opacity=".45"/>' % (f(x - 12), f(yy - 2.5), f(x - 8), f(yy - 1.8))
        o += '<circle cx="%s" cy="%s" r="2" fill="#000" opacity=".4"/>' % (f(x + 15), f(yy))
        yy += step
    return o


@scene('articles/jenis-jilid-untuk-skripsi', 'Foto produk: tiga jenis jilid skripsi, spiral, lem, dan hardcover, dengan label')
def _(s):
    studio(s, 'abu', (400, 280), 520)
    w, h = 205, 290
    # spiral
    flat(s, 165, 272, w, h, -3, art=report_cover(s, w, h, ORANGE, NAVY, 'LAPORAN') + sheen(s, w, h, .35), thick=2.4, sh=(7, 11, 7, .3))
    overlay(s, 165, 272, w, h, -3, coil_flat(s, -1, 22, h - 14, 17))
    # lem (perfect binding)
    spine = '<rect width="17" height="%d" fill="%s"/><path d="M17 0V%d" stroke="#000" stroke-width="1" opacity=".3"/><path d="M19 0V%d" stroke="#fff" stroke-width="1.4" opacity=".5"/>' % (h, darken(TEAL, .22), h, h)
    flat(s, 400, 268, w, h, 2, art=cover_art(s, w, h, TEAL, YELLOW, 'MAKALAH', 0) + spine + '<rect width="%d" height="%d" fill="%s"/>' % (w, h, s.lg([(0, '#fff', .1), (1, '#000', .06)], 0, 0, 1, 1)), thick=4.2, sh=(7, 11, 7, .3), edge='#efe9db')
    # hardcover
    hing = '<path d="M20 0V%d" stroke="#000" stroke-width="2" opacity=".4"/><path d="M23 0V%d" stroke="#fff" stroke-width="1.4" opacity=".28"/>' % (h, h)
    flat(s, 636, 276, w, h, -2, art=cover_art(s, w, h, NAVY, '#d9b45a', 'SKRIPSI', 3, ink='#d9b45a') + hing, thick=8, sh=(8, 13, 8, .34), edge='#0e2540', r=3)
    for cx, txt, rot in ((165, 'Spiral', -1), (400, 'Lem', 1), (636, 'Hardcover', -1)):
        tag_flat(s, cx, 496, 160 if txt == 'Hardcover' else 130, 40, txt, 22, rot)
    s.finish()


def droplet(s, x, y, r, stretch=1.0):
    ry = r * .92 * stretch
    o = '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#0b1f38" opacity=".26" filter="%s"/>' % (f(x + r * .2), f(y + r * .28), f(r), f(ry), s.blur(max(.8, r * .1)))
    o += '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s"/>' % (f(x), f(y), f(r), f(ry), s.rg([(0, '#e6f3fb', .08), (.62, '#c4def0', .16), (.9, '#4d7fa6', .5), (1, '#2e5d85', .65)], .5, .42, .56))
    o += '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff" opacity=".92" transform="rotate(-25 %s %s)"/>' % (f(x - r * .32), f(y - ry * .4), f(r * .3), f(r * .15), f(x - r * .32), f(y - ry * .4))
    o += '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff" opacity=".4"/>' % (f(x + r * .36), f(y + ry * .46), f(r * .14), f(r * .08))
    return o


@scene('articles/manfaat-laminating', 'Foto produk: dokumen terlaminasi mengilap dengan tetesan air yang tidak meresap')
def _(s):
    studio(s, 'dingin', (390, 290), 540)
    laminated(s, 345, 300, 360, 480, -4, doc_page(s, 360, 480, ORANGE, NAVY, 1) , pad=12, r=14, strong=1.2)
    laminated(s, 665, 215, 200, 126, 7, id_card_art(s, 200, 126, TEAL, YELLOW, 'ID'), pad=9, r=11, strong=1.0)
    drops = [(250, 190, 15, 1), (305, 245, 9, 1), (420, 170, 12, 1.1), (470, 300, 17, 1), (210, 340, 11, 1), (330, 405, 14, 1), (400, 480, 8, 1),
             (500, 420, 10, 1.3), (255, 470, 6, 1), (445, 230, 6, 1), (370, 330, 7, 1), (300, 160, 6, 1), (520, 215, 8, 1), (640, 205, 10, 1), (700, 235, 6, 1), (655, 260, 5, 1), (180, 255, 7, 1)]
    for x, y, r, st in drops:
        s.add(droplet(s, x, y, r, st))
    s.finish()


@scene('articles/memilih-jenis-kertas', 'Foto produk: empat jenis kertas, HVS, art paper, kraft, dan ivory, dalam tumpukan berlabel')
def _(s):
    studio(s, 'hangat', (400, 300), 520)
    cam = Cam(ey=(.45, -.5)).fit(-15, -10, 490, 565, 50, (30, 40, 770, 570))
    kr = '<rect width="170" height="230" fill="#c9a272"/>' + ''.join('<path d="M%d %dh%d" stroke="#a9804d" stroke-width=".8" opacity=".5"/>' % (10 + (i * 37) % 60, 12 + i * 14, 40 + (i * 23) % 70) for i in range(16))
    hv = '<rect width="170" height="230" fill="#fdfdfb"/>' + lines(16, 30, 138, 5, 12, th=3) + lines(16, 120, 138, 5, 12, th=3)
    ar = art_print(s, 170, 230, BLUE, TEAL) + sheen(s, 170, 230, .5)
    iv = '<rect width="170" height="230" fill="#f3e9cf"/><rect x="12" y="12" width="146" height="206" fill="none" stroke="#c4a14e" stroke-width="1.4"/><rect x="18" y="18" width="134" height="194" fill="none" stroke="#c4a14e" stroke-width=".7"/>' + \
         '<circle cx="85" cy="100" r="26" fill="none" stroke="#c4a14e" stroke-width="1.4"/>' + lines(40, 160, 90, 3, 12, col='#cdbd96', th=3)
    specs = ((0, 0, 36, hv, '#f4f2ec', 'HVS', '#fdfdfb', INK), (205, 0, 28, ar, '#f7f7f7', 'Art Paper', '#fff', INK),
             (100, 310, 24, kr, '#bf9764', 'Kraft', '#d9b98c', INK), (305, 310, 44, iv, '#f1e6c8', 'Ivory', '#f8f1dd', INK))
    for x, y, h, art, eb, name, tagc, ink in reversed(specs):
        pe = s.paper_edge(eb, line=darken(eb, .2))
        box_shadow(s, cam, x, y, 170, 230, h, 0, (.55, .3), 7, .32)
        lab = '<rect x="12" y="%s" width="%s" height="%s" rx="3" fill="%s"/>' % (f(h * .2), f(tw(name, h * .44) + 20), f(h * .6), '#fff') + T(22, h * .62, name, h * .44, INK)
        box(s, cam, x, y, 0, 170, 230, h, color=eb, front=pe, side=pe, top=eb, art_top=art, art_front=lab, hl=.5)
    s.finish()


@scene('articles/siapkan-file-sebelum-cetak', 'Foto produk: lembar proof cetak dengan tanda potong, batang warna CMYK, kipas warna, dan loupe')
def _(s):
    studio(s, 'abu', (380, 300), 540)
    W_, H_ = 330, 440
    art = '<rect width="%d" height="%d" fill="#fff"/>' % (W_, H_)
    mk = ''
    for (x, y, dx, dy) in ((26, 26, 1, 1), (W_ - 26, 26, -1, 1), (26, H_ - 26, 1, -1), (W_ - 26, H_ - 26, -1, -1)):
        mk += 'M%s %sh%s M%s %sv%s' % (f(x - dx * 4), f(y + dy * 10), f(-dx * 16), f(x + dx * 10), f(y - dy * 4), f(-dy * 16))
    art += '<path d="%s" stroke="#111" stroke-width="1" fill="none"/>' % mk
    art += '<g transform="translate(%d 22)"><circle r="8" fill="none" stroke="#111" stroke-width="1"/><circle r="3" fill="none" stroke="#111" stroke-width="1"/><path d="M-13 0H13M0 -13V13" stroke="#111" stroke-width="1"/></g>' % (W_ / 2)
    art += '<rect x="46" y="46" width="%d" height="%d" fill="#f4f7fa"/>' % (W_ - 92, H_ - 120)
    art += '<g style="mix-blend-mode:multiply"><circle cx="125" cy="150" r="62" fill="#00AEEF" opacity=".9"/><circle cx="195" cy="150" r="62" fill="#EC008C" opacity=".85"/><circle cx="160" cy="210" r="62" fill="#FFF200" opacity=".9"/></g>'
    art += lines(62, 292, W_ - 124, 3, 14, col='#b4bcc8', th=4)
    for i, c in enumerate(('#00AEEF', '#EC008C', '#FFF200', '#222222', '#7fd6f6', '#f48ac6', '#fff7a0', '#888888')):
        art += '<rect x="%s" y="%d" width="32" height="18" fill="%s"/>' % (f(44 + i * 30), H_ - 52, c)
    art += T(W_ / 2, H_ - 14, 'CMYK', 13, '#333', anchor='middle', ls=2)
    flat(s, 270, 300, W_, H_, -3, art=art, thick=2, sh=(7, 11, 7, .3))
    pvx, pvy = 630, 260
    for ang, c in zip((-56, -40, -24, -8, 8, 24), ('#00AEEF', '#EC008C', YELLOW, ORANGE, GREEN, NAVY)):
        a = math.radians(ang)
        flat(s, pvx + math.sin(a) * 86, pvy - math.cos(a) * 86, 60, 200, ang, art='<circle cx="30" cy="182" r="4" fill="#000" opacity=".25"/>', fill=c, thick=1.6, sh=(4, 6, 4, .26), r=2.5, light=.18)
    s.add('<circle cx="%s" cy="%s" r="9" fill="#000" opacity=".3" filter="%s"/><circle cx="%s" cy="%s" r="8.5" fill="%s"/>' % (f(pvx + 2), f(pvy + 4), s.blur(2.5), f(pvx), f(pvy), s.rg([(0, '#fff'), (.6, '#b3bcc7'), (1, '#7d8794')], .35, .3, .7)))
    # loupe dengan titik raster
    lx, ly, lr = 600, 470, 58
    s.add('<path d="M%s %sL%s %s" stroke="#000" stroke-width="16" stroke-linecap="round" opacity=".25" filter="%s" transform="translate(5 8)"/>' % (f(lx + lr * .7), f(ly + lr * .7), f(lx + lr * 1.9), f(ly + lr * 1.9), s.blur(4)))
    s.add('<path d="M%s %sL%s %s" stroke="#272c33" stroke-width="15" stroke-linecap="round"/><path d="M%s %sL%s %s" stroke="#fff" stroke-width="2" opacity=".25" stroke-linecap="round"/>' % (
        f(lx + lr * .75), f(ly + lr * .75), f(lx + lr * 1.9), f(ly + lr * 1.9), f(lx + lr * .8), f(ly + lr * .7), f(lx + lr * 1.85), f(ly + lr * 1.8)))
    s.add('<circle cx="%s" cy="%s" r="%s" fill="#000" opacity=".25" filter="%s" transform="translate(6 9)"/>' % (f(lx), f(ly), f(lr + 6), s.blur(6)))
    dots = ''
    for i in range(9):
        for j in range(9):
            c = ('#00AEEF', '#EC008C', '#e8c800', '#222')[(i + j * 2) % 4]
            dots += '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".9"/>' % (f(lx - 50 + j * 12.5 + (6 if i % 2 else 0)), f(ly - 50 + i * 12.5), f(3.6), c)
    s.add('<clipPath id="%s-lens"><circle cx="%s" cy="%s" r="%s"/></clipPath>' % (s.key, f(lx), f(ly), f(lr - 4)) if False else '')
    cp = s.clip_path('M%s %sa%s %s 0 1 0 %s 0a%s %s 0 1 0 %s 0z' % (f(lx - lr + 5), f(ly), f(lr - 5), f(lr - 5), f((lr - 5) * 2), f(lr - 5), f(lr - 5), f(-(lr - 5) * 2)))
    s.add('<circle cx="%s" cy="%s" r="%s" fill="#fff"/><g clip-path="%s">%s</g>' % (f(lx), f(ly), f(lr - 3), cp, dots))
    s.add('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(lx), f(ly), f(lr - 4), s.lg([(0, '#fff', .45), (.45, '#fff', 0), (1, '#0a1020', .12)], 0, 0, 1, 1)))
    s.add('<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="8"/><circle cx="%s" cy="%s" r="%s" fill="none" stroke="#fff" stroke-width="1.6" opacity=".5"/>' % (f(lx), f(ly), f(lr), s.lg([(0, '#4a525c'), (.5, '#20252b'), (1, '#4a525c')], 0, 0, 1, 1), f(lx), f(ly), f(lr + 3.5)))
    s.finish()


def nup_art(s, w, h, c=GREEN):
    o = '<rect width="%s" height="%s" fill="#fbfbf8"/><rect width="%s" height="%s" fill="%s"/>' % (f(w), f(h), f(w), f(h * .06), c)
    gx, gy = w * .06, h * .09
    cw, ch = (w - gx * 3) / 2, (h - h * .09 - gy * 2 - h * .03) / 2
    for i in range(4):
        x = gx + (i % 2) * (cw + gx)
        y = h * .09 + (i // 2) * (ch + gy)
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="#fff" stroke="#c9d0d8" stroke-width="1.2"/>' % (f(x), f(y), f(cw), f(ch))
        o += '<rect x="%s" y="%s" width="%s" height="%s" fill="%s" opacity=".9"/>' % (f(x + 8), f(y + 8), f(cw * .45), f(ch * .06), (BLUE, ORANGE, TEAL, NAVY)[i])
        o += photo(s, x + 8, y + ch * .2, cw - 16, ch * .3, r=1.5)
        o += lines(x + 8, y + ch * .62, cw - 16, 4, ch * .08, th=2.6)
    return o


def coin(s, x, y, r=25):
    s.shadow([(x + math.cos(a) * r, y + math.sin(a) * r) for a in [i * math.pi / 8 for i in range(16)]], 3, .3, 4, 6)
    s.add('<circle cx="%s" cy="%s" r="%s" fill="%s"/><circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="2"/><circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".55"/>' % (
        f(x), f(y), f(r), s.rg([(0, '#fff3b8'), (.5, '#e9bf45'), (1, '#b78a1f')], .35, .3, .8), f(x), f(y), f(r * .74), '#b78a1f',
        f(x - r * .25), f(y - r * .3), f(r * .22), '#fff'))


@scene('articles/tips-hemat-print-dokumen', 'Foto produk: kertas dengan empat halaman per lembar, koin, dan ranting daun sebagai simbol hemat')
def _(s):
    studio(s, 'mint', (380, 300), 520)
    flat_stack(s, 300, 305, 320, 440, -4, 4, art=nup_art(s, 320, 440), fill='#fff', step=1.6, jitter=.9, sh=(7, 12, 7, .3))
    # lencana daun
    s.add('<circle cx="448" cy="130" r="30" fill="#000" opacity=".25" filter="%s" transform="translate(4 7)"/><circle cx="448" cy="130" r="30" fill="%s"/><path d="M438 131l7 7 14-15" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>' % (s.blur(4), s.rg([(0, lighten(GREEN, .3)), (1, darken(GREEN, .2))], .35, .3, .8)))
    for x, y in ((640, 150), (692, 200), (600, 210), (655, 275), (590, 300), (710, 320)):
        coin(s, x, y, 27 if (x + y) % 2 else 24)
    s.add(sprig(s, 520, 520, -12, 8, '#4b8a5c', 190, mono='#1c2433').replace('<g ', '<g opacity=".22" filter="%s" ' % s.blur(3.5), 1).replace('transform="', 'transform="translate(7 10) ', 1))
    s.add(sprig(s, 520, 520, -12, 8, '#4b8a5c', 190))
    s.finish()


def dim_line(s, a, b, label, size=17, below=True):
    """Garis ukuran dengan ujung panah dan kotak teks (koordinat layar)."""
    (x0, y0), (x1, y1) = a, b
    s.add('<path d="M%s %sL%s %s M%s %sv-8 M%s %sv-8" stroke="#2c3a4d" stroke-width="1.6" fill="none"/>' % (f(x0), f(y0), f(x1), f(y1), f(x0), f(y0 + 4), f(x1), f(y1 + 4)))
    s.add('<polygon points="%s" fill="#2c3a4d"/><polygon points="%s" fill="#2c3a4d"/>' % (
        pt([(x0, y0), (x0 + 9, y0 - 3.5), (x0 + 9, y0 + 3.5)]), pt([(x1, y1), (x1 - 9, y1 - 3.5), (x1 - 9, y1 + 3.5)])))
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2 + (26 if below else -26)
    wd = tw(label, size) + 18
    s.add('<rect x="%s" y="%s" width="%s" height="%s" rx="7" fill="#fff" stroke="#2c3a4d" stroke-width="1"/>' % (f(mx - wd / 2), f(my - size * .8), f(wd), f(size * 1.6)))
    s.add(T(mx, my + size * .35, label, size, '#2c3a4d', anchor='middle'))


@scene('articles/ukuran-banner-yang-tepat', 'Foto produk: tiga roll-up banner berukuran berbeda dengan garis ukuran lebar')
def _(s):
    studio(s, 'dingin', (400, 290), 520)
    cam = Cam(ey=(.5, -.3)).fit(-25, -60, 560, 30, 390, (40, 30, 760, 520), bias=(0, -4))
    specs = ((0, 100, 290, BLUE, ORANGE, 'SALE', '60 x 160 cm'), (165, 140, 380, TEAL, YELLOW, 'PROMO', '85 x 200 cm'), (345, 190, 380, BRICK, NAVY, 'OPEN', '120 x 200 cm'))
    for x, w, h, c1, c2, tx, lab in specs:
        rollup(s, cam, x, 0, w, h, c1, c2, tx)
    for x, w, h, c1, c2, tx, lab in specs:
        a, b = cam.P(x - 4, -48, 0), cam.P(x + w + 4, -48, 0)
        dim_line(s, a, b, lab, 17)
    s.finish()


# ---------------------------------------------------------------------------------------------------------
# UMUM: hero (meja studio) dan dua interior berperspektif satu titik
# ---------------------------------------------------------------------------------------------------------
@scene('general/hero', 'Foto produk: banner, brosur, buku, kartu nama, dan stiker tertata di satu meja studio', 800, 640)
def _(s):
    studio(s, 'hangat', (400, 300), 560)
    cam = Cam(ey=(.3, -.5)).fit(-25, -100, 650, 330, 320, (20, 24, 780, 622))
    # belakang: roll-up
    rollup(s, cam, 0, 250, 120, 300, TEAL, YELLOW, 'SALE')
    # brosur lipat zigzag berdiri
    pw, hb = 64, 200
    px, py = 175.0, 215.0
    panels = []
    for i, ang in enumerate((34, -34, 34)):
        a = math.radians(ang)
        cx, cy = px + math.cos(a) * pw / 2, py + math.sin(a) * pw / 2
        panels.append((cx, cy, ang, i))
        px, py = px + math.cos(a) * pw, py + math.sin(a) * pw
    bro_sh = [(c[0], c[1]) for c in panels]
    for cx, cy, ang, i in reversed(panels):
        rc = cam.turned(cx, cy, ang)
        art = '<g transform="translate(%s 0)">%s</g>' % (f(-i * pw), bro_outside(s, pw, hb, BLUE, ORANGE))
        if i == 0:
            box_shadow(s, rc, cx - pw / 2, cy - .8, pw, 1.6, hb, 0, (.45, .25), 6, .3)
        box(s, rc, cx - pw / 2, cy - .8, 0, pw, 1.6, hb, color='#fff', art_front=art, hl=.35, edge='#d8d6cf')
    # tumpukan buku (belakang kanan)
    for (z, deg, w, d, h, cov, acc, ttl, st) in ((0, 0, 130, 176, 26, NAVY, ORANGE, 'BUKU', 0), (26, 5, 124, 168, 22, BRICK, AMBER, 'PANDUAN', 2), (48, -4, 118, 160, 20, TEAL, YELLOW, 'NOVEL', 1)):
        cx, cy = 455, 205
        rc = cam.turned(cx, cy, deg) if deg else cam
        book_flat(s, rc, cx - w / 2, cy - d / 2, z, w, d, h, cov, art=cover_art(s, w, d, cov, acc, ttl, st), spine_art='', shadow=(z == 0), bt=2.2)
    # lembar stiker + gulungan label
    W_, D_ = 220, 165
    rc = cam.turned(425, 20, 7)
    box_shadow(s, rc, 425 - W_ / 2, 20 - D_ / 2, W_, D_, 1.2, 0, (.9, .35), 5, .3)
    box(s, rc, 425 - W_ / 2, 20 - D_ / 2, 0, W_, D_, 1.2, color='#eef1f5', top='#eef1f5',
        art_top='<g transform="scale(%s)">%s</g>' % ('%.4f' % (W_ / 360.0), sticker_sheet_art(s, 360, 270)), edge='#c9d0d9', hl=.4)
    label_roll(s, cam, 590, 95, 52, 84)
    # kartu nama: tumpukan + kartu lepas (depan kiri)
    pe = s.paper_edge('#f8f6f1')
    box_shadow(s, cam, 10, 30, 190, 114, 28, 0, (.9, .35), 7, .32)
    box(s, cam, 10, 30, 0, 190, 114, 28, color='#fff', front=pe, side=pe, top='#fff', art_top=card_art(s, 190, 114, NAVY, ORANGE, 'Nama Usaha', 0), hl=.5)
    for cx, cy, deg, st, c1, c2 in ((120, -52, -10, 1, TEAL, YELLOW), (215, -62, 9, 2, BRICK, AMBER)):
        rc = cam.turned(cx, cy, deg)
        box_shadow(s, rc, cx - 82, cy - 49, 164, 98, 1.6, 0, (.9, .35), 4, .3)
        box(s, rc, cx - 82, cy - 49, 0, 164, 98, 1.6, color='#fff', art_top=card_art(s, 164, 98, c1, c2, 'Nama Usaha', st), edge='#d8d3c8', hl=.4)
    s.finish()


class Persp:
    """Perspektif satu titik: x kanan, y jarak dari kamera, z tinggi dari lantai; mata di x=0, setinggi eye."""

    def __init__(s, vp=(400, 250), f=760.0, eye=170.0):
        s.vp, s.f, s.eye = vp, f, eye

    def P(s, x, y, z=0):
        k = s.f / y
        return (s.vp[0] + x * k, s.vp[1] - (z - s.eye) * k)

    def k(s, y):
        return s.f / y


def poly(s, pts_, fill, extra=''):
    s.add('<polygon points="%s" fill="%s"%s/>' % (pt(pts_), fill, extra))


def pbox(s, per, x0, y0, z0, x1, y1, z1, color='#e6e9ee', top=None, front=None, left=None, right=None, art='', shadow=True, op=.2, hl=.35, zs=0):
    """Balok dalam perspektif; art = gambar muka depan (satuan dunia, 0..lebar, 0..tinggi)."""
    P = per.P
    c = color if color.startswith('#') else '#c9d0d8'
    top = top or lighten(c, .22)
    front = front or color
    left = left or darken(c, .17)
    right = right or darken(c, .07)
    if shadow:
        base = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        hh = z1 - zs
        sh = [(a - .4 * hh - 3, b + .1 * hh + 2) for a, b in base]
        s.shadow([P(a, b, zs) for a, b in hull(base + sh)], 9, op * .8)
        s.shadow([P(a, b, zs) for a, b in [(x0 - 1, y0 - 2), (x1 + 1, y0 - 2), (x1 + 1, y1), (x0 - 1, y1)]], 1.6, min(.6, op * 1.8))
    st = lambda fl: ' stroke="%s" stroke-width=".7" stroke-linejoin="round"' % (fl if fl.startswith('#') else darken(c, .1))
    if x0 > 0:
        poly(s, [P(x0, y0, z1), P(x0, y1, z1), P(x0, y1, z0), P(x0, y0, z0)], left, st(left))
    if x1 < 0:
        poly(s, [P(x1, y0, z1), P(x1, y1, z1), P(x1, y1, z0), P(x1, y0, z0)], right, st(right))
    if z1 < per.eye:
        poly(s, [P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], top, st(top))
    fq = [P(x0, y0, z1), P(x1, y0, z1), P(x1, y0, z0), P(x0, y0, z0)]
    poly(s, fq, front, st(front))
    k = per.k(y0)
    if art:
        s.add('<g clip-path="%s" transform="translate(%s %s) scale(%s)">%s</g>' % (
            s.clip_path('M0 0H%sV%sH0Z' % (f(x1 - x0), f(z1 - z0))), f(fq[0][0]), f(fq[0][1]), '%.4f' % k, art) if False else
            '<g transform="translate(%s %s) scale(%s)"><g clip-path="%s">%s</g></g>' % (f(fq[0][0]), f(fq[0][1]), '%.4f' % k, s.clip(0, 0, x1 - x0, z1 - z0), art))
    poly(s, fq, s.lg([(0, '#fff', .14), (.5, '#fff', 0), (1, '#0a1020', .10)], 0, 0, 0, 1))
    if hl:
        s.add('<path d="M%s %sL%s %s" stroke="#fff" stroke-width="1" opacity="%s" fill="none"/>' % (f(fq[0][0]), f(fq[0][1]), f(fq[1][0]), f(fq[1][1]), '%g' % hl))


def pcyl(s, per, x, y, r, z0, z1, c, top=None, hole=None, shadow=True):
    """Silinder tegak dalam perspektif (gulungan kertas)."""
    k = per.k(y)
    px, py = per.P(x, y, z0)
    rx = r * k
    ry = max(rx * .14, rx * (per.eye - z1) / y * 1.0)
    cyl(s, px, py, rx, ry, (z1 - z0) * k, c, top=top, hole=hole, shadow=shadow)


def room(s, per, xw=330, yb=1000, zc=300, yn=300, wall=('#eef2f6', '#dfe6ee'), floor=('#dcd8d0', '#c9c4ba'), ceil='#f7f9fb', back='#e8edf3'):
    P = per.P
    poly(s, [P(-xw, yn, zc), P(xw, yn, zc), P(xw, yb, zc), P(-xw, yb, zc)], s.lg([(0, ceil), (1, darken(ceil, .06))], 0, 1, 0, 0))
    poly(s, [P(-xw, yb, 0), P(xw, yb, 0), P(xw, yb, zc), P(-xw, yb, zc)], s.lg([(0, lighten(back, .35)), (1, back)], 0, 0, 0, 1))
    poly(s, [P(-xw, yn, zc), P(-xw, yb, zc), P(-xw, yb, 0), P(-xw, yn, 0)], s.lg([(0, darken(wall[1], .1)), (1, wall[0])], 0, 0, 1, 0))
    poly(s, [P(xw, yn, zc), P(xw, yb, zc), P(xw, yb, 0), P(xw, yn, 0)], s.lg([(0, lighten(wall[0], .3)), (1, wall[1])], 0, 0, 1, 0))
    poly(s, [P(-xw, yn, 0), P(xw, yn, 0), P(xw, yb, 0), P(-xw, yb, 0)], s.lg([(0, floor[1]), (1, floor[0])], 0, 1, 0, 0))
    ln = ''
    for xi in range(-xw, xw + 1, 55):
        a, b = P(xi, yn, 0), P(xi, yb, 0)
        ln += 'M%s %sL%s %s' % (f(a[0]), f(a[1]), f(b[0]), f(b[1]))
    for yi in (330, 400, 480, 580, 710, 880):
        a, b = P(-xw, yi, 0), P(xw, yi, 0)
        ln += 'M%s %sL%s %s' % (f(a[0]), f(a[1]), f(b[0]), f(b[1]))
    s.add('<path d="%s" stroke="#fff" stroke-width="1" opacity=".22" fill="none"/>' % ln)
    s.add('<path d="%s" stroke="#1c2330" stroke-width=".8" opacity=".07" fill="none" transform="translate(0 1.5)"/>' % ln)
    # plint
    for a, b in (((-xw, yb), (xw, yb)),):
        poly(s, [P(a[0], a[1], 0), P(b[0], b[1], 0), P(b[0], b[1], 14), P(a[0], a[1], 14)], '#b9c2cc')


def wall_decal(s, per, x0, z0, x1, z1, y, art, aw, ah, frame='#fff'):
    """Gambar menempel di dinding belakang (bidang y = konstan)."""
    P = per.P
    a, b = P(x0, y, z1), P(x1, y, z0)
    sx, sy = (b[0] - a[0]) / aw, (b[1] - a[1]) / ah
    s.shadow([a, (b[0], a[1]), b, (a[0], b[1])], 3, .25, -2, 3)
    s.add('<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>' % (f(a[0] - 1.5), f(a[1] - 1.5), f(b[0] - a[0] + 3), f(b[1] - a[1] + 3), frame))
    s.add('<g transform="translate(%s %s) scale(%s %s)"><g clip-path="%s">%s</g></g>' % (f(a[0]), f(a[1]), '%.4f' % sx, '%.4f' % sy, s.clip(0, 0, aw, ah), art))


def window_r(s, per, xw, y0, y1, z0, z1):
    P = per.P
    q = [P(xw, y0, z1), P(xw, y1, z1), P(xw, y1, z0), P(xw, y0, z0)]
    poly(s, q, s.lg([(0, '#ffffff'), (1, '#dcecf8')], 0, 0, 1, 1))
    ln = ''
    for u in (.33, .66):
        a, b = P(xw, y0 + (y1 - y0) * u, z1), P(xw, y0 + (y1 - y0) * u, z0)
        ln += 'M%s %sL%s %s' % (f(a[0]), f(a[1]), f(b[0]), f(b[1]))
    a, b = P(xw, y0, (z0 + z1) / 2), P(xw, y1, (z0 + z1) / 2)
    ln += 'M%s %sL%s %s' % (f(a[0]), f(a[1]), f(b[0]), f(b[1]))
    s.add('<path d="%s" stroke="#aab6c4" stroke-width="3"/>' % ln)
    s.add('<polygon points="%s" fill="none" stroke="#98a5b4" stroke-width="4" stroke-linejoin="round"/>' % pt(q))


def stripes_art(cols, w, h):
    n = len(cols)
    return ''.join('<rect y="%s" width="%s" height="%s" fill="%s"/>' % (f(h * i / n), f(w), f(h / n + .5), c) for i, c in enumerate(cols))


@scene('general/ruang-produksi', 'Foto produk: sudut ruang produksi percetakan dengan printer format besar, rak kertas, dan meja potong')
def _(s):
    per = Persp((400, 250), 760, 170)
    s.shc = '#1b2330'
    s.add('<rect width="800" height="600" fill="#dfe5ec"/>')
    room(s, per, 330, 1000, 300, 300)
    mark = len(s.body)
    # lampu langit-langit
    for yi in (420, 640, 860):
        q = [per.P(-70, yi, 300), per.P(70, yi, 300), per.P(70, yi + 120, 300), per.P(-70, yi + 120, 300)]
        s.shadow(q, 12, .5, 0, 3, color='#ffffff')
        poly(s, q, '#fff')
    # jendela kanan + cahaya di lantai
    s.shadow([per.P(330, 640, 0), per.P(330, 960, 0), per.P(80, 1000, 0), per.P(110, 690, 0)], 16, .5, 0, 0, color='#ffffff')
    window_r(s, per, 330, 640, 950, 90, 250)
    # poster di dinding belakang
    wall_decal(s, per, 70, 95, 210, 235, 1000, art_poster(s, 140, 140, NAVY, ORANGE), 140, 140)
    wall_decal(s, per, 228, 120, 312, 235, 1000, art_print(s, 84, 115, BLUE, TEAL), 84, 115)
    # rak kertas
    rk = '#6d7885'
    for xu in (-310, -185, -60):
        pbox(s, per, xu - 3, 945, 0, xu + 3, 953, 255, rk, shadow=False)
    levels = (0, 85, 170, 250)
    for zl in levels[1:]:
        pbox(s, per, -310, 940, zl - 4, -60, 1000, zl, '#8a95a2', shadow=False)
    items = [(0, [(-298, 'carton', 58, 44), (-232, 'carton', 58, 38), (-168, 'ream', 50, 26), (-168, 'ream', 50, 56), (-110, 'carton', 44, 50)]),
             (85, [(-298, 'ream', 50, 20), (-298, 'ream', 50, 44), (-236, 'roll', 0, 58), (-198, 'roll', 0, 58), (-160, 'carton', 62, 40), (-92, 'ream', 28, 24)]),
             (170, [(-298, 'carton', 60, 36), (-232, 'ream', 54, 20), (-232, 'ream', 54, 44), (-170, 'carton', 56, 50), (-108, 'roll', 0, 56)])]
    for zl, row in items:
        for x, kind, w, h in row:
            zb = zl + (h if (kind == 'ream' and h > 30) else 0) if False else zl
            if kind == 'carton':
                pbox(s, per, x, 955, zl, x + w, 995, zl + h, '#cfa877', shadow=False, art='<rect x="%s" y="%s" width="%s" height="3" fill="#9c7a4c" opacity=".6"/>' % (f(w * .4), f(h * .35), f(w * .2)), hl=.25)
            elif kind == 'ream':
                zbase = zl + (0 if h <= 30 else 22)
                pbox(s, per, x, 955, zbase, x + w, 995, zbase + 22, '#f6f5f0', shadow=False, art='<rect y="8" width="%s" height="6" fill="%s"/>' % (f(w), BLUE), hl=.2)
            else:
                pcyl(s, per, x + 14, 975, 17, zl, zl + h, '#f1eee6', top='#fbfaf6', hole=.3, shadow=False)
    s.body[mark:] = ['<g filter="%s">' % s.blur(.8)] + s.body[mark:] + ['</g>']
    # printer format besar
    metal = '#cfd6de'
    pbox(s, per, -172, 630, 0, -150, 650, 62, '#5d6874', shadow=True)
    pbox(s, per, 130, 630, 0, 152, 650, 62, '#5d6874', shadow=True)
    pbox(s, per, -165, 735, 0, 145, 745, 14, '#5d6874', shadow=False)
    pr_art = ('<rect width="340" height="92" fill="%s"/><rect x="26" y="52" width="288" height="9" rx="4" fill="#20262e"/>' % '#f1f4f7'
              + '<rect x="0" y="0" width="340" height="14" fill="%s"/>' % '#dfe5ec'
              + ''.join('<rect x="%d" y="22" width="26" height="14" rx="3" fill="%s"/>' % (28 + i * 32, c) for i, c in enumerate(('#00AEEF', '#EC008C', '#f4d000', '#2a2f36')))
              + '<rect x="238" y="20" width="78" height="26" rx="4" fill="#232a33"/><rect x="244" y="24" width="40" height="18" rx="2" fill="%s"/>' % '#4aa3d8'
              + '<circle cx="298" cy="33" r="5" fill="%s"/>' % ORANGE)
    s.shadow([per.P(a, b, 0) for a, b in ((-200, 625), (150, 625), (160, 805), (-190, 805))], 14, .2)
    pbox(s, per, -170, 630, 62, 170, 800, 152, '#e4e9ee', art=pr_art, top='#f7f9fb', shadow=False)
    pbox(s, per, -150, 660, 152, 130, 760, 180, '#f4f2ea', top='#fbfaf6', front=s.lg([(0, '#bfc4c9'), (.3, '#fbfaf6'), (.7, '#eceae2'), (1, '#a7adb3')], 0, 0, 0, 1), shadow=False)
    pbox(s, per, -112, 616, 6, 88, 618, 86, '#fff', art=art_print(s, 200, 80, BLUE, TEAL), shadow=False, hl=.2)
    # meja potong kanan
    s.shadow([per.P(a, b, 0) for a, b in ((70, 540), (232, 540), (222, 700), (60, 700))], 12, .16)
    for lx, ly in ((76, 545), (224, 545), (76, 680), (224, 680)):
        pbox(s, per, lx, ly, 0, lx + 7, ly + 7, 82, '#7b8591', shadow=False)
    pbox(s, per, 70, 535, 82, 232, 700, 90, '#e9edf1', top='#f8fafb', shadow=False)
    pbox(s, per, 92, 575, 90, 170, 650, 114, '#f3f3ef', top='#ffffff', art=stripes_art(['#ffffff', ORANGE, '#ffffff', BLUE, '#ffffff', TEAL, '#ffffff'], 78, 24), hl=.25, zs=90)
    pbox(s, per, 186, 590, 90, 224, 636, 112, '#f4f1ea', front=s.lg([(0, '#bfc4c9'), (.3, '#fbfaf6'), (.7, '#eceae2'), (1, '#a7adb3')], 0, 0, 0, 1), top='#fbfaf6', hl=.2, zs=90)
    # gulungan kertas berdiri di kiri depan
    for x, y, r, c in ((-212, 470, 19, '#f1eee6'), (-170, 505, 17, '#d9c3a0'), (-132, 462, 18, '#f1eee6')):
        pcyl(s, per, x, y, r, 0, 125, c, top='#fbfaf6', hole=.28)
    s.finish(.24, .05)


@scene('general/tempat-usaha', 'Foto produk: sudut tempat usaha percetakan dengan meja kasir, etalase, mesin fotocopy, dan rak')
def _(s):
    per = Persp((400, 250), 760, 170)
    s.shc = '#2a1d12'
    s.add('<rect width="800" height="600" fill="#efe9df"/>')
    room(s, per, 330, 1000, 300, 300, wall=('#f4efe7', '#e6dfd3'), floor=('#d9bf98', '#c2a47c'), ceil='#fbf8f3', back='#eee7da')
    mark = len(s.body)
    # panel bawah dinding belakang + papan nama
    P = per.P
    poly(s, [P(-330, 1000, 0), P(330, 1000, 0), P(330, 1000, 90), P(-330, 1000, 90)], '#2b8f95')
    poly(s, [P(-330, 1000, 90), P(330, 1000, 90), P(330, 1000, 94), P(-330, 1000, 94)], '#e9d9a6')
    sign = ('<rect width="300" height="64" rx="10" fill="%s"/><rect x="8" y="8" width="284" height="48" rx="6" fill="none" stroke="#fff" stroke-width="1.2" opacity=".45"/>' % NAVY
            + T(150, 43, 'Sinar Copy', 34, '#fff', anchor='middle', ls=1) + '<rect x="96" y="49" width="108" height="3" rx="1.5" fill="%s"/>' % ORANGE)
    wall_decal(s, per, -150, 205, 150, 269, 1000, sign, 300, 64, frame=darken(NAVY, .3))
    # rak dinding belakang kiri dan kanan
    for side in (-1, 1):
        x0, x1 = (-310, -165) if side < 0 else (165, 310)
        for zl in (120, 185):
            pbox(s, per, x0, 960, zl - 4, x1, 1000, zl, '#c9b08a', shadow=False)
        cols = (BLUE, ORANGE, TEAL, YELLOW, BRICK, GREEN)
        for j in range(5):
            xx = x0 + 8 + j * 28
            pbox(s, per, xx, 965, 120, xx + 24, 995, 120 + 34 + (j % 2) * 8, cols[(j + (2 if side > 0 else 0)) % 6], shadow=False, hl=.2)
        for j in range(4):
            xx = x0 + 10 + j * 33
            pbox(s, per, xx, 965, 185, xx + 28, 995, 185 + 26 + (j % 3) * 6, '#f6f5f0', shadow=False, art='<rect y="9" width="28" height="6" fill="%s"/>' % cols[(j + 1) % 6], hl=.2)
    # jendela kanan
    s.shadow([per.P(330, 640, 0), per.P(330, 960, 0), per.P(100, 1000, 0), per.P(130, 700, 0)], 16, .4, 0, 0, color='#fff6dc')
    window_r(s, per, 330, 660, 940, 90, 250)
    s.body[mark:] = ['<g filter="%s">' % s.blur(.8)] + s.body[mark:] + ['</g>']
    # lampu gantung
    for lx in (-215, 215):
        a, b = P(lx, 640, 300), P(lx, 640, 232)
        k = per.k(640)
        s.add('<path d="M%s %sL%s %s" stroke="#3a3f47" stroke-width="1.6"/>' % (f(a[0]), f(a[1]), f(b[0]), f(b[1] - 2)))
        s.add('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#ffe7a8" opacity=".5" filter="%s"/>' % (f(b[0]), f(b[1] + 18 * k), f(60 * k), f(34 * k), s.blur(14)))
        s.add('<path d="M%s %sL%s %sL%s %sL%s %sZ" fill="%s"/><ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff4cf"/>' % (
            f(b[0] - 9 * k), f(b[1] - 14 * k), f(b[0] + 9 * k), f(b[1] - 14 * k), f(b[0] + 26 * k), f(b[1] + 10 * k), f(b[0] - 26 * k), f(b[1] + 10 * k), s.lg([(0, '#3b6f8f'), (1, '#27506b')], 0, 0, 1, 0),
            f(b[0]), f(b[1] + 10 * k), f(26 * k), f(5 * k)))
    # mesin fotocopy kanan
    pbox(s, per, 180, 700, 0, 320, 830, 100, '#eceff2', art='<rect width="140" height="100" fill="#eceff2"/><rect x="0" y="62" width="140" height="3" fill="#c7ced6"/><rect x="14" y="70" width="112" height="22" rx="3" fill="#dfe4e9" stroke="#c0c8d1"/><rect x="14" y="8" width="44" height="14" rx="3" fill="#232a33"/><rect x="18" y="11" width="24" height="8" rx="1.5" fill="#4aa3d8"/><circle cx="104" cy="15" r="4" fill="%s"/><circle cx="118" cy="15" r="4" fill="%s"/>' % (ORANGE, TEAL), top='#ffffff')
    pbox(s, per, 176, 696, 100, 324, 834, 112, '#d4dae1', top='#f3f5f7', shadow=False)
    # etalase kaca (kiri)
    pbox(s, per, -290, 610, 0, -160, 720, 34, '#f1f1ee', art='<rect width="130" height="34" fill="#f1f1ee"/><rect x="0" y="30" width="130" height="4" fill="#cdd2d8"/>')
    for j, (c, hh) in enumerate(((BLUE, 18), (ORANGE, 24), (TEAL, 16), (YELLOW, 22), (BRICK, 14))):
        pbox(s, per, -282 + j * 24, 640, 34, -262 + j * 24, 700, 34 + hh, c, shadow=False, hl=.2)
    for pts_, op in (([P(-290, 610, 110), P(-160, 610, 110), P(-160, 610, 34), P(-290, 610, 34)], .2), ([P(-290, 610, 110), P(-160, 610, 110), P(-160, 720, 110), P(-290, 720, 110)], .3), ([P(-160, 610, 110), P(-160, 720, 110), P(-160, 720, 34), P(-160, 610, 34)], .16)):
        poly(s, pts_, '#e7f2f8', ' fill-opacity="%s" stroke="#fff" stroke-width="2" stroke-opacity=".95"' % op)
    # meja kasir tengah
    pbox(s, per, -150, 540, 0, 150, 640, 90, '#254a73', art=''.join('<rect x="%d" y="0" width="3" height="90" fill="#fff" opacity=".14"/>' % (i * 20) for i in range(15)) +
         '<rect x="120" y="30" width="60" height="28" rx="4" fill="%s"/>' % ORANGE + T(150, 50, 'KASIR', 15, '#fff', anchor='middle', ls=1))
    pbox(s, per, -160, 532, 90, 160, 650, 97, '#e9d9a6', top='#f6ecc8', shadow=False)
    # barang di atas meja
    pbox(s, per, -105, 585, 97, -20, 635, 127, '#dfe4e9', top='#f4f6f8', art='<rect x="8" y="10" width="40" height="5" fill="#9aa5b1"/>', hl=.25, zs=97)
    pbox(s, per, -95, 575, 97, -30, 579, 101, '#ffffff', art=art_print(s, 65, 4, BLUE, TEAL), shadow=False, hl=.1)
    pbox(s, per, 38, 592, 97, 98, 600, 150, '#20262e', zs=97, art='<rect x="3" y="3" width="54" height="46" fill="%s"/><rect x="8" y="9" width="30" height="5" fill="#fff" opacity=".8"/><rect x="8" y="20" width="44" height="5" fill="%s"/>' % (BLUE, ORANGE), hl=.2)
    pbox(s, per, 56, 596, 97, 80, 616, 106, '#2b3038', shadow=False)
    pbox(s, per, 108, 590, 97, 140, 622, 120, '#fff', art=art_print(s, 32, 23, ORANGE, YELLOW), zs=97, hl=.2)
    s.finish(.24, .05, warm=('#ffd9a0', .06))


# ---------------------------------------------------------------------------------------------------------
# KEMASAN: paper bag bertali pilin dan kotak kemasan (gaya mockup "shopping bag": satu latar polos, bayangan lembut)
# ---------------------------------------------------------------------------------------------------------
def bag_print(s, w, h, c1, c2, ink, name='Nama Usaha', hem=16, band=None):
    """Cetakan merek di muka kantong (koordinat muka: asal kiri-atas, y ke bawah): lipatan atas, logo, nama, keterangan."""
    cx = w / 2
    cy = hem + (h - hem) * .36
    r = w * .15
    o = '<rect width="%s" height="%s" fill="#fff" opacity=".07"/>' % (f(w), f(hem))
    o += '<path d="M0 %s H%s" stroke="#000" stroke-width="1.3" opacity=".2"/><path d="M0 %s H%s" stroke="#fff" stroke-width="1" opacity=".3"/>' % (f(hem), f(w), f(hem + 1.2), f(w))
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/><circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="%s" opacity=".9"/>' % (
        f(cx), f(cy), f(r), c1, f(cx), f(cy), f(r * .62), c2, f(max(1.4, r * .13)))
    o += '<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (f(cx), f(cy), f(r * .26), c2)
    o += T(cx, cy + r + w * .13, name, w * .105, ink, anchor='middle')
    o += lines(cx - w * .2, cy + r + w * .2, w * .4, 2, w * .04, col=ink, th=max(2, w * .016), last=.62, op=.45)
    if band:
        o += '<rect y="%s" width="%s" height="%s" fill="%s"/><rect y="%s" width="%s" height="%s" fill="%s"/>' % (
            f(h - 22), f(w), f(11), band[0], f(h - 11), f(w), f(11), band[1])
    return o


def rope(s, cam, x1, x2, y, z_hole, z_top, lift, col, dark, wid=5.0, shade=False):
    """Tali pilin: dua ujung di (x1, y) dan (x2, y), melengkung setinggi lift di atas tepi atas."""
    p1, p2 = cam.P(x1, y, z_hole), cam.P(x2, y, z_hole)
    c1, c2 = cam.P(x1 - 8, y, z_top + lift * 1.36), cam.P(x2 + 8, y, z_top + lift * 1.36)
    d = 'M%s %sC%s %s %s %s %s %s' % (f(p1[0]), f(p1[1]), f(c1[0]), f(c1[1]), f(c2[0]), f(c2[1]), f(p2[0]), f(p2[1]))
    if shade:
        s.add('<path d="%s" transform="translate(2.5 3.5)" fill="none" stroke="%s" stroke-width="%s" opacity=".22" filter="%s"/>' % (d, s.shc, f(wid), s.blur(1.6)))
    s.add('<path d="%s" fill="none" stroke="%s" stroke-width="%s" stroke-linecap="round"/>' % (d, col, f(wid)))
    s.add('<path d="%s" fill="none" stroke="%s" stroke-width="%s" stroke-dasharray="1.5 2.5" opacity=".6"/>' % (d, dark, f(wid * .95)))
    s.add('<path d="%s" fill="none" stroke="#fff" stroke-width="%s" stroke-dasharray="1.2 2.8" stroke-dashoffset="1.4" opacity=".4" transform="translate(-.6 -.9)"/>' % (d, f(wid * .35)))
    for p in (p1, p2):
        s.add('<circle cx="%s" cy="%s" r="%s" fill="%s"/><circle cx="%s" cy="%s" r="%s" fill="%s" opacity=".9"/>' % (
            f(p[0]), f(p[1]), f(wid * .85), dark, f(p[0]), f(p[1]), f(wid * .5), col))


def paper_bag(s, cam, x, y, w, d, h, body, side, top_in, art, rope_col, rope_dark, hem=16, lift=None, wid=5.2, front_tex=None):
    """Paper bag berdiri (badan, lipatan atas, gusset samping, dua tali pilin)."""
    lift = lift or h * .4
    zh = h - hem * .55
    xa, xb = x + w * .27, x + w * .73
    box_shadow(s, cam, x, y, w, d, h, 0, (.5, .3), 9, .36)
    # tali belakang: digambar sebelum badan agar pangkalnya tertutup tepi atas
    rope(s, cam, xa, xb, y + d, h - 2, h, lift * 1.06, rope_col, rope_dark, wid, shade=False)
    top_art = ('<rect width="%s" height="%s" fill="%s"/><rect x="2.2" y="2.2" width="%s" height="%s" rx="1.5" fill="%s"/>'
               '<rect x="2.2" y="2.2" width="%s" height="%s" rx="1.5" fill="%s"/>') % (
        f(w), f(d), body, f(w - 4.4), f(d - 4.4), top_in,
        f(w - 4.4), f(d - 4.4), s.lg([(0, '#fff', .16), (.55, '#000', .05), (1, '#000', .34)], 0, 0, 0, 1))
    gusset = ('<path d="M0 0 L%s %s L%s 0 Z" fill="#000" opacity=".16"/><path d="M%s %s V%s" stroke="#000" stroke-width="1.4" opacity=".22"/>'
              '<path d="M%s %s V%s" stroke="#fff" stroke-width="1" opacity=".28"/>') % (
        f(d / 2), f(hem * 1.5), f(d), f(d / 2), f(hem * 1.5), f(h), f(d / 2 + 1.1), f(hem * 1.5), f(h))
    box(s, cam, x, y, 0, w, d, h, color=body, top=body, front=front_tex or body, side=side, art_top=top_art, art_front=art, art_right=gusset, hl=.55)
    # lubang tali + tali depan
    rope(s, cam, xa, xb, y, zh, h, lift, rope_col, rope_dark, wid, shade=True)


@scene('services/cetak-paper-bag', 'Foto produk: tiga paper bag bertali pilin (kraft, putih, navy) dengan cetakan logo usaha')
def _(s):
    studio(s, 'dingin', (400, 280), 540)
    cam = Cam(ey=(.46, -.38)).fit(-10, -45, 505, 130, 352, (40, 28, 760, 572))
    kr = kraft_gradient(s)
    # kraft besar
    paper_bag(s, cam, 0, 45, 190, 84, 250, '#c9a272', '#a9804d', '#7a5a35', bag_print(s, 190, 250, NAVY, ORANGE, '#1e2733', hem=17), '#e9dcc0', '#9a7a4a', 17, 78, 5.4, front_tex=kr)
    # putih sedang
    paper_bag(s, cam, 222, 5, 152, 68, 190, '#f5f3ec', '#dcd8cf', '#9a968c', bag_print(s, 152, 190, TEAL, ORANGE, '#1e2733', hem=14, band=(TEAL, ORANGE)), '#d8d2c4', '#a9a290', 14, 62, 4.6)
    # navy kecil
    paper_bag(s, cam, 392, -42, 122, 56, 142, '#22476f', '#183657', '#0e2037', bag_print(s, 122, 142, '#f6f3ea', ORANGE, '#f6f3ea', hem=12), '#e6dcc4', '#a8996f', 12, 46, 4.2)
    s.finish(.22, .05, warm=('#ffe2b8', .05))


@scene('services/cetak-box-kemasan', 'Foto produk: kotak hadiah putih berpita, kotak mailer kraft bercetak logo, kotak kecil bermotif, dan kartu ucapan')
def _(s):
    studio(s, 'persik', (400, 300), 540)
    cam = Cam(ey=(.5, -.36)).fit(-10, -75, 515, 250, 112, (34, 40, 766, 562))
    kr = kraft_gradient(s)
    # kotak hadiah putih: alas + tutup, pita navy dan simpul
    box_shadow(s, cam, 0, 70, 215, 170, 100, 0, (.5, .3), 10, .34)
    rib = lambda ln: '<rect x="%s" width="26" height="400" fill="%s"/><rect x="%s" width="26" height="400" fill="#fff" opacity=".12"/>' % (f(ln / 2 - 13), NAVY, f(ln / 2 - 13))
    box(s, cam, 0, 70, 0, 215, 170, 66, color='#f6f4ee', top='#f6f4ee', art_front=rib(215), art_right=rib(170), hl=.5)
    box(s, cam, -5, 65, 28, 225, 180, 42, color='#fbfaf6', top='#fbfaf6', art_top=rib(225), art_front=rib(225), art_right=rib(180), hl=.55)
    bx, by = cam.P(107, 155, 70)
    for sg in (-1, 1):
        s.add('<ellipse cx="%s" cy="%s" rx="23" ry="12" fill="%s" transform="rotate(%s %s %s)"/>' % (f(bx + sg * 21), f(by - 8), NAVY, f(sg * -24), f(bx + sg * 21), f(by - 8)))
        s.add('<ellipse cx="%s" cy="%s" rx="14" ry="6" fill="#fff" opacity=".16" transform="rotate(%s %s %s)"/>' % (f(bx + sg * 21), f(by - 10), f(sg * -24), f(bx + sg * 21), f(by - 8)))
    s.add('<ellipse cx="%s" cy="%s" rx="9" ry="8" fill="%s"/><ellipse cx="%s" cy="%s" rx="5" ry="3" fill="#fff" opacity=".2"/>' % (f(bx), f(by - 7), darken(NAVY, .2), f(bx - 2), f(by - 10)))
    # kotak mailer kraft bercetak
    box_shadow(s, cam, 255, 60, 250, 175, 64, 0, (.5, .3), 9, .34)
    top_art = ('<path d="M0 %s H250" stroke="#000" stroke-width="1.3" opacity=".2"/><path d="M0 %s H250" stroke="#fff" stroke-width="1" opacity=".3"/>' % (f(46), f(47.2)) +
               '<circle cx="125" cy="98" r="34" fill="%s"/><circle cx="125" cy="98" r="21" fill="none" stroke="%s" stroke-width="3.4"/><circle cx="125" cy="98" r="8" fill="%s"/>' % (NAVY, ORANGE, ORANGE) +
               T(125, 154, 'Nama Usaha', 21, NAVY, anchor='middle') + lines(80, 162, 90, 1, 1, col=NAVY, th=3, last=1, op=.45))
    box(s, cam, 255, 60, 0, 250, 175, 64, color='#c9a272', top=kr, front=kr, side='#a9804d',
        art_top=top_art, art_front='<path d="M0 12 H250" stroke="#000" stroke-width="1.2" opacity=".18"/><rect x="104" y="26" width="42" height="14" rx="3" fill="#fff" opacity=".35"/>', hl=.5)
    # kotak kecil bermotif belang
    box_shadow(s, cam, 100, -60, 130, 96, 70, 0, (.5, .3), 9, .34)
    stripes = ''.join('<rect x="%s" width="13" height="400" fill="%s"/>' % (f(i * 26), c) for i, c in enumerate([ORANGE] * 12))
    pat = '<rect width="400" height="400" fill="#fbfaf6"/>' + stripes
    box(s, cam, 100, -60, 0, 130, 96, 70, color='#fbfaf6', top='#fbfaf6', front='#fbfaf6', side='#e8e4da',
        art_top=pat + '<rect x="28" y="22" width="74" height="52" rx="6" fill="#fff"/>' + T(65, 53, 'Nama', 15, NAVY, anchor='middle'),
        art_front=pat + '<rect x="40" y="19" width="50" height="32" rx="5" fill="#fff"/>' + T(65, 41, 'Usaha', 13, NAVY, anchor='middle'),
        art_right=pat, hl=.5)
    # kartu ucapan bertali
    tx, ty = 600, 455
    s.shadow([(tx - 52, ty - 52), (tx + 56, ty - 46), (tx + 62, ty + 58), (tx - 46, ty + 62)], 7, .3, 5, 9)
    s.add('<g transform="rotate(8 %s %s)"><rect x="%s" y="%s" width="96" height="116" rx="7" fill="#fbfaf6"/><rect x="%s" y="%s" width="96" height="116" rx="7" fill="%s"/>' % (
        f(tx), f(ty), f(tx - 48), f(ty - 58), f(tx - 48), f(ty - 58), s.lg([(0, '#fff', .3), (1, '#000', .08)], 0, 0, 1, 1)) +
        '<circle cx="%s" cy="%s" r="5" fill="#cdd5de"/><circle cx="%s" cy="%s" r="2.6" fill="#8a96a3"/>' % (f(tx), f(ty - 44), f(tx), f(ty - 44)) +
        T(tx, ty - 6, 'Terima', 17, NAVY, anchor='middle') + T(tx, ty + 15, 'kasih!', 17, ORANGE, anchor='middle') +
        lines(tx - 28, ty + 32, 56, 1, 1, col=NAVY, th=3, last=1, op=.4) + '</g>')
    s.finish(.22, .05, warm=('#ffd9a0', .05))


# ==== AKHIR ADEGAN ====


def main(argv):
    flt = argv[1:]
    n = 0
    for path, title, w, h, fn in SCENES:
        if flt and not any(a in path for a in flt):
            continue
        d, name = path.split('/')
        key = PREFIX[d] + '-' + name
        s = Svg(key, title, w, h)
        fn(s)
        dest = OUT / d / (name + '.svg')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(s.render(), encoding='utf-8')
        n += 1
    print('selesai: %d berkas -> %s' % (n, OUT))


if __name__ == '__main__':
    main(sys.argv)
