"""The panel's Achievements page (server/panel/achievement_panel.py): the client's texts and icons for the game server's rows."""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
os.environ.setdefault('OO_LOG_DIR', tempfile.mkdtemp())
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'server'), str(ROOT / 'server' / 'panel')]
import achievement as ACV
import achievement_panel as AP
import lang
from player_profile import Profile

BOXES = 'achievement_collect_bonusboxes'
PNG = b'\x89PNG\r\n\x1a\n...'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, value in (('CDN_DIR', tmp.name), ('urlopen', mock.Mock(side_effect=URLError('no network in tests')))):
            p = mock.patch.object(AP, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.ach = ACV.Achievements(Profile(path=str(Path(tmp.name) / 'profile.json')), lambda *a: None)

    def page(self, code, titles=()):
        return AP.page({'rows': self.ach.overview(), 'titles': list(titles), 'title': None}, code)


class Page(Base):
    def test_every_text_in_every_panel_language(self):
        for code in lang.LANGUAGES:
            page = self.page(code)
            categories = {c['id'] for c in page['categories']}
            for r in page['rows']:
                self.assertIn(r['category'], categories)
                if r['category'] == 'EVENT':
                    self.assertTrue(r['event'], (code, r['group']))
                for x in r['levels']:
                    self.assertTrue(x['name'] and x['name'] != r['id'] and x['description'], (code, r['id'], x))
                    self.assertFalse((x['title'] or '').startswith('title_'), (code, x['title']))

    def test_texts_are_the_clients(self):                     # resource_achievement.xml: the names per grade, the description once
        r = next(r for r in self.page('en')['rows'] if r['id'] == BOXES)
        self.assertEqual([x['name'] for x in r['levels']], ['Small fortune', 'Waves of wealth', 'Boxful of riches', 'Collection rage', 'King of the boxes'])
        self.assertEqual({x['description'] for x in r['levels']}, {'Collect %COUNT% bonus boxes.'})
        self.assertEqual(self.page('en', ['title_%s-1' % BOXES])['titles'], [{'key': 'title_%s-1' % BOXES, 'name': 'Boxful of riches'}])


class Icons(Base):
    def setUp(self):
        super().setUp()
        self.fetch = {'thread': None, 'missing': set(), 'wait': 0.0}
        p = mock.patch.object(AP, '_FETCH', self.fetch)
        p.start()
        self.addCleanup(p.stop)

    def open(self, reply):
        """Opens the page with this answer of the CDN, waits for the downloads -> the file names asked."""
        with mock.patch.object(AP, 'urlopen', side_effect=reply) as net:
            self.page('en')
            if self.fetch['thread']:
                self.fetch['thread'].join(30)
            self.fetch['thread'] = None
            return [c.args[0].full_url for c in net.call_args_list]

    def level(self, n=0):
        return next(r for r in self.page('en')['rows'] if r['id'] == BOXES)['levels'][n]

    def test_downloaded_once(self):
        asked = self.open(lambda *a, **k: io.BytesIO(PNG))
        levels = sum(len(a['levels']) for a in ACV.ACH.values() if a['enabled'])
        self.assertEqual((len(asked), len(set(asked))), (levels, levels))
        self.assertIn('https://darkorbit-22.bpsecure.com/do_img/global/achievements/%s_1_63x63.png' % BOXES, asked[:levels // 2 + 10])   # the list's first
        self.assertEqual(self.level()['icon'], BOXES + '_1.png')
        path = AP.icon(BOXES + '_1.png')
        self.assertEqual(Path(path).read_bytes(), PNG)
        self.assertTrue(path.endswith(os.path.join('do_img', 'global', 'achievements', BOXES + '_1_63x63.png')))      # the game's own CDN copy
        self.assertEqual(self.open(lambda *a, **k: io.BytesIO(PNG)), [])

    def test_missing_image_is_not_asked_again(self):
        def reply(request, **k):
            if '_1_' in request.full_url:
                raise HTTPError(request.full_url, 404, 'none', None, None)
            return io.BytesIO(b'<!DOCTYPE html>')
        self.assertTrue(self.open(reply))
        self.assertEqual(self.open(reply), [])

    def test_offline_waits(self):
        def offline(*a, **k):
            raise URLError('no internet')
        self.assertEqual(len(self.open(offline)), 1)
        self.assertEqual(self.open(offline), [])
        self.fetch['wait'] = 0.0
        self.assertEqual(len(self.open(offline)), 1)

    def test_only_icons_are_served(self):
        for name in ('../../save/panel.json', '..\\achievement_x_1.png', BOXES + '_1.png/../x', BOXES + '_1.xml'):
            self.assertIsNone(AP.icon(name), name)


if __name__ == '__main__':
    unittest.main()
