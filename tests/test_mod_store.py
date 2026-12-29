"""The panel's mods (server/panel/mod_store.py) and the example mod: installing from a release and a file, the checks of an archive, the approval of
code, updates, order and requirements, settings, what the servers and the client plugin get, and the panel's requests. GitHub is a fake opener."""
import hashlib, io, json, os, shutil, sys, tempfile, unittest, zipfile
from urllib.error import HTTPError

TMP = tempfile.mkdtemp(prefix='oo_mod_store_panel_')
os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'save'), os.path.join(TMP, 'logs')         # paths.py: not the real ones
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'server', 'panel'), os.path.join(ROOT, 'server')]
import lang as D                 # noqa: E402
D.bind(lambda: 'en')
import mod_store as M            # noqa: E402
import processes as PR           # noqa: E402


def archive(files, about=None, head=''):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        if about is not None:
            z.writestr(head + 'mod.json', json.dumps(dict({'id': 'hd', 'api': 1, 'version': '1'}, **about)))
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


class Hub:
    """GitHub: repo -> (tag, zip, asset name or None for the source archive)."""

    def __init__(self):
        self.repos, self.limit, self.digest, self.asked = {}, False, True, []

    def __call__(self, req, timeout=0):
        url = req.full_url
        self.asked.append(url)
        if self.limit:
            raise HTTPError(url, 403, 'limit', {'X-RateLimit-Remaining': '0'}, None)
        if '/search/' in url:
            return io.BytesIO(json.dumps({'items': [{'full_name': 'a/hd', 'description': 'HD', 'stargazers_count': 3, 'pushed_at': '2026-12-01T00:00:00Z'},
                                                    {'full_name': '../bad'}]}).encode())
        for repo, (tag, data, name) in self.repos.items():
            if url == 'https://api.github.com/repos/%s/releases/latest' % repo:
                assets = [{'name': name, 'state': 'uploaded', 'size': len(data), 'browser_download_url': 'https://github.com/%s/x.zip' % repo,
                           'digest': 'sha256:' + (hashlib.sha256(data).hexdigest() if self.digest else '0' * 64)}] if name else []
                return io.BytesIO(json.dumps({'tag_name': tag, 'assets': assets, 'zipball_url': 'https://api.github.com/%s/zip' % repo}).encode())
            if url in ('https://github.com/%s/x.zip' % repo, 'https://api.github.com/%s/zip' % repo):
                return io.BytesIO(data)
        raise HTTPError(url, 404, 'no', {}, None)


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='oo_mod_store_')
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.hub = Hub()
        self.s = M.Store(self.dir, log=lambda t: None, opener=self.hub)

    def file(self, data):
        p = os.path.join(self.dir, 'in.zip')
        with open(p, 'wb') as fh:
            fh.write(data)
        return self.s.install(file=p, wait=True)

    def row(self, mid='hd'):
        return next(m for m in self.s.rows() if m['id'] == mid)


class Installing(StoreCase):
    def test_texture_pack_from_a_release_needs_no_approval(self):
        self.hub.repos['a/hd'] = 'v1', archive({'pack/assets/Texture/goliath_diffuse_512.dds': 'x', 'README.md': 'not part'}, {'name': 'OpenOrbit HD'}, 'pack/'), 'hd.zip'
        r = self.s.install(repo='https://github.com/a/hd', wait=True)
        self.assertEqual((r['state'], r['id']), ('done', 'hd'), r)
        m = self.row()
        self.assertEqual((m['name'], m['repo'], m['tag'], m['code'], m['on']), ('OpenOrbit HD', 'a/hd', 'v1', 'none', False))
        self.assertEqual(sorted(M.files(self.s.folder('hd'))), ['assets/Texture/goliath_diffuse_512.dds', 'mod.json'])
        self.assertIsNone(self.s.env())
        self.s.set_on('hd', True)
        self.assertEqual([m['id'] for m in json.loads(self.s.env())], ['hd'])
        self.assertFalse(os.path.exists(self.s.stage))

    def test_source_archive_without_an_attached_zip(self):
        self.hub.repos['a/hd'] = 'v1', archive({'a-hd-123/data/bank.json': '{}'}, {}, 'a-hd-123/'), None
        self.assertEqual(self.s.install(repo='a/hd', wait=True)['state'], 'done')

    def test_damaged_download_and_limit_leave_the_old_version(self):
        self.hub.repos['a/hd'] = 'v1', archive({'a.txt': '1'}, {}), 'hd.zip'
        self.s.install(repo='a/hd', wait=True)
        self.hub.repos['a/hd'], self.hub.digest = ('v2', archive({'a.txt': '2'}, {}), 'hd.zip'), False
        self.assertIsNone(self.s.check())
        self.assertTrue(self.row()['update'])
        self.assertIn('damaged', self.s.install(repo='a/hd', wait=True)['error'])
        self.assertEqual(self.row()['tag'], 'v1')
        self.hub.limit = True
        self.assertIn('limit', self.s.install(repo='a/hd', wait=True)['error'])
        self.hub.limit, self.hub.digest = False, True
        self.assertEqual(self.s.install(repo='a/hd', wait=True)['state'], 'done')
        self.assertFalse(self.row()['update'])
        with open(os.path.join(self.s.folder('hd'), 'a.txt')) as fh:
            self.assertEqual(fh.read(), '2')

    def test_bad_archives(self):
        for files in ({'../out.txt': 'x'}, {'a/../../out.txt': 'x'}, {'/abs.txt': 'x'}, {'C:/x.txt': 'x'}, {'nul.txt': 'x'}, {'a.txt': '1', 'A.txt': '2'}):
            self.assertEqual(self.file(archive(files, {}))['state'], 'error', files)
        self.assertIn('mod.json', self.file(archive({'a.txt': 'x'}))['error'])
        self.assertIn('corrupt', self.file(b'not a zip')['error'])
        self.assertIn('more than one', self.file(archive({'b/mod.json': '{}'}, {}, 'a/'))['error'])
        self.assertIn('id', self.file(archive({}, {'id': '../x'}))['error'])
        self.assertIn('newer', self.file(archive({}, {'api': 99}))['error'])
        self.assertEqual(self.s.rows(), [])
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'out.txt')))
        link = io.BytesIO()
        with zipfile.ZipFile(link, 'w') as z:
            z.writestr('mod.json', '{"id": "hd", "api": 1}')
            i = zipfile.ZipInfo('link')
            i.external_attr = 0o120777 << 16
            z.writestr(i, '/etc/passwd')
        self.assertEqual(self.file(link.getvalue())['state'], 'error')

    def test_a_folder_of_this_computer(self):
        src = os.path.join(self.dir, 'work', 'my-mod')
        def put(name, text='x'):
            p = os.path.join(src, *name.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as fh:
                fh.write(text)
        put('data/bank.json', '{}')
        folder = lambda p=src: self.s.install(file=p, wait=True)
        self.assertIn('mod.json', folder()['error'])
        put('mod.json', '{"id": "hd", "api": 1}')
        for name in ('.git/config', '__pycache__/server.pyc', 'server.py'):
            put(name)
        r = folder(src + os.sep)                               # macOS gives the path with a / at the end
        self.assertEqual((r['state'], r['id'], r['name']), ('done', 'hd', 'my-mod'), r)
        self.assertEqual(sorted(M.files(self.s.folder('hd'))), ['data/bank.json', 'mod.json', 'server.py'])
        self.assertEqual((self.row()['code'], self.row()['repo'], self.row()['on']), ('new', None, False))
        self.s.set_on('hd', True)
        put('data/npc.json', '{}')                              # changed and imported again: replaced, the switch stays
        os.remove(os.path.join(src, 'data', 'bank.json'))
        self.assertEqual(folder(os.path.dirname(src))['state'], 'done')                       # the folder around it
        self.assertEqual(sorted(M.files(self.s.folder('hd'))), ['data/npc.json', 'mod.json', 'server.py'])
        self.assertTrue(self.row()['on'])
        self.assertEqual(folder(self.s.folder('hd'))['state'], 'done')                        # the installed one itself: no harm
        self.assertTrue(os.path.isfile(os.path.join(src, 'mod.json')))
        shutil.copytree(src, src + '-2')
        self.assertIn('more than one', folder(os.path.dirname(src))['error'])

    def test_names(self):
        self.assertEqual(M.repo_name(' https://github.com/a/b.git '), 'a/b')
        for bad in ('', 'a', 'a/b/c', 'https://example.com/a/b', 'a/..', 'a/b?x'):
            self.assertRaises(M.StoreError, M.repo_name, bad)
        self.assertEqual([r['repo'] for r in self.s.discover()], ['a/hd'])

    def test_another_source_does_not_take_over_a_mod(self):
        self.hub.repos.update({'a/hd': ('v1', archive({}, {}), 'x.zip'), 'evil/hd': ('v9', archive({}, {}), 'x.zip')})
        self.s.install(repo='a/hd', wait=True)
        self.assertIn('another source', self.s.install(repo='evil/hd', wait=True)['error'])
        self.s.remove('hd')
        self.assertEqual(self.s.install(repo='evil/hd', wait=True)['state'], 'done')

    def test_not_while_the_game_is_open(self):
        self.file(archive({}, {}))
        self.s.in_use = lambda: True
        for fn in (lambda: self.s.install(repo='a/hd'), lambda: self.s.remove('hd')):
            self.assertRaises(M.StoreError, fn)
        self.s.set_on('hd', True)                             # applies at the next start


class Code(StoreCase):
    def test_only_approved_code_goes_to_the_game(self):
        code = {'server.py': 'def setup(mod): pass', 'client/hd.dll': 'dll', '__pycache__/server.cpython-313.pyc': 'hidden', 'assets/a.png': 'x'}
        self.file(archive(code, {}))
        self.assertFalse(os.path.exists(os.path.join(self.s.folder('hd'), '__pycache__')))
        self.s.set_on('hd', True)
        self.assertEqual((self.row()['code'], json.loads(self.s.env())[0]['code']), ('new', False))
        self.assertRaises(M.StoreError, self.s.approve, 'hd', 'other')
        self.s.approve('hd', self.row()['digest'])
        self.assertTrue(json.loads(self.s.env())[0]['code'])
        self.assertFalse(json.loads(self.s.env(code=False))[0]['code'])
        self.file(archive(dict(code, **{'assets/a.png': 'y'}), {'version': '2'}))              # only an image changed
        self.assertEqual((self.row()['code'], self.row()['on'], self.row()['version']), ('approved', True, '2'))
        self.file(archive(dict(code, **{'client/hd.dll': 'other'}), {'version': '3'}))
        self.assertEqual((self.row()['code'], json.loads(self.s.env())[0]['code']), ('changed', False))

    def test_client_list(self):
        self.file(archive({'client/hd.dll': 'dll', 'client/lib/x.dll': 'x', 'other.dll': 'x'}, {'settings': {'q': {'type': 'choice', 'choices': ['a', 'b'], 'default': 'a'}}}))
        self.s.set_on('hd', True)
        client = os.path.join(self.dir, 'client')
        self.s.write_client(client, str)                      # no BepInEx: nothing to write to
        self.assertFalse(os.path.exists(client))
        os.makedirs(os.path.join(client, 'BepInEx'))

        def got():
            self.s.write_client(client, lambda p: 'Z:' + p)
            with open(os.path.join(client, M.CLIENT_FILE), encoding='utf8') as fh:
                return json.load(fh)['mods']
        self.assertEqual(got(), [{'id': 'hd', 'folder': 'Z:' + self.s.folder('hd'), 'dlls': [], 'settings': {'q': 'a'}}])
        self.s.approve('hd', self.row()['digest'])
        self.assertEqual(got()[0]['dlls'], [{'file': 'client/hd.dll', 'sha256': hashlib.sha256(b'dll').hexdigest()}])
        self.s.set_on('hd', False)
        self.assertEqual(got(), [])


class Order(StoreCase):
    def make(self, mid, **about):
        self.file(archive({'data/bank.json': '{}'}, dict(about, id=mid)))
        self.s.set_on(mid, True)

    def ids(self):
        return [m['id'] for m in self.s.active()]

    def test_order_and_requirements(self):
        self.make('aa', requires=['cc'])
        self.make('bb')
        self.assertEqual((self.ids(), self.row('aa')['missing']), (['bb'], ['cc']))
        self.make('cc')
        self.assertEqual(self.ids(), ['cc', 'aa', 'bb'])
        self.s.move('bb', -1)
        self.assertEqual(self.ids(), ['bb', 'cc', 'aa'])
        self.make('dd', requires=['ee'])
        self.make('ee', requires=['dd'])                      # a circle: neither
        self.assertEqual(self.ids(), ['bb', 'cc', 'aa'])
        self.s.set_on('cc', False)
        self.assertEqual(self.ids(), ['bb'])

    def test_settings(self):
        self.make('aa', settings={'n': {'type': 'number', 'default': 1, 'min': 0, 'max': 5}, 'b': {'type': 'bool', 'default': False}})
        before = self.s.signature()
        self.s.set_value('aa', 'n', 9)
        self.s.set_value('aa', 'b', 'yes')                    # not a bool: the default
        self.assertEqual(json.loads(self.s.env())[0]['settings'], {'n': 5, 'b': False})
        self.assertNotEqual(before, self.s.signature())
        self.s.set_value('aa', 'n', None)
        self.assertEqual(self.row('aa')['current']['n'], 1)
        self.assertRaises(M.StoreError, self.s.set_value, 'aa', 'zz', 1)

    def test_a_folder_put_there_by_hand_and_a_broken_one(self):
        os.makedirs(os.path.join(self.s.dir, 'own'))
        self.assertTrue(self.row('own')['error'])
        self.s.set_on('own', True)
        self.assertEqual(self.ids(), [])
        with open(os.path.join(self.s.dir, 'own', 'mod.json'), 'w') as fh:
            fh.write('{"id": "own", "api": 1}')
        self.assertEqual(self.ids(), ['own'])

    def test_servers_restart_when_the_mods_change(self):
        m = PR.Manager(self.dir, lambda t: None)
        m.running, m.profile, m.mods = (lambda: True), 'p', self.s
        m.mods_open = self.s.signature()
        self.assertFalse(m.needs_restart('p'))
        self.make('aa')
        self.assertTrue(m.needs_restart('p'))


class Panel(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)

    def test_the_example_mod_through_the_requests_of_the_page(self):
        import panel as PN
        post = lambda what, **b: PN.h_post('/api/mods/' + what, b)
        shutil.copytree(os.path.join(ROOT, 'docs', 'modding', 'example_mod'), os.path.join(PN.MODS.dir, 'example-arena'),
                        ignore=shutil.ignore_patterns('__pycache__'))
        r = PN.h_get('/api/mods', {})
        m = r['mods'][0]
        self.assertEqual((m['id'], m['on'], m['code'], r['in_use'], r['job']['state']), ('example-arena', False, 'new', False, 'idle'))
        post('approve', id=m['id'], digest=m['digest'])
        post('set', id=m['id'], on=True)
        m = post('setting', id=m['id'], key='strength', value=99)['mods'][0]
        self.assertEqual((m['on'], m['code'], m['current']), (True, 'approved', {'strength': 10}))
        self.assertIs(PN.MANAGER.mods, PN.MODS)
        self.assertRaises(M.StoreError, post, 'install', repo='nonsense')
        self.assertRaises(M.StoreError, post, 'remove', id='../../save')
        self.assertRaises(PN.Error, post, 'unknown')
        self.assertEqual(post('remove', id=m['id'])['mods'], [])


if __name__ == '__main__':
    unittest.main()
