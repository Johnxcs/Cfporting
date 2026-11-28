"""Texture conversion, porting and validation on top of iffscan/dds.

NOTE: no verified NBA 2K20 Mobile container spec is available, so "porting"
here means: convert every texture to a chosen size/format, then either patch
the original container in place (when sizes allow) or export loose DDS files.
"""
import json, zipfile, io, hashlib
import dds
import iffscan

PROFILES = {
    'Keep as-is (validate only)': {'max_dim': None, 'format': 'keep'},
    'Max 512 - DXT1/DXT5':        {'max_dim': 512,  'format': 'auto'},
    'Max 1024 - DXT1/DXT5':       {'max_dim': 1024, 'format': 'auto'},
    'Max 2048 - DXT1/DXT5':       {'max_dim': 2048, 'format': 'auto'},
    'Max 1024 - keep format':     {'max_dim': 1024, 'format': 'keep'},
}


def texture_name(r):
    return f'tex_{r.idx:03d}_{r.info.width}x{r.info.height}.dds'


def convert_texture(src_dds, info, profile, log=None):
    """Return converted DDS bytes (or src_dds unchanged if nothing to do)."""
    md = profile.get('max_dim')
    fmt = profile.get('format', 'keep')
    level = 0
    while md and (info.width >> level) > md and level + 1 < info.mips:
        level += 1
    w0 = info.width >> level
    if md and w0 > md or (md and (info.height >> level) > md):
        level = max(level, 0)  # no more mips available; handled by nearest resize below
    out_fmt = info.fmt if fmt == 'keep' else ('DXT5' if info.fmt in ('DXT3', 'DXT5', 'RGBA32') else 'DXT1')
    if level == 0 and out_fmt == info.fmt:
        return src_dds, False
    if info.fmt == 'UNKNOWN':
        raise ValueError('unsupported source pixel format')
    w, h, rgba = dds.decode_mip(src_dds, info, level)
    while md and max(w, h) > md:
        nw, nh = max(1, w // 2), max(1, h // 2)
        rgba = dds.resize_nearest(rgba, w, h, nw, nh)
        w, h = nw, nh
    mips = max(1, min(info.mips - level, 1 + max(w, h).bit_length() - 1)) if info.mips > 1 else 1
    return dds.encode_dds(rgba, w, h, out_fmt, mips), True


def port(data, resources, profile, progress=None):
    """Convert all textures. Returns dict(zip_bytes, patched, report)."""
    lines = []
    files = {}
    patched = data
    can_patch = True
    changed = 0
    tex = [r for r in resources if r.is_texture]
    for n, r in enumerate(tex):
        if progress:
            progress(f'Converting texture {n + 1}/{len(tex)}...')
        try:
            src = iffscan.payload(data, r)
            out, did = convert_texture(src, r.info, profile)
        except Exception as e:
            lines.append(f'  SKIP {texture_name(r)}: {e}')
            continue
        files[texture_name(r)] = out
        if did:
            changed += 1
            try:
                patched = iffscan.replace_payload(patched, r, out)
            except ValueError:
                can_patch = False
    lines.insert(0, f'Textures: {len(tex)}, converted: {changed}')
    manifest = {'profile': profile, 'source_sha256': hashlib.sha256(data).hexdigest(),
                'textures': {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr('manifest.json', json.dumps(manifest, indent=2))
    if changed and not can_patch:
        patched = None
        lines.append('Converted textures no longer fit the original container slots, so only the loose '
                     'DDS export (zip) is produced. Writing a new container needs the target format.')
    elif changed:
        lines.append('Converted textures fit; a patched copy of the original container is available.')
    return {'zip': buf.getvalue(), 'patched': patched if changed else None, 'report': '\n'.join(lines)}


def validate(data, source=None):
    """Re-scan an output container and sanity-check every texture."""
    res = iffscan.scan(data)
    issues = []
    tex = [r for r in res if r.is_texture]
    for r in tex:
        if r.note == 'TRUNCATED':
            issues.append(f'#{r.idx}: truncated texture data')
        try:
            p = iffscan.payload(data, r)
            if r.info.total and len(p) < r.info.total:
                issues.append(f'#{r.idx}: payload {len(p)}B < expected {r.info.total}B')
            elif r.info.fmt != 'UNKNOWN':
                dds.decode_mip(p, r.info, r.info.mips - 1)
            else:
                issues.append(f'#{r.idx}: unsupported pixel format {r.info.fourcc!r}')
        except Exception as e:
            issues.append(f'#{r.idx}: {e}')
    if source is not None:
        s = iffscan.scan(source)
        if len(source) != len(data):
            issues.append(f'size differs from source ({len(source):,} vs {len(data):,})')
        if len(s) != len(res):
            issues.append(f'resource count differs ({len(s)} vs {len(res)})')
    head = f'Validation: {len(tex)} textures, {len(res)} resources, {len(issues)} issue(s).'
    return head + ('\n' + '\n'.join('  ! ' + i for i in issues) if issues else '\n  All checks passed.')
