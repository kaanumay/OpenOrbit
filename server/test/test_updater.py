"""Test of the panel's GitHub update (no internet; panel/updater.py, panel.py):
- zip mode (a manually downloaded install, no git), with a fake GitHub API: the installed version from server/surum.txt (the archive's
  export-subst) or from the record of the last update; check (up to date / available); install: changed and new files are written,
  unchanged ones are not touched, those absent from the new version are removed (the old list first from GitHub's tree, then from the
  record), the old states are in the backup; user data (save, logs, personal templates, client, protocol versions) never changes, even if
  it is in the archive; when a new ZIP is unpacked by hand the version comes from version.txt; an install of unknown version; at most 2 backups;
- errors: no repository (404), rate limit, no internet, corrupt archive, another project's archive, harmful path: no file changes;
- the token (OO_GITHUB_TOKEN) is sent only to the API and not on redirects;
- git mode (with a temporary local remote): up to date, fast-forward, local changes (untouched), unpushed commit; untracked user files
  are not an obstacle;
- rename (OpenOrbit): the files the updater looks for are in the repository, no file name contains DarkOrbit;
- panel: automatic install only when idle and the setup wizard is finished, not installed on "notify"; restart after install when idle;
  warnings; API.
The real save and settings are not used (temporary folder).

Usage: python -I test_updater.py
"""
import io, json, os, shutil, subprocess, sys, tempfile, threading, time, zipfile
from urllib.error import HTTPError, URLError

TMP = tempfile.mkdtemp(prefix='oo_updater_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.normpath(os.path.join(HERE, '..'))
PANEL = os.path.join(SERVER, 'panel')
sys.path.insert(0, SERVER)
sys.path.insert(0, PANEL)
import updater as G        # noqa: E402

REPO = 'https://api.github.com/repos/%s' % G.REPO
SHA = {k: (k * 40)[:40] for k in 'abcdef'}
BASE = {'OpenOrbit Panel.pyw': b'pyw', 'server/panel/panel.py': b'panel v1', 'server/game.py': b'game v1', 'README.md': b'readme',
        'server/data/items.json': b'{"a": 1}', 'server/old_module.py': b'old', 'tools/il2cpp/pe.py': b'pe'}


def version(files, sha):
    out = dict(files)
    out['server/surum.txt'] = ('%s 2026-10-18T12:00:00+03:00\n' % sha).encode()
    return out


V = {SHA['a']: version(BASE, SHA['a'])}
V[SHA['b']] = version(dict({k: v for k, v in BASE.items() if k != 'server/old_module.py'}, **{
    'server/panel/panel.py': b'panel v2', 'server/new_module.py': b'new', 'server/panel/updater.py': b'g',
    'server/save/bad.json': b'from-archive', 'server/data/login.json': b'from-archive', 'DarkOrbit_Version1.1.114/x.dll': b'from-archive'}), SHA['b'])
V[SHA['c']] = version(dict({k: v for k, v in V[SHA['b']].items() if k != 'server/new_module.py' and k != 'server/surum.txt'},
                           **{'server/game.py': b'game v3'}), SHA['c'])
V[SHA['d']] = version(dict(V[SHA['c']], **{'README.md': b'readme v4'}), SHA['d'])


def zip_of(sha, extra=None, top=None):
    buf = io.BytesIO()
    top = top or 'kaanumay-OpenOrbit-%s/' % sha[:7]
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(dict(V[sha], **(extra or {})).items()):
            z.writestr(top + name, data)
    return buf.getvalue()


class Resp:
    def __init__(self, data, headers=None):
        self.f, self.headers, self.status = io.BytesIO(data), headers or {}, 200

    def read(self, n=-1):
        return self.f.read(n)

    def close(self):
        pass


class Hub:
    """Fake GitHub: last commit, tree, archive; optional errors."""

    def __init__(self, latest):
        self.latest, self.calls, self.fail, self.zips, self.auth = latest, [], None, {}, []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.calls.append(url)
        self.auth.append((url, req.get_header('Authorization'), 'Authorization' in req.headers))
        if self.fail == 'none':
            raise HTTPError(url, 404, 'Not Found', {}, None)
        if self.fail == 'cap':
            raise HTTPError(url, 403, 'Forbidden', {'X-RateLimit-Remaining': '0'}, None)
        if self.fail == 'internet':
            raise URLError('getaddrinfo failed')
        if url == '%s/commits/main' % REPO:
            return Resp(json.dumps({'sha': self.latest, 'commit': {'committer': {'date': '2026-10-18T12:00:00Z'},
                                                                   'message': 'Version %s\n\ndetail' % self.latest[:1]}}).encode())
        if url.startswith('%s/git/trees/' % REPO):
            sha = url.split('/git/trees/')[1].split('?')[0]
            if sha not in V:
                raise HTTPError(url, 404, 'Not Found', {}, None)
            return Resp(json.dumps({'tree': [{'path': p, 'type': 'blob'} for p in V[sha]], 'truncated': False}).encode())
        if url.startswith('%s/zipball/' % REPO):
            sha = url.rsplit('/', 1)[1]
            data = self.zips.get(sha) or zip_of(sha)
            return Resp(data, {'Content-Length': str(len(data))})
        raise HTTPError(url, 404, 'Not Found', {}, None)


def write_tree(root, files):
    for rel, data in files.items():
        p = os.path.join(root, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data)


def read_tree(root, skip=('server/save/', 'server/logs/', 'DarkOrbit_Version', 'server/data/login.json', 'server/data/protokol/')):
    out = {}
    for dp, dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, root).replace(os.sep, '/')
            if not rel.startswith(skip):
                out[rel] = open(p, 'rb').read()
    return out


USER = {'server/save/kayitlar/ana/profile.json': b'record', 'server/save/settings.json': b'setting', 'server/logs/gs.log': b'daily',
        'server/data/login.json': b'personal template', 'DarkOrbit_Version1.1.114/DarkOrbit.exe': b'MZ',
        'server/data/protokol/1.1.114/protocol.json': b'produced'}


def wait(u, timeout=10):
    t = time.time() + timeout
    while u.running() and time.time() < t:
        time.sleep(0.01)
    assert not u.running()
    return u.state()


def zip_mode():
    assert G.protected('server/cdn/do_img/new/bg/x.jpg') and not G.protected('server/cdn/flashAPI/brNews.php')   # those downloaded from the official CDN
    root = os.path.join(TMP, 'zip_install')
    save = os.path.join(root, 'server', 'save')
    write_tree(root, V[SHA['a']])
    write_tree(root, USER)
    hub = Hub(SHA['a'])
    u = G.Updater(root, save, log=lambda s: None, opener=hub, go=None)
    assert u.mode() == 'zip' and u.installed()['version'] == SHA['a'] and u.installed()['date'].startswith('2026-10-18')
    st = u.check()
    assert st['state'] == 'up_to_date' and st['last']['version'] == SHA['a'] and st['last']['message'] == 'Version a', st
    try:
        u.install_async()
        raise AssertionError('must not install when up to date')
    except G.UpdateError:
        pass
    # a -> b: changed, new, removed; the user paths in the archive are ignored
    hub.latest = SHA['b']
    assert u.check()['state'] == 'exists'
    m0 = os.path.getmtime(os.path.join(root, 'server', 'game.py'))
    time.sleep(0.05)
    u.install_async()
    st = wait(u)
    assert st['state'] == 'installed' and st['built']['version'] == SHA['b'], st
    want = {k: v for k, v in V[SHA['b']].items() if not G.protected(k)}
    assert read_tree(root) == want, sorted(set(read_tree(root)) ^ set(want))
    assert all(open(os.path.join(root, *k.split('/')), 'rb').read() == v for k, v in USER.items())     # the user data is the same
    assert not os.path.exists(os.path.join(root, 'server', 'save', 'bad.json'))
    assert not os.path.exists(os.path.join(root, 'DarkOrbit_Version1.1.114', 'x.dll'))
    assert os.path.getmtime(os.path.join(root, 'server', 'game.py')) == m0                          # the unchanged one was not touched
    assert (st['changed'], st['removed']) == (4, 1), st          # panel.py, new_module, updater.py, version.txt; old_module
    bot_clan = st['backup']
    assert open(os.path.join(bot_clan, 'server', 'panel', 'panel.py'), 'rb').read() == b'panel v1'
    assert open(os.path.join(bot_clan, 'server', 'old_module.py'), 'rb').read() == b'old'
    assert any('/git/trees/%s' % SHA['a'] in c for c in hub.calls)                                  # the old list from GitHub
    saved = json.load(open(os.path.join(save, 'update.json'), encoding='utf8'))
    assert saved['version'] == SHA['b'] and saved['previous'] == SHA['a'] and 'server/new_module.py' in saved['files']
    assert u.check()['state'] == 'installed'                          # until restarted, 'up to date' does not cover an installed update
    u = G.Updater(root, save, log=lambda s: None, opener=hub, go=None)             # restart
    assert u.check()['state'] == 'up_to_date'
    # b -> c: the old list from the record (GitHub's tree is not requested)
    hub.latest, hub.calls = SHA['c'], []
    assert u.check()['state'] == 'exists'
    u.install_async()
    st = wait(u)
    want = {k: v for k, v in V[SHA['c']].items() if not G.protected(k)}
    assert st['state'] == 'installed' and read_tree(root) == want, sorted(set(read_tree(root)) ^ set(want))
    assert not any('/git/trees/' in c for c in hub.calls), hub.calls
    # the user unpacked the new ZIP by hand (d): the version from version.txt
    write_tree(root, V[SHA['d']])
    u = G.Updater(root, save, log=lambda s: None, opener=hub, go=None)             # restart
    assert u.installed(fresh=True)['version'] == SHA['d']
    hub.latest = SHA['d']
    assert u.check()['state'] == 'up_to_date'
    # at most 2 backups
    for k in range(3):
        hub.latest = SHA['e'] if k % 2 == 0 else SHA['d']
        V.setdefault(SHA['e'], version(dict(V[SHA['d']], **{'README.md': b'e'}), SHA['e']))
        assert u.check()['state'] == 'exists'
        u.install_async()
        assert wait(u)['state'] == 'installed'
        u = G.Updater(root, save, log=lambda s: None, opener=hub, go=None)             # restart
        time.sleep(1.1)                                      # the backup folder's name has seconds
    assert len([n for n in os.listdir(os.path.join(save, 'update')) if n.startswith('backup_')]) == G.BACKUP_COUNT
    print('zip mode: ok')


def errors():
    root = os.path.join(TMP, 'errors')
    save = os.path.join(root, 'server', 'save')
    write_tree(root, V[SHA['a']])
    before = read_tree(root)
    hub = Hub(SHA['b'])
    u = G.Updater(root, save, log=lambda s: None, opener=hub, go=None)
    for fail, word in (('none', 'bulunamadı'), ('cap', 'sınırı'), ('internet', 'ulaşılamadı')):
        hub.fail = fail
        st = u.check()
        assert st['state'] == 'error' and word in st['error'], (fail, st)
    hub.fail = None
    for kind, extra, word in (('corrupt', None, 'bozuk'), ('another', None, 'projenin'), ('harmful', {'../../bad.txt': b'x'}, 'geçersiz yol')):
        hub.zips[SHA['b']] = b'PK bozuk' if kind == 'corrupt' else zip_of(SHA['b'], extra)
        if kind == 'another':
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as z:
                z.writestr('other-project/README.md', b'x')
            hub.zips[SHA['b']] = buf.getvalue()
        assert u.check()['state'] == 'exists'
        u.install_async()
        st = wait(u)
        assert st['state'] == 'error' and word in st['error'], (kind, st)
        assert read_tree(root) == before, kind
    assert not os.path.exists(os.path.join(TMP, 'bad.txt'))
    # an install of unknown version (version.txt did not come from the archive): installed, nothing removed
    root2 = os.path.join(TMP, 'unknown')
    files = dict(V[SHA['a']], **{'server/surum.txt': b'$Format:%H %cI$\n', 'server/extra.py': b'x'})
    write_tree(root2, files)
    hub2 = Hub(SHA['b'])
    u2 = G.Updater(root2, os.path.join(root2, 'server', 'save'), log=lambda s: None, opener=hub2, go=None)
    assert u2.installed()['version'] is None and u2.check()['state'] == 'exists'
    u2.install_async()
    assert wait(u2)['state'] == 'installed' and os.path.isfile(os.path.join(root2, 'server', 'extra.py'))
    assert u2.installed(fresh=True)['version'] == SHA['b']
    # token: only to the API, not sent on redirect (unredirected)
    os.environ['OO_GITHUB_TOKEN'] = 'test-belirteci'
    try:
        hub2.auth = []
        u2 = G.Updater(root2, os.path.join(root2, 'server', 'save'), log=lambda s: None, opener=hub2, go=None)   # restart
        u2.check()
        assert hub2.auth and all(a == 'Bearer test-belirteci' and not redirected for url, a, redirected in hub2.auth), hub2.auth
    finally:
        del os.environ['OO_GITHUB_TOKEN']
    hub2.auth = []
    u2.check()
    assert all(a is None for url, a, r in hub2.auth)
    print('errors: ok')


def go(cwd, *args):
    r = subprocess.run(['git', '-C', cwd] + list(args), capture_output=True, text=True,
                       env=dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t'))
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()


def reward_pass():
    """Rename (OpenOrbit, 2026-10-24): the files the updater looks for are in the archive; no file name contains DarkOrbit
    (user decision; the old "DarkOrbit Panel.pyw" was removed)."""
    tracked = go(os.path.dirname(SERVER), 'ls-files').splitlines()
    assert set(G.REQUIRED) <= set(tracked)
    assert not [f for f in tracked if 'darkorbit' in f.lower()], [f for f in tracked if 'darkorbit' in f.lower()]


def git_mode():
    if not shutil.which('git'):
        print('git mode: no git, skipped')
        return
    bare, dev, user = (os.path.join(TMP, n) for n in ('uzak.git', 'developer', 'user'))
    go(TMP, 'init', '-q', '--bare', '-b', 'main', bare)
    go(TMP, 'clone', '-q', bare, dev)
    go(dev, 'symbolic-ref', 'HEAD', 'refs/heads/main')
    go(dev, 'config', 'core.autocrlf', 'false')
    write_tree(dev, BASE)
    go(dev, 'add', '-A')
    go(dev, 'commit', '-qm', 'first')
    go(dev, 'push', '-q', 'origin', 'main')
    go(TMP, 'clone', '-q', bare, user)
    write_tree(user, USER)                                   # untracked user files are not an obstacle
    u = G.Updater(user, os.path.join(user, 'server', 'save'), log=lambda s: None, opener=None)
    assert u.mode() == 'git' and u.installed()['version'] == go(user, 'rev-parse', 'HEAD')
    assert u.check()['state'] == 'up_to_date'
    write_tree(dev, {'server/game.py': b'game v2'})
    go(dev, 'commit', '-qam', 'second version')
    go(dev, 'push', '-q', 'origin', 'main')
    st = u.check()
    assert st['state'] == 'exists' and st['last']['version'] == go(dev, 'rev-parse', 'HEAD') and st['last']['message'] == 'second version', st
    u.install_async()
    st = wait(u, 30)
    assert st['state'] == 'installed' and go(user, 'rev-parse', 'HEAD') == go(dev, 'rev-parse', 'HEAD'), st
    assert open(os.path.join(user, 'server', 'game.py'), 'rb').read() == b'game v2'
    assert all(open(os.path.join(user, *k.split('/')), 'rb').read() == v for k, v in USER.items())
    # local change: untouched
    u = G.Updater(user, os.path.join(user, 'server', 'save'), log=lambda s: None, opener=None)   # restart
    write_tree(user, {'README.md': b'mine'})
    write_tree(dev, {'server/game.py': b'game v3'})
    go(dev, 'commit', '-qam', 'third')
    go(dev, 'push', '-q', 'origin', 'main')
    st = u.check()
    assert st['state'] == 'local_changes', st
    try:
        u.install_async()
        raise AssertionError('must not install with a local change')
    except G.UpdateError:
        pass
    assert open(os.path.join(user, 'README.md'), 'rb').read() == b'mine'
    # unpushed commit (developer copy)
    go(user, 'commit', '-qam', 'local')
    assert u.check()['state'] == 'local_ahead'
    print('git mode: ok')


def panel():
    import panel as PN
    calls = []

    class FakeUpd:
        def __init__(self):
            self.d = {'state': 'exists', 'running': False, 'last': {'version': SHA['b'], 'date': None, 'message': 'x'}, 'built': {'version': SHA['a']}}

        def state(self):
            return dict(self.d)

        def check(self):
            calls.append('check')
            return self.state()

        def install_async(self):
            calls.append('install')
            self.d['state'] = 'installing'
            return self.state()

    real_upd, real_restart, real_idle_clients = PN.UPD, PN.restart, PN.IST.running_clients
    PN.UPD, PN.restart = FakeUpd(), lambda: calls.append('restart')
    PN.IST.running_clients = lambda: []
    try:
        PN.CFG.update({'update': 'auto', 'setup_done': False})
        PN.STATE['next_check'] = 0
        PN.update_tick(time.time())
        assert calls == ['check'], calls                                     # not installed before the wizard finishes
        w = [x for x in PN.warnings() if x['page'] == 'panel']
        assert w and 'Panel sayfasından' in w[0]['text'], w
        PN.CFG.update({'setup_done': True})
        busy = PN.MANAGER.running
        PN.MANAGER.running = lambda: True
        try:
            PN.update_tick(time.time())
            assert calls == ['check'], calls                                 # game open: waits
            w = [x for x in PN.warnings() if x['page'] == 'panel']
            assert 'kendiliğinden kurulur' in w[0]['text'], w
            try:
                PN.h_post('/api/update/install', {})
                raise AssertionError('must not install while the game is open')
            except PN.Error:
                pass
        finally:
            PN.MANAGER.running = busy
        PN.CFG.update({'update': 'notify'})
        PN.update_tick(time.time())
        assert calls == ['check'], calls                                     # only notify
        PN.CFG.update({'update': 'auto'})
        PN.update_tick(time.time())
        assert calls == ['check', 'install'], calls
        PN.UPD.d['state'] = 'installed'
        PN.update_tick(time.time())
        assert calls[-1] == 'restart', calls
        g = PN.h_get('/api/update', {})
        assert g['setting'] == 'auto' and g['idle'] is True and g['state'] == 'installed'
        PN.CFG.update({'update': 'off'})
        PN.UPD.d['state'] = 'exists'
        PN.STATE['next_check'] = 0
        n = len(calls)
        PN.update_tick(time.time())
        assert len(calls) == n                                                # off: no check either
        try:
            PN.CFG.update({'update': 'another'})
            raise AssertionError('invalid choice')
        except ValueError:
            pass
    finally:
        PN.UPD, PN.restart, PN.IST.running_clients = real_upd, real_restart, real_idle_clients
    print('panel: ok')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        zip_mode()
        errors()
        reward_pass()
        git_mode()
        panel()
        print('OK: zip mode (version, install, removal, backup, user data kept), errors, token, git mode '
              '(fast-forward, local change, unpushed commit), panel automatic install and restart, rename transition')
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
