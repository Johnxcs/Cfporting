"""Minimal pure-Python DDS reader/decoder/encoder + PNG reader/writer.

Pure Python on purpose (no Pillow) so the Android build stays light.
Supports DXT1/DXT3/DXT5 and uncompressed 32-bit RGB(A). Anything else is
reported as unsupported rather than guessed.
"""
import struct, zlib

MAGIC = b'DDS '


class DDSInfo:
    def __init__(self):
        self.width = self.height = self.mips = 0
        self.fourcc = b''
        self.bits = 0
        self.masks = (0, 0, 0, 0)
        self.header_size = 128
        self.fmt = 'UNKNOWN'   # DXT1 / DXT3 / DXT5 / RGBA32 / UNKNOWN
        self.total = 0         # expected total file size

    def describe(self):
        return f'{self.width}x{self.height} {self.fmt} mips={self.mips}'


def block_size(fmt):
    return 8 if fmt == 'DXT1' else 16


def mip_size(fmt, w, h):
    if fmt in ('DXT1', 'DXT3', 'DXT5'):
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block_size(fmt)
    if fmt == 'RGBA32':
        return w * h * 4
    return 0


def parse_header(b, off=0):
    """Return DDSInfo or None if b[off:] is not a plausible DDS."""
    if len(b) - off < 128 or b[off:off + 4] != MAGIC:
        return None
    hsize, flags, h, w, _pitch, _depth, mips = struct.unpack_from('<7I', b, off + 4)
    pfsize, pfflags, fourcc, bits, rm, gm, bm, am = struct.unpack_from('<II4sI4I', b, off + 76)
    if hsize != 124 or pfsize != 32 or not (1 <= w <= 16384 and 1 <= h <= 16384):
        return None
    d = DDSInfo()
    d.width, d.height = w, h
    d.mips = max(1, mips) if mips < 32 else 1
    d.fourcc, d.bits, d.masks = fourcc, bits, (rm, gm, bm, am)
    if pfflags & 0x4:  # FOURCC
        d.fmt = {b'DXT1': 'DXT1', b'DXT3': 'DXT3', b'DXT5': 'DXT5'}.get(fourcc, 'UNKNOWN')
        if fourcc == b'DX10':
            d.header_size = 148
    elif (pfflags & 0x40) and bits == 32:  # RGB
        d.fmt = 'RGBA32'
    if d.fmt == 'UNKNOWN':
        d.total = 0
        return d
    t = d.header_size
    mw, mh = w, h
    for _ in range(d.mips):
        t += mip_size(d.fmt, mw, mh)
        mw, mh = max(1, mw // 2), max(1, mh // 2)
    d.total = t
    return d


def mip_offset(info, level):
    off = info.header_size
    w, h = info.width, info.height
    for _ in range(level):
        off += mip_size(info.fmt, w, h)
        w, h = max(1, w // 2), max(1, h // 2)
    return off, max(1, w), max(1, h)


def _c565(v):
    r = (v >> 11) & 31
    g = (v >> 5) & 63
    b = v & 31
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))


def _color_block(blk, dxt1):
    c0, c1, idx = struct.unpack('<HHI', blk)
    p0, p1 = _c565(c0), _c565(c1)
    if c0 > c1 or not dxt1:
        pal = [p0 + (255,), p1 + (255,),
               tuple((2 * a + b) // 3 for a, b in zip(p0, p1)) + (255,),
               tuple((a + 2 * b) // 3 for a, b in zip(p0, p1)) + (255,)]
    else:
        pal = [p0 + (255,), p1 + (255,),
               tuple((a + b) // 2 for a, b in zip(p0, p1)) + (255,), (0, 0, 0, 0)]
    return [pal[(idx >> (2 * i)) & 3] for i in range(16)]


def _alpha5(blk):
    a0, a1 = blk[0], blk[1]
    bits = int.from_bytes(blk[2:8], 'little')
    if a0 > a1:
        tab = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    else:
        tab = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
    return [tab[(bits >> (3 * i)) & 7] for i in range(16)]


def decode_mip(data, info, level=0):
    """Decode one mip level to (w, h, RGBA bytes). Raises ValueError if unsupported."""
    if info.fmt == 'UNKNOWN':
        raise ValueError('unsupported DDS pixel format %r' % (info.fourcc,))
    off, w, h = mip_offset(info, level)
    out = bytearray(w * h * 4)
    if info.fmt == 'RGBA32':
        masks = info.masks
        shifts = []
        for m in masks:
            shifts.append((m & -m).bit_length() - 1 if m else None)
        for i in range(w * h):
            px = struct.unpack_from('<I', data, off + i * 4)[0]
            for c in range(4):
                if shifts[c] is None:
                    out[i * 4 + c] = 255 if c == 3 else 0
                else:
                    out[i * 4 + c] = (px & masks[c]) >> shifts[c]
        return w, h, bytes(out)
    bs = block_size(info.fmt)
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    p = off
    for by in range(bh):
        for bx in range(bw):
            if info.fmt == 'DXT1':
                px = _color_block(data[p:p + 8], True)
                al = None
            else:
                if info.fmt == 'DXT3':
                    bits = int.from_bytes(data[p:p + 8], 'little')
                    al = [((bits >> (4 * i)) & 15) * 17 for i in range(16)]
                else:
                    al = _alpha5(data[p:p + 8])
                px = _color_block(data[p + 8:p + 16], False)
            p += bs
            for i in range(16):
                x, y = bx * 4 + (i & 3), by * 4 + (i >> 2)
                if x < w and y < h:
                    r, g, b, a = px[i]
                    o = (y * w + x) * 4
                    out[o:o + 4] = bytes((r, g, b, al[i] if al else a))
    return w, h, bytes(out)


# ---------------- encoding ----------------
def _to565(r, g, b):
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def _enc_color(px, allow_alpha):
    """px: 16 (r,g,b,a). Bounding-box endpoint compressor."""
    opaque = [p for p in px if p[3] >= 128] if allow_alpha else px
    use = opaque or px
    lo = [min(p[i] for p in use) for i in range(3)]
    hi = [max(p[i] for p in use) for i in range(3)]
    c0, c1 = _to565(*hi), _to565(*lo)
    if allow_alpha:
        if c0 > c1:
            c0, c1 = c1, c0
        pal = [_c565(c0), _c565(c1), tuple((a + b) // 2 for a, b in zip(_c565(c0), _c565(c1)))]
        idx = 0
        for i, p in enumerate(px):
            if p[3] < 128:
                k = 3
            else:
                k = min(range(3), key=lambda j: sum((p[t] - pal[j][t]) ** 2 for t in range(3)))
            idx |= k << (2 * i)
        return struct.pack('<HHI', c0, c1, idx)
    if c0 < c1:
        c0, c1 = c1, c0
    if c0 == c1:
        idx = 0
        return struct.pack('<HHI', c0, c1, idx)
    e0, e1 = _c565(c0), _c565(c1)
    pal = [e0, e1, tuple((2 * a + b) // 3 for a, b in zip(e0, e1)),
           tuple((a + 2 * b) // 3 for a, b in zip(e0, e1))]
    idx = 0
    for i, p in enumerate(px):
        k = min(range(4), key=lambda j: sum((p[t] - pal[j][t]) ** 2 for t in range(3)))
        idx |= k << (2 * i)
    return struct.pack('<HHI', c0, c1, idx)


def _enc_alpha5(al):
    a0, a1 = max(al), min(al)
    if a0 == a1:
        return bytes((a0, a1)) + bytes(6)
    tab = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    bits = 0
    for i, a in enumerate(al):
        k = min(range(8), key=lambda j: abs(tab[j] - a))
        bits |= k << (3 * i)
    return bytes((a0, a1)) + bits.to_bytes(6, 'little')


def downsample(rgba, w, h):
    nw, nh = max(1, w // 2), max(1, h // 2)
    out = bytearray(nw * nh * 4)
    for y in range(nh):
        for x in range(nw):
            acc = [0, 0, 0, 0]
            for dy in (0, 1):
                for dx in (0, 1):
                    sx, sy = min(w - 1, x * 2 + dx), min(h - 1, y * 2 + dy)
                    o = (sy * w + sx) * 4
                    for c in range(4):
                        acc[c] += rgba[o + c]
            o = (y * nw + x) * 4
            for c in range(4):
                out[o + c] = acc[c] // 4
    return nw, nh, bytes(out)


def resize_nearest(rgba, w, h, nw, nh):
    out = bytearray(nw * nh * 4)
    for y in range(nh):
        sy = min(h - 1, y * h // nh)
        for x in range(nw):
            sx = min(w - 1, x * w // nw)
            out[(y * nw + x) * 4:(y * nw + x) * 4 + 4] = rgba[(sy * w + sx) * 4:(sy * w + sx) * 4 + 4]
    return bytes(out)


def _encode_level(rgba, w, h, fmt):
    if fmt == 'RGBA32':
        out = bytearray(w * h * 4)
        for i in range(w * h):
            r, g, b, a = rgba[i * 4:i * 4 + 4]
            out[i * 4:i * 4 + 4] = bytes((b, g, r, a))   # BGRA, matches masks below
        return bytes(out)
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    out = bytearray()
    for by in range(bh):
        for bx in range(bw):
            px = []
            for i in range(16):
                x, y = min(w - 1, bx * 4 + (i & 3)), min(h - 1, by * 4 + (i >> 2))
                o = (y * w + x) * 4
                px.append((rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3]))
            if fmt == 'DXT1':
                out += _enc_color(px, True)
            elif fmt == 'DXT3':
                bits = 0
                for i, p in enumerate(px):
                    bits |= (p[3] >> 4) << (4 * i)
                out += bits.to_bytes(8, 'little') + _enc_color(px, False)
            else:
                out += _enc_alpha5([p[3] for p in px]) + _enc_color(px, False)
    return bytes(out)


def build_header(w, h, mips, fmt):
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | (0x20000 if mips > 1 else 0) | 0x80000
    caps = 0x1000 | (0x400000 | 0x8 if mips > 1 else 0)
    if fmt == 'RGBA32':
        pf = struct.pack('<II4sI4I', 32, 0x41, b'', 32, 0x00ff0000, 0x0000ff00, 0x000000ff, 0xff000000)
        flags = (flags & ~0x80000) | 0x8
        pitch = w * 4
    else:
        pf = struct.pack('<II4sI4I', 32, 0x4, fmt.encode(), 0, 0, 0, 0, 0)
        pitch = mip_size(fmt, w, h)
    return (MAGIC + struct.pack('<7I', 124, flags, h, w, pitch, 0, mips) + bytes(44) + pf
            + struct.pack('<5I', caps, 0, 0, 0, 0))


def encode_dds(rgba, w, h, fmt, mips=1):
    out = bytearray(build_header(w, h, mips, fmt))
    cw, ch, cur = w, h, rgba
    for lvl in range(mips):
        out += _encode_level(cur, cw, ch, fmt)
        if lvl + 1 < mips:
            cw, ch, cur = downsample(cur, cw, ch)
    return bytes(out)


# ---------------- PNG ----------------
def write_png(rgba, w, h):
    raw = b''.join(b'\x00' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def read_png(b):
    """Decode 8-bit non-interlaced PNG (gray, gray+alpha, RGB, RGBA, palette). Returns (w,h,RGBA)."""
    if b[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a PNG file (only PNG or DDS can be imported)')
    p, idat, plte, trns = 8, b'', b'', b''
    while p < len(b):
        ln, t = struct.unpack_from('>I4s', b, p)
        d = b[p + 8:p + 8 + ln]
        if t == b'IHDR':
            w, h, depth, ct, _, _, il = struct.unpack('>IIBBBBB', d)
        elif t == b'IDAT':
            idat += d
        elif t == b'PLTE':
            plte = d
        elif t == b'tRNS':
            trns = d
        p += 12 + ln
    if depth != 8 or il != 0 or ct not in (0, 2, 3, 4, 6):
        raise ValueError('unsupported PNG (need 8-bit, non-interlaced)')
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
    raw = zlib.decompress(idat)
    stride = w * ch
    prev = bytearray(stride)
    out = bytearray(w * h * 4)
    pos = 0
    for y in range(h):
        f = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        for i in range(stride):
            a = line[i - ch] if i >= ch else 0
            up = prev[i]
            c = prev[i - ch] if i >= ch else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + up) & 255
            elif f == 3:
                line[i] = (line[i] + (a + up) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(up - c), abs(a - c), abs(a + up - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (up if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        prev = line
        for x in range(w):
            o = (y * w + x) * 4
            if ct == 6:
                out[o:o + 4] = line[x * 4:x * 4 + 4]
            elif ct == 2:
                out[o:o + 4] = bytes(line[x * 3:x * 3 + 3]) + b'\xff'
            elif ct == 0:
                v = line[x]
                out[o:o + 4] = bytes((v, v, v, 255))
            elif ct == 4:
                v = line[x * 2]
                out[o:o + 4] = bytes((v, v, v, line[x * 2 + 1]))
            else:
                i = line[x]
                out[o:o + 3] = plte[i * 3:i * 3 + 3]
                out[o + 3] = trns[i] if i < len(trns) else 255
    return w, h, bytes(out)
