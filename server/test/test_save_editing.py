"""Save editor test (the panel's Saves > Edit: saves.editor_apply, profile_tool.py; no client):
- giving items: every item in the list (profile_tool.known_loots) one at a time (1 each) to a new profile and all together (2 each), none
  fails; equipment goes into an empty slot (H174: the tool built the Shop without a template, and the HangarShipEquipmentCommand of the fitted equipment
  failed with "'NoneType' object has no attribute 'pop'");
- the notification end to end (the tool in a separate process): credits, uridium, honor, EP + LF-5-MF x50, Cerberus design x20, Helios cannon x1;
- if the tool fails the save returns to its state before the edit (no half edit stays), the message says so.
The real save is not used.

Usage: python -I test_save_editing.py
"""
import contextlib, functools, io, json, os, shutil, sys, tempfile

TMP = tempfile.mkdtemp(prefix='do_save_edit_')
os.environ['OO_SAVE_DIR'] = os.path.join(TMP, 'save')          # paths.py: instead of the real save/
os.environ['OO_LOG_DIR'] = os.path.join(TMP, 'logs')
HERE = os.path.dirname(os.path.abspath(__file__))
PANEL = os.path.join(HERE, '..', 'panel')
sys.path.insert(0, PANEL)
sys.argv = ['profile_tool.py']
import profile_tool as PA     # noqa: E402
from player_profile import Profile      # noqa: E402
import saves as SAV        # noqa: E402

BASE = os.path.join(TMP, 'clean.json')
LF5 = 'equipment_weapon_laser_lf-5-mf'


def equipped(path, loot):
    """How many pieces of loot are fitted in the profile (in a config slot)."""
    d = json.load(open(path, encoding='utf8'))
    ids = {i for i, l in d['items'].items() if l == loot}
    return sum(1 for g in d['ships'].values() for c in g['configs'].values() for v in c.values()
               if isinstance(v, list) for i in v if str(i) in ids)


def give(path, items, pr=None):
    with contextlib.redirect_stdout(io.StringIO()):
        return PA.give(path, items, pr)


# ------------------------------------------------------------------ every item
def every_item():
    load = PA._load
    PA._load = functools.lru_cache(None)(load)                  # so that responses.json is not re-read on every call (only in the test)
    try:
        known = sorted(PA.known_loots())
        assert len(known) > 1000 and LF5 in known
        p, bad = os.path.join(TMP, 'single.json'), []
        base, seed = open(BASE, encoding='utf8').read(), PA._load('login.json').get('seed')
        for loot in known:                                       # each item alone to the base profile (in memory; the file path is below)
            try:
                give(None, [[loot, 1]], Profile(seed, p, d=json.loads(base)))
            except Exception as e:
                bad.append('%s: %s: %s' % (loot, type(e).__name__, e))
        assert not bad, '%d items could not be given:\n%s' % (len(bad), '\n'.join(bad[:30]))
        shutil.copy(BASE, p)
        r = give(p, [[l, 2] for l in known])                      # all at once: when the slots are full the equipment goes to the inventory
        assert r['item'] > 500 and r['ship'] > 50, r
    finally:
        PA._load = load
    print('every item: ok (%d)' % len(known))


# ------------------------------------------------------------------ notification and rollback
def edit():
    root = tempfile.mkdtemp(prefix='do_save_edit_k_')
    k = SAV.Saves({}, root=os.path.join(root, 'slots'), trash=os.path.join(root, 'deleted'), legacy=os.path.join(root, 'none.json'))
    k.in_use = lambda slot: False
    os.makedirs(k.dir('a'), exist_ok=True)
    shutil.copy(BASE, k.profile('a'))
    p = k.profile('a')
    assert equipped(p, LF5) == 0
    # character editor (draft + save; the old Saves.edit was not in the interface, it was removed)
    k.editor_apply('a', [{'operation': 'pilot', 'credits': 888372888, 'uridium': 999999999, 'honor': 99999999, 'ep': 7229928829},
                         {'operation': 'give', 'items': [[LF5, 50], ['drone_designs_cerberus', 20], ['equipment_weapon_cannon_ul-helios-goliath-plus', 1]]}])
    k.editor_commit('a')
    d = json.load(open(p, encoding='utf8'))
    pl = d['pilot']
    assert (pl['credits'], pl['uridium'], pl['honourPoints'], pl['ep']) == (888372888, 999999999, 99999999, 7229928829), pl
    assert pl['level'] > 1
    assert sum(1 for l in d['items'].values() if l == LF5) == 50 and equipped(p, LF5) > 0
    # when an operation fails: the save is byte for byte the same (the editor works on a draft)
    before = open(p, 'rb').read()
    try:
        k.editor_apply('a', [{'operation': 'pilot', 'credits': 0, 'ep': 0}, {'operation': 'give', 'items': [['no_such', 5]]}])
        raise AssertionError('an error was expected')
    except SAV.SaveError as e:
        assert 'no_such' in str(e), e
    assert open(p, 'rb').read() == before
    k.editor_discard('a')
    print('edit and rollback: ok')


def main():
    PA.new_(BASE, 'Apix', 1)
    every_item()
    edit()
    print('ALL OK')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
