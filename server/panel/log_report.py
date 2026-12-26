"""Log report: one small .zip with every technical log, to attach on Discord or to a GitHub issue, and a short text for the message itself.

- build(): the logs are trimmed (the start of a file and its end: the client writes the graphics card at the start, errors are at the end) until
  the archive is under ZIP_LIMIT, which a free Discord account can upload. The original logs are not changed;
- Cleaner: what a player does not expect to publish is replaced first: the user name in paths, internet addresses, cookies, session keys,
  passwords, e-mail addresses and whispers. Pilot names and the room chat stay (the panel says so). Saves are never added;
- facts(): versions, system and the last errors as a few lines (TEXT_LIMIT): a message or an issue is readable without opening the archive;
- copy_file(): puts the .zip itself on the clipboard, so Ctrl+V attaches it in Discord. issue_url(): GitHub's new issue page, filled in.
Nothing is uploaded by the panel: the player sends the file. The archives are in logs/reports/ (the last KEEP). """
import ipaddress, os, re, shutil, subprocess, sys, time, zipfile
from urllib.parse import quote

ZIP_LIMIT = 9 * 1000 * 1000      # bytes; free Discord accounts: 20 MB since August 2026, 10 MB before (GitHub: 25 MB)
FILE_LIMIT = 4 * 1024 * 1024     # bytes taken from one log; halved until the archive fits
HEAD = 64 * 1024                 # of these, from the start of the file
TEXT_LIMIT = 1300                # characters of facts(): with the player's description it fits one Discord message (2000)
URL_LIMIT = 1900                 # Windows does not open an address longer than 2083 characters
KEEP = 3
CUT = '\n[... %d bytes left out ...]\n'
GONE = '[removed]'

_IP4 = re.compile(r'(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.]*\d)')
_IP6 = re.compile(r'(?<![\w:.])(?:[0-9a-fA-F]{0,4}:){2,7}(?:[0-9a-fA-F]{1,4}|(?<=::))(?!\w|:[\w:])')
_RULES = (
    (re.compile(r'([A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+)(?!Public\b|steamuser\b)[^\\/\r\n"\'<>|:*?]+(?=[\\/])', re.I), r'\1[user]'),
    (re.compile(r'([\\/]+(?:home|Users)[\\/]+)(?!Public\b|steamuser\b|\[user\])[^\\/\s"\'<>|:*?]+', re.I), r'\1[user]'),
    (re.compile(r'\bcookie=(?!None\b).*?(?= body=|$)', re.I | re.M), 'cookie=' + GONE),
    (re.compile(r'(chat: whisper [^\r\n]*?/whisper/[^:\r\n]*: )[^\r\n]*'), r'\1' + GONE),
    (re.compile(r'(chat: (?:flood|muted), dropped [^:\r\n]*: )[^\r\n]*'), r'\1' + GONE),
    (re.compile(r'\b(dosid|sid|session(?:_?id)?|token|password|passwd|api[_-]?key|authorization)(["\']?\s*[=:]\s*["\']?)(?:Bearer\s+)?'
                r'[^\s"\'&,;<>#]{6,}', re.I), r'\1\2' + GONE),
    (re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}'), '[e-mail]'),
)
_ERROR = re.compile(r'^(?:\[(?:Error|Fatal)\s*:[^\]]*\]\s*)?([A-Za-z_][\w.]*(?:Exception|Error)\b(?::.*)?)$')


class Cleaner:
    def __init__(self, secrets=(), home=None):
        """secrets: {value: what is written instead}; short values are skipped (they would match ordinary words and numbers)."""
        self.secrets = sorted(((v, n) for v, n in dict(secrets).items() if v and len(v) >= 4), key=lambda x: -len(x[0]))
        home = os.path.expanduser('~') if home is None else home
        self.home = home if len(home.strip('\\/')) > 3 else ''
        self.addresses = {}

    def _address(self, m):
        try:
            a = ipaddress.ip_address(m.group(0))
        except ValueError:                                   # a clock time, a version
            return m.group(0)
        if not a.is_global:                                  # this computer, the home network: says nothing about the player and helps
            return m.group(0)
        return self.addresses.setdefault(str(a), '[ip-%d]' % (len(self.addresses) + 1))      # the same guest keeps the same number

    def __call__(self, text):
        for value, name in self.secrets:
            text = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(value), lambda m: name, text)      # whole: a password '1234' is not cut out of 51234
        if self.home:
            for h in {self.home, self.home.replace('\\', '\\\\'), self.home.replace('\\', '/')}:
                text = re.sub(re.escape(h) + r'(?![\w-])', '~', text, flags=re.I if os.name == 'nt' else 0)
        for rule, new in _RULES:
            text = rule.sub(new, text)
        return _IP6.sub(self._address, _IP4.sub(self._address, text))


def read(path, limit):
    """The log's text: whole if it fits the limit, otherwise its start and its end, cut at line ends (a half line could hide an address or a
    key from the Cleaner)."""
    with open(path, 'rb') as fh:
        size = fh.seek(0, 2)
        fh.seek(0)
        if size <= limit:
            return fh.read().decode('utf8', 'replace')
        head = min(HEAD, limit // 4)
        a = fh.read(head)
        fh.seek(size - (limit - head))
        b = fh.read(limit - head)
    a, b = a[:a.rfind(b'\n') + 1], b[b.find(b'\n') + 1:]
    return a.decode('utf8', 'replace') + CUT % (size - len(a) - len(b)) + b.decode('utf8', 'replace')


def sources(paths):
    """[(name, path)] of the logs that exist and are not empty; the previous copy of a rotated log (gs.1.log) comes after it."""
    out = []
    for name, path in paths:
        base, ext = os.path.splitext(path)
        for n, p in ((name, path), (os.path.splitext(name)[0] + '.1' + ext, base + '.1' + ext)):
            if os.path.isfile(p) and os.path.getsize(p):
                out.append((n, p))
    return out


def errors(texts, count=4):
    """The last different errors: ['gs.log: KeyError: 5 (x3)']. A Python traceback counts by its last line, a Unity one by its first."""
    found = {}
    for name, text in texts:
        for line in text.splitlines():
            m = _ERROR.match(line.strip()) if line[:1] not in (' ', '\t') else None
            if m:
                k = '%s: %s' % (name, m.group(1)[:200])
                found[k] = found.pop(k, 0) + 1              # moved to the end: the last ones stay
    return [k + (' (x%d)' % n if n > 1 else '') for k, n in list(found.items())[-count:]]


def facts(info, errs, limit=TEXT_LIMIT):
    """info: [(label, value)] -> the lines of the message; errors that do not fit are left out (they are in the archive)."""
    text = '\n'.join('%s: %s' % x for x in info if x[1] not in (None, ''))
    text += '\n\nLast errors:' if errs else '\n\nNo errors found in the logs.'
    text = text.replace('`', "'")                            # it goes into a code block
    for e in reversed(errs):
        line = '\n- ' + e.replace('`', "'")
        if len(text) + len(line) > limit:
            break
        text += line
    return text[:limit]


def build(folder, paths, info, details='', secrets=(), zip_limit=ZIP_LIMIT):
    """Write the archive -> {'route', 'name', 'size', 'files', 'facts'}. paths: [(name, path)]; details: extra text only for report.txt."""
    clean, limit = Cleaner(secrets), FILE_LIMIT
    logs = sources(paths)
    os.makedirs(folder, exist_ok=True)
    name = time.strftime('OpenOrbit-logs-%Y%m%d-%H%M%S.zip')
    dest = os.path.join(folder, name)
    try:
        while True:
            texts = []
            for n, p in logs:
                try:
                    texts.append((n, clean(read(p, limit))))
                except OSError as e:                         # held by another program: the others still go
                    texts.append((n, 'could not be read: %s' % e.__class__.__name__))
            # what happened last must be the last one: the previous copies (.1) first
            short = clean(facts(info, errors(sorted(texts, key=lambda x: '.1.' not in x[0]))))
            report = 'OpenOrbit log report, %s\n\n%s\n\n%s\n' % (time.strftime('%Y-%m-%d %H:%M:%S %z'), short, clean(details))
            with zipfile.ZipFile(dest + '.tmp', 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for n, text in [('report.txt', report)] + texts:
                    z.writestr(n, text.encode('utf8'))
            if os.path.getsize(dest + '.tmp') <= zip_limit or limit <= 4096:
                break
            limit //= 2
        os.replace(dest + '.tmp', dest)
    finally:
        if os.path.exists(dest + '.tmp'):
            os.remove(dest + '.tmp')
    for old in sorted(f for f in os.listdir(folder) if re.fullmatch(r'OpenOrbit-logs-[\d-]+\.zip', f))[:-KEEP]:
        try:
            os.remove(os.path.join(folder, old))
        except OSError:
            pass
    return {'route': dest, 'name': name, 'size': os.path.getsize(dest), 'files': [n for n, text in texts], 'facts': short}


def issue_url(repo, description, text, limit=URL_LIMIT):
    """GitHub's new issue page with the description and the facts; what does not fit in the address is cut from the end."""
    description, lines = description.strip(), text.split('\n')

    def url():
        body = '%s\n\n```\n%s\n```\n\n' % (description, '\n'.join(lines).strip())
        return 'https://github.com/%s/issues/new?body=%s' % (repo, quote(body, safe=''))
    while len(url()) > limit and lines:
        lines.pop()
    while len(url()) > limit:                                # a long description: one Cyrillic letter takes 6 characters
        description = description[:-10]
    return url()


def copy_file(path, no_window=0):
    """Put the file itself (not its path) on the clipboard, as the file manager's Copy does -> did it work."""
    env = dict(os.environ, OO_FILE=path)
    if os.name == 'nt':
        cmd = ['powershell', '-NoProfile', '-NonInteractive', '-STA', '-Command',
               "$ErrorActionPreference = 'Stop'; Set-Clipboard -LiteralPath $env:OO_FILE"]
    elif sys.platform == 'darwin':
        cmd = ['osascript', '-e', 'on run a', '-e', 'set the clipboard to (POSIX file (item 1 of a))', '-e', 'end run', path]
    elif os.environ.get('WAYLAND_DISPLAY') and shutil.which('wl-copy'):
        cmd = ['wl-copy', '--type', 'text/uri-list']
    elif shutil.which('xclip'):
        cmd = ['xclip', '-selection', 'clipboard', '-t', 'text/uri-list']
    else:
        return False
    uri = ('file://' + quote(path) + '\r\n').encode('ascii') if cmd[0] in ('wl-copy', 'xclip') else b''
    try:                                                     # no pipes for the output: wl-copy and xclip stay behind to serve the clipboard
        return subprocess.run(cmd, input=uri, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, env=env,
                              creationflags=no_window).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def show_file(path):
    """Open the file's folder with the file selected (Linux: only the folder), to drag it into Discord or GitHub."""
    if os.name == 'nt':
        subprocess.Popen('explorer /select,"%s"' % path)
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', '-R', path])
    else:
        subprocess.Popen(['xdg-open', os.path.dirname(path)])
