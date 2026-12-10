"""Folder change tracker; also streamed to the selected SSH host.

Starting a tracking copies the folder into a private git object store. Later
snapshots are compared with that copy, so edits by any program appear,
including shell edits. Each chat keeps its own starting point in the folder's
store. The user's own repository, index, hooks and attribute filters are never
used, and nothing outside the private store is written.
"""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

DATA = Path.home() / '.local/share/tmux-mobile/tracking'
FILE_LIMIT = 2 * 1024 * 1024      # larger files are compared by size and time only
COUNT_LIMIT = 50000
TOTAL_LIMIT = 256 * 1024 * 1024
LIST_LIMIT = 3000
DIFF_LIMIT = 4 * 1024 * 1024
STALE = 14 * 86400
EXCLUDE = ['node_modules/', '__pycache__/', '*.pyc', '.venv/', 'venv/', '.mypy_cache/', '.pytest_cache/',
           '.ipynb_checkpoints/', '.cache/', '*.swp', '*.swo', '*~', '.DS_Store']
# Command-line settings outrank the user's global git configuration.
SETTINGS = ['core.hooksPath=/dev/null', 'core.fsmonitor=false', 'core.untrackedCache=false', 'core.quotePath=false',
            'core.autocrlf=false', 'core.safecrlf=false', 'core.symlinks=true', 'core.fileMode=true',
            'core.splitIndex=false', 'gc.auto=0', 'safe.directory=*']
OBJECT = re.compile(r'[0-9a-f]{40}(?:[0-9a-f]{24})?')


class Failure(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def environment():
    values = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    values.update(GIT_CONFIG_NOSYSTEM='1', GIT_LITERAL_PATHSPECS='1', LC_ALL='C')
    return values


def git(store, root, *args, data=None, check=True):
    command = ['git']
    for setting in SETTINGS:
        command += ['-c', setting]
    command += ['--git-dir=' + str(store / '.git'), '--work-tree=' + str(root), *args]
    result = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment())
    if result.returncode and check:
        raise Failure('변경 내용을 읽지 못했어요. ' + result.stderr.decode(errors='replace').strip()[-300:], 500)
    return result.stdout if not result.returncode else None


def folder(raw, top=False):
    if not isinstance(raw, str) or not raw or '\0' in raw or len(raw) > 4096:
        raise Failure('추적할 폴더를 확인해 주세요.')
    path = Path(os.path.expanduser(raw)).resolve()
    if not path.is_dir():
        raise Failure('폴더를 찾을 수 없어요.', 404)
    if top:
        # Agents edit the whole repository, not only the directory they started in.
        result = subprocess.run(['git', '-c', 'safe.directory=*', '-C', str(path), 'rev-parse', '--show-toplevel'],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=environment())
        if not result.returncode and result.stdout.strip():
            path = Path(os.fsdecode(result.stdout.strip())).resolve()
    return path


def conversation(options):
    value = options.get('chat', '')
    if not isinstance(value, str) or len(value) > 200 or '\0' in value:
        raise Failure('추적할 채팅을 확인해 주세요.')
    return value


def location(root):
    return DATA / hashlib.sha256(os.fsencode(str(root))).hexdigest()[:32]


@contextmanager
def locked(store):
    DATA.mkdir(parents=True, exist_ok=True)
    DATA.chmod(0o700)
    with open(str(store) + '.lock', 'a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def load(store):
    try:
        state = json.loads((store / 'state.json').read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict):
        return None
    if 'bases' not in state:
        # A tracking from before per-chat starting points belongs to the window without a chat.
        state = {'root': state.get('root'), 'bases': {'': state}}
    bases = state['bases'] if isinstance(state['bases'], dict) else {}
    state['bases'] = {chat: base for chat, base in bases.items() if isinstance(base, dict) and OBJECT.fullmatch(str(base.get('tree', '')))}
    return state


def save(store, state):
    temp = store / 'state.tmp'
    temp.write_text(json.dumps(state))
    temp.replace(store / 'state.json')


def pattern(path):
    # Anchored literal ignore rule for a path below the tracked folder.
    escaped = re.sub(r'([\\*?\[\]])', r'\\\1', path)
    return '/' + re.sub(r' $', r'\\ ', escaped) + '/'


def snapshot(store, root, first=False):
    """Stage the folder in the private index and return its tree."""
    # The caller holds the tracking lock, so an old index lock was left by a killed check.
    stale = store / '.git/index.lock'
    try:
        if time.time() - stale.stat().st_mtime > 60:
            stale.unlink()
    except OSError:
        pass
    cached = [path for path in git(store, root, 'ls-files', '-z', '--cached').split(b'\0') if path]
    others = [path for path in git(store, root, 'ls-files', '-z', '--others', '--exclude-standard').split(b'\0')
              if path and not path.endswith(b'/')]  # a trailing slash marks a nested repository
    if len(cached) + len(others) > COUNT_LIMIT:
        raise Failure('파일이 너무 많아 추적할 수 없어요. 더 좁은 폴더에서 작업 화면을 열어 주세요.')
    known, base = set(cached), os.fsencode(str(root)) + b'/'
    add, drop, meta, times, total = [], [], {}, {}, 0
    for raw in dict.fromkeys(cached + others):
        try:
            name = raw.decode()
        except UnicodeDecodeError:
            continue  # Names that are not UTF-8 cannot round-trip through the browser.
        try:
            info = os.lstat(base + raw)
        except OSError:
            if raw in known:
                add.append(raw)  # update-index --remove drops the vanished file
            continue
        times[name] = info.st_mtime
        regular = stat.S_ISREG(info.st_mode)
        if stat.S_ISLNK(info.st_mode) or regular and info.st_size <= FILE_LIMIT and os.access(base + raw, os.R_OK):
            add.append(raw)
            total += info.st_size if regular else 0
            continue
        if regular:
            meta[name] = [info.st_size, info.st_mtime_ns]
        if raw in known:
            drop.append(raw)
    if first and total > TOTAL_LIMIT:
        raise Failure('폴더가 너무 커서 추적할 수 없어요. 더 좁은 폴더에서 작업 화면을 열어 주세요.')
    if drop:
        git(store, root, 'update-index', '--force-remove', '-z', '--stdin', data=b'\0'.join(drop) + b'\0')
    if add:
        git(store, root, 'update-index', '--add', '--remove', '-z', '--stdin', data=b'\0'.join(add) + b'\0')
    return git(store, root, 'write-tree').decode().strip(), meta, times


def changes(store, root, base, tree, meta, times):
    entries = {}
    raw = git(store, root, 'diff-tree', '-r', '-z', '--no-renames', base['tree'], tree).split(b'\0')
    for index in range(0, len(raw) - 1, 2):
        head, name = raw[index].decode(), raw[index + 1].decode(errors='replace')
        old_mode, new_mode, old, new, status = head.lstrip(':').split(' ')
        entries[name] = {'path': name, 'status': status[0], 'old': old, 'new': new, 'added': 0, 'deleted': 0}
    for record in git(store, root, 'diff-tree', '-r', '-z', '--no-renames', '--numstat', base['tree'], tree).split(b'\0'):
        if record.count(b'\t') >= 2:
            added, deleted, name = record.decode(errors='replace').split('\t', 2)
            entry = entries.get(name)
            if entry and added == '-':
                entry['binary'] = True
            elif entry:
                entry['added'], entry['deleted'] = int(added), int(deleted)
    # Large or unreadable files never enter the private store; compare them by size and time.
    before = base.get('meta') or {}
    for name in set(before) | set(meta):
        entry = entries.get(name)
        if name in before and name in meta and before[name] == meta[name] and not entry:
            continue
        was = name in before or bool(entry and entry['status'] in 'DM')
        now = name in meta or bool(entry and entry['status'] in 'AM')
        entries[name] = {'path': name, 'status': 'M' if was and now else 'A' if now else 'D', 'large': True,
                         'size': meta.get(name, [None])[0], 'before_size': before.get(name, [None])[0],
                         'new': '%d:%d' % tuple(meta[name]) if name in meta else ''}
    for name, entry in entries.items():
        if name in times and entry['status'] != 'D':
            entry['time'] = times[name]
    return sorted(entries.values(), key=lambda entry: entry['path'])


def report(root, base, tree, files):
    shown = files[:LIST_LIMIT]
    return {'tracking': True, 'root': str(root), 'started': base['started'], 'tree': tree, 'files': shown,
            'omitted': len(files) - len(shown), 'added': sum(entry['added'] for entry in files if 'added' in entry),
            'deleted': sum(entry['deleted'] for entry in files if 'deleted' in entry)}


def sweep(current):
    for path in DATA.glob('*/state.json'):
        state = load(path.parent)
        if path.parent != current and state and all(time.time() - (base.get('used') or 0) > STALE for base in state['bases'].values()):
            shutil.rmtree(str(path.parent), ignore_errors=True)


def create(store, root):
    shutil.rmtree(str(store), ignore_errors=True)
    store.mkdir(mode=0o700)
    git(store, root, 'init', '-q', '--template=')
    info = store / '.git/info'
    info.mkdir(exist_ok=True)
    (info / 'attributes').write_text('* !filter !diff !merge !text !eol !ident !working-tree-encoding\n')
    rules = list(EXCLUDE)
    if root == DATA or root in DATA.parents:
        rules.append(pattern(str(DATA.relative_to(root))) if root != DATA else '/*')
    (info / 'exclude').write_text('\n'.join(rules) + '\n')


def start(options, reset=False):
    # A folder the user picked by hand is tracked as chosen; the pane's folder widens to its repository.
    root, chat = folder(options.get('path'), top=not options.get('exact')), conversation(options)
    store = location(root)
    with locked(store):
        sweep(store)
        state = load(store)
        if state and chat in state['bases'] and not reset:
            return status_locked(store, root, state, chat)
        first = not state
        try:
            if first:
                create(store, root)
                state = {'root': str(root), 'bases': {}}
            tree, meta, times = snapshot(store, root, first=first)
        except BaseException:
            if first:
                shutil.rmtree(str(store), ignore_errors=True)
            raise
        base = state['bases'][chat] = {'tree': tree, 'meta': meta, 'started': time.time(), 'used': time.time()}
        save(store, state)
        return report(root, base, tree, [])


def status_locked(store, root, state, chat):
    base = state['bases'][chat]
    tree, meta, times = snapshot(store, root)
    files = changes(store, root, base, tree, meta, times)
    if time.time() - (base.get('used') or 0) > 600:
        base['used'] = time.time()
        save(store, state)
    return report(root, base, tree, files)


def status(options):
    root, chat = folder(options.get('root')), conversation(options)
    store = location(root)
    with locked(store):
        state = load(store)
        return status_locked(store, root, state, chat) if state and chat in state['bases'] else {'tracking': False, 'root': str(root)}


def stop(options):
    root, chat = folder(options.get('root')), conversation(options)
    store = location(root)
    with locked(store):
        state = load(store)
        if state:
            state['bases'].pop(chat, None)
        if state and state['bases']:
            save(store, state)
        else:
            shutil.rmtree(str(store), ignore_errors=True)
    return {'tracking': False, 'root': str(root)}


def difference(options):
    root, chat = folder(options.get('root')), conversation(options)
    store = location(root)
    state = load(store)
    base = state and state['bases'].get(chat)
    tree, name, blob, previous = (options.get(key, '') for key in ['tree', 'file', 'blob', 'previous'])
    if not base:
        raise Failure('변경 추적이 꺼져 있어요.', 409)
    if not isinstance(name, str) or not name or '\0' in name or len(name) > 4096 or not OBJECT.fullmatch(str(tree)):
        raise Failure('비교할 파일을 확인해 주세요.')
    # Full context lets the window show the whole file; very large patches fall back to nearby lines.
    partial = False
    text = git(store, root, 'diff-tree', '-p', '--no-renames', '--no-color', '-U1000000', base['tree'], tree, '--', name)
    if len(text) > DIFF_LIMIT:
        partial = True
        text = git(store, root, 'diff-tree', '-p', '--no-renames', '--no-color', '-U5', base['tree'], tree, '--', name)[:DIFF_LIMIT]
    recent = []
    if OBJECT.fullmatch(str(blob)) and OBJECT.fullmatch(str(previous)) and blob != previous:
        # The lines that changed since the window last saw this file.
        delta = git(store, root, 'diff', '--no-color', '--no-ext-diff', '--no-textconv', '-U0', previous, blob, check=False) or b''
        recent = [[int(line), int(count or 1)] for line, count in re.findall(rb'^@@ -\S+ \+(\d+)(?:,(\d+))? @@', delta, re.M)][:500]
    return {'diff': text.decode(errors='replace'), 'partial': partial, 'recent': recent}


def main():
    try:
        options = json.load(sys.stdin)
        actions = {'start': start, 'reset': lambda options: start(options, True), 'status': status, 'stop': stop, 'diff': difference}
        if not isinstance(options, dict) or options.get('action') not in actions:
            raise Failure('변경 추적 요청을 확인해 주세요.')
        result = actions[options['action']](options)
    except Failure as error:
        result = {'error': str(error), 'status': error.status}
    except FileNotFoundError:
        result = {'error': '이 서버에서 git을 찾지 못해 변경을 추적할 수 없어요.', 'status': 400}
    except (OSError, ValueError) as error:
        result = {'error': '변경 추적을 처리하지 못했어요. ' + str(error)[:300], 'status': 400}
    sys.stdout.write(json.dumps(result))


if __name__ == '__main__':
    main()
