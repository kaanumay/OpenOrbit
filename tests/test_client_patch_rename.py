"""The client plugin was renamed (OpenOrbitYama.dll -> OpenOrbitPatch.dll): installing removes the old copy so BepInEx does not
load both and apply every patch twice."""
import os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'panel'))
sys.path.insert(0, os.path.join(ROOT, 'server'))
import client_patch as CP  # noqa: E402


class PluginRename(unittest.TestCase):
    def test_install_replaces_the_old_plugin_name(self):
        with tempfile.TemporaryDirectory() as client:
            plugins = os.path.join(client, 'BepInEx', 'plugins')
            os.makedirs(plugins)
            old = os.path.join(plugins, 'OpenOrbitYama.dll')
            with open(old, 'wb') as fh:
                fh.write(b'old build')
            CP.plugin(client)
            self.assertFalse(os.path.exists(old))
            with open(os.path.join(plugins, 'OpenOrbitPatch.dll'), 'rb') as fh, open(CP.PLUGIN, 'rb') as ref:
                self.assertEqual(fh.read(), ref.read())

    def test_install_without_old_plugin(self):
        with tempfile.TemporaryDirectory() as client:
            CP.plugin(client)
            self.assertTrue(os.path.isfile(os.path.join(client, 'BepInEx', 'plugins', 'OpenOrbitPatch.dll')))


if __name__ == '__main__':
    unittest.main()
