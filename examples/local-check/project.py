'''Bounded local CSV import with all-or-nothing refresh. POSIX only.'''
import contextlib
import csv
import fcntl
import hashlib
import io
import json
import os
import stat
import tempfile
import time

from talonic_local import Store

MAX_FILE = 8 * 1024 * 1024
MAX_STATE = 32 * 1024 * 1024
MAX_ROWS = 10000
MAX_SOURCES = 32
MAX_FIELDS = 256
LOCK_TIMEOUT = 10.0  # seconds
STATE, MARKER, LOCK = 'state.json', 'invalid', 'lock'


class Stale(RuntimeError):
    '''expected does not match the committed version; nothing was changed.'''


class Blocked(RuntimeError):
    '''No complete snapshot is available; a full successful retry is needed.'''


class Busy(Blocked):
    '''The lock stayed held past LOCK_TIMEOUT; nothing was changed.'''


def _check_root(root):
    info = os.lstat(root)
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError('root must be a real directory')
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError('root must be owned by you with mode 0700')
    return os.path.realpath(root)


@contextlib.contextmanager
def _locked(root, mode):
    create = os.O_CREAT if mode == fcntl.LOCK_EX else 0
    fd = _open_internal(os.path.join(root, LOCK), os.O_RDWR | create)
    try:
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Busy('project lock is busy; try again later') from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


def _open(path, flags):
    '''Open a regular file, refusing a symlink as the last component.'''
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError(f'{path}: not a regular file')
    return fd


def _open_internal(path, flags):
    '''Open one of our own files; the caller must not pass O_TRUNC.'''
    fd = _open(path, flags)
    info = os.fstat(fd)
    if (info.st_nlink != 1 or info.st_uid != os.geteuid()
            or info.st_mode & 0o077):
        os.close(fd)
        raise PermissionError(f'{path}: must be private, yours and not linked')
    return fd


def _sync_dir(root):
    fd = os.open(root, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path, data):
    fd = _open_internal(path, os.O_WRONLY | os.O_CREAT)
    with os.fdopen(fd, 'wb') as f:
        os.ftruncate(fd, 0)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')


def _digest(sources):
    return hashlib.sha256(_encode(sources)).hexdigest()


def _load(root):
    try:
        fd = _open_internal(os.path.join(root, STATE), os.O_RDONLY)
        with os.fdopen(fd, 'rb') as f:
            data = f.read(MAX_STATE + 1)
        if len(data) > MAX_STATE:
            raise ValueError('state.json is too large')
        state = json.loads(data.decode('utf-8'))
    except FileNotFoundError:
        return None
    if state['version'].split('-')[1] != _digest(state['sources']):
        raise ValueError('state.json is corrupt')
    return state


def _name(value, what):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{what} must be a nonblank string')
    return value


def _read_csv(path, key, seen):
    fd = _open(path, os.O_RDONLY)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(fd)
        inode = info.st_dev, info.st_ino
        if inode in seen:
            raise ValueError(f'{path}: same file declared twice')
        limit = min(MAX_FILE, MAX_STATE - sum(seen.values()))
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f'{path}: file or batch too large')
    seen[inode] = len(data)
    text = data.decode('utf-8-sig')
    if chr(0) in text:
        raise ValueError(f'{path}: NUL character')
    rows = []
    try:
        reader = csv.reader(io.StringIO(text, newline=''), strict=True)
        header = next(reader, None)
        if not header or len(set(header)) != len(header):
            raise ValueError(f'{path}: missing header or duplicate field')
        if len(header) > MAX_FIELDS or key not in header:
            raise ValueError(f'{path}: too many fields or missing key field')
        for field in header:
            _name(field, 'field')
        for cells in reader:
            if len(cells) != len(header):
                raise ValueError(f'{path}: wrong width at line {reader.line_num}')
            if len(rows) >= MAX_ROWS:
                raise ValueError(f'{path}: too many rows')
            rows.append(dict(zip(header, cells)))
    except csv.Error as e:
        raise ValueError(f'{path}: {e}') from e
    if not rows:
        raise ValueError(f'{path}: no data rows')
    return rows


def _clean(rows, keys):
    if not keys or len(keys) > MAX_SOURCES or set(rows) != set(keys):
        raise ValueError('rows and keys must name the same 1-32 sources')
    out, size = {}, 0
    for source, key in keys.items():
        _name(source, 'source')
        _name(key, 'key field')
        if len(rows[source]) > MAX_ROWS:
            raise ValueError(f'{source}: too many rows')
        items = [dict(r) for r in rows[source]]
        seen = set()
        for row in items:
            if len(row) > MAX_FIELDS:
                raise ValueError(f'{source}: too many fields')
            for field, value in row.items():
                _name(field, 'field')
                if value is not None and not isinstance(value, str):
                    raise ValueError(f'{source}: values must be str or None')
                size += len(field) + len(value or '')
                if size > MAX_STATE:
                    raise ValueError('batch too large')
            ident = _name(row.get(key), f'{source}: key value')
            if ident in seen:
                raise ValueError(f'{source}: duplicate key {ident!r}')
            seen.add(ident)
        out[source] = {'key': key, 'rows': items}
    return out


def _commit(root, expected, produce):
    os.makedirs(root, mode=0o700, exist_ok=True)
    root = _check_root(root)
    marker = os.path.join(root, MARKER)
    with _locked(root, fcntl.LOCK_EX):
        old = _load(root)
        current = old['version'] if old else None
        if expected != current:
            raise Stale(f'expected {expected!r}, current {current!r}')
        _write(marker, b'')
        _sync_dir(root)
        sources = _clean(*produce())
        for source, item in (old['sources'] if old else {}).items():
            if source not in sources or sources[source]['key'] != item['key']:
                raise ValueError(f'{source}: source or key was dropped')
        digest = _digest(sources)
        generation, _, previous = (current or '0-').partition('-')
        new = current
        if digest != previous:
            new = f'{int(generation) + 1}-{digest}'
        data = _encode({'version': new, 'sources': sources})
        if len(data) > MAX_STATE:
            raise ValueError('batch too large')
        with tempfile.TemporaryDirectory(prefix='check-', dir=root) as tmp:
            with Store(tmp) as db:
                for source, item in sources.items():
                    db.replace(source, [dict(r) for r in item['rows']],
                               key=item['key'])
        if new != current:
            staged = os.path.join(root, STATE + '.tmp')
            _write(staged, data)
            os.replace(staged, os.path.join(root, STATE))
            _sync_dir(root)
        os.unlink(marker)
        _sync_dir(root)
        return new


def refresh(root, spec, expected=None):
    '''Import every {source: (csv_path, key_field)} or publish nothing.'''
    return refresh_from(root, lambda: spec, expected)


def refresh_from(root, load_spec, expected=None):
    '''Open the batch before reading its configuration so a bad file blocks reuse.'''
    def produce():
        spec = load_spec()
        if not 0 < len(spec) <= MAX_SOURCES:
            raise ValueError('spec must name 1-32 sources')
        rows, keys, seen = {}, {}, {}
        for source, (path, key) in spec.items():
            rows[source], keys[source] = _read_csv(path, key, seen), key
        return rows, keys
    return _commit(root, expected, produce)


def replace(root, rows, keys, expected=None):
    '''Import in-memory rows under the same rules as refresh.'''
    return _commit(root, expected, lambda: (rows, keys))


@contextlib.contextmanager
def reading(root):
    '''Yield (version, rows), holding off writers until the block exits.'''
    if not os.path.lexists(os.path.join(root, LOCK)):
        raise Blocked('nothing imported, or lock file is missing')
    root = _check_root(root)
    with _locked(root, fcntl.LOCK_SH):
        if os.path.lexists(os.path.join(root, MARKER)):
            raise Blocked('last refresh did not complete; retry the full batch')
        state = _load(root)
        if state is None:
            raise Blocked('nothing imported')
        yield (state['version'],
               {s: i['rows'] for s, i in state['sources'].items()})


def snapshot(root):
    '''Return (version, rows), or raise Blocked.'''
    with reading(root) as result:
        return result


def version(root):
    '''Committed version or None; also works after a failed refresh.'''
    if not os.path.lexists(root):
        return None
    root = _check_root(root)
    if not os.path.lexists(os.path.join(root, LOCK)):
        if os.path.lexists(os.path.join(root, STATE)):
            raise Blocked('lock file is missing')
        return None
    with _locked(root, fcntl.LOCK_SH):
        state = _load(root)
    return state['version'] if state else None
