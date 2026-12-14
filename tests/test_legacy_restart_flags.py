"""Panels installed before the English rename restart the new panel.py after an update with the old flags
(--pencere-yok --guncellendi --port=N; their restart() is old code). The new panel must still honour them."""
import ast, os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(ROOT, 'server', 'panel', 'panel.py')


class LegacyRestartFlags(unittest.TestCase):
    def setUp(self):
        self.src = open(PANEL, encoding='utf8').read()
        self.strings = {n.value for n in ast.walk(ast.parse(self.src)) if isinstance(n, ast.Constant) and isinstance(n.value, str)}

    def test_old_and_new_flags_are_both_read(self):
        for new, old in (('--no-window', '--pencere-yok'), ('--updated', '--guncellendi')):
            self.assertIn(new, self.strings)
            self.assertIn(old, self.strings)
            self.assertTrue(any(new in line and old in line and 'sys.argv' in line for line in self.src.splitlines()), (new, old))

    def test_port_flag_unchanged(self):
        self.assertIn("a.startswith('--port=')", self.src)

    def test_entry_points_stay_where_the_old_updater_looks(self):
        for p in ('OpenOrbit Panel.pyw', 'server/panel/panel.py', 'server/game.py', 'server/surum.txt'):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, p)), p)


if __name__ == '__main__':
    unittest.main()
