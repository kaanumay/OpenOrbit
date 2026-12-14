"""Files that only the maintainer's machine has: research notes (belgeler/), recordings of the official server (server/recording/),
the client source rewrite (istemci_kaynak/, kaynak_cikti/), local tools (most of tools/) and the downloaded client. They are not in the
repository, so a test that needs one is decorated with needs(): it is skipped where a file is missing, and tests/run_tests.py counts a
job whose tests were all skipped as skipped instead of failed.
"""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def path(*parts):
    """A path from the repository root."""
    return os.path.join(ROOT, *parts)


def missing(*paths):
    """The paths (from the repository root, '/'-separated) that do not exist."""
    return [p for p in paths if not os.path.exists(path(*p.split('/')))]


def needs(*paths, why=''):
    """unittest.skipUnless for local-only files; works on a test method or a whole TestCase class."""
    gone = missing(*paths)
    return unittest.skipIf(bool(gone), '%s (missing: %s)' % (why or 'needs local-only files', ', '.join(gone)))
