"""Signature-based scanner for 2K-style .iff containers.

The container header/table layout is NOT assumed. Instead the file is scanned
for recognisable payloads (raw DDS, zlib streams, zlib streams holding DDS,
PNG, EA-IFF FORM chunks). This works regardless of the header, and gives the
exact byte span of every resource so it can be extracted or patched in place.
"""
import struct, zlib
from dds import parse_header, MAGIC

MAX_INFLATE = 128 * 1024 * 1024


class Resource:
    def __init__(self, idx, kind, offset, length, comp=False, info=None, inflated=0, note=''):
        self.idx = idx
        self.kind = kind          # 'dds' | 'zlib-dds' | 'zlib-blob' | 'png'
        self.offset = offset      # byte offset in the container
        self.length = length      # bytes occupied in the container
        self.comp = comp          # stored zlib-compressed
        self.info = info          # DDSInfo for textures
        self.inflated = inflated  # decompressed size if comp
        self.note = note

    @property
    def is_texture(self):
        return self.info is not None

    def label(self):
        d = self.info.describe() if self.info else self.note or ''
        return f'#{self.idx} {self.kind} @0x{self.offset:X} {self.length:,}B {d}'.strip()


def header_report(data):
    head = data[:32]
    asc = ''.join(chr(c) if 32 <= c < 127 else '.' for c in head)
    lines = [f'Header (first 32 bytes): {head.hex(" ")}', f'ASCII: {asc}']
    if data[:4] == b'FORM' and len(data) >= 12:
        size = struct.unpack_from('>I', data, 4)[0]
        lines.append(f'Looks like standard EA IFF: FORM size {size}, type {data[8:12]!r}')
        p = 12
        n = 0
        while p + 8 <= len(data) and n < 40:
            cid, cl = data[p:p + 4], struct.unpack_from('>I', data, p + 4)[0]
            lines.append(f'  chunk {cid!r} {cl:,}B @0x{p:X}')
            p += 8 + cl + (cl & 1)
            n += 1
    else:
        lines.append('Not a standard EA IFF header; using signature scan instead.')
    return '\n'.join(lines)


def scan(data):
    res = []
    spans = []
    mv = memoryview(data)
    n = len(data)
    # 1) zlib streams
    i = 0
    while i < n - 2:
        b0 = data[i]
        if b0 == 0x78 and data[i + 1] in (0x01, 0x5E, 0x9C, 0xDA) and ((b0 << 8) | data[i + 1]) % 31 == 0:
            d = zlib.decompressobj()
            try:
                out = d.decompress(mv[i:], MAX_INFLATE)
            except zlib.error:
                out = None
            if out is not None and d.eof and len(out) >= 64:
                used = (n - i) - len(d.unused_data)
                info = parse_header(out, 0)
                if info is not None:
                    r = Resource(len(res), 'zlib-dds', i, used, True, info, len(out))
                else:
                    r = Resource(len(res), 'zlib-blob', i, used, True, None, len(out),
                                 f'inflates to {len(out):,}B magic={out[:4]!r}')
                res.append(r)
                spans.append((i, i + used))
                i += used
                continue
        i += 1
    # 2) raw DDS outside zlib spans
    def inside(p):
        return any(a <= p < b for a, b in spans)
    p = data.find(MAGIC)
    while p != -1:
        if not inside(p):
            info = parse_header(data, p)
            if info is not None:
                ln = info.total if info.total else 128
                trunc = p + ln > n
                ln = min(ln, n - p)
                res.append(Resource(len(res), 'dds', p, ln, False, info,
                                    note='TRUNCATED' if trunc else ''))
        p = data.find(MAGIC, p + 4)
    # 3) PNG
    p = data.find(b'\x89PNG\r\n\x1a\n')
    while p != -1:
        if not inside(p):
            e = data.find(b'IEND', p)
            if e != -1:
                res.append(Resource(len(res), 'png', p, e + 8 - p, note='embedded PNG'))
        p = data.find(b'\x89PNG\r\n\x1a\n', p + 8)
    res.sort(key=lambda r: r.offset)
    for k, r in enumerate(res):
        r.idx = k
    return res


def payload(data, r):
    """Decompressed payload bytes of a resource."""
    raw = data[r.offset:r.offset + r.length]
    if r.comp:
        return zlib.decompressobj().decompress(raw, MAX_INFLATE)
    return raw


def replace_payload(data, r, new_payload):
    """Return new container bytes with resource r replaced, never changing the
    container size or moving any other resource. Raises ValueError if it won't fit."""
    if r.comp:
        if len(new_payload) != r.inflated:
            raise ValueError(f'decompressed size must stay {r.inflated:,}B (got {len(new_payload):,}B). '
                             'Use the same dimensions/format/mips, or Port to a loose-file export.')
        best = None
        for lvl in (9, 6, 1):
            c = zlib.compress(new_payload, lvl)
            if best is None or len(c) < len(best):
                best = c
        if len(best) > r.length:
            raise ValueError(f'recompressed data is {len(best) - r.length:,}B larger than the original slot.')
        blob = best + bytes(r.length - len(best))
    else:
        if len(new_payload) != r.length:
            raise ValueError(f'raw texture must stay {r.length:,}B (got {len(new_payload):,}B). '
                             'Use the same dimensions/format/mips, or Port to a loose-file export.')
        blob = new_payload
    return data[:r.offset] + blob + data[r.offset + r.length:]


def summary(data, res):
    t = sum(1 for r in res if r.is_texture)
    lines = [header_report(data), '',
             f'Resources found: {len(res)} ({t} textures)']
    for r in res:
        lines.append('  ' + r.label())
    if not res:
        lines.append('No DDS/zlib/PNG payloads found. The file may use a custom compression or encryption; '
                     'send a sample so the format can be identified.')
    return '\n'.join(lines)
