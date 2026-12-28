'''Bounded local CSV import with all-or-nothing refresh. POSIX only.'''
import contextlib
import csv
import fcntl
import hashlib
import io
import json
import os
import re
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
BATCH = 'required-batch.json'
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
    if not isinstance(state, dict) or set(state) - {'sources', 'version', 'batch'}:
        raise ValueError('invalid state')
    generation, _, digest = state['version'].partition('-')
    if not re.fullmatch('[1-9][0-9]{0,20}', generation) or digest != _state_digest(state):
        raise ValueError('state.json is corrupt')
    return state


def _state_digest(state):
    if 'batch' in state:
        return _digest([state['batch'], state['sources']])
    return _digest(state['sources'])


def _name(value, what):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{what} must be a nonblank string')
    return value


def _read_csv(path, key, seen, digest=None):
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
    if digest is not None and hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('source does not belong to this batch')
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


def _requirement(root):
    path = os.path.join(root, BATCH)
    if not os.path.lexists(path):
        return None
    with os.fdopen(_open_internal(path, os.O_RDONLY), 'rb') as handle:
        raw = handle.read(513)
    if len(raw) > 512:
        raise ValueError('invalid requirement')
    doc = json.loads(raw)
    if doc.pop('seal') != _digest(doc) or set(doc) != {'revision', 'identity'}:
        raise ValueError('invalid requirement')
    return doc


def _pin(root, requirement):
    staged = os.path.join(root, BATCH + '.tmp')
    _write(staged, _encode(dict(requirement, seal=_digest(requirement))))
    os.replace(staged, os.path.join(root, BATCH))
    _sync_dir(root)


def _batch(root, old, load_batch):
    '''Pin a well-formed revision before reading any of its source bytes.'''
    required = _requirement(root)
    if old and 'batch' not in old:
        raise ValueError('choose a fresh project for verified batches')
    if required is None:
        if old:
            raise Blocked('batch requirement missing')
        required = {'revision': 0, 'identity': ''}
        _pin(root, required)
    revision, spec = load_batch()
    if type(revision) is not int or not 1 <= revision <= 2**53 - 1:
        raise ValueError('expected a positive, safe integer revision')
    if not isinstance(spec, dict) or not 1 <= len(spec) <= MAX_SOURCES:
        raise ValueError('expected 1-32 sources')
    declared = {}
    files = {}
    for name, (path, key, sha) in spec.items():
        _name(name, 'source')
        _name(key, 'key')
        if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha):
            raise ValueError('expected SHA-256 in lowercase hex')
        declared[name] = [key, sha]
        files[name] = path
    if old and {s: v['key'] for s, v in old['sources'].items()} != {
            s: v[0] for s, v in declared.items()}:
        raise ValueError('source or key changed')
    batch = {'revision': revision, 'identity': _digest(declared)}
    for floor in (required, old['batch'] if old else required):
        if revision < floor['revision'] or (
                revision == floor['revision'] and batch != floor):
            raise ValueError('revision is older or reused with different content')
    if batch != required:
        _pin(root, batch)
    seen = {}
    rows = {name: _read_csv(files[name], key, seen, sha)
            for name, (key, sha) in declared.items()}
    return _clean(rows, {s: v[0] for s, v in declared.items()}), batch


def _commit(root, expected, produce, *, batch_mode=False):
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
        if batch_mode:
            sources, batch = _batch(root, old, produce)
        else:
            if os.path.lexists(os.path.join(root, BATCH)) or (old and 'batch' in old):
                raise ValueError('this project requires a verified batch')
            sources = _clean(*produce())
        for source, item in (old['sources'] if old else {}).items():
            if source not in sources or sources[source]['key'] != item['key']:
                raise ValueError(f'{source}: source or key was dropped')
        state = {'sources': sources}
        if batch_mode:
            state['batch'] = batch
        digest = _state_digest(state)
        generation, _, previous = (current or '0-').partition('-')
        new = current
        if digest != previous:
            new = f'{int(generation) + 1}-{digest}'
        data = _encode(dict(state, version=new))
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
        try:
            _sync_dir(root)
        except BaseException:
            # Publication is uncertain. Restore the block before releasing the
            # writer lock when the filesystem still accepts writes.
            _write(marker, b'')
            _sync_dir(root)
            raise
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


def refresh_batch(root, load_batch, expected=None):
    """Call load_batch under lock for (revision, {source: (path, key, sha256)}).

    A trusted producer must supply the complete manifest independently. A later
    revision can correct a failed one. Plain imports cannot clear the block.
    """
    return _commit(root, expected, load_batch, batch_mode=True)


def replace(root, rows, keys, expected=None):
    '''Import in-memory rows under the same rules as refresh.'''
    return _commit(root, expected, lambda: (rows, keys))


@contextlib.contextmanager
def reading(root, *, revision=None):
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
        if _requirement(root) != state.get('batch'):
            raise Blocked('expected batch is missing or incomplete')
        if 'batch' in state and revision is None:
            raise Blocked('require a revision from the producer for a verified batch')
        if revision is not None and (type(revision) is not int
                                     or state.get('batch', {}).get('revision') != revision):
            raise Blocked('required revision is not current')
        yield (state['version'],
               {s: i['rows'] for s, i in state['sources'].items()})


def snapshot(root, *, revision=None):
    '''Return (version, rows) from the import. Verified batches need a producer revision.'''
    with reading(root, revision=revision) as result:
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
