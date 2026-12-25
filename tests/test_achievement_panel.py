"""The panel's Achievements page (server/panel/achievement_panel.py): the client's texts and icons for the game server's rows."""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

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
        self.fetch = {'thread': None, 'order': [], 'queue': [], 'now': None, 'missing': set(), 'wait': 0.0}
        for name, value in (('CDN_DIR', tmp.name), ('_FETCH', self.fetch), ('_connection', mock.Mock(side_effect=OSError('no network in tests')))):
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


class Cdn:
    """The CDN's answers instead of a connection: reply(path) -> (status, body) or raises."""

    def __init__(self, reply):
        self.reply, self.asked, self.opened = reply, [], 0

    def open(self):
        self.opened += 1
        return self

    def request(self, method, path, headers=None):
        self.asked.append(path)
        self.answer = self.reply(path)

    def getresponse(self):
        return mock.Mock(status=self.answer[0], read=lambda: self.answer[1])

    def close(self):
        pass


class Icons(Base):
    PATH = '/do_img/global/achievements/%s_%d_63x63.png'

    def open(self, reply, **k):
        """Opens the page with this CDN and waits for the downloads -> (CDN, the state of the icons afterwards)."""
        cdn = Cdn(reply)
        with mock.patch.object(AP, '_connection', cdn.open):
            self.page('en')
            if k:
                AP.icons(**k)
            thread = self.fetch['thread']
            if thread:
                thread.join(30)
            return cdn, AP.icons() if not cdn.asked else dict(pending=[n for n in self.fetch['order'] if not AP.icon(n)], loading=bool(self.fetch['thread']))

    def test_downloaded_once_on_one_connection(self):
        cdn, state = self.open(lambda path: (200, PNG))
        levels = sum(len(a['levels']) for a in ACV.ACH.values() if a['enabled'])
        self.assertEqual((len(cdn.asked), len(set(cdn.asked)), cdn.opened), (levels, levels, 1))
        self.assertLess(cdn.asked.index(self.PATH % (BOXES, 1)), 80)                  # the level on the list before the other levels
        self.assertGreater(cdn.asked.index(self.PATH % (BOXES, 2)), 200)
        self.assertEqual(state, {'pending': [], 'loading': False})
        path = AP.icon(BOXES + '_1.png')
        self.assertEqual(Path(path).read_bytes(), PNG)
        self.assertTrue(path.endswith(os.path.join('do_img', 'global', 'achievements', BOXES + '_1_63x63.png')))      # the game's own CDN copy
        self.assertEqual(self.open(lambda path: (200, PNG))[0].asked, [])

    def test_those_on_the_screen_first(self):
        gate = threading.Event()
        def reply(path):
            gate.wait(30)
            return 200, PNG
        cdn = Cdn(reply)
        with mock.patch.object(AP, '_connection', cdn.open):
            self.page('en')
            self.assertTrue(AP.icons([BOXES + '_5.png'])['loading'])
            thread = self.fetch['thread']
            gate.set()
            thread.join(30)
        self.assertIn(self.PATH % (BOXES, 5), cdn.asked[:2])                          # [0]: the one already on its way
        self.assertEqual(len(cdn.asked), len(set(cdn.asked)))

    def test_missing_image_is_not_asked_again(self):
        reply = lambda path: (404, b'none') if '_1_' in path else (200, b'<!DOCTYPE html>')
        self.assertTrue(self.open(reply)[0].asked)
        cdn, state = self.open(reply)
        self.assertEqual((cdn.asked, state['loading']), ([], False))
        self.assertIn(BOXES + '_1.png', state['pending'])

    def test_closed_idle_connection(self):
        answers = iter([(200, PNG), OSError('closed')])
        def reply(path):
            a = next(answers, (200, PNG))
            if isinstance(a, Exception):
                raise a
            return a
        cdn, state = self.open(reply)
        self.assertEqual((cdn.opened, state['pending']), (2, []))

    def test_offline_waits(self):
        def offline(path):
            raise OSError('no internet')
        self.assertEqual(len(self.open(offline)[0].asked), 2)
        self.assertEqual(self.open(offline)[0].asked, [])
        self.fetch['wait'] = 0.0
        self.assertEqual(self.open(lambda path: (200, PNG))[1]['pending'], [])

    def test_only_icons_are_served(self):
        for name in ('../../save/panel.json', '..\\achievement_x_1.png', BOXES + '_1.png/../x', BOXES + '_1.xml'):
            self.assertIsNone(AP.icon(name), name)


if __name__ == '__main__':
    unittest.main()
