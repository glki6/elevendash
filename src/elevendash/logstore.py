"""The game logs kept in a workspace's logs folder.

Each log is kept compressed (gzip), as ALL-….log.gz: about 8 times smaller, with nothing lost. A log copied in is
compressed right after, and the compressed copy is read back and checked against the log, byte for byte, before the
plain one is removed. A plain ALL-….log (one from before, or one a compression could not finish) is read just the same.
Everything that lists, sizes or reads the logs goes through here, so a log keeps the name the game gave it (without
.gz) either way: in the dashboard's data, in backups and in videos.json.
"""
import gzip
import hashlib
import os
import re

LOG_NAME = re.compile(r'^ALL-\d{2}\.\d{2}\.\d{4}\.\d{1,2}\.\d{2}\.\d{2}\.(AM|PM)\.log\Z')    # \Z: no newline after it
GZ = '.gz'
LEVEL = 6               # gzip's own default: ~8x on a log, and fast (a 22 MB log in a fraction of a second)
CHUNK = 1 << 20


def name_of(path):
    """The log's name as the game gave it, from a path or file name, with or without .gz."""
    n = os.path.basename(path)
    return n[:-len(GZ)] if n.endswith(GZ) else n


def is_stored(file_name):
    """A file name in the logs folder that is a game log, plain or compressed."""
    return bool(LOG_NAME.match(name_of(file_name))) and (file_name.endswith('.log') or file_name.endswith('.log' + GZ))


def size(path, packed=None):
    """How long the log is unpacked, in bytes. A .gz written here is one gzip member, whose last 4 bytes give it
    (modulo 4 GB; no log comes near). packed: whether the file is compressed, when its name does not say."""
    if not (path.endswith(GZ) if packed is None else packed):
        return os.path.getsize(path)
    with open(path, 'rb') as f:
        f.seek(-4, os.SEEK_END)
        return int.from_bytes(f.read(4), 'little')


def path(logs_dir, name):
    """Where the log called name is, or None. With both a plain and a compressed copy (a compression cut short),
    the longer one: a log only grows."""
    plain = os.path.join(logs_dir, name)
    packed = plain + GZ
    have = [p for p in (plain, packed) if os.path.isfile(p)]
    if len(have) < 2:
        return have[0] if have else None
    try:
        return plain if size(plain) >= size(packed) else packed
    except OSError:
        return plain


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
    if not p.endswith(GZ) and not os.path.exists(p) and os.path.isfile(p + GZ):
        return p + GZ
    return p


def open_text(p, errors='replace', newline=None):
    """The log as text, as open() reads it, compressed or not."""
    p = _found(p)
    if p.endswith(GZ):
        return gzip.open(p, 'rt', encoding='utf-8', errors=errors, newline=newline)
    return open(p, encoding='utf-8', errors=errors, newline=newline)


def open_bytes(p):
    p = _found(p)
    return gzip.open(p, 'rb') if p.endswith(GZ) else open(p, 'rb')


def _digest(f):
    h, n = hashlib.sha256(), 0
    for chunk in iter(lambda: f.read(CHUNK), b''):
        h.update(chunk)
        n += len(chunk)
    return n, h.digest()


def compress(logs_dir, name):
    """Compress the plain log called name: write ALL-….log.gz, read it back and compare it with the log (length and
    SHA-256), then remove the plain one. Returns (bytes before, bytes after). Raises OSError and leaves the plain log as
    it was if anything does not match."""
    src = os.path.join(logs_dir, name)
    dest = src + GZ
    part = dest + '.part'
    st = os.stat(src)
    h, n = hashlib.sha256(), 0
    try:
        with open(src, 'rb') as f, open(part, 'wb') as raw:
            with gzip.GzipFile(filename=name, mode='wb', fileobj=raw, compresslevel=LEVEL, mtime=int(st.st_mtime)) as z:
                for chunk in iter(lambda: f.read(CHUNK), b''):
                    h.update(chunk)
                    n += len(chunk)
                    z.write(chunk)
            raw.flush()
            os.fsync(raw.fileno())
        with gzip.open(part, 'rb') as z:
            back = _digest(z)
        if back != (n, h.digest()) or size(part, packed=True) != n % (1 << 32):
            raise OSError(f'{name}: the compressed copy did not read back the same; the log is kept as it was')
        os.replace(part, dest)
    finally:
        if os.path.exists(part):
            os.remove(part)
    os.utime(dest, (st.st_atime, st.st_mtime))         # it keeps the log's own time
    if os.path.getsize(src) == n:                       # unless something wrote more to it meanwhile
        os.remove(src)
    return n, os.path.getsize(dest)


def compress_all(logs_dir, say=None):
    """Compress every plain log in the folder (the ones copied in before logs were kept compressed, or one a
    compression could not finish). Returns {'logs': how many, 'before': bytes, 'after': bytes}."""
    done = {'logs': 0, 'before': 0, 'after': 0}
    if not os.path.isdir(logs_dir):
        return done
    for n in sorted(os.listdir(logs_dir)):
        if n.endswith(GZ + '.part'):                    # left from a compression that was stopped
            try:
                os.remove(os.path.join(logs_dir, n))
            except OSError:
                pass
            continue
        if not LOG_NAME.match(n) or not os.path.isfile(os.path.join(logs_dir, n)):
            continue
        plain, packed = os.path.join(logs_dir, n), os.path.join(logs_dir, n + GZ)
        try:
            if os.path.isfile(packed) and size(packed) >= os.path.getsize(plain):
                # a compression stopped between its two steps: the plain copy goes only if it is the same, byte for byte
                with open(plain, 'rb') as a, gzip.open(packed, 'rb') as b:
                    same = _digest(a) == _digest(b)
                if same:
                    os.remove(plain)
                continue
            a, b = compress(logs_dir, n)
        except OSError as e:
            if say:
                say(f'  {n}: kept uncompressed ({e})')
            continue
        done['logs'] += 1
        done['before'] += a
        done['after'] += b
    if say and done['logs']:
        say(f"  Compressed {done['logs']} log file(s): {done['before'] / 1e6:,.1f} MB down to {done['after'] / 1e6:,.1f} MB, "
            'nothing lost.')
    return done
