"""Client download test (offline; panel/client_download.py): with a fake HTTP server (range requests, a zip in memory)
- the archive is extracted with its top folder (DarkOrbit_Version1.1.114/) into a temporary folder and takes that name in the project root once verified; the archive is never written to disk;
- if the connection drops it resumes from the same byte (files have the right CRC and content);
- when stopped the extracted files stay, on restart only the missing ones are downloaded; a half folder is not a client candidate; it can be deleted;
- corrupt data (CRC), a harmful path (../), a server without range requests, a changed archive, no internet, too little disk: an error, nothing is written outside;
- if the target name is taken, "name (2)";
- panel: when the download ends an invalid client setting moves to the new folder, the warning and the Play check mention the download.
The real client, save and settings are not used (temporary folder).

Usage: python -I test_client_download.py
"""
import io, os, random, shutil, sys, tempfile, threading, time, zipfile, zlib

TMP = tempfile.mkdtemp(prefix='do_download_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.normpath(os.path.join(HERE, '..'))
PANEL = os.path.join(SERVER, 'panel')
sys.path.insert(0, SERVER)
sys.path.insert(0, PANEL)
import client_download as DL         # noqa: E402
import client as IST         # noqa: E402

DL.cooldown = lambda k: 0.01
DL.CHUNK_SIZE = 1 << 18                # small groups: even the fake archive opens several connections together
TOP = 'DarkOrbit_Version1.1.114'


def make_zip(extra=None, top=TOP):
    rnd = random.Random(7)
    files = {'DarkOrbit.exe': b'MZ' + bytes(rnd.getrandbits(8) for _ in range(5000)),
             'GameAssembly.dll': bytes(rnd.getrandbits(8) for _ in range(300000)),
             'DarkOrbit_Data/il2cpp_data/Metadata/global-metadata.dat': b'\xaf\x1b\xb1\xfa' + b'x' * 200000,
             'DarkOrbit_Data/StreamingAssets/aa/big.bundle': bytes(rnd.getrandbits(8) for _ in range(3 << 20)),
             'DarkOrbit_Data/StreamingAssets/aa/dense.bundle': b'abc' * 900000}
    files.update(extra or {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        if top:
            z.writestr(zipfile.ZipInfo(top + '/'), b'')
        for name, data in files.items():
            z.writestr((top + '/' if top else '') + name, data,
                       compress_type=zipfile.ZIP_STORED if name.endswith('big.bundle') else zipfile.ZIP_DEFLATED)
    return buf.getvalue(), files


class Resp:
    def __init__(self, data, start, end, status, fail_at, etag):
        self.data, self.p, self.end, self.status, self.fail_at = data, start, end, status, fail_at
        self.headers = {'Content-Range': 'bytes %d-%d/%d' % (start, end, len(data)), 'ETag': etag}

    def read(self, n):
        if self.fail_at is not None and self.p >= self.fail_at:
            raise ConnectionResetError('fake drop')
        n = min(n, self.end + 1 - self.p, (self.fail_at - self.p) if self.fail_at is not None else n)
        out = self.data[self.p:self.p + n]
        self.p += len(out)
        return out

    def close(self):
        pass


class Server:
    """Fake download server: Range and If-Range; optional drops, a response without ranges, a changing ETag."""

    def __init__(self, data):
        self.data, self.etag = data, '"v1"'
        self.fails = []              # drop points (bytes); each once
        self.no_range = False
        self.dead = None             # after this byte every connection drops at once
        self.requests, self.served = [], 0
        self.gate = None             # if given, it is waited on before every read (stop test)
        self.lock, self.active, self.max_count = threading.Lock(), 0, 0     # responses open at the same time (parallel download)

    def __call__(self, req, timeout=None):
        rng = req.headers.get('Range') or req.get_header('Range')
        a, b = rng.split('=')[1].split('-')
        start = int(a)
        end = int(b) if b else len(self.data) - 1
        self.requests.append(start)
        ir = req.get_header('If-range')
        if self.no_range or (ir and ir != self.etag):
            r = Resp(self.data, 0, len(self.data) - 1, 200, None, self.etag)
            return r
        fail = None                  # drops (fails) in the reading connection: the first one to reach that byte drops (parallel download)
        if self.dead is not None and start <= self.dead:                # keep the index at the end of the archive readable
            fail = self.dead
        srv = self
        with self.lock:
            self.active += 1
            self.max_count = max(self.max_count, self.active)

        class R(Resp):
            def read(self, n):
                if srv.gate:
                    srv.gate()
                time.sleep(0.001)
                with srv.lock:
                    x = min((f for f in srv.fails if self.p <= f <= self.end and f > start), default=None)
                    if x == self.p:
                        srv.fails.remove(x)
                        raise ConnectionResetError('fake drop')
                if x is not None:
                    n = min(n, x - self.p)
                out = Resp.read(self, n)
                with srv.lock:
                    srv.served += len(out)
                return out

            def close(self):
                with srv.lock:
                    srv.active -= 1
        return R(self.data, start, end, 206, fail, self.etag)


def wait(d, timeout=20):
    t = time.time() + timeout
    while d.running() and time.time() < t:
        time.sleep(0.01)
    assert not d.running(), d.state()
    return d.state()


def tree(path):
    out = {}
    for dp, dn, fn in os.walk(path):
        for f in fn:
            p = os.path.join(dp, f)
            out[os.path.relpath(p, path).replace(os.sep, '/')] = open(p, 'rb').read()
    return out


def fresh(name):
    root = os.path.join(TMP, name)
    os.makedirs(root)
    return root


def main():
    data, files = make_zip()
    # ---- normal: extracted under the top folder name, the archive is not written to disk, the candidate is found
    root = fresh('normal')
    srv = Server(data)
    done = []
    d = DL.Downloader(root, IST.check, log=lambda s: None, on_done=done.append, url='https://example/DarkOrbit_Version1.1.114.zip',
                     opener=srv)
    st0 = d.start()
    assert st0['running'] and d.start()['running']                     # a second start does not open a new job
    st = wait(d)
    target = os.path.join(root, TOP)
    assert st['state'] == 'finished' and st['target'] == target and done == [target], st
    assert tree(target) == files and not os.path.exists(os.path.join(root, DL.TEMP))
    assert os.listdir(root) == [TOP]                                       # no zip or .part left
    assert st['claimed'] == st['total'] > 0 and st['done_files'] == st['file_count'] == len(files)
    assert srv.served < len(data) * 1.02                                   # the archive was read once
    assert 1 < srv.max_count <= DL.CONNECTIONS, srv.max_count                      # groups with several connections together
    assert len(srv.requests) < 10, srv.requests                            # few requests (CDN protection)
    c = IST.check(target)
    assert c['valid'] and c['version'] == '1.1.114' and c['metadata']

    # ---- dropped connection: resumes from the same byte
    root = fresh('drop')
    srv = Server(data)
    srv.fails = [len(data) // 3, len(data) // 2, 2 * len(data) // 3]
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=srv)
    st = d.start() and wait(d)
    assert st['state'] == 'finished' and tree(os.path.join(root, TOP)) == files, st
    assert not srv.fails and srv.served < len(data) * 1.05, (srv.fails, srv.served)

    # ---- many drops: error
    root = fresh('many_drops')
    srv = Server(data)
    srv.dead = len(data) // 2
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=srv)
    st = d.start() and wait(d)
    assert st['state'] == 'error' and 'koptu' in st['error'] and not os.path.exists(os.path.join(root, TOP)), st
    assert srv.requests.count(srv.dead) == DL.RETRIES, srv.requests                # reconnected RETRIES times

    # ---- stop and resume: extracted files stay, a half folder is not a candidate, on restart only the missing ones
    root = fresh('resume')
    srv = Server(data)
    big = len(files['DarkOrbit_Data/StreamingAssets/aa/big.bundle'])
    ev = threading.Event()

    off = zipfile.ZipFile(io.BytesIO(data)).getinfo(TOP + '/DarkOrbit_Data/StreamingAssets/aa/big.bundle').header_offset

    def gate():
        if srv.served > off + 100000:                                  # stop at the start of the big file
            ev.set()
            time.sleep(0.05)
    srv.gate = gate
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=srv)
    d.start()
    assert ev.wait(10)
    d.cancel()
    st = wait(d)
    stage = os.path.join(root, DL.TEMP)
    assert st['state'] == 'stopped' and st['partial'] and os.path.isdir(stage) and not os.path.exists(os.path.join(root, TOP)), st
    have = tree(stage)
    assert 'DarkOrbit.exe' in have
    c = IST.check(stage)                                                        # ... choosing it by hand is refused (issue #88: no UnityPlayer.dll yet)
    assert not c['valid'] and c['unfinished'] and c['exe'] and c['data'] and len(c['issues']) == 1, c
    assert IST.check(stage, staging=True)['valid']                          # reserved for the downloader
    assert IST.check(os.path.join(stage, 'DarkOrbit_Data'))['unfinished']
    real_candidates = IST.candidates
    old_root = IST.ROOT
    IST.ROOT = root
    try:
        assert not any(DL.TEMP in c['route'] for c in IST.candidates())          # ... it is not counted as a candidate
    finally:
        IST.ROOT = old_root
    srv.gate, srv.served, srv.requests = None, 0, []
    st = d.start() and wait(d)
    assert st['state'] == 'finished' and tree(os.path.join(root, TOP)) == files, st
    # only the remaining ones: connections are parallel, when stopped a file before the big one may also be half done (it used to fail under load)
    missing = sum(i.compress_size for i in zipfile.ZipFile(io.BytesIO(data)).infolist()
                if not i.is_dir() and have.get(i.filename[len(TOP) + 1:]) != files.get(i.filename[len(TOP) + 1:]))
    assert big < srv.served <= missing + 1000 * len(files), (srv.served, missing)

    # ---- delete a half download
    root = fresh('delete')
    srv = Server(data)
    ev3 = threading.Event()
    srv.gate = lambda: ev3.wait(10) if srv.served > 100000 else None
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=srv)
    d.start()
    t = time.time() + 5
    while not os.path.isdir(os.path.join(root, DL.TEMP)) and time.time() < t:
        time.sleep(0.01)
    try:
        d.discard()
        raise AssertionError('must not be deleted while running')
    except DL.DownloadError:
        pass
    d.cancel()
    ev3.set()
    assert wait(d)['state'] == 'stopped'
    st = d.discard()
    assert st['state'] == 'vacant' and not st['partial'] and os.listdir(root) == []

    # ---- corrupt data: CRC error, no client is created
    root = fresh('corrupt')
    bad = bytearray(data)
    i = data.find(files['DarkOrbit_Data/StreamingAssets/aa/big.bundle'][:64])
    bad[i + 1000] ^= 0xFF
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=Server(bytes(bad)))
    st = d.start() and wait(d)
    assert st['state'] == 'error' and 'bozuk' in st['error'].lower() and not os.path.exists(os.path.join(root, TOP)), st

    # ---- harmful path
    root = fresh('harmful')
    evil, _f = make_zip({'../../evil.txt': b'x'})
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=Server(evil))
    st = d.start() and wait(d)
    assert st['state'] == 'error' and 'geçersiz yol' in st['error'], st
    assert not os.path.exists(os.path.join(TMP, 'evil.txt')) and not os.path.exists(os.path.join(root, 'evil.txt'))

    # ---- ranges not supported / archive changed
    root = fresh('interval')
    srv = Server(data)
    srv.no_range = True
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=srv)
    st = d.start() and wait(d)
    assert st['state'] == 'error' and 'sürdürmeyi' in st['error'], st
    root = fresh('changed')
    srv = Server(data)
    srv.gate = lambda: (setattr(srv, 'etag', '"v2"') if srv.served > 2000 else None)   # changes after the index was read
    srv.fails = [len(data) // 2 + 100000]
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=srv)
    st = d.start() and wait(d)
    assert st['state'] == 'error' and 'değişti' in st['error'], st

    # ---- no internet
    from urllib.error import URLError

    def offline(req, timeout=None):
        raise URLError('getaddrinfo failed')
    root = fresh('offline')
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=offline)
    st = d.start() and wait(d)
    assert st['state'] == 'error' and 'bağlanılamadı' in st['error'] and os.listdir(root) == [], st

    # ---- CDN block (403): not retried, the user is told
    from urllib.error import HTTPError
    root = fresh('block')
    srv = Server(data)
    counter = []

    def blocked(req, timeout=None):
        if req.get_header('Range') != 'bytes=0-0' and len(srv.requests) > 3:
            counter.append(1)
            raise HTTPError(req.full_url, 403, 'Forbidden', {}, None)
        return srv(req, timeout)
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=blocked)
    st = d.start() and wait(d)
    assert st['state'] == 'error' and '403' in st['error'] and 'engelledi' in st['error'], st
    assert len(counter) <= DL.CONNECTIONS, len(counter)                          # each connection tried once

    # ---- not enough disk
    root = fresh('disk')
    real = shutil.disk_usage
    DL.shutil.disk_usage = lambda p: real(p)._replace(free=1000)
    try:
        d = DL.Downloader(root, IST.check, log=lambda s: None, opener=Server(data))
        st = d.start() and wait(d)
    finally:
        DL.shutil.disk_usage = real
    assert st['state'] == 'error' and 'GB' in st['error'] and os.listdir(root) in ([], [DL.TEMP]), st

    # ---- target name taken: "name (2)"
    root = fresh('full')
    os.makedirs(os.path.join(root, TOP))
    open(os.path.join(root, TOP, 'mine.txt'), 'w').close()
    d = DL.Downloader(root, IST.check, log=lambda s: None, opener=Server(data))
    st = d.start() and wait(d)
    assert st['target'] == os.path.join(root, TOP + ' (2)') and os.listdir(os.path.join(root, TOP)) == ['mine.txt'], st
    assert IST.check(st['target'])['version'] == '1.1.114'

    # ---- panel: warning, Play check, client setting when done
    import panel as PN
    PN.CFG.update({'client_folder': os.path.join(TMP, 'none')})
    srv = Server(data)
    ev2 = threading.Event()
    srv.gate = lambda: ev2.wait(10) if srv.served > 100000 else None
    root = fresh('panel')
    PN.DL = DL.Downloader(root, IST.check, log=lambda s: None, on_done=PN._downloaded, opener=srv)
    PN.DL.start()
    t = time.time() + 5
    while PN.DL.state()['state'] != 'downloading' and time.time() < t:
        time.sleep(0.01)
    w = [x for x in PN.warnings() if x['page'] == 'client']
    assert w and w[0]['type'] == 'warning' and 'indiriliyor' in w[0]['text'], w
    assert PN.h_get('/api/client/download_status', {})['state'] == 'downloading'
    assert PN.api_client()['download']['running']
    ev2.set()
    st = wait(PN.DL)
    assert st['state'] == 'finished' and PN.CFG.get('client_folder') == st['target'], (st, PN.CFG.get('client_folder'))
    assert PN.IST.check(PN.client_folder())['valid']
    w = [x for x in PN.warnings() if x['page'] == 'client' and x['type'] == 'error' and 'action' not in x]   # 1.1.114: update warning
    assert not w, w
    PN.CFG.update({'client_folder': os.path.join(TMP, 'none')})
    w = [x for x in PN.warnings() if x['page'] == 'client']
    assert w[0]['type'] == 'error' and 'indirin' in w[0]['text'], w
    print('OK: download (top folder, no archive on disk), dropped connection, many drops, stop/resume, half folder is not a candidate, delete, '
          'corrupt data, harmful path, server without ranges, changed archive, no internet, disk, taken target, panel warning and setting')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
