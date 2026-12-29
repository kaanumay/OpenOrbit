"""The mods on this computer (Mods page): install from GitHub, a .zip or a folder, update, switch on and off, approve code, remove. What a mod is and how the
game uses it: ../mods.py; guide for mod authors: docs/modding/README.md.

save/mods/<id>/ is an installed mod, save/mods.json keeps the order they apply in and what the panel knows about each: on, repo, tag, the approved code, the values of its settings.
A repository is found with the topic TOPIC or by its address. What gets installed is its latest release: the .zip attached to it (the mod
folder's content, or that folder in the archive), otherwise the release's source archive. The download goes to a file, is checked, unpacked into a
separate folder and only then takes the place of the old version, so an interrupted update leaves the old one.
Code: a mod's .py files and DLLs run with the player's rights, nothing limits them. The game only gets the code of a mod while its fingerprint
(code_digest) is the one the player approved: an update that changes the code asks again. Data and assets need no approval.
"""
import hashlib, http.client, json, os, re, shutil, threading, time, zipfile
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import mods as MODS
from lang import t as _

API = 'https://api.github.com'
TOPIC = 'openorbit-mod'
REPO = re.compile(r'^(?:https?://(?:www\.)?github\.com/)?([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$')
TIMEOUT = 30
CHUNK = 1 << 20
MAX_ZIP = 8 << 30                       # an HD texture pack is large; this only stops a runaway download
MAX_FILES = 100000
SPARE = 200 << 20                       # free space left on the disk
CHECK_SEC = 6 * 3600                    # update check for the installed mods
CODE = ('.py', '.pyc', '.pyd', '.dll', '.so', '.dylib', '.exe')
CLIENT_FILE = os.path.join('BepInEx', 'openorbit', 'mods.json')         # read by the plugin (Modding.cs)
RESERVED = re.compile(r'^(con|prn|aux|nul|com\d|lpt\d)(\.|$)', re.I)


KEPT = ('id', 'on', 'repo', 'tag', 'latest', 'approved', 'values')         # a mod's row in save/mods.json


class StoreError(Exception):
    """Error shown to the user."""


class Cancelled(Exception):
    pass


def repo_name(text):
    """'owner/repo' from an address or name, StoreError if it is neither."""
    m = REPO.match((text or '').strip())
    if not m or m[2] in ('.', '..'):
        raise StoreError(_('Enter a GitHub repository as owner/name or its address.'))
    return '%s/%s' % (m[1], m[2])


def files(folder):
    """The relative paths (with /) of a mod's files; links are not followed."""
    out = []
    for base, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d != '__pycache__' and not os.path.islink(os.path.join(base, d)))
        out += [os.path.relpath(os.path.join(base, n), folder).replace(os.sep, '/') for n in sorted(names) if not os.path.islink(os.path.join(base, n))]
    return out


def code_files(folder):
    return [f for f in files(folder) if f.lower().endswith(CODE)]


def code_digest(folder, names=None):
    """The fingerprint of a mod's code ('' if it has none)."""
    names = code_files(folder) if names is None else names
    if not names:
        return ''
    h = hashlib.sha256()
    for f in names:
        with open(os.path.join(folder, *f.split('/')), 'rb') as fh:
            data = fh.read()
        h.update(('%s\0%d\0' % (f, len(data))).encode('utf8') + data)
    return h.hexdigest()


def safe_name(name):
    """The path parts of an archive entry; StoreError for one that would leave the folder or that Windows cannot store."""
    parts = [p for p in name.replace('\\', '/').split('/') if p not in ('', '.')]
    if name.startswith(('/', '\\')) or not parts or any(
            p == '..' or re.search(r'[<>:"|?*\x00-\x1f]', p) or p != p.rstrip('. ') or RESERVED.match(p) for p in parts):
        raise StoreError(_('Invalid path in the archive: %s', name[:120]))
    return parts


def copy_folder(path, dest, tick=lambda n: None):
    """The mod in a folder on this computer -> dest (new); like an archive, mod.json may be up to two folders down. Left out: links, __pycache__ (see
    unpack) and names with a leading dot (.git, .vs)."""
    level = [path]
    for depth in range(3):
        found = [d for d in level if os.path.isfile(os.path.join(d, 'mod.json'))]
        if found or depth == 2:
            break
        level = [e.path for d in level for e in _entries(d) if not e.name.startswith('.') and e.is_dir(follow_symlinks=False)]
    if not found:
        raise StoreError(_('There is no mod.json in the folder: this is not an OpenOrbit mod.'))
    if len(found) > 1:
        raise StoreError(_('The folder contains more than one mod.'))
    todo = [(f, os.path.join(found[0], *f.split('/'))) for f in files(found[0]) if not any(p.startswith('.') or p.lower() == '__pycache__' for p in f.split('/'))]
    if sum(os.path.getsize(src) for f, src in todo) + SPARE > shutil.disk_usage(os.path.dirname(dest)).free:
        raise StoreError(_('Not enough disk space for the mod.'))
    for f, src in todo:
        p = os.path.join(dest, *f.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copyfile(src, p)
        tick(os.path.getsize(p))


def _entries(folder):
    try:
        with os.scandir(folder) as it:
            return list(it)
    except OSError:                                      # a folder next to the mod that may not be read
        return []


def unpack(path, dest, tick=lambda n: None):
    """The mod folder in a zip -> dest (new). Entries outside it (a repository's own files next to the mod folder) are left out."""
    try:
        with zipfile.ZipFile(path) as z:
            entries = [i for i in z.infolist() if not i.is_dir()]
            if len(entries) > MAX_FILES:
                raise StoreError(_('The archive has too many files.'))
            heads = sorted((i.filename.replace('\\', '/')[:-len('mod.json')] for i in entries
                            if i.filename.replace('\\', '/').split('/')[-1] == 'mod.json'), key=lambda h: (h.count('/'), h))
            if not heads or heads[0].count('/') > 2:
                raise StoreError(_('There is no mod.json in the archive: this is not an OpenOrbit mod.'))
            if len(heads) > 1 and heads[1].count('/') == heads[0].count('/'):
                raise StoreError(_('The archive contains more than one mod.'))
            head, seen = heads[0], set()
            # __pycache__: Python would run a compiled file in place of the .py that the player approved
            todo = [i for i in entries if i.filename.replace('\\', '/').startswith(head) and '__pycache__' not in i.filename.lower()]
            if sum(i.file_size for i in todo) + SPARE > shutil.disk_usage(os.path.dirname(dest)).free:
                raise StoreError(_('Not enough disk space for the mod.'))
            for i in todo:
                parts = safe_name(i.filename.replace('\\', '/')[len(head):])
                if (i.external_attr >> 16) & 0o170000 == 0o120000:
                    raise StoreError(_('Invalid path in the archive: %s', i.filename[:120]))
                p = os.path.join(dest, *parts)
                if p.lower() in seen:                    # Windows: the second would replace the first
                    raise StoreError(_('Invalid path in the archive: %s', i.filename[:120]))
                seen.add(p.lower())
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with z.open(i) as src, open(p, 'wb') as out:
                    left = i.file_size                   # never more than the size the disk check counted
                    while True:
                        b = src.read(CHUNK)
                        if not b:
                            break
                        left -= len(b)
                        if left < 0:
                            raise StoreError(_('The archive is corrupt.'))
                        out.write(b)
                        tick(len(b))
    except (zipfile.BadZipFile, NotImplementedError, EOFError, RuntimeError, zipfile.zlib.error):
        raise StoreError(_('The archive is corrupt.'))


class Store:
    def __init__(self, save_dir, log=print, opener=urlopen):
        self.dir, self.path = os.path.join(save_dir, 'mods'), os.path.join(save_dir, 'mods.json')
        self.stage = os.path.join(save_dir, 'mods_new')
        self.log, self.opener = log, opener
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.job = {'state': 'idle', 'name': '', 'done': 0, 'total': 0, 'error': None, 'id': None}
        self.next_check = 0.0
        self.in_use = lambda: False              # the panel binds: the game or a server is open (files of a mod in use are not replaced)
        self._digests = {}                       # id -> (sizes and times of the code files, digest)

    # ------------------------------------------------------------ what is installed
    def _saved(self):
        try:
            with open(self.path, encoding='utf8') as fh:
                d = json.load(fh)
            return [m for m in d['mods'] if isinstance(m, dict) and MODS.ID.match(str(m.get('id')))]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def _write(self, rows):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf8', newline='\n') as fh:
            json.dump({'mods': rows}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def folder(self, mid):
        if not MODS.ID.match(str(mid or '')):
            raise StoreError(_('Unknown mod.'))
        return os.path.join(self.dir, mid)

    def _digest(self, mid):
        """code_digest, computed again only when a code file changed (the page and PLAY ask often)."""
        d = self.folder(mid)
        names = code_files(d)
        key = [(n, s.st_size, s.st_mtime_ns) for n in names for s in [os.stat(os.path.join(d, *n.split('/')))]]
        if self._digests.get(mid, (None,))[0] != key:
            self._digests[mid] = (key, code_digest(d, names))
        return self._digests[mid][1]

    def rows(self):
        """The installed mods in the order they apply: the saved ones, then folders put there by hand (off until switched on)."""
        with self.lock:
            have = sorted(n for n in (os.listdir(self.dir) if os.path.isdir(self.dir) else ())
                          if MODS.ID.match(n) and os.path.isdir(os.path.join(self.dir, n)))
            rows = [m for m in self._saved() if m['id'] in have]
            rows += [{'id': n, 'on': False} for n in have if n not in {m['id'] for m in rows}]
        out = []
        for m in rows:
            m = {k: m.get(k) for k in KEPT}
            m['on'], m['error'] = m['on'] is True, None
            m['values'] = m['values'] if isinstance(m['values'], dict) else {}
            try:
                m.update(MODS.read(self.folder(m['id'])), id=m['id'])
                m['current'] = {k: MODS.clean_setting(s, m['values'].get(k)) for k, s in m['settings'].items()}
            except MODS.ModError as e:
                m.update(name=m['id'], version='', author='', description='', requires=[], settings={}, current={}, error=str(e))
            try:
                m['digest'] = self._digest(m['id'])
            except OSError as e:
                m.update(digest='?', error=str(e))
            m['code'] = 'none' if not m['digest'] else 'approved' if m['digest'] == m['approved'] else 'new' if not m['approved'] else 'changed'
            m['update'] = bool(m['repo'] and m['latest'] and m['latest'] != m['tag'])
            out.append(m)
        on = {m['id'] for m in out if m['on'] and not m['error']}
        for m in out:
            m['missing'] = [r for r in m['requires'] if r not in on]
        return out

    def _change(self, fn):
        """fn(rows) changes the saved list in place."""
        with self.lock:
            rows = [{k: m[k] for k in KEPT} for m in self.rows()]
            fn(rows)
            self._write(rows)

    def _row(self, rows, mid):
        m = next((m for m in rows if m['id'] == mid), None)
        if m is None:
            raise StoreError(_('Unknown mod.'))
        return m

    def set_on(self, mid, on):
        self._change(lambda rows: self._row(rows, mid).update(on=bool(on)))

    def approve(self, mid, digest):
        """digest: the fingerprint the player saw; code that changed since then is not approved."""
        def fn(rows):
            if not digest or self._digest(mid) != digest:
                raise StoreError(_('The mod changed in the meantime: check it again.'))
            self._row(rows, mid)['approved'] = digest
        self._change(fn)
        self.log('mod code approved: %s %s' % (mid, digest[:12]))

    def set_value(self, mid, key, value):
        """A setting of the mod's mod.json; None: back to its default."""
        m = next((m for m in self.rows() if m['id'] == mid), None)
        if m is None or key not in m['settings']:
            raise StoreError(_('Unknown mod.'))

        def fn(rows):
            row = self._row(rows, mid)
            row['values'] = {k: v for k, v in row['values'].items() if k != key}
            if value is not None:
                row['values'][key] = MODS.clean_setting(m['settings'][key], value)
        self._change(fn)

    def move(self, mid, step):
        def fn(rows):
            i = rows.index(self._row(rows, mid))
            rows.insert(max(0, i + (1 if step > 0 else -1)), rows.pop(i))
        self._change(fn)

    def remove(self, mid):
        d = self.folder(mid)
        with self.lock:
            self._idle()
            self._change(lambda rows: rows.remove(self._row(rows, mid)))
            old = os.path.join(self.stage, 'old')
            shutil.rmtree(old, ignore_errors=True)
            os.makedirs(self.stage, exist_ok=True)
            os.replace(d, old)                           # at once or not at all
            shutil.rmtree(self.stage, ignore_errors=True)
        self.log('mod removed: %s' % mid)

    def _idle(self):
        if self.in_use():
            raise StoreError(_('Close the game and stop the servers first.'))
        if self.job['state'] in ('downloading', 'installing'):
            raise StoreError(_('A mod is already being installed.'))

    # ------------------------------------------------------------ for the game
    def active(self):
        """The mods the servers and the client get, in the order they apply: on, readable, with everything they require also on (and before them)."""
        rows = {m['id']: m for m in self.rows() if m['on'] and not m['error']}
        done, out = {}, []

        def add(m):
            if m['id'] not in done:
                done[m['id']] = False                    # a circle of requirements: none of its mods
                if all(r in rows and add(rows[r]) for r in m['requires']):
                    done[m['id']] = True
                    out.append(m)
            return done[m['id']]
        for m in rows.values():
            add(m)
        return [{'id': m['id'], 'path': self.folder(m['id']), 'code': m['code'] == 'approved', 'settings': m['current']} for m in out]

    def env(self, code=True):
        """OO_MODS for the servers (mods.py), None without mods. code=False: a guest's web server, only its images are the guest's."""
        entries = [dict(m, code=m['code'] and code) for m in self.active()]
        return json.dumps(entries) if entries else None

    def signature(self):
        """Changes when the servers need a restart: another set or order of mods, or another data file or code."""
        out = []
        for m in self.active():
            st = [(f, s.st_size, s.st_mtime_ns) for f in files(m['path']) if f.startswith('data/') or f.lower().endswith(CODE)
                  for s in [os.stat(os.path.join(m['path'], *f.split('/')))]]
            out.append((m['id'], m['code'], json.dumps(m['settings'], sort_keys=True), st))
        return out

    @staticmethod
    def _sha256(folder, name):
        with open(os.path.join(folder, *name.split('/')), 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    def write_client(self, client, win_path):
        """PLAY: the list the plugin reads in the client folder; the files stay where they are. The plugin loads a DLL only with the fingerprint
        written here: an old list (the client opened without the panel) must not load code that changed since the player approved it."""
        if not client or not os.path.isdir(os.path.join(client, 'BepInEx')):
            return
        out = []
        for m in self.active():
            names = [f for f in files(m['path']) if f.startswith('client/') and f.count('/') == 1 and f.lower().endswith('.dll')] if m['code'] else []
            out.append({'id': m['id'], 'folder': win_path(m['path']), 'dlls': [{'file': f, 'sha256': self._sha256(m['path'], f)} for f in names],
                        'settings': m['settings']})
        p = os.path.join(client, CLIENT_FILE)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf8') as fh:
            json.dump({'mods': out}, fh, ensure_ascii=False)

    # ------------------------------------------------------------ GitHub
    def _request(self, url, accept='application/vnd.github+json'):
        req = Request(url, headers={'Accept': accept, 'User-Agent': 'OpenOrbit', 'X-GitHub-Api-Version': '2022-11-28'})
        try:
            return self.opener(req, timeout=TIMEOUT)
        except HTTPError as e:
            if e.code == 404:
                raise StoreError(_('Not found on GitHub: the repository may be private or renamed, or it has no release.'))
            if e.code in (403, 429) and (e.headers or {}).get('X-RateLimit-Remaining') == '0':
                raise StoreError(_('GitHub request limit reached; try again within an hour.'))
            raise StoreError(_('GitHub did not answer (HTTP %s).', e.code))
        except (OSError, http.client.HTTPException) as e:
            raise StoreError(_('Could not reach GitHub (check your internet connection): %s', getattr(e, 'reason', e)))

    def _json(self, url):
        try:
            with self._request(url) as r:
                d = json.loads(r.read(16 << 20).decode('utf8'))
        except (ValueError, OSError, http.client.HTTPException):
            raise StoreError(_('GitHub gave an unexpected answer.'))
        if not isinstance(d, dict):
            raise StoreError(_('GitHub gave an unexpected answer.'))
        return d

    def release(self, repo):
        """The latest release of a repository -> {tag, url, size, sha256}."""
        d = self._json('%s/repos/%s/releases/latest' % (API, repo))
        tag = str(d.get('tag_name') or '')
        zips = [a for a in d.get('assets') or [] if str(a.get('name')).lower().endswith('.zip') and a.get('state') == 'uploaded']
        if len(zips) > 1:                                # several: the one named openorbit*.zip
            zips = [a for a in zips if a['name'].lower().startswith('openorbit')][:1] or zips[:1]
        if zips:
            url, size, digest = zips[0].get('browser_download_url'), zips[0].get('size') or 0, zips[0].get('digest') or ''
            ok = str(url).startswith('https://github.com/')
        else:
            url, size, digest = d.get('zipball_url'), 0, ''
            ok = str(url).startswith(API + '/')
        if not tag or not ok:
            raise StoreError(_('GitHub gave an unexpected answer.'))
        return {'tag': tag[:100], 'url': url, 'size': int(size), 'sha256': digest[7:].lower() if digest.startswith('sha256:') else ''}

    def discover(self):
        """The public repositories with the topic TOPIC, the most starred first."""
        d = self._json('%s/search/repositories?q=%s&sort=stars&per_page=50' % (API, quote('topic:%s' % TOPIC)))
        have = {(m['repo'] or '').lower() for m in self.rows()}
        return [{'repo': r['full_name'], 'description': str(r.get('description') or '')[:300], 'stars': int(r.get('stargazers_count') or 0),
                 'updated': str(r.get('pushed_at') or '')[:10], 'installed': r['full_name'].lower() in have}
                for r in d.get('items') or [] if REPO.match(str(r.get('full_name')))]

    def check(self):
        """Asks GitHub for the latest release of the installed mods; the last error if there was one."""
        self.next_check, error, found = time.time() + CHECK_SEC, None, {}
        for m in self.rows():
            if m['repo']:
                try:
                    found[m['id']] = self.release(repo_name(m['repo']))['tag']
                except StoreError as e:
                    error = str(e)
                    self.log('mod update check (%s): %s' % (m['id'], e))

        def fn(rows):
            for m in rows:
                m['latest'] = found.get(m['id'], m['latest'])
        if found:
            self._change(fn)
        return error

    # ------------------------------------------------------------ installing
    def state(self):
        with self.lock:
            return dict(self.job)

    def _set(self, **kw):
        with self.lock:
            self.job.update(kw)

    def install(self, repo=None, file=None, wait=False):
        """Installs or updates a mod from a repository's latest release, or from a .zip file or folder (a copy), in a thread (state() follows it)."""
        repo = repo_name(repo) if repo else None
        with self.lock:
            self._idle()
            self.stop.clear()
            self.job = {'state': 'downloading' if repo else 'installing', 'name': repo or os.path.basename(os.path.normpath(file)) or file, 'done': 0, 'total': 0,
                        'error': None, 'id': None}
        t = threading.Thread(target=self._install, args=(repo, file), daemon=True)
        t.start()
        if wait:
            t.join()
        return self.state()

    def _tick(self, n):
        if self.stop.is_set():
            raise Cancelled
        self._set(done=self.job['done'] + n)

    def _install(self, repo, file):
        try:
            shutil.rmtree(self.stage, ignore_errors=True)
            os.makedirs(self.stage, exist_ok=True)
            r = self.release(repo) if repo else None
            if r:
                file = os.path.join(self.stage, 'mod.zip')
                self._download(r, file)
            self._set(state='installing', done=0, total=0)
            new = os.path.join(self.stage, 'new')
            (copy_folder if os.path.isdir(file) else unpack)(file, new, self._tick)
            try:
                about = MODS.read(new)
            except MODS.ModError as e:
                raise StoreError(str(e))
            self._place(new, about['id'], repo, r and r['tag'])
            self._set(state='done', id=about['id'])
            self.log('mod installed: %s %s (%s)' % (about['id'], about['version'], repo or 'from this computer'))
        except Cancelled:
            self._set(state='idle')
        except StoreError as e:
            self._set(state='error', error=str(e))
            self.log('mod could not be installed: %s' % e)
        except Exception as e:
            self._set(state='error', error=_('Unexpected error: %r', e))
            self.log('mod could not be installed: %r' % e)
        finally:
            shutil.rmtree(self.stage, ignore_errors=True)

    def _download(self, r, path):
        if r['size'] > MAX_ZIP:
            raise StoreError(_('The archive is too large.'))
        if r['size'] + SPARE > shutil.disk_usage(self.stage).free:
            raise StoreError(_('Not enough disk space for the mod.'))
        self._set(total=r['size'])
        h, n = hashlib.sha256(), 0
        try:
            with self._request(r['url'], 'application/octet-stream') as src, open(path, 'wb') as out:
                while True:
                    b = src.read(CHUNK)
                    if not b:
                        break
                    n += len(b)
                    if n > MAX_ZIP:
                        raise StoreError(_('The archive is too large.'))
                    h.update(b)
                    out.write(b)
                    self._tick(len(b))
        except (OSError, http.client.HTTPException) as e:
            raise StoreError(_('The download was interrupted: %s', e))
        if (r['size'] and n != r['size']) or (r['sha256'] and h.hexdigest() != r['sha256']):
            raise StoreError(_('The download is damaged: try again.'))

    def _place(self, new, mid, repo, tag):
        """The checked new version takes the old one's place; the on switch and the approval stay (the approval counts only for the same code)."""
        with self.lock:
            if self.in_use():                            # the game was opened during the download
                raise StoreError(_('Close the game and stop the servers first.'))
            old = next((m for m in self.rows() if m['id'] == mid), None)
            if old and old['repo'] and (repo or '').lower() != old['repo'].lower():     # another author's mod must not take over an id
                raise StoreError(_('The mod %s is already installed from another source (%s): remove it first.', mid, old['repo']))
            d, away = self.folder(mid), os.path.join(self.stage, 'old')
            os.makedirs(self.dir, exist_ok=True)
            if os.path.isdir(d):
                os.replace(d, away)
            try:
                os.replace(new, d)
            except OSError:
                if os.path.isdir(away):
                    os.replace(away, d)
                raise
            self._change(lambda rows: self._row(rows, mid).update(repo=repo or None, tag=tag, latest=tag))
