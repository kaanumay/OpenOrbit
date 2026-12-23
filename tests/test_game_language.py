"""The game's language on the Panel page: saved per save where the login page reads it (web.py stored_lang), independent of the panel's language."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get('OO_SAVE_DIR'):                     # a direct run: never the real save
    _tmp = tempfile.mkdtemp(prefix='oo_game_lang_')
    os.environ['OO_SAVE_DIR'], os.environ['OO_LOG_DIR'] = os.path.join(_tmp, 'save'), os.path.join(_tmp, 'logs')
sys.path.insert(0, str(ROOT / 'server'))
sys.path.insert(0, str(ROOT / 'server' / 'panel'))
import panel as PN  # noqa: E402


def login_page(profile):
    """The page web.py gives to the client's browser for this profile (its own process: web.py reads its arguments on import)."""
    code = ('import sys; sys.path.insert(0, %r); sys.argv = ["web.py", %r, %r]; import web; print(web.redirect_page())'
            % (str(ROOT / 'server'), tempfile.mkdtemp(), '--profile=' + profile))
    return subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, check=True).stdout


class GameLanguage(unittest.TestCase):
    def test_choice_is_per_save_and_reaches_the_login_page(self):
        a = PN.SAV.create('Lang A', 'LangPilotA', 1)
        b = PN.SAV.create('Lang B', 'LangPilotB', 1)
        PN.SAV.set_active(a)
        PN.CFG.update({'lang': 'fr'})
        self.assertIsNone(PN.h_get('/api/about', {})['game_lang'])          # the panel's language is not the game's
        self.assertNotIn('Unity_ChangeLanguage', login_page(PN.SAV.profile(a)))

        web = os.path.join(PN.SAV.dir(a), 'web_settings.json')
        with open(web, 'w', encoding='utf8') as fh:
            json.dump({'lang': 'tr', 'other': 1}, fh)                       # chosen earlier on the login screen
        self.assertEqual(PN.h_get('/api/about', {})['game_lang'], 'tr')
        self.assertEqual(PN.h_post('/api/game_language', {'lang': 'de'}), {'game_lang': 'de'})
        with open(web, encoding='utf8') as fh:
            self.assertEqual(json.load(fh), {'lang': 'de', 'other': 1})
        self.assertIn('Unity_ChangeLanguagede', login_page(PN.SAV.profile(a)))
        self.assertEqual(PN.CFG.get('lang'), 'fr')
        self.assertIsNone(PN.SAV.game_lang(b))

        for bad in ('xx', None, ['de']):
            with self.assertRaises(PN.SaveError):
                PN.h_post('/api/game_language', {'lang': bad})
        self.assertEqual(PN.SAV.game_lang(a), 'de')


if __name__ == '__main__':
    unittest.main()
