"""Test of the BepInEx setup that loads the client's fixes (panel/client_patch.py; patches in panel/plugin/Patches.cs: auction
counter CANLI_TEST H175, rank window H219, shop amount H233), without a client and without network (fake archives):
- setup: the archive is extracted into the client folder, Doorstop is off (only [General] enabled), BepInEx's console is off, the Unity libraries are in
  unity-libs, the plugin in plugins, the MARKER is written; the client's own files do not change; an existing BepInEx.cfg is kept;
- arguments: --doorstop-enabled true when installed (a changed copy of the plugin is refreshed), none when not installed or outside Windows;
- an error if SHA-256 does not match or the archive has a path that leaves the folder, it does not count as installed;
- the compiled plugin in the repository is a BepInEx plugin (openorbit.patch).
Live trial: belgeler/CANLI_TEST.md H245 (BepInEx; earlier memory patches H175, H219, H233).

Usage: python -I test_client_patch.py
"""
from unittest.mock import patch
import hashlib, io, os, shutil, sys, tempfile, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'panel'))
import client_patch as Y      # noqa: E402

TMP = tempfile.mkdtemp(prefix='do_client_patch_')
INI = (b'# General options for Unity Doorstop\n[General]\n\n# Enable Doorstop?\nenabled = true\n\n[UnityMono]\n'
       b'debug_enabled = false\n')


def archive(extra=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, data in (('BepInEx/', b''), ('BepInEx/core/BepInEx.Unity.IL2CPP.dll', b'core'), ('dotnet/coreclr.dll', b'clr'),
                         ('doorstop_config.ini', INI), ('.doorstop_version', b'4.5.0'), ('winhttp.dll', b'proxy')) + tuple(extra):
            z.writestr(name, data)
    return buf.getvalue()


def fake(bep, unity):
    """Turn Y.BEPINEX and Y.UNITY into fake archives -> opener."""
    for d, data in ((Y.BEPINEX, bep), (Y.UNITY, unity)):
        d.update(url='https://example.invalid/' + d['name'], sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    served_files = {Y.BEPINEX['url']: bep, Y.UNITY['url']: unity}
    return lambda req, timeout=None: io.BytesIO(served_files[req.full_url])


def client(name):
    d = os.path.join(TMP, name)
    os.makedirs(os.path.join(d, 'DarkOrbit_Data'))
    with open(os.path.join(d, 'DarkOrbit.exe'), 'wb') as fh:
        fh.write(b'exe')
    return d


def read(d, rel):
    with open(Y.route(d, rel), 'rb') as fh:
        return fh.read()


def setup():
    unity = b'unity-libs'
    d = client('exchange_rate')
    patcher = Y.Patcher(log=lambda s: None, opener=fake(archive(), unity))
    assert patcher.state(d)['state'] == 'none' and not Y.installed(d) and Y.arguments(d) == []
    assert patcher.wait(d) and patcher.state(d)['state'] == 'built', patcher.state(d)
    assert read(d, 'winhttp.dll') == b'proxy' and read(d, 'dotnet/coreclr.dll') == b'clr' and read(d, 'DarkOrbit.exe') == b'exe'
    ini = read(d, 'doorstop_config.ini')
    assert b'\nenabled = false\n' in ini and b'enabled = true' not in ini and b'debug_enabled = false' in ini
    assert read(d, Y.SETTINGS) == b'[Logging.Console]\n\nEnabled = false\n\n[IL2CPP]\n\nPreloadIL2CPPInteropAssemblies = false\n'
    assert read(d, Y.UNITY['route']) == unity and read(d, Y.PLUGIN_PATH) == open(Y.PLUGIN, 'rb').read()
    print('setup: ok')

    assert Y.arguments(d) == ['--doorstop-enabled', 'true']
    with open(Y.route(d, Y.PLUGIN_PATH), 'wb') as fh:          # the panel was updated: the plugin's copy is refreshed at startup
        fh.write(b'old')
    assert Y.arguments(d) and read(d, Y.PLUGIN_PATH) == open(Y.PLUGIN, 'rb').read()
    assert Y.arguments(client('not_installed')) == [] and Y.Patcher(opener=None).state(d)['required']   # on every platform
    print('arguments: ok')

    d = client('configured')                                     # the user's BepInEx setting is kept
    os.makedirs(os.path.dirname(Y.route(d, Y.SETTINGS)))
    with open(Y.route(d, Y.SETTINGS), 'wb') as fh:
        fh.write(b'[Logging.Console]\nEnabled = true\n')
    assert Y.Patcher(log=lambda s: None, opener=fake(archive(), unity)).wait(d)
    assert read(d, Y.SETTINGS) == b'[Logging.Console]\nEnabled = true\n\n[IL2CPP]\n\nPreloadIL2CPPInteropAssemblies = false\n'
    with open(Y.route(d, Y.SETTINGS), 'wb') as fh:                  # old setup: BepInEx wrote the default (true), it is turned off at startup
        fh.write(b'[IL2CPP]\nPreloadIL2CPPInteropAssemblies = true\nScanMethodRefs = false\n')
    assert Y.arguments(d) and read(d, Y.SETTINGS) == b'[IL2CPP]\nPreloadIL2CPPInteropAssemblies = false\nScanMethodRefs = false\n'
    Y.setting(d)
    assert read(d, Y.SETTINGS).count(b'PreloadIL2CPPInteropAssemblies') == 1
    print('existing setting: ok')


def errors():
    d = client('summary')
    opener = fake(archive(), b'unity')
    Y.BEPINEX['sha256'] = '0' * 64
    patcher = Y.Patcher(log=lambda s: None, opener=opener)
    assert not patcher.wait(d)
    st = patcher.state(d)
    assert st['state'] == 'error' and 'SHA-256' in st['error'] and not os.path.exists(os.path.join(d, 'winhttp.dll'))
    assert patcher.state(client('another'))['state'] == 'none'                # another folder's error does not count

    d = client('fugitive')
    patcher = Y.Patcher(log=lambda s: None, opener=fake(archive(extra=(('../outside.dll', b'x'),)), b'unity'))
    assert not patcher.wait(d) and patcher.state(d)['state'] == 'error' and not Y.installed(d)
    assert not os.path.exists(os.path.join(TMP, 'outside.dll'))
    print('errors: ok')


def warmup():
    # the interops are generated in a windowless start before the game: closed when the client finishes generating (hash written), no waiting
    d = client('warmup')
    fake_client = ("import os, sys, time; assert sys.argv[-2:] == ['-batchmode', '-nographics']; time.sleep(1); "
                     "os.makedirs('BepInEx/interop'); open('BepInEx/interop/assembly-hash.txt', 'w').write('x'); time.sleep(120)")
    assert not Y.ready(d)
    t0 = time.time()
    assert Y.warm_up(d, [sys.executable, '-c', fake_client, '--doorstop-enabled', 'true'], None, TMP) and Y.ready(d)
    assert time.time() - t0 < 30, time.time() - t0
    assert not Y.warm_up(client('crashed'), [sys.executable, '-c', 'raise SystemExit(1)'], None, TMP)   # closes without generating
    outgoing = []                                                # the panel's PLAY step: progress is 100% at the end
    Y.warm_up(client('with_notice'), [sys.executable, '-c', fake_client], None, TMP, outgoing.append)
    assert outgoing and outgoing[-1]['stage'] == 3 and outgoing[-1]['percent'] == 100, outgoing[-1:]
    # when the client is updated in place (GameAssembly.dll changed) it warms up again; the old interops are deleted and regenerated
    ga = os.path.join(d, 'GameAssembly.dll')
    with open(ga, 'wb') as fh:
        fh.write(b'115')
    os.utime(ga, (1, 1))                                      # older than the interops: the earlier panel's setup (no fingerprint) is ready
    assert Y.ready(d)
    assert Y.warm_up(d, [sys.executable, '-c', fake_client], None, TMP) and Y.ready(d)
    with open(ga, 'wb') as fh:
        fh.write(b'1.1.116')
    assert not Y.ready(d)
    assert Y.warm_up(d, [sys.executable, '-c', fake_client], None, TMP) and Y.ready(d)
    os.utime(ga, None)
    open(os.path.join(d, *Y.INSTALL_MARKER.split('/')), 'w').write('{}')   # no fingerprint, GameAssembly newer than the interops: updated
    os.utime(os.path.join(d, *Y.INTEROP.split('/')), (1, 1))
    assert not Y.ready(d)
    print('warm-up: ok')

    # progress from files: BepInEx started (ErrorLog.log), interop being written (file count), done (hash); the percent never goes back,
    # a file from the earlier start is not counted
    d = client('progress')
    os.makedirs(os.path.join(d, 'BepInEx'))
    b = Y.route(d, Y.STARTED)
    open(b, 'w').close()
    os.utime(b, (time.time() - 60, time.time() - 60))
    start, looks = time.time(), {}
    i = Y.progress(d, start, looks)
    assert i['stage'] == 0 and i['percent'] <= 9, i
    os.utime(b, None)
    i = Y.progress(d, start, looks)
    assert i['stage'] == 1 and 10 <= i['percent'] < 90, i
    once = i['percent']
    folder = os.path.dirname(Y.route(d, Y.INTEROP))
    os.makedirs(folder)
    for n in range(50):
        open(os.path.join(folder, 'A%d.dll' % n), 'w').close()
    i = Y.progress(d, start, looks)
    assert i['stage'] == 2 and i['percent'] == int(once + (99 - once) * 50 / Y.INTEROP_FILES), i   # without jumping
    for n in range(50):
        os.remove(os.path.join(folder, 'A%d.dll' % n))
    assert Y.progress(d, start, looks)['percent'] == i['percent']          # does not go back
    open(Y.route(d, Y.INTEROP), 'w').close()
    # File creation and cleanup can take several seconds on a busy machine.
    with patch.object(Y.time, 'time', return_value=start + 12):
        assert Y.progress(d, start, looks) == {'stage': 3, 'percent': 100, 'elapsed_sec': 12}
    print('progress: ok')


def reset_targets():
    # Interop method names from the two supported clients. A direct reference to either breaks the other build.
    with open(os.path.join(os.path.dirname(Y.PLUGIN), 'Patches.cs'), encoding='utf8') as f:
        reset = f.read().split('static class SettingsReset', 1)[1].split('class SettingsResetWatcher', 1)[0]
    for owner, method in [('__c', '_ResetBtnOnClick_b__27_0'), ('__c__DisplayClass27_0', '_ResetBtnOnClick_b__0')]:
        assert f'GetNestedType("{owner}", nested)?.GetMethod("{method}", Type.EmptyTypes)' in reset
    assert 'UISettingsSystem.__c' not in reset


def quest_list_colors():
    # Mission Control showed quests waiting for a previous quest like acceptable ones. The client's own rule (QuestListItem.SetQuestActive,
    # client 1.1.121): white if acceptable or in progress, else #9b9b9b. Rows are colored when filled and again after a selection.
    folder = os.path.dirname(Y.PLUGIN)
    with open(os.path.join(folder, 'Patches.cs'), encoding='utf8') as f:
        assert 'QuestListColors.Apply(h)' in f.read()
    with open(os.path.join(folder, 'QuestList.cs'), encoding='utf8') as f:
        colors = f.read().split('static class QuestListColors', 1)[1]
    for target, postfix in [('OnGetItemByIndex', 'fill, postfix: new HarmonyMethod(typeof(QuestListColors), nameof(Filled))'),
                            ('SetToggleItem', 'select, postfix: new HarmonyMethod(typeof(QuestListColors), nameof(Selected))')]:
        assert 'nameof(UIMissionSystem.%s)' % target in colors and postfix in colors
    assert 'new(0x9b, 0x9b, 0x9b, 0xff)' in colors
    assert 'quest.Acceptable || quest.GetQuestActive() ? Color.white : (Color)Grey' in colors


def engine_flames():
    # The engines of a ship standing still burned. In the client (1.1.121) ApplyMovementVisualState only switches the 19th engine, and
    # RefreshEngineVisibility turns the flames on again at any time: the plugin must filter the switches themselves, not only the stop.
    folder = os.path.dirname(Y.PLUGIN)
    with open(os.path.join(folder, 'Patches.cs'), encoding='utf8') as f:
        patches = f.read()
    assert 'EngineFlames.Apply(h);' in patches and 'AddComponent<EngineFlameLoop>();' in patches
    with open(os.path.join(folder, 'EngineFlames.cs'), encoding='utf8') as f:
        flames = f.read()
    for target, hook in [('ShipAsset.SetEngineVisible', 'engines, prefix: new HarmonyMethod(typeof(EngineFlames), nameof(BeforeVisible))'),
                         ('ShipAsset.SetSpeedEngineVisible', 'speed, prefix: new HarmonyMethod(typeof(EngineFlames), nameof(BeforeVisible))'),
                         ('MoveComponentSystem.ApplyMovementVisualState', 'visual, postfix: new HarmonyMethod(typeof(EngineFlames), nameof(Moved))'),
                         ('ShipComponentSystem.ResetShipTrail', 'created, postfix: new HarmonyMethod(typeof(EngineFlames), nameof(Created))')]:
        assert 'nameof(%s)' % target in flames and hook in flames, target
    assert '__0 = true' not in flames       # only ever turns flames off: the display setting and the low-FPS mode stay in charge


def main():
    try:
        setup()
        errors()
        warmup()
        reset_targets()
        quest_list_colors()
        engine_flames()
        assert b'openorbit.patch' in open(Y.PLUGIN, 'rb').read()
        print('plugin: ok')
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print('ALL OK')


if __name__ == '__main__':
    main()
