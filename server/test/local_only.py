"""Files that only the maintainer's machine has: research notes (belgeler/), recordings of the official server (server/recording/),
the client source rewrite (istemci_kaynak/, kaynak_cikti/), local tools (most of tools/) and the downloaded client. They are not in the
repository, so a script test that needs one calls require() first: where a file is missing it prints "SKIP: <reason>" and exits 0, and
tests/run_tests.py counts the job as skipped instead of failed.
"""
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def path(*parts):
    """A path from the repository root."""
    return os.path.join(ROOT, *parts)


def missing(*paths):
    """The paths (from the repository root) that do not exist."""
    return [p for p in paths if not os.path.exists(path(*p.split('/')))]


def require(*paths, why=''):
    """Exit as skipped unless every path (from the repository root, '/'-separated) exists."""
    gone = missing(*paths)
    if gone:
        print('SKIP: %s (missing: %s)' % (why or 'needs local-only files', ', '.join(gone)))
        sys.exit(0)
