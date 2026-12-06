"""The game logs kept in a workspace's logs folder.

Each log is kept compressed with xz, as ALL-….log.xz: about 10 times smaller, with nothing lost. A log is copied in
plain and compressed after it has been read (compress_all): the app does it in the background once an import has
updated the dashboard, and stops it whenever something else needs the logs (stop); `elevendash update` does it last.
The compressed copy is read back and checked against the log, byte for byte, before the plain one is removed. Logs
kept as ALL-….log.gz (1.2.0 and 1.2.1 kept them so, about 7 times smaller) are repacked as .xz the same way, each
checked against its .gz before that goes. A plain ALL-….log (one not compressed yet, or one a compression could not
finish) and a .gz are read just the same.
Everything that lists, sizes or reads the logs goes through here, so a log keeps the name the game gave it (without
.xz or .gz) either way: in the dashboard's data, in backups and in videos.json.
"""
import gzip
import hashlib
import lzma
import os
import re
import zlib

LOG_NAME = re.compile(r'^ALL-\d{2}\.\d{2}\.\d{4}\.\d{1,2}\.\d{2}\.\d{2}\.(AM|PM)\.log\Z')    # \Z: no newline after it
XZ = '.xz'
GZ = '.gz'              # read, never written: logs kept by 1.2.0 and 1.2.1
PACKED = (XZ, GZ)
PRESET = 6              # xz's own default: ~10x on a log (gzip ~7x), about a second for a 6 MB log
CHUNK = 1 << 20
# what reading a damaged compressed copy raises besides OSError (a .gz's BadGzipFile is one): it ends too soon, or its
# data does not unpack
DAMAGED = (EOFError, lzma.LZMAError, zlib.error)


class Stopped(Exception):
    """A compression stopped partway because stop() said so: the log is left as it was, and nothing half-written."""


def name_of(path):
    """The log's name as the game gave it, from a path or file name, with or without .xz or .gz."""
    n = os.path.basename(path)
    for s in PACKED:
        if n.endswith(s):
            return n[:-len(s)]
    return n


def packing(path):
    """'.xz' or '.gz' for a compressed log, '' for a plain one, from the file name."""
    return next((s for s in PACKED if path.endswith(s)), '')


def is_stored(file_name):
    """A file name in the logs folder that is a game log, plain or compressed."""
    return bool(LOG_NAME.match(name_of(file_name))) and file_name.endswith(('.log', '.log' + XZ, '.log' + GZ))


def _varint(b, i):
    n = shift = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 0x7F) << shift
        if c < 0x80:
            return n, i
        shift += 7
        if shift > 63:
            raise ValueError('not an xz index')


def _xz_size(path):
    """How long an .xz file is unpacked, from the index at its end, without unpacking it (xz file format 1.0.4:
    every stream ends with an index of its blocks' sizes and a 12-byte footer). Raises ValueError when the file does
    not read as xz."""
    with open(path, 'rb') as f:
        end = f.seek(0, os.SEEK_END)
        total = 0
        while end > 0:
            f.seek(max(0, end - 4))
            if end >= 4 and f.read(4) == b'\0\0\0\0':       # stream padding
                end -= 4
                continue
            if end < 24:
                raise ValueError('not an xz file')
            f.seek(end - 12)
            foot = f.read(12)
            if foot[10:] != b'YZ':
                raise ValueError('not an xz file')
            back = (int.from_bytes(foot[4:8], 'little') + 1) * 4
            start = end - 12 - back
            if start < 12:
                raise ValueError('not an xz file')
            f.seek(start)
            index = f.read(back)
            if index[0] != 0:
                raise ValueError('not an xz index')
            count, i = _varint(index, 1)
            blocks = 0
            for _ in range(count):
                unpadded, i = _varint(index, i)
                size, i = _varint(index, i)
                blocks += (unpadded + 3) & ~3
                total += size
            end = start - blocks - 12                       # the stream's header is 12 bytes
            if end < 0:
                raise ValueError('not an xz file')
            f.seek(end)
            if f.read(6) != b'\xfd7zXZ\0':
                raise ValueError('not an xz file')
        return total


def size(path, packed=None):
    """How long the log is unpacked, in bytes, without unpacking it. A .gz written by 1.2 is one gzip member, whose
    last 4 bytes give it (modulo 4 GB; no log comes near); an .xz says it in its index. packed: '.xz', '.gz' or ''
    when the file name does not say (a .part being written)."""
    kind = packing(path) if packed is None else packed
    if kind == GZ:
        with open(path, 'rb') as f:
            f.seek(-4, os.SEEK_END)
            return int.from_bytes(f.read(4), 'little')
    if kind == XZ:
        try:
            return _xz_size(path)
        except (ValueError, IndexError):        # not one this module wrote: count it the slow way
            try:
                with lzma.open(path, 'rb') as f:
                    return _digest(f)[0]
            except DAMAGED as e:                # cut short (a compression stopped by a crash, a full disk): no length
                raise OSError(f'{name_of(path)}: the compressed copy is damaged ({type(e).__name__})') from e
    return os.path.getsize(path)


def path(logs_dir, name):
    """Where the log called name is, or None. With more than one copy (a compression cut short, or a log that grew
    after it was kept as .gz), the longest: a log only grows. On a tie the plain one, then the .xz."""
    plain = os.path.join(logs_dir, name)
    have = [p for p in (plain, plain + XZ, plain + GZ) if os.path.isfile(p)]
    if len(have) < 2:
        return have[0] if have else None

    def length(p):
        try:
            return size(p)
        except OSError:
            return -1
    return max(have, key=length)        # max keeps the first of equals


def stored_size(logs_dir, name):
    """How long the kept copy of the log is unpacked, or -1 when there is none."""
    p = path(logs_dir, name)
    try:
        return size(p) if p else -1
    except OSError:
        return -1


def files(logs_dir):
    """{name: path} for every log in the folder, one path each, sorted by name."""
    if not os.path.isdir(logs_dir):
        return {}
    names = sorted({name_of(n) for n in os.listdir(logs_dir) if is_stored(n)})
    return {n: p for n, p in ((n, path(logs_dir, n)) for n in names) if p}


def names(logs_dir):
    return list(files(logs_dir))


def _found(p):
    """A path by the log's own name (ALL-….log) reads its compressed copy when only that is there."""
    if not packing(p) and not os.path.exists(p):
        for s in PACKED:
            if os.path.isfile(p + s):
                return p + s
    return p


def _opener(p, kind=None):
    kind = packing(p) if kind is None else kind
    return lzma.open if kind == XZ else gzip.open if kind == GZ else None


def open_text(p, errors='replace', newline=None):
    """The log as text, as open() reads it, compressed or not."""
    p = _found(p)
    op = _opener(p)
    if op:
        return op(p, 'rt', encoding='utf-8', errors=errors, newline=newline)
    return open(p, encoding='utf-8', errors=errors, newline=newline)


def open_bytes(p):
    p = _found(p)
    op = _opener(p)
    return op(p, 'rb') if op else open(p, 'rb')


def _digest(f, limit=None):
    """(length, SHA-256) of what f reads, or of its first limit bytes."""
    h, n = hashlib.sha256(), 0
    while limit is None or n < limit:
        chunk = f.read(CHUNK if limit is None else min(CHUNK, limit - n))
        if not chunk:
            break
        h.update(chunk)
        n += len(chunk)
    return n, h.digest()


def _pack(src, dest, kind_of_src, mtime, stop=None):
    """Write src (a plain or .gz log) to dest as .xz, read it back and compare it with src (length and SHA-256), and
    only then put it in place. Returns the unpacked length. Raises OSError, with nothing written, when they differ, and
    Stopped, with nothing written, when stop() turns true before it is put in place (it is asked after every chunk)."""
    part = dest + '.part'
    h, n = hashlib.sha256(), 0
    op = _opener(src, kind_of_src)
    try:
        with (op(src, 'rb') if op else open(src, 'rb')) as f, open(part, 'wb') as raw:
            with lzma.LZMAFile(raw, 'wb', format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64, preset=PRESET) as z:
                for chunk in iter(lambda: f.read(CHUNK), b''):
                    if stop and stop():
                        raise Stopped()
                    h.update(chunk)
                    n += len(chunk)
                    z.write(chunk)
            raw.flush()
            os.fsync(raw.fileno())
        if stop and stop():
            raise Stopped()
        with lzma.open(part, 'rb') as z:
            back = _digest(z)
        if back != (n, h.digest()) or size(part, packed=XZ) != n:
            raise OSError(f'{name_of(dest)}: the compressed copy did not read back the same; the log is kept as it was')
        os.replace(part, dest)
    except lzma.LZMAError as e:
        raise OSError(f'{name_of(dest)}: could not be compressed ({e}); the log is kept as it was')
    finally:
        if os.path.exists(part):
            os.remove(part)
    os.utime(dest, (mtime, mtime))                      # it keeps the log's own time
    return n


def _drop_older_gz(plain, n):
    """After a longer or equal .xz copy of the log is in place: an older .gz copy of it (1.2 kept them so) goes, as
    1.2 replaced its .gz when the log grew."""
    gz = plain + GZ
    try:
        if os.path.isfile(gz) and size(gz) <= n:
            os.remove(gz)
    except OSError:
        pass


def compress(logs_dir, name, stop=None):
    """Compress the plain log called name: write ALL-….log.xz, read it back and compare it with the log (length and
    SHA-256), then remove the plain one. Returns (bytes before, bytes after). Raises OSError and leaves the plain log as
    it was if anything does not match (Stopped, the same way, when stop() turns true)."""
    src = os.path.join(logs_dir, name)
    dest = src + XZ
    st = os.stat(src)
    n = _pack(src, dest, '', st.st_mtime, stop)
    if os.path.getsize(src) == n:                       # unless something wrote more to it meanwhile
        os.remove(src)
    _drop_older_gz(src, n)
    return n, os.path.getsize(dest)


def repack(logs_dir, name, stop=None):
    """Repack the log kept as ALL-….log.gz as ALL-….log.xz, checked against the .gz's content before that goes.
    Returns (bytes on disk before, after). Raises OSError and leaves the .gz as it was if anything does not match
    (Stopped, the same way, when stop() turns true)."""
    plain = os.path.join(logs_dir, name)
    src = plain + GZ
    st = os.stat(src)
    n = _pack(src, plain + XZ, GZ, st.st_mtime, stop)
    os.remove(src)
    return st.st_size, os.path.getsize(plain + XZ)


def _same_start(longer, shorter):
    """Whether the log copy shorter holds exactly the first bytes of the copy longer (so it can go, nothing lost)."""
    with open_bytes(shorter) as b:
        n, d = _digest(b)
    with open_bytes(longer) as a:
        return _digest(a, n) == (n, d)


def to_pack(logs_dir):
    """Whether compress_all has anything to do: a log kept plain or as .gz, or a .part left by a stopped one."""
    try:
        listed = os.listdir(logs_dir)
    except OSError:
        return False
    return any((is_stored(n) and packing(n) != XZ) or n.endswith((XZ + '.part', GZ + '.part')) for n in listed)


def compress_all(logs_dir, say=None, stop=None):
    """Compress every plain log in the folder (the ones just copied in, or one a compression could not finish) and
    repack every .gz as .xz. stop: asked before each log and after every chunk; once it is true this returns at once,
    the log it was on left as it was ('stopped' True), and the next call goes on from there. Returns {'logs': plain logs
    compressed, 'before', 'after': their bytes, 'repacked': .gz logs repacked, 'was', 'now': their bytes on disk,
    'stopped'}."""
    done = {'logs': 0, 'before': 0, 'after': 0, 'repacked': 0, 'was': 0, 'now': 0, 'stopped': False}
    if not os.path.isdir(logs_dir):
        return done
    listed = sorted(os.listdir(logs_dir))
    for n in listed:
        if n.endswith((XZ + '.part', GZ + '.part')):    # left from a compression that was stopped
            try:
                os.remove(os.path.join(logs_dir, n))
            except OSError:
                pass
    todo = sorted({name_of(n) for n in listed if is_stored(n) and packing(n) != XZ})
    if say and len(todo) > 3:
        say(f'  Compressing {len(todo)} log file(s), about a second each ...')
    for n in todo:
        if stop and stop():
            done['stopped'] = True
            break
        plain = os.path.join(logs_dir, n)
        xz, gz = plain + XZ, plain + GZ
        try:
            if os.path.isfile(plain):
                kept = xz if os.path.isfile(xz) else gz if os.path.isfile(gz) else None
                try:
                    kept_n = size(kept) if kept else -1
                except OSError:
                    kept_n = -1         # a damaged copy: the plain log is compressed again, over it
                if kept and kept_n >= os.path.getsize(plain):
                    # a compression stopped between its two steps: the plain copy goes only if it is the same, byte for byte
                    with open(plain, 'rb') as a, open_bytes(kept) as b:
                        same = _digest(a) == _digest(b)
                    if same:
                        os.remove(plain)
                else:
                    a, b = compress(logs_dir, n, stop)
                    done['logs'] += 1
                    done['before'] += a
                    done['after'] += b
            if os.path.isfile(gz):
                if os.path.isfile(xz):
                    # a repack stopped between its two steps, or a log that grew: the .gz goes if the .xz holds it all
                    if size(xz) >= size(gz) and _same_start(xz, gz):
                        os.remove(gz)
                    continue
                a, b = repack(logs_dir, n, stop)
                done['repacked'] += 1
                done['was'] += a
                done['now'] += b
        except Stopped:
            done['stopped'] = True
            break
        except (OSError, *DAMAGED) as e:
            if say:
                say(f'  {n}: kept as it was ({e or type(e).__name__})')
            continue
    if say and done['logs']:
        say(f"  Compressed {done['logs']} log file(s): {done['before'] / 1e6:,.1f} MB down to {done['after'] / 1e6:,.1f} MB, "
            'nothing lost.')
    if say and done['repacked']:
        say(f"  Repacked {done['repacked']} log file(s) from .gz to .xz: {done['was'] / 1e6:,.1f} MB down to "
            f"{done['now'] / 1e6:,.1f} MB, nothing lost.")
    return done
