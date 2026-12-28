"""docs/reverse-engineering belongs to one client version: a client update has to update it too, and its links and lists stay usable."""
import glob
import importlib.util
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'docs', 'reverse-engineering')
MARKED = 'README.md', 'client-map.md', 'messages.md', 'windows.md'


def read(*path):
    with open(os.path.join(*path), encoding='utf8') as f:
        return f.read()


class ReverseEngineeringDocs(unittest.TestCase):
    def test_checked_against_the_supported_client(self):
        supported = re.search(r"(?m)^SUPPORTED = '([\d.]+)'", read(ROOT, 'server', 'panel', 'client.py')).group(1)
        for name in MARKED:
            self.assertEqual(re.findall(r'Checked against client \*\*([\d.]+)\*\*', read(DOCS, name)), [supported],
                             '%s: run tools/il2cpp/docs_check.py with the new client, correct the documents, then set the version '
                             '("After a client update" in docs/reverse-engineering/README.md)' % name)

    def test_links_lead_somewhere(self):
        for path in glob.glob(os.path.join(DOCS, '*.md')):
            for link in re.findall(r'\]\(([^)#]+)\)', read(path)):
                if not link.startswith('http'):
                    self.assertTrue(os.path.exists(os.path.join(DOCS, link)), '%s: %s' % (os.path.basename(path), link))

    def test_skills_lead_to_the_documents(self):
        self.assertIn('docs/reverse-engineering/', read(ROOT, '.claude', 'skills', 'reverse-engineer', 'SKILL.md'))
        self.assertIn('tools/il2cpp/docs_check.py', read(ROOT, '.claude', 'skills', 'update-game-version', 'SKILL.md'))

    def test_the_check_reads_the_message_lists(self):
        spec = importlib.util.spec_from_file_location('docs_check', os.path.join(ROOT, 'tools', 'il2cpp', 'docs_check.py'))
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        text = read(DOCS, 'messages.md')
        empty, none, never = check.listed(text)
        for names, stated in ((empty, r'is empty\*\* \((\d+)'), (none, r'another message\*\* \((\d+)'), (never, r'\((\d+) of \d+ request')):
            self.assertEqual(len(names), int(re.search(stated, text).group(1)))
        self.assertFalse(empty & none)


if __name__ == '__main__':
    unittest.main()
