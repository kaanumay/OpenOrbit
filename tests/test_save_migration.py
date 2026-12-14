"""Save format migration v1 -> v2 (server/save_migration.py) on copies of real saves (tools/rename/corpus) and on synthetic cases."""
import json, os, shutil, sys, tempfile, time, unittest, zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
import save_migration as SM  # noqa: E402

CORPUS = os.path.join(ROOT, 'tools', 'rename', 'corpus')
M = SM.load_map()


def leaves(o):
    """Multiset of leaf values (keys ignored): migration must keep every value. Strings are compared by their v3 form
    (ids and enum values are renamed; free text is not, and its v3 form is itself)."""
    if isinstance(o, dict):
        return sorted((x for v in o.values() for x in leaves(v)), key=repr)
    if isinstance(o, list):
        return sorted((x for v in o for x in leaves(v)), key=repr)
    return [SM.migrate_value(o) if isinstance(o, str) else o]


def field_keys_left(o):
    """Source keys still present in field dicts."""
    out = []
    if isinstance(o, dict):
        if SM.is_field_dict(o, M['fields']):
            out += [k for k in o if k in M['keys']]
        for v in o.values():
            out += field_keys_left(v)
    elif isinstance(o, list):
        for v in o:
            out += field_keys_left(v)
    return out


@unittest.skipUnless(os.path.isdir(os.path.join(CORPUS, 'save')), 'corpus (copies of real saves) is local only')
class Corpus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.save = os.path.join(self.tmp, 'save')
        self.data = os.path.join(self.tmp, 'data')
        shutil.copytree(os.path.join(CORPUS, 'save'), self.save)
        shutil.copytree(os.path.join(CORPUS, 'data'), self.data)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def originals(self):
        out = {}
        for r, _, fs in os.walk(os.path.join(CORPUS, 'save')):
            for f in fs:
                if f.endswith('.json'):
                    out[os.path.relpath(os.path.join(r, f), os.path.join(CORPUS, 'save'))] = json.load(open(os.path.join(r, f), encoding='utf8'))
        return out

    def test_full_tree(self):
        self.assertTrue(SM.ensure(self.save, self.data))
        self.assertFalse(SM.needs_migration(self.save))
        for old in ('kayitlar', 'botlar', 'dunyalar', 'silinenler', 'ayarlar' + '.json', 'klanlar' + '.json'):   # v1 names (split: the layout tool must not rewrite them)
            self.assertFalse(os.path.exists(os.path.join(self.save, old)), old)
        for slot in os.listdir(os.path.join(self.save, 'slots')):
            d = os.path.join(self.save, 'slots', slot)
            self.assertTrue(os.path.isfile(os.path.join(d, 'profile.json')), slot)
            self.assertTrue(os.path.isfile(os.path.join(d, 'slot.json')), slot)
            self.assertFalse(os.path.exists(os.path.join(d, 'yed' + 'ek')))
        self.assertTrue(os.path.isfile(os.path.join(self.data, 'login.json')))
        self.assertFalse(os.path.exists(os.path.join(self.data, 'giris' + '.json')))

    def test_values_kept_and_no_source_keys_left(self):
        SM.ensure(self.save, self.data)
        orig = json.load(open(os.path.join(CORPUS, 'save', 'kayit' + 'lar', 'kaanumay', 'profil' + '.json'), encoding='utf8'))
        new = json.load(open(os.path.join(self.save, 'slots', 'kaanumay', 'profile.json'), encoding='utf8'))
        self.assertEqual(leaves(orig), leaves(new))
        self.assertEqual(field_keys_left(new), [])

    def test_idempotent(self):
        orig = self.originals()
        for rel, d in orig.items():
            once = SM.migrate_obj(d)
            self.assertEqual(SM.migrate_obj(once), once, rel)

    def test_backup_holds_the_v1_tree(self):
        SM.ensure(self.save, self.data)
        z = [n for n in os.listdir(self.save) if n.startswith('v1_backup_') and n.endswith('.zip')]
        self.assertEqual(len(z), 1)
        names = set(zipfile.ZipFile(os.path.join(self.save, z[0])).namelist())
        self.assertIn('kayitlar/kaanumay/profil.json', {n.replace('\\', '/') for n in names})
        stamp = json.load(open(os.path.join(self.save, SM.STAMP), encoding='utf8'))
        self.assertEqual(stamp['version'], SM.VERSION)
        self.assertEqual(stamp['backup'], z[0])

    def test_interrupted_migration_resumes(self):
        real = SM.apply_layout
        calls = []

        def boom(root, rules, **kw):
            calls.append(root)
            if root != self.save:
                return real(root, rules)
            real(root, rules[:5])                      # some moves done, then the power goes out
            raise OSError('power cut')
        with mock.patch.object(SM, 'apply_layout', boom):
            with self.assertRaises(OSError):
                SM.ensure(self.save, self.data)
        self.assertTrue(SM.needs_migration(self.save))
        self.assertFalse(os.path.exists(os.path.join(self.save, SM.LOCK)))
        SM.ensure(self.save, self.data)
        self.assertFalse(SM.needs_migration(self.save))
        self.assertEqual(len([n for n in os.listdir(self.save) if n.startswith('v1_backup_')]), 1)   # first backup kept
        new = json.load(open(os.path.join(self.save, 'slots', 'kaanumay', 'profile.json'), encoding='utf8'))
        self.assertEqual(field_keys_left(new), [])

    def test_concurrent_processes(self):
        """Panel, game server and web server start together: one migrates, the others wait; nothing is lost."""
        import subprocess
        code = ('import sys; sys.path.insert(0, %r); import save_migration as SM; SM.ensure(%r, %r)'
                % (os.path.join(ROOT, 'server'), self.save, self.data))
        procs = [subprocess.Popen([sys.executable, '-c', code]) for _ in range(4)]
        self.assertEqual([p.wait(120) for p in procs], [0, 0, 0, 0])
        self.assertFalse(SM.needs_migration(self.save))
        self.assertEqual(len([n for n in os.listdir(self.save) if n.startswith('v1_backup_')]), 1)
        self.assertEqual(len([n for n in os.listdir(self.data) if n.startswith('v1_backup_')]), 1)
        self.assertFalse(os.path.exists(os.path.join(self.save, SM.LOCK)))
        new = json.load(open(os.path.join(self.save, 'slots', 'kaanumay', 'profile.json'), encoding='utf8'))
        orig = json.load(open(os.path.join(CORPUS, 'save', 'kayit' + 'lar', 'kaanumay', 'profil' + '.json'), encoding='utf8'))
        self.assertEqual(leaves(orig), leaves(new))

    def test_backup_notes_follow_renamed_files(self):
        bk = os.path.join(self.save, 'kayit' + 'lar', 'kaanumay', 'yed' + 'ek')
        os.makedirs(bk, exist_ok=True)
        json.dump({'prof': 1}, open(os.path.join(bk, 'elle_20260101_101010.json'), 'w'))
        json.dump({'elle_20260101_101010.json': 'benim notum'}, open(os.path.join(bk, 'notlar' + '.json'), 'w', encoding='utf8'))
        SM.ensure(self.save, self.data)
        nb = os.path.join(self.save, 'slots', 'kaanumay', 'backups')
        self.assertTrue(os.path.isfile(os.path.join(nb, 'manual_20260101_101010.json')))
        self.assertEqual(json.load(open(os.path.join(nb, 'notes.json'), encoding='utf8')).get('manual_20260101_101010.json'), 'benim notum')

    def test_second_run_does_nothing(self):
        SM.ensure(self.save, self.data)
        self.assertFalse(SM.ensure(self.save, self.data))


@unittest.skipUnless(os.path.isdir(os.path.join(CORPUS, 'save')), 'corpus (copies of real saves) is local only')
class Imports(unittest.TestCase):
    """Old-format data arriving after the migration: a slot exported by the old panel, a world shared by it."""

    def test_v1_slot_zip(self):
        sys.path.insert(0, os.path.join(ROOT, 'server', 'panel'))
        import saves as SAV
        src = os.path.join(CORPUS, 'save', 'kayit' + 'lar', 'kaanumay')
        prof = json.load(open(os.path.join(src, 'profil' + '.json'), encoding='utf8'))
        with tempfile.TemporaryDirectory() as t:
            z = os.path.join(t, 'old.zip')
            with zipfile.ZipFile(z, 'w') as zf:
                zf.writestr('kaanumay/profil' + '.json', json.dumps(prof))
                zf.writestr('kaanumay/kayit' + '.json', json.dumps({'ad': 'Eski yuva'}))
                zf.writestr('kaanumay/yed' + 'ek/oto_20260101_101010.json', json.dumps(prof))
                zf.writestr('kaanumay/yed' + 'ek/notlar' + '.json', json.dumps({'oto_20260101_101010.json': 'not'}))
            k = SAV.Saves({}, root=os.path.join(t, 'slots'), trash=os.path.join(t, 'trash'), legacy=os.path.join(t, 'none.json'))
            sid = k.import_file(z)
            d = os.path.join(t, 'slots', sid)
            self.assertEqual(sorted(os.listdir(os.path.join(d, 'backups'))), ['auto_20260101_101010.json', 'notes.json'])
            new = json.load(open(os.path.join(d, 'profile.json'), encoding='utf8'))
            self.assertEqual(field_keys_left(new), [])
            self.assertEqual(leaves(new), leaves(prof))
            self.assertEqual(field_keys_left(json.load(open(os.path.join(d, 'backups', 'auto_20260101_101010.json'), encoding='utf8'))), [])
            self.assertEqual(json.load(open(os.path.join(d, 'slot.json'), encoding='utf8'))['name'], 'Eski yuva')
            self.assertEqual(json.load(open(os.path.join(d, 'backups', 'notes.json'), encoding='utf8')), {'auto_20260101_101010.json': 'not'})

    def test_v1_world_package(self):
        old_file, new_file = next(iter(M['data_files'].items()))
        seg = next(k for k in M['keys'] if k.islower())
        pkg = {'openorbit_world': 1, 'ad': 'x', 'yamalar': {old_file: {'/%s' % seg: 1}}}
        out = SM.migrate_world(pkg)
        self.assertEqual(out[M['values'].get('yamalar', 'yamalar')], {new_file: {'/%s' % M['keys'][seg]: 1}})
        self.assertEqual(SM.migrate_world(out), out)


class Synthetic(unittest.TestCase):
    def test_name_keyed_dicts_untouched(self):
        src = next(k for k in M['keys'] if k.islower())
        d = {'Kaan': {'x': 1}, src: {'y': 2}, 'Nova': 3, 'Zed': 4}     # keys are names: not a field dict
        self.assertEqual(SM.migrate_obj(d), d)

    def test_field_dict_renamed(self):
        a, b = [k for k in M['keys'] if k in M['fields'] and M['keys'][k] in M['fields']][:2]
        self.assertEqual(SM.migrate_obj({a: 1, b: [{a: 2}]}), {M['keys'][a]: 1, M['keys'][b]: [{M['keys'][a]: 2}]})

    def test_world_patches(self):
        old_file, new_file = next(iter(M['data_files'].items()))
        seg = next(k for k in M['keys'])
        w = {'yamalar': {old_file: {'/%s/3' % seg: {'x': 1}, '/a': {'$sil': True}}}}
        out = SM.migrate_world(w)
        pk = M['values'].get('yamalar', 'yamalar')
        self.assertIn(new_file, out[pk])
        self.assertIn('/%s/3' % M['keys'][seg], out[pk][new_file])
        self.assertEqual(out[pk][new_file]['/a'], {'$delete': True})          # v1 delete marker

    def test_fresh_install_gets_a_stamp_only(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, 'save'))
            self.assertTrue(SM.ensure(os.path.join(t, 'save'), os.path.join(t, 'data')))
            self.assertEqual(sorted(os.listdir(os.path.join(t, 'save'))), [SM.STAMP])

    def test_client_folder(self):
        with tempfile.TemporaryDirectory() as c:
            os.makedirs(os.path.join(c, 'BepInEx', 'openorbit', 'gorsel'))
            json.dump({'surum': 'x', 'sayfalar': {'p': [1, 2]}, 'sprite': {'a': [0]}},
                      open(os.path.join(c, 'BepInEx', 'openorbit', 'gorsel', 'dizin.json'), 'w'))
            json.dump({'a': 1}, open(os.path.join(c, 'BepInEx', 'openorbit', 'gorev_metinleri' + '.json'), 'w'))
            SM.migrate_client(c)
            self.assertTrue(os.path.isdir(os.path.join(c, 'BepInEx', 'openorbit', 'images')))
            self.assertTrue(os.path.isfile(os.path.join(c, 'BepInEx', 'openorbit', 'quest_texts.json')))
            d = json.load(open(os.path.join(c, 'BepInEx', 'openorbit', 'images', 'dizin.json')))
            self.assertIn(M['keys'].get('sayfalar', 'sayfalar'), d)


def jw(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf8') as fh:
        json.dump(d, fh)


def jr(path):
    with open(path, encoding='utf8') as fh:
        return json.load(fh)


class ReviewFindings(unittest.TestCase):
    """Independent review of P4a (2026-11-01): each case once lost or skipped data."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.save, self.data = os.path.join(self.t, 'save'), os.path.join(self.t, 'data')
        os.makedirs(self.save)
        self.addCleanup(shutil.rmtree, self.t, True)

    def test_v1_and_v2_key_in_one_dict_keeps_v2(self):
        for d in ({'kurulum_tamam': False, 'setup_done': True}, {'setup_done': True, 'kurulum_tamam': False}):
            self.assertEqual(SM.migrate_obj(d, force=True), {'setup_done': True})

    def test_sparse_panel_config_migrates(self):
        cfg = {'dil': 'en', 'kurulum_tamam': True, 'pencere_modu': 'kenarliksiz', 'istemci_kapaninca': 'bekle',
               'pencere_kapaninca': 'bekle', 'monitor': 0, 'discord_rp': True, 'rp_klan': False, 'genislik': 1920}
        jw(os.path.join(self.save, 'panel.json'), cfg)
        SM.ensure(self.save, self.data)
        new = jr(os.path.join(self.save, 'panel.json'))
        self.assertTrue(new['setup_done'])
        self.assertEqual((new['window_mode'], new['width']), ('borderless', 1920))           # v3: enum value too
        self.assertNotIn('kurulum_tamam', new)

    def test_save_without_slots_still_migrates(self):
        jw(os.path.join(self.save, 'panel.json'), {'kurulum_tamam': True})
        jw(os.path.join(self.save, 'llm', 'saglayici' + '.json'), {'secili': 'x', 'saglayicilar': {'x': {'anahtar': 'k'}}})
        jw(os.path.join(self.save, 'ayar_sablonlari' + '.json'), {'Benim': {'kurulum_tamam': 1}})
        SM.ensure(self.save, self.data)
        self.assertTrue(os.path.isfile(os.path.join(self.save, 'llm', 'provider.json')))
        self.assertFalse(os.path.exists(os.path.join(self.save, 'llm', 'saglayici' + '.json')))
        prov = jr(os.path.join(self.save, 'llm', 'provider.json'))
        self.assertEqual(prov[M['keys'].get('saglayicilar', 'saglayicilar')], {'x': {'key': 'k'}})
        self.assertIn('Benim', jr(os.path.join(self.save, 'settings_templates.json')))
        self.assertEqual(len([n for n in os.listdir(self.save) if n.startswith('v1_backup_')]), 1)

    def test_rerun_after_stamp_finishes_leftover_moves(self):
        jw(os.path.join(self.save, 'llm', 'kurulum' + '.json'), {'a': 1})
        jw(os.path.join(self.save, SM.STAMP), {'version': SM.VERSION})       # crashed after an earlier stamp / copied in later
        self.assertTrue(SM.needs_migration(self.save))
        SM.ensure(self.save, self.data)
        self.assertTrue(os.path.isfile(os.path.join(self.save, 'llm', 'install.json')))
        self.assertFalse(SM.needs_migration(self.save))

    def test_conflicting_new_file_keeps_old_one(self):
        jw(os.path.join(self.save, 'kayit' + 'lar', 'ana', 'profil' + '.json'), {'pilot': {'credits': 999}})
        jw(os.path.join(self.save, 'slots', 'ana', 'profile.json'), {'pilot': {'credits': 1}})
        SM.ensure(self.save, self.data)
        d = os.path.join(self.save, 'slots', 'ana')
        self.assertEqual(jr(os.path.join(d, 'profile.json'))['pilot']['credits'], 1)
        self.assertEqual(jr(os.path.join(d, 'profile.json.v1'))['pilot']['credits'], 999)

    def test_backup_skips_prefixes_model_parts_and_dangling_links(self):
        jw(os.path.join(self.save, 'kayit' + 'lar', 'a', 'profil' + '.json'), {'pilot': {}})
        for rel in ('wine/drive_c/x.json', 'DarkOrbitPanel/tarayici/Local State', 'llm/model.gguf.part'):
            os.makedirs(os.path.dirname(os.path.join(self.save, rel)), exist_ok=True)
            open(os.path.join(self.save, rel), 'w').write('x')
        try:
            os.symlink(os.path.join(self.t, 'nowhere'), os.path.join(self.save, 'SingletonLock'))
        except (OSError, NotImplementedError):
            pass                                                            # Windows without the symlink privilege
        SM.ensure(self.save, self.data)
        z = next(n for n in os.listdir(self.save) if n.startswith('v1_backup_'))
        names = {n.replace('\\', '/') for n in zipfile.ZipFile(os.path.join(self.save, z)).namelist()}
        self.assertIn('kayitlar/a/profil.json', names)
        self.assertFalse([n for n in names if n.startswith(('wine/', 'DarkOrbitPanel/')) or n.endswith('.part') or 'SingletonLock' in n])

    def test_stale_lock_from_a_crash_is_taken_over(self):
        lock = os.path.join(self.save, SM.LOCK)
        open(lock, 'w').write('1 1')
        old = time.time() - SM.STALE_LOCK - 5
        os.utime(lock, (old, old))
        t0 = time.time()
        SM.ensure(self.save, self.data)
        self.assertLess(time.time() - t0, 10)
        self.assertFalse(SM.needs_migration(self.save))


class V3Values(unittest.TestCase):
    """v3: ids and enum values (values), with the exceptions that keep user content."""

    def test_ids_enums_and_prefix_rules(self):
        d = {'etkinlikler': {'karantina': 'acik', 'plutus_kolay': 'kapali'}, 'hedef': 'kesif', 'x': 'paskalya+3',
             'istat': {'harcama_uridyum': 5, 'grup_77': 1}, 'tip': 'ozel_3', 'gorev': '501_kabul', 'npc': 'etk_hakem_x3'}
        self.assertEqual(SM.migrate_obj(d), {
            'events': {'quarantine': 'on', 'plutus_easy': 'off'}, 'target': 'exploring', 'x': 'easter+3',
            'stats': {'spend_uridium': 5, 'group_77': 1}, 'tip': 'custom_3', 'quest': '501_accept', 'npc': 'event_referee_x3'})

    def test_user_content_kept(self):
        d = {'hafiza': {'avci': {'tur': 'kasici'}}, 'uyeler': {'kesif': {'ad': 'Kesif'}}, 'ad': 'kasici', 'dunya': 'kis',
             'aktif_kayit': 'standart', 'ozel_xyz': 1}
        out = SM.migrate_obj(d)
        self.assertEqual(out['memory'], {'avci': {'type': 'grinder'}})      # player-name keys stay, values are ids
        self.assertEqual(out['members'], {'kesif': {'name': 'Kesif'}})
        self.assertEqual(out['name'], 'kasici')                               # free text
        self.assertEqual((out['world'], out['active_save']), ('kis', 'standard'))   # user-made ids stay, built-ins change
        self.assertEqual(out['ozel_xyz'], 1)                               # 'ozel_' + digits only

    def test_v2_save_gets_v3_with_its_own_backup(self):
        with tempfile.TemporaryDirectory() as t:
            save, data = os.path.join(t, 'save'), os.path.join(t, 'data')
            jw(os.path.join(save, 'format.json'), {'version': 2})
            jw(os.path.join(save, 'panel.json'), {'window_mode': 'kenarliksiz', 'when_client_closes': 'acik'})
            jw(os.path.join(data, 'login.json'), {'durum': 'kapali'})
            self.assertTrue(SM.ensure(save, data))
            self.assertEqual(jr(os.path.join(save, 'panel.json')), {'window_mode': 'borderless', 'when_client_closes': 'on'})
            self.assertEqual(SM.stamp_version(save), SM.VERSION)
            self.assertEqual(len([n for n in os.listdir(save) if n.startswith('v2_backup_')]), 1)
            self.assertEqual(jr(os.path.join(data, 'login.json')), {'state': 'off'})
            self.assertEqual(jr(os.path.join(data, SM.TEMPLATE_STAMP))['version'], SM.VERSION)
            self.assertEqual(len([n for n in os.listdir(data) if n.startswith('v2_backup_')]), 1)
            self.assertFalse(SM.ensure(save, data))                         # done: nothing pending


if __name__ == '__main__':
    unittest.main()
