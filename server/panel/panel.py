"""DarkOrbit local server management panel: starts the game, manages settings, saves and servers.

Launch: "OpenOrbit Panel.pyw" in the main directory (double-click; no console) or python server/panel/panel.py.
The panel opens a local web UI on 127.0.0.1:8077 and shows it in an app window of Edge (or Chrome if absent) (no address bar,
no internet needed). When the window closes: if the game is running it waits until the client closes (setting), then closes the servers
the panel opened and exits. If the panel is already open, a second launch only reopens the window.
API: /api/... (JSON). Requests must carry the page's token (X-Panel-Token): this stops other sites from sending requests
to the panel from the browser. Binds to 127.0.0.1 only.
Paths: paths.py (save/slots, save/panel.json, save/settings.json, logs/).
Language: the languages in lang.py (texts are written in English, those of the other languages are in ui/<code>.json). On first launch the
UI opens the setup wizard: language, game folder, first pilot, game settings (panel.json 'lang', 'setup_done'). If the game is not found
on the computer, the wizard's game folder step starts downloading it (client_download.py; from the Client page too). BepInEx, which loads
the client's fixes, is also installed into the client folder (client_patch.py: in the wizard's game folder step, once the client is
downloaded, from the Client page, or on the first PLAY). Multi-client (multi_client.py): after PLAY, extra clients with the other saves on
the same server (with at least two saves and the setting on, the server is opened in multi-session mode); while an extra client is open,
actions that restart the server are rejected, and the servers close when the last client closes. Update (updater.py): only by hand on
the Panel page, Check now and Install update (user request 2026-11-24 "удали автопроверку обновлений": the panel never contacts GitHub
by itself and never installs by itself); after an install the panel restarts once no game, servers, download or other job is running
(the new process takes the same port, the open window refreshes the page). Linux and macOS: the client is opened with Wine or Proton (client_runner.py, the Client page's Wine / Proton card);
on macOS, Automatic is the Wine + DXMT the panel installs itself (wine_engine.py: downloaded on the first PLAY, while the client
downloads, or from the Client page; on Apple Silicon the panel also has Rosetta 2 installed). The window is in Chrome, Edge, Chromium or
Brave; file dialogs are tkinter on Linux (zenity if absent), AppleScript on macOS (Tk works there only on the main thread); the shortcut
is a .desktop on Linux, an app bundle (.app) on macOS. """
import datetime, json, os, re, secrets, shlex, shutil, subprocess, sys, threading, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PANEL_DIR = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.dirname(PANEL_DIR)
ROOT = os.path.dirname(SERVER)
sys.path.insert(0, SERVER)
sys.path.insert(0, PANEL_DIR)
import platform_compat                   # noqa: E402
platform_compat.certificates()           # macOS: if python.org Python's root certificate is missing, the system's bundle (before HTTPS; the servers inherit it)
import paths as PTH          # noqa: E402
import save_migration as SM  # noqa: E402
import settings as SET             # noqa: E402
import lang as D               # noqa: E402
from lang import t as _        # noqa: E402
import client as IST         # noqa: E402
import client_runner as RUN     # noqa: E402
import client_patch as PATCH   # noqa: E402
import processes as PR         # noqa: E402
from saves import Saves, SaveError, COMPANIES  # noqa: E402
from config import PanelConfig  # noqa: E402
from protocol_builds import Adapter  # noqa: E402
from client_download import Downloader, DownloadError, archive_url, newer as newer_clients  # noqa: E402
from updater import Updater, UpdateError  # noqa: E402
from friends import Friend, FriendError  # noqa: E402
from multi_client import MultiClient, MultiClientError  # noqa: E402
import worlds as WLD          # noqa: E402
import bots as BT            # noqa: E402  (Bots page: bot packs)
import llm_setup as LLMS     # noqa: E402  (language model of the Advanced bot mode)
import discord_rp as DRP       # noqa: E402  (Discord Rich Presence)
from bot import llm_provider as PRV  # noqa: E402  (the language model's provider: built-in or the user's choice)
import pilot_panel as PP     # noqa: E402  (Auto Mode page; local feature)

VERSION = '1.0'
DISCORD = 'https://discord.com/invite/openorbit'   # community server (Panel page, README); permanent invite
DONATE_URL = 'https://buymeacoffee.com/kaanumay'       # support link (bottom of the sidebar)
DONATE_API_URL = 'https://app.buymeacoffee.com/api/creators/slug/kaanumay/coffees?web=1&page=1&per_page=20'   # recent supporters


def read_build():
    """This copy's name and support buttons (server/panel/build.json, 2026-12-06): {'name', 'donate_author', 'crysis': {'show', 'label',
    'url', 'usdt_trc20'}}. Without the file (or with a broken one) the copy is plain OpenOrbit with the author's card only."""
    b = {'name': 'OpenOrbit', 'default_world': None, 'donate_author': True,
         'crysis': {'show': False, 'label': 'COFFEE FOR CRYSIS♥️', 'url': '', 'usdt_trc20': ''}}
    try:
        with open(os.path.join(PANEL_DIR, 'build.json'), encoding='utf8') as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return b
    if isinstance(d, dict):
        name = str(d.get('name') or '').strip()
        if name and len(name) <= 60:
            b['name'] = name
        dw = str(d.get('default_world') or '').strip()
        b['default_world'] = dw if re.fullmatch(r'[a-z0-9_]{1,40}', dw) else None
        b['donate_author'] = bool(d.get('donate_author', b['donate_author']))
        c = d.get('crysis') if isinstance(d.get('crysis'), dict) else {}
        url = str(c.get('url') or '').strip()
        wallet = str(c.get('usdt_trc20') or '').strip()
        b['crysis'] = {'show': bool(c.get('show')), 'label': str(c.get('label') or b['crysis']['label']).strip()[:40],
                       'url': url if re.fullmatch(r'https?://[^\s"<>]{3,300}', url) else '',
                       'usdt_trc20': wallet if re.fullmatch(r'T[1-9A-HJ-NP-Za-km-z]{33}', wallet) else ''}
    return b


BUILD = read_build()


def build_public():
    """What the page needs of build.json (index.html meta panel-build)."""
    c = BUILD['crysis']
    return {'name': BUILD['name'], 'donate_author': BUILD['donate_author'],
            'crysis': {'show': c['show'], 'label': c['label'], 'url': bool(c['url']), 'usdt_trc20': c['usdt_trc20']}}


def html_text(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def brand_html(name):
    """The sidebar's brand: the name in capitals, a long one on two lines broken at the space nearest the middle
    ("WORLD OF DARK / SPACE AGE")."""
    n = name.upper()
    spaces = [i for i, ch in enumerate(n) if ch == ' ']
    if len(n) <= 12 or not spaces:
        return html_text(n)
    i = min(spaces, key=lambda k: abs(k - len(n) / 2))
    return html_text(n[:i]) + '<br>' + html_text(n[i + 1:])


PORT = 8077
UI_DIR = os.path.join(PANEL_DIR, 'ui')
TEMPLATES = os.path.join(PTH.SAVE, 'settings_templates.json')
BROWSER_PROFILE = os.path.join(os.environ.get('LOCALAPPDATA') or PTH.SAVE, 'DarkOrbitPanel', 'browser')
LOGS = ('gs.log', 'http.log', 'client.log', 'game_console.log', 'web_console.log', 'panel.log', 'errors.log', 'unknown.log') + (
    () if os.name == 'nt' else ('wine.log',))      # Linux and macOS: output of Wine / Proton (processes.open_client)
EXTRA_LOG = re.compile(r'client_[a-z0-9_]{1,40}\.log')          # logs of the multi-client's extra clients (multi_client.py)
HEARTBEAT_SEC = 180                      # if the browser window cannot be watched: if this many requests do not arrive the window is considered closed (monotonic:
                                    # time spent asleep on macOS and Linux is not counted)
HANDOVER_SEC = 10                       # if the browser process exits before this, it handed the window over to a running process (watch_window)
EVENT_DESCRIPTIONS = {
    'upgrade_hour': "Equipment upgrades in the Assembly cost 25% less uridium.",
    'dispatch_day': 'Event day for Dispatch missions.',
    'gate_weekend': 'Galaxy Gate energy is 15% off.',
    'kronos_day': 'Kronos gate parts drop twice as often.',
    'gold_booty_box': "Golden Booty Boxes appear on the maps.",
    'halloween': "Curcubitors and the Boss Curcubitor on X-2..X-8, Candy Corn boxes, pumpkins, the Trial of Terrors "
                 "gate (X-4; dark maps), Battle Pass.",
    'agatus': "Spinels and Agatus; event currency and Assembly recipes.",
    'hitac': "Underlings and the Underboss; the Hitac mothership roams from map to map.",
    'immortal_union': 'Lanatum, Styxus and Charopos; event currency.',
    'protegit': "Chaos Protegits; event currency.",
    'winter': "Ice Meteoroids, gift boxes and Santa.",
    'thanksgiving': 'Thanksgiving Box and Roast Turkey Cargo Box.',
    'thanksgiving_ice': "Ice Meteoroids and the Super Ice Meteoroid (from 3 days before Thanksgiving to 5 December).",
    'thanksgiving_gg_double': "Galaxy Gate double rewards from Thanksgiving to Monday (in addition to the Sunday rule).",
    'snowman': 'New year Snowman window (WIZ-X).',
    'plutus': 'Gauntlet of Plutus gate (Easy X-1, Normal X-8; once a day).',
    'labyrinth': "Frozen Labyrinth: a 16-map maze from X-1, Labyrinth Keys and Synk.",
    'galactic_strife': ('Battle Pass and the key exchange (Arios and Neikos designs); PvP reputation on 4-1..4-4 against bot pilots '
                        '(Reputation Fever, Flux and Mire crates, milestone rewards).'),
    'sector_control': ('Sector Control at the beacon in the middle of X-1: the three companies (bot pilots) fight for 4 control points and tickets '
                       '(SC-1 level 8-13, SC-2 14+); the last company with tickets wins the EP & Honor bonus.'),
    'spaceball': ('Spaceball on 4-4: the companies (and bot pilots) shoot the ball to their own portal to X-5; a goal drops prize boxes there, the '
                  "day's winner company gets bonuses the next day."),
    'capture_the_beacon': ("Capture the Beacon on the X-2 maps: steal your company's beacon from an enemy X-2 and deliver it to your own X-2; enemy bot pilots "
                           "raid yours; the hour's winner company gets +5% EP and Honor."),
    'levelup_sale': 'Level Up Booster Packs in the shop (the real weekly rotation, Thursday to Monday).',
    'subscription_sale': 'The best subscription offer in the shop (the real weekly rotation, Thursday to Monday).',
    'team_deathmatch': ('Team Deathmatch at the X-1 battlemaster: matches of up to 8 against 8 with bot pilots of another company (TDM I level 8-13, '
                        'TDM II 14+), 3 lives, 15 minutes or 100 points; the winning company gets +10% ore price, bonus box and EP for 24 hours.'),
    'birthday': 'Birthday Gate (X-1).',
    'empyrian': 'Empyrian boxes; keys come from Galaxy Gate rewards.',
    'prosperous': 'Prosperous boxes; keys come from Galaxy Gate rewards.',
    'spring': 'Spring eggs and boxes.',
    'chaos_omen': 'Chaos Omen map event (before Protegit Pandemonium).',
    'gg_double_reward': 'Galaxy Gate EP, honor, Xenomit, log disk, voucher and Assembly resource rewards and lucky reward '
                        'chances are doubled (not for Dispatch).',
    'lf4_day': 'Chance of an LF-4 or 10,000 UCB-100 from the Delta, Epsilon, Lambda and Kuiper gates.',
    'lf4_enhanced': "Chance of an LF-4-HP from Delta, LF-4-PD from Kappa and LF-4-MD from Zeta.",
    'gg_weekend_1': ('Chance of a design or laser package from the Delta, Epsilon, Kuiper and Lambda gates; chance of an '
                     'event design from the Zeta and Kappa gates.'),
    'gg_weekend_3': ('Chance of a design or laser package from the Delta, Epsilon, Kuiper and Lambda gates; chance of an '
                     'event design from the Zeta and Kappa gates.'),
    'gg_weekend_4': ('Chance of a design or laser package from the Delta, Epsilon, Kuiper and Lambda gates; chance of an '
                     'event design from the Zeta and Kappa gates.'),
    'nova_weekend': 'The Delta, Epsilon, Lambda and Kuiper gates give N.E.U.',
    'obsidian_booty': "Obsidian Booty Boxes appear on the maps.",
    'rb_booty': "Red and Blue Booty Boxes appear on the maps.",
    'apocalypse_booty': "Apocalypse Booty Boxes appear on the maps.",
    'fever': 'A boost for the listed ships; only while Gauntlet of Plutus, Mimesis Mutiny or Protegit runs, and during the Black Light Fever weeks.',
    'fever_black_light': 'Black Light Fever weeks: Fever only on the BL maps.',
    'astral_ascension': 'Battle Pass (2022 run) and key exchange.',
    'spacecup': 'Battle Pass (2022 run; no Spaceball or PvP) and key exchange.',
}
DAYS = {'tr': ('Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'), 'en': ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'),
          'de': ('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'), 'es': ('lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'),
          'fr': ('lun', 'mar', 'mer', 'jeu', 'ven', 'sam', 'dim'), 'pl': ('pon', 'wt', 'śr', 'czw', 'pt', 'sob', 'niedz'),
          'pt': ('seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'), 'ru': ('Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс')}
MONTHS = {'tr': ('Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara'),
         'en': ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'),
         'de': ('Jan.', 'Feb.', 'März', 'Apr.', 'Mai', 'Juni', 'Juli', 'Aug.', 'Sept.', 'Okt.', 'Nov.', 'Dez.'),
         'es': ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sept', 'oct', 'nov', 'dic'),
         'fr': ('janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'),
         'pl': ('sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'),
         'pt': ('jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'),
         'ru': ('янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек')}

os.makedirs(PTH.LOGS, exist_ok=True)
_log_lock = threading.Lock()


def log(text):
    with _log_lock:
        try:
            with open(os.path.join(PTH.LOGS, 'panel.log'), 'a', encoding='utf8') as fh:
                fh.write(time.strftime('%Y-%m-%d %H:%M:%S ') + text + '\n')
        except OSError:
            pass


CFG = PanelConfig(PTH.PANEL)
D.bind(lambda: CFG.get('lang'))
MANAGER = PR.Manager(PTH.LOGS, log)
SAV = Saves(CFG, python=PR.python_exe())
FRD = Friend(CFG, SAV, MANAGER, log, VERSION)                        # Play with Friends: Host and Join (friends.py)
MULTI = MultiClient(CFG, SAV, MANAGER, lambda: FRD.key, PTH.LOGS, log)  # multi-client: extra clients with the other saves (multi_client.py)
SAV.in_use = lambda slot: (MANAGER.running() and MANAGER.slot == slot) or FRD.in_use(slot) or MULTI.in_use(slot)
ADAPTER = Adapter(ROOT, PR.python_exe(), log, PR.NO_WINDOW)    # protocol adaptation to a new client (protocol_builds.py)
UPD = Updater(ROOT, PTH.SAVE, log)                          # update from GitHub (updater.py)
ENG = RUN.engine()                                                # macOS: the Wine + DXMT the panel installs (wine_engine.py)
ENG.log = log
PATCHER = PATCH.Patcher(log)                                           # BepInEx, which loads the client's fixes (client_patch.py)
TOKEN = secrets.token_hex(16)
STATE = {'play': {'running': False, 'steps': [], 'error': None, 'finished': None, 'server_only': False},
         'heartbeat': time.monotonic(), 'window_closed': False, 'window_watched': False, 'last_backup': 0.0, 'closing': False,
         'updated': bool({'--updated', '--guncellendi'} & set(sys.argv)), 'srv': None, 'opening': time.time()}


def rp_source():
    """Source of Discord Rich Presence (discord_rp.py) -> (live status or None, the panel's state)."""
    live = read_json(os.path.join(PTH.LOGS, 'live_status.json'), None) if MANAGER.running() else None
    if live and time.time() - live.get('time', 0) > 15:
        live = None
    if MANAGER.client_alive():
        return live, 'in_game' if live and live.get('connected') else 'friend' if FRD.m['state'] == 'in_game' else 'entry'
    return None, 'starting' if STATE['play']['running'] else 'panel'


RP = DRP.Presence(CFG, rp_source, _, log)


class Error(Exception):
    """Error shown to the user."""


# ------------------------------------------------------------------ helpers
def read_json(path, default):
    try:
        with open(path, encoding='utf8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf8', newline='\n') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def world_id(slot, friend=False):
    """The server's world: on a friend server the one the Host chose (panel setting friend_world), otherwise the save's default world."""
    choice = CFG.get('friend_world') if friend else None
    if choice and WLD.var(choice):
        return choice
    return SAV.meta(slot).get('world') if slot else None


PLUGIN_TEXTS = os.path.join(PANEL_DIR, 'plugin', 'plugin_texts.json')


def write_plugin_texts(client):
    """PLAY: the plugin's own texts in the panel's other languages (server/panel/plugin/plugin_texts.json {English: {lang: text}}) ->
    <client>/BepInEx/openorbit/plugin_texts.json, copied only when it changed (user request 2026-12-06: everything added to the game in
    every language)."""
    if not client or not os.path.isdir(os.path.join(client, 'BepInEx')) or not os.path.isfile(PLUGIN_TEXTS):
        return False
    dst = os.path.join(client, 'BepInEx', 'openorbit', 'plugin_texts.json')
    with open(PLUGIN_TEXTS, 'rb') as fh:
        data = fh.read()
    try:
        with open(dst, 'rb') as fh:
            if fh.read() == data:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst + '.tmp', 'wb') as fh:
        fh.write(data)
    os.replace(dst + '.tmp', dst)
    return True


def default_world():
    """The world a save without one gets (build.json default_world; 2026-12-06 "ставь мир dark age как стандартный": Dark Age); None when it
    is unset, the standard world or gone."""
    w = BUILD.get('default_world')
    return w if w and w != WLD.STANDARD and WLD.var(w) else None


def give_default_world(sid):
    """A new or imported save without a world plays the default world."""
    dw = default_world()
    if dw and sid and not SAV.meta(sid).get('world'):
        SAV.set_meta(sid, world=dw)


def apply_default_world():
    """Once per default world (panel.json default_world_done): every save without a world of its own gets it, so the saves made before
    play it too. A save that picks the standard world on the Play page afterwards keeps that choice."""
    dw = default_world()
    if not dw or CFG.get('default_world_done') == dw:
        return
    given = [s for s in SAV.slots() if not SAV.meta(s).get('world')]
    for s in given:
        SAV.set_meta(s, world=dw)
    CFG.update({'default_world_done': dw})
    log('default world %s given to: %s' % (dw, ', '.join(given) or 'no save'))


def world_file(slot, friend=False):
    """The server's world file (World Editor; OO_WORLD) or None (standard world, deleted world)."""
    return WLD.file_path(world_id(slot, friend))


def bot_file(slot, friend=False):
    """The server's bot pack (Bots page; OO_BOT): the pack assigned to the save's world or None."""
    return BT.file_path(BT.world_pack(world_id(slot, friend) or WLD.STANDARD))


def world_info(wid):
    """The Play page's world chip: {id, name, cover, changes}; a deleted world counts as standard."""
    try:
        w = WLD.summary(wid if wid and WLD.var(wid) else WLD.STANDARD)
    except WLD.WorldError:
        w = WLD.summary(WLD.STANDARD)
    return {'id': w['id'], 'name': w['name'], 'cover': w['cover'], 'changes': 0 if w['standard'] else w['changes'], 'standard': w['standard']}


def world_users():
    """World -> the saves that make it their default [{id, ad, pilot}]."""
    out = {}
    for k in SAV.list():
        w = k.get('world') if k.get('world') and WLD.var(k.get('world')) else WLD.STANDARD
        out.setdefault(w, []).append({'id': k['id'], 'name': k.get('name'), 'pilot': k.get('pilot')})
    return out


def settings_file(slot=None):
    """The game settings file: the save's own settings (the active save; the old shared file if there is no save)."""
    slot = slot or SAV.active()
    return SAV.settings(slot) if slot else PTH.SETTINGS


def game_settings():
    return SET.read(settings_file())


def wait_multiplier(slot, source):
    """The save's 'Crafting and waiting times' multiplier for a source (assembly, upgrade ...): parent x sub-setting, as the game server's
    settings.multiplier('cooldown', source) computes it; the client's windows show the times with it (user request 2026-11-27: the Assembly
    showed 8:00 and 58:00:00 while the server, at 0, finished in a second)."""
    v = SET.read(settings_file(slot))

    def f(k):
        try:
            return float(v.get(k, SET.DEFAULTS.get(k, 1.0)))
        except (TypeError, ValueError):
            return 1.0
    sub = SET.SUB.get(('cooldown', source))
    return f('cooldown') * (f(sub) if sub else 1.0)


def client_folder():
    return IST.resolve(CFG.get('client_folder'))


# ------------------------------------------------------------------ in-game menus (Shop)
# While the game is open the panel changes the game through the game server's local channel (server/panel_channel.py; the key is in the log
# folder). The visuals are the dump of the client's BepInEx plugin (plugin/Images.cs: <client>/BepInEx/openorbit/images), under
# /game_images/.
def is_pack_running(pid):
    """Is the bot pack in the running game now."""
    return bool(MANAGER.running() and getattr(MANAGER, 'bot', None) and BT.file_path(pid)
                and MANAGER.bot[0] == os.path.normcase(BT.file_path(pid)))


# formation bonuses the client has no attribute name for (save_editor.ATTRIBUTE_NAME has the others): the panel's own label
FORMATION_LABEL = {'absorb': 'Shield absorption', 'launcher_cooldown': 'Rocket launcher cooldown', 'rocket_cooldown': 'Rocket cooldown',
                   'mine_lance': 'Mine damage', 'npc_laser': 'Laser damage to aliens', 'pvp_laser': 'Laser damage to players',
                   'shield_decay_sec': 'Shield loss per second', 'shield_refill_max': 'Shield regeneration limit',
                   'shield_refill_sec': 'Shield regeneration per second'}


def formation_texts(slot):
    """Formations whose bonuses the save's world changed (user report 2026-11-14: the Drill's text and lines showed the game's values):
    -> {lootId: ([[attribute, fraction]], description)}. The description keeps the client's first sentence ("Adds the Drill formation to
    the drone control module.") and lists the world's bonuses, with the client's attribute names (metinler_<lang>.json) or the panel's
    label. The plugin (AmmoNames: item_texts.json) shows the same text in the game, the panel's tooltip in the Shop and Hangar."""
    import save_editor as SE
    did = world_id(slot, False) if slot else None
    if not did or did == WLD.STANDARD or not WLD.var(did):      # the standard world plays with the game's values
        return {}
    cur, std = WLD.world_data(did, 'items.json')['formations'], WLD.raw('items.json')['formations']
    texts = read_json(game_image('metinler_%s.json' % (CFG.get('lang') or 'en')) or '', None) or read_json(game_image('metinler_en.json') or '', None) or {}
    out = {}
    for loot, f in cur.items():
        if f == std.get(loot):
            continue
        m, lines = [], []
        for k, v in f.items():
            if k == 'id' or not v:
                continue
            attr = SE.ATTRIBUTE_NAME.get(k)
            m.append([attr or 'oo_' + k, v])
            label = (texts.get('n') or {}).get(attr) if attr else None
            lines.append('%s: %+g%%' % (label or _(FORMATION_LABEL.get(k, k.replace('_', ' '))), round(v * 100, 2)))
        t = (texts.get('e') or {}).get(loot) or []
        first = re.split(r'<br\s*/?>', (t[3] if len(t) > 3 and t[3] else t[2] if len(t) > 2 and t[2] else '') or '')[0].strip()
        out[loot] = (m, (first + '<br /><br />' if first else '') + '<br />'.join(lines))
    return out


DESIGN_LABEL = {'hit': 'Hit chance', 'cooldown': 'Ship ability cooldown', 'drone_laser': 'Drone laser damage', 'mine_cooldown': 'Mine cooldown'}


def design_texts(slot):
    """Designs whose bonus the save's world changed (World Editor, Designs section) -> {lootId: ([[attribute, fraction]], description)}: the
    client's first sentence and the world's bonuses (a drone design: per drone and when every drone carries it; a P.E.T. design: while the
    P.E.T. is in space). The plugin shows it in the game (item_texts.json), the panel in its tooltip."""
    import save_editor as SE
    did = world_id(slot, False) if slot else None
    changes = WLD.design_changes(did)
    if not changes:
        return {}
    texts = read_json(game_image('metinler_%s.json' % (CFG.get('lang') or 'en')) or '', None) or read_json(game_image('metinler_en.json') or '', None) or {}

    def lines(b):
        out = []
        for k, v in b.items():
            attr = SE.ATTRIBUTE_NAME.get(k)
            label = (texts.get('n') or {}).get(attr) if attr else None
            out.append('%s: %+g%%' % (label or _(DESIGN_LABEL.get(k) or FORMATION_LABEL.get(k) or k.replace('_', ' ').capitalize()), round(v * 100, 2)))
        return out
    out = {}
    for loot, c in changes.items():
        if c['kind'] == 'drone':
            m = [[SE.ATTRIBUTE_NAME.get(k) or 'oo_' + k, v] for k, v in c['set_bonus'].items()]
            body = []
            if c['per_drone']:
                body += [_('For each drone with this design:')] + lines(c['per_drone'])
            if c['set_bonus']:
                body += ([''] if body else []) + [_('If all of the drones are equipped with it:')] + lines(c['set_bonus'])
        else:
            m = [[SE.ATTRIBUTE_NAME.get(k) or 'oo_' + k, v] for k, v in c['bonus'].items()]
            body = ([_('While the P.E.T. is in space:')] if c['kind'] == 'pet' and c['bonus'] else []) + lines(c['bonus'])
        t = (texts.get('e') or {}).get(loot) or []
        first = re.split(r'<br\s*/?>', (t[3] if len(t) > 3 and t[3] else t[2] if len(t) > 2 and t[2] else '') or '')[0].strip()
        if '%' in first:                       # the game's own numbers (Havoc "by 10%") would contradict the world's lines
            first = ''
        text = '<br />'.join(body) or _('No bonus.')
        out[loot] = (m, (first + '<br /><br />' if first else '') + text)
    return out


GG_TOKEN = 'resource_collectable_ggeu'       # galaxy_gates.AUTO_TOKEN


def token_text():
    """The GG auto-complete token's description in the game (user request 2026-11-22): the client's own GGEU text and what the token does now
    -> (lootId, text or None)."""
    texts = read_json(game_image('metinler_%s.json' % (CFG.get('lang') or 'en')) or '', None) or read_json(game_image('metinler_en.json') or '', None) or {}
    t = (texts.get('e') or {}).get(GG_TOKEN) or []
    own = (t[3] if len(t) > 3 and t[3] else t[2] if len(t) > 2 and t[2] else '') or ''
    extra = _('GG token: in the panel (In-game > Galaxy Gates) it completes a gate you have already completed yourself, with all its rewards. '
              '1 token per gate.')
    return GG_TOKEN, (own + '<br /><br />' if own else '') + extra


def tech_texts(slot):
    """Tech items with their own name in the world's items.json (technology.items.<loot>.name: Ghost Attack on NPC Nuke, user request
    2026-11-22) -> {lootId: (name, description built from its values)}."""
    did = world_id(slot, False) if slot else None
    items = (WLD.world_data(did, 'items.json') if did and did != WLD.STANDARD and WLD.var(did) else WLD.raw('items.json'))['technology']['items']
    out = {}
    for loot, t in items.items():
        if not isinstance(t, dict) or not t.get('name'):
            continue
        cd = int(t.get('cooldown_sec') or 0)
        text = _('For %s s it deals %s damage per second to the hull of every alien within %s around your ship.',
                 int(t.get('duration_sec') or 0), '{:,}'.format(int(t.get('damage') or 0)).replace(',', ' '), int(t.get('radius') or 0))
        text += '<br />' + _('Cooldown: %s.', _('%s min', cd // 60) if cd and cd % 60 == 0 else _('%s s', cd))
        if t.get('euro_price'):
            text += '<br />' + _('Sold in the shop for %s euro of the bonus-box jackpot.', t['euro_price'])
        out[loot] = (t['name'], text)
    return out


# Shield generators the 1.1.119 client has data for but no name, text or picture (user request 2026-12-05, UGS-HP01: "нету иконки и нету
# всего описания"): {lootId: name}. The description follows the save world's values (items.json shield_generators: shield, absorb,
# hp_bonus; World Editor > Weapons), the picture is the panel's own (ui/images/items, worlds.write_item_icons).
OWN_GENERATORS = {'equipment_generator_shield_ugs-hp01': 'UGS-HP01'}
GENERATOR_KIND_FROM = 'equipment_generator_shield_sg3n-b02'      # the client's own "Shield generator" line, in its language


def _dots(n):
    return '{:,}'.format(int(n)).replace(',', '.')


def generator_texts(slot):
    """-> {lootId: (name, description, kind)} of OWN_GENERATORS with the world's values in the panel's language: the plugin shows the name
    and description in the game (item_texts.json), the panel in its lists and tooltips; kind is the client's own type line of a shield
    generator ('' if the dump has none)."""
    did = world_id(slot, False) if slot else None
    gens = (WLD.world_data(did, 'items.json') if did and did != WLD.STANDARD and WLD.var(did) else WLD.raw('items.json'))['shield_generators']
    texts = read_json(game_image('metinler_%s.json' % (CFG.get('lang') or 'en')) or '', None) or read_json(game_image('metinler_en.json') or '', None) or {}
    t = (texts.get('e') or {}).get(GENERATOR_KIND_FROM) or []
    kind = t[1] if len(t) > 1 and t[1] else ''
    out = {}
    for loot, name in OWN_GENERATORS.items():
        g = gens.get(loot)
        if not g:
            continue
        text = _('Provides %s shield points and absorbs %s%% of the damage.', _dots(g.get('shield', 0)), '%g' % round(g.get('absorb', 0) * 100, 2))
        if g.get('hp_bonus'):
            text += ' ' + _('Each fitted generator, on the ship or a drone, adds %s%% to the ship\'s maximum hit points.', '%g' % round(g['hp_bonus'] * 100, 2))
        if g.get('hp_bonus_level'):          # its upgrade levels (user request 2026-12-05: +1.0% shield and +0.1% hit points per level)
            text += ' ' + _('Each upgrade level of the generator adds %s%% more.', '%g' % round(g['hp_bonus_level'] * 100, 2))
        out[loot] = (name, text, kind)
    return out


# Items the 1.1.119 client knows but has no name or description for (user report 2026-11-27 "нету картинки и описаний": the shop showed a
# blank title and text; the Extra Gold Pass also lacks a picture, MissingIcons.cs gives it the Gold Pass's): {lootId: (name, description)}
MISSING_ITEM_TEXTS = {
    'resource_ext-gold-pass': ('Extra Gold Pass', 'Opens the Extra Gold reward track of the running Season Pass season once it has the Gold Pass. '
                                                  'More passes wait in storage for the next seasons.'),
    'resource_monthly-deluxe': ('Monthly Deluxe', 'Daily Deluxe login rewards for 28 days from the day it is bought. One bought while another '
                                                  'runs starts the day that one ends.'),
}


def missing_item_texts():
    """The names and descriptions of MISSING_ITEM_TEXTS in the panel's language, for those the client's own name dump still lacks."""
    names = read_json(game_image('adlar_%s.json' % (CFG.get('lang') or 'en')) or '', None) or {}
    return {loot: (_(name), _(text)) for loot, (name, text) in MISSING_ITEM_TEXTS.items() if not names.get(loot)}


# the item descriptions with the world's slots (user request 2026-11-28; worlds.item_descriptions): labels of the description line
DESC_SHIP_SLOTS = (('lasers', 'Lasers'), ('generators', 'Generators'), ('extras', 'Extra slots'), ('ship_upgrades', 'Ship modules'),
                   ('cannons', 'Cannons'), ('cannon_shields', 'Refractors'), ('drives', 'Drives'), ('lenses', 'Lenses'))
DESC_DRONE_SLOTS = (('default', 'Item slots'), ('design', 'Design slots'), ('visual', 'Look slots'))
DESC_PET_SLOTS = (('lasers', 'Lasers'), ('generators', 'Generators'), ('gears', 'Gears'), ('protocols', 'Protocols'), ('heat', 'HEAT'))
DESC_STATS = ('lasers', 'generators', 'extras', 'ship_upgrades', 'hp', 'speed', 'cargo')      # the shop's ship panel (plugin ItemDescriptions)
ITEM_DESC_FILE = os.path.join('BepInEx', 'openorbit', 'item_descriptions.json')


def item_description_lines(d):
    """{lootId: the description line with the world's slots} for the ships, drones and the P.E.T. the world changed (the panel's language;
    the plugin adds it below the item's description in the game)."""
    def line(head, labels, values):
        return _(head, ' · '.join('%s %s' % (_(label), '{:,}'.format(values[k]).replace(',', '.')) for k, label in labels if k in values))
    out = {}
    for loot in d['changed']:
        if loot in d['ships']:
            out[loot] = line('Slots in this world: %s', DESC_SHIP_SLOTS, d['ships'][loot])
        elif loot in d['drones']:
            out[loot] = line('Drone slots in this world: %s', DESC_DRONE_SLOTS, d['drones'][loot])
        elif loot == 'pet_pet10':
            out[loot] = line('Most P.E.T. slots in this world: %s', DESC_PET_SLOTS, d['pet'])
    return out


def write_item_descriptions(folder, slot, friend=False):
    """PLAY: BepInEx/openorbit/item_descriptions.json {'stats': {ship lootId: {lasers, generators, extras, ship_upgrades, hp, speed, cargo}}
    (every ship: the shop's ship panel shows the client's own numbers otherwise), 'lines': {lootId: description line}} for the plugin."""
    if not folder or not os.path.isdir(os.path.join(folder, 'BepInEx')):
        return 0
    d = WLD.item_descriptions(world_id(slot, friend))
    m = {'stats': {loot: {k: v[k] for k in DESC_STATS if k in v} for loot, v in d['ships'].items()}, 'lines': item_description_lines(d)}
    p = os.path.join(folder, ITEM_DESC_FILE)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'w', encoding='utf8') as fh:
        json.dump(m, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(p + '.tmp', p)
    return len(m['lines'])


def write_item_texts(folder, slot):
    """PLAY: the changed formations' texts for the plugin (BepInEx/openorbit/item_texts.json {lootId: description})."""
    if not folder or not os.path.isdir(os.path.join(folder, 'BepInEx')):
        return 0
    m = {loot: text for loot, (_m, text) in formation_texts(slot).items()}
    for loot, (name, text) in missing_item_texts().items():     # items the client has no name / description for
        m['name:' + loot], m[loot] = name, text
    m.update({loot: text for loot, (_m, text) in design_texts(slot).items()})      # designs with the world's bonus
    loot, text = token_text()
    if text:
        m[loot] = text                                  # GGEU: also the Galaxy Gate auto-complete token
    for loot, (name, text) in tech_texts(slot).items():        # a tech item the world renamed (NPC Nuke -> Ghost Attack)
        m['name:' + loot], m[loot] = name, text
    for loot, (name, text, kind) in generator_texts(slot).items():      # UGS-HP01: name and description with the world's values
        m['name:' + loot], m[loot] = name, text
        if kind:
            m['short:' + loot] = kind       # the shop's line under the name, the client's own "Shield generator" (AmmoNames _short)
    # the Upgrade tab's hit points line (plugin UpgradeHpBuff.cs, buff type HITPOINTS): its tooltip, a client text it has none of
    m['key:crafting_hitpoints_buff_tooltip'] = _('Ship hit points bonus')
    p = os.path.join(folder, 'BepInEx', 'openorbit', 'item_texts.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'w', encoding='utf8') as fh:
        json.dump(m, fh, ensure_ascii=False, indent=1)
    os.replace(p + '.tmp', p)
    return len(m)


def item_info_world():
    """The item tooltip's values with the active save world's ammo damage (user report 2026-11-14: the shop showed RB-214 x4 while the
    world gives x9): laser ammo multiplier and rocket / rocket launcher damage from worlds.ammo_names; 'ammo': [standard, world] for the
    texts (the panel replaces the standard number in the description, like the plugin's AmmoNames in the game)."""
    info = SAV.item_info()
    try:
        slot = SAV.active()
        names = WLD.ammo_names(world_id(slot, False)) if slot else {}
    except Exception as e:
        log('item tooltip: the world ammo values could not be read: %r' % e)
        return info
    out = dict(info)
    try:
        forms = formation_texts(slot)
    except Exception as e:
        log('item tooltip: the world formation values could not be read: %r' % e)
        forms = {}
    try:
        forms.update(design_texts(slot))
    except Exception as e:
        log('item tooltip: the world design bonuses could not be read: %r' % e)
    for loot, (m, text) in forms.items():
        row = dict(out.get(loot) or {})
        row['m'], row['desc'] = m, text
        out[loot] = row
    try:
        techs = tech_texts(slot)
    except Exception as e:
        log('item tooltip: the world tech texts could not be read: %r' % e)
        techs = {}
    for loot, (name, text) in techs.items():          # renamed tech items: the panel's tooltip shows the world's text
        row = dict(out.get(loot) or {})
        row['desc'], row['title'] = text, name
        out[loot] = row
    try:
        gens = generator_texts(slot)
    except Exception as e:
        log('item tooltip: the generator texts could not be built: %r' % e)
        gens = {}
    for loot, (name, text, kind) in gens.items():     # UGS-HP01 (the client has no text for it): name, type line, description
        row = dict(out.get(loot) or {})
        row['desc'], row['title'] = text, name
        if kind:
            row['kind'] = kind
        out[loot] = row
    try:
        loot, text = token_text()                         # GGEU: also the Galaxy Gate auto-complete token
        out[loot] = dict(out.get(loot) or {}, desc=text)
    except Exception as e:
        log('item tooltip: the GG token text could not be built: %r' % e)
    for loot, a in names.items():
        row = dict(out.get(loot) or {})
        key, fmt = ('laser_multiplier', 'x') if loot.startswith('ammunition_laser_') else ('damage', 'n')
        val = float(a['value'])
        stats = [s for s in (row.get('stats') or []) if s[0] != key]
        row['stats'] = [[key, val, fmt]] + stats
        out[loot] = row
    # every other changed value (worlds.item_changes): the tooltip's value lines and 'subs' [[standard, world]] for its texts
    try:
        changes = WLD.item_changes(world_id(slot, False)) if slot else {}
    except Exception as e:
        log('item tooltip: the world item values could not be read: %r' % e)
        changes = {}
    for loot, c in changes.items():
        row = dict(out.get(loot) or {})
        stats = [list(s) for s in (row.get('stats') or [])]
        for key, v in c['stats'].items():
            tag = ITEM_STAT_TAG.get(key, key)
            for s in stats:
                if s[0] == tag and not isinstance(v, (list, dict)):
                    s[1] = v
        row['stats'] = stats
        row['subs'] = c['subs']
        out[loot] = row
    # the world's slots, HP, speed and cargo of every ship, the drones' and the P.E.T.'s slots (user request 2026-11-28: the tooltip showed the
    # client's standard counts), and the drone descriptions' slot count ("с 2 отсеками" -> "с 4 отсеками")
    try:
        d = WLD.item_descriptions(world_id(slot, False)) if slot else None
        subs = WLD.drone_slot_subs(world_id(slot, False)) if slot else {}
    except Exception as e:
        log('item tooltip: the world slots could not be read: %r' % e)
        d, subs = None, {}
    if d:
        for loot, v in d['ships'].items():
            row = dict(out.get(loot) or {})
            row['slot_info'] = {k: n for k, n in v.items() if k not in ('hp', 'speed', 'cargo') and n}
            stats = [list(s) for s in (row.get('stats') or [])]
            for s in stats:
                if s[0] in ('hp', 'speed', 'cargo') and s[0] in v:
                    s[1] = v[s[0]]
            row['stats'] = stats
            out[loot] = row
        for loot, v in d['drones'].items():
            row = dict(out.get(loot) or {})
            row['slot_info'] = {k: n for k, n in v.items() if n and (k == 'default' or n > 1)}
            if subs.get(loot):
                row['subs'] = list(row.get('subs') or []) + subs[loot]
            out[loot] = row
        out['pet_pet10'] = dict(out.get('pet_pet10') or {}, slot_info={k: n for k, n in d['pet'].items() if n})
    return out


# items.json key -> the tooltip's value line (save_editor.info stats)
ITEM_STAT_TAG = {'multiplier': 'laser_multiplier', 'cooldown_sec': 'cooldown', 'full_repair_sec': 'full_repair'}


def ensure_game_server(wait_sec=60):
    """The panel's Shop, Hangar, Skylab and Auction without entering the game (user request 2026-11-14): if the game server is not running it is
    started on its own (PLAY without the client: start_launch(server_only)) and its channel awaited; without a client the server answers
    from its offline session (game.offline_session). -> the channel's {port, key}."""
    path = os.path.join(PTH.LOGS, 'panel_channel.json')
    k = read_json(path, None)
    if k and MANAGER.running():
        return k
    started, ours = time.time(), not STATE['play']['running']
    if ours:
        start_launch(server_only=True)
    while time.time() - started < wait_sec:
        time.sleep(0.5)
        o = STATE['play']
        if ours and o.get('error') and not o['running']:
            raise Error(o['error'])
        k = read_json(path, None)
        # the channel file of the server just started (an old one from the previous run is not taken while ours starts)
        if k and MANAGER.running() and (not ours or os.path.getmtime(path) >= started - 1):
            return k
    raise Error(_('The game server did not start in time.'))


def game_channel(route, body=None):
    k = ensure_game_server()
    req = Request('http://127.0.0.1:%d%s' % (k['port'], route), data=None if body is None else json.dumps(body).encode('utf8'),
                  headers={'X-Anahtar': k['key'], 'Content-Type': 'application/json'})
    try:
        with urlopen(req, timeout=10) as r:
            return json.load(r)
    except HTTPError as e:
        if e.code == 409:
            raise Error(_('The game server is not ready yet: try again in a moment.'))
        raise Error(_('The game server refused the request (%s).', e.code))
    except OSError:
        raise Error(_('Could not connect to the game server.'))


def game_image(name):
    """The atlas page, index or name file dumped by the plugin -> path (None if absent)."""
    if not re.fullmatch(r'[\w.-]+\.(png|json)', name) or not client_folder():
        return None
    p = os.path.join(client_folder(), 'BepInEx', 'openorbit', 'images', name)      # folder dumped by the plugin
    return p if os.path.isfile(p) else None


def _downloaded(path):
    """Download finished: if the client in use is invalid or being updated, the new folder is used (if it is found automatically the
    setting stays empty); on update the old folder is deleted."""
    old = STATE.pop('old_client', None)
    if old or not IST.check(client_folder())['valid']:
        auto = IST.resolve(None)
        same = auto and os.path.normcase(os.path.normpath(auto)) == os.path.normcase(os.path.normpath(path))
        CFG.update({'client_folder': None if same else path})
    if old:
        delete_old_client(old, path)
    PATCHER.start(path)                                   # BepInEx for the client's fixes (client_patch.py)


def delete_old_client(old, new_):
    """Client update: delete the old version's folder. Only a DarkOrbit_Version… folder extracted from an archive: the official install is
    updated by its own launcher, and is not touched."""
    if (os.path.normcase(os.path.normpath(old)) == os.path.normcase(os.path.normpath(new_))
            or not re.match(r'DarkOrbit_Version\d', os.path.basename(os.path.normpath(old))) or not IST.check(old)['valid']):
        log('old client not deleted: %s' % old)
        return
    try:
        shutil.rmtree(old)
        log('old client deleted: %s' % old)
    except OSError as e:
        log('old client could not be deleted: %s: %r' % (old, e))


DL = Downloader(ROOT, IST.check, log, on_done=_downloaded)       # downloading the game client (client_download.py)
LLM = LLMS.LlmSetup(log)                                       # the bots' language model (llm_setup.py)


def _dl_pct(st):
    return int(100 * st['claimed'] / st['total']) if st['total'] else 0


_dialog_lock = threading.Lock()
_settings_lock = threading.RLock()            # settings.json / templates read-modify-write sequences (ThreadingHTTPServer)
_launch_lock = threading.Lock()               # start_launch's check and claim of STATE['play']


def dialog(kind, **kw):
    """Local file/folder dialog (tkinter; opens in front of the panel) -> the chosen path or ''. AppleScript on macOS, zenity on Linux if
    tkinter is missing."""
    with _dialog_lock:
        if sys.platform == 'darwin':
            q = lambda s: '"%s"' % str(s).replace('\\', '\\\\').replace('"', '\\"')
            ask = '%s with prompt %s' % ({'folder': 'choose folder', 'ac': 'choose file', 'save': 'choose file name'}[kind],
                                         q(kw.get('title', '')))
            if kind == 'save' and kw.get('initialfile'):
                ask += ' default name ' + q(kw['initialfile'])
            if kw.get('initialdir') and os.path.isdir(kw['initialdir']):
                ask += ' default location POSIX file ' + q(kw['initialdir'])
            return subprocess.run(['osascript', '-e', 'POSIX path of (%s)' % ask], capture_output=True, text=True).stdout.strip()
        try:
            import tkinter as tk
            from tkinter import filedialog
        except ImportError:
            if os.name == 'nt' or not shutil.which('zenity'):
                raise Error(_('The file dialog needs tkinter (Debian/Ubuntu: sudo apt install python3-tk).'))
            a = ['zenity', '--file-selection', '--title=%s' % kw.get('title', '')]
            a += {'folder': ['--directory'], 'ac': [], 'save': ['--save']}[kind]
            if kw.get('initialfile') or kw.get('initialdir'):
                a.append('--filename=%s' % os.path.join(kw.get('initialdir') or '', kw.get('initialfile') or ''))
            return subprocess.run(a, capture_output=True, text=True).stdout.strip()
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        try:
            fn = {'folder': filedialog.askdirectory, 'ac': filedialog.askopenfilename, 'save': filedialog.asksaveasfilename}[kind]
            return fn(parent=root, **kw) or ''
        finally:
            root.destroy()


def open_folder(path):
    if not os.path.exists(path):
        raise Error(_("Folder doesn't exist: %s", path))
    if os.name == 'nt':
        os.startfile(path)
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', path])


# ------------------------------------------------------------------ events
def _period_text(a, b, lang):
    (ma, da), (mb, db) = (a.month, a.day), (b.month, b.day)
    months = MONTHS[lang]
    if lang == 'en':
        return '%s %d – %s %d' % (months[ma - 1], da, months[mb - 1], db)
    return '%d%s %s – %d%s %s' % (da, '.' * (lang == 'de'), months[ma - 1], db, '.' * (lang == 'de'), months[mb - 1])


def running_pass(vals, sel, now):
    """The active save's running Battle Pass (event key, end, profile record) or None: same rule as battle_pass.BattlePass.kept (closed in
    the panel stops; one started outside its calendar period runs only while the event is on by hand or its period comes)."""
    import event_calendar as CAL
    slot = SAV.active()
    bp = (read_json(SAV.profile(slot), {}) if slot else {}).get('battle_pass') or {}
    ev = bp.get('period', '').rsplit('-', 1)[0]
    end = (bp.get('start') or 0) + vals.get('battle_pass_duration', SET.DEFAULTS['battle_pass_duration']) * 86400
    if ev not in CAL.EVENTS or end <= now or sel.get(ev) == 'off':
        return None
    if sel.get(ev) != 'on' and CAL.period(ev, bp['start']) is None and CAL.period(ev, now) is None:
        return None
    return ev, end, bp


def event_list():
    import event_calendar as CAL
    lang = D.current()
    now = time.time()
    t = datetime.datetime.fromtimestamp(now)
    vals = game_settings()
    sel = vals.get('events') or {}
    run = running_pass(vals, sel, now)
    out = []
    for key, e in CAL.EVENTS.items():
        yearly = 'periods' in e
        if yearly:                                      # the periods of the coming year (event_calendar.upcoming; end day included)
            spans = CAL.upcoming(key, now)
            when = ', '.join(_period_text(a, b - datetime.timedelta(days=1), lang) for a, b in spans[:4]) + (
                ' …' if len(spans) > 4 else '') or _('No upcoming dates')
        else:
            days = e.get('days', range(7))
            when = (_('Every day') if len(list(days)) == 7 else ', '.join(DAYS[lang][d] for d in days))
            hrs = e.get('hours')
            if hrs:
                when += ' ' + ', '.join('%02d:00–%02d:00' % (a, b) for a, b in hrs)
            if e.get('nth_of_month'):
                when += ' ' + _('(week %s of the month)', '/'.join(map(str, e['nth_of_month'])))
            if e.get('week_cycle'):
                when += ' ' + _('(every %s weeks)', e['week_cycle'][0])
        per = CAL.period(key, now)
        nxt = None
        if yearly and not per:
            best = next((s for s, f in spans if s > t), None)
            nxt = (best - t).days + 1 if best else None
        st = sel.get(key)
        kept = bool(run) and run[0] == key and st != 'off'   # a running pass keeps its event open (event_calendar._on)
        kinds = e.get('kinds', [])
        features = [f for f, has in (('pass', 'BattlePass' in kinds), ('map', bool(e.get('map') or e.get('map_extra') or 'NpcEvent' in kinds)),
                                     ('gate', 'gate_reward' in e), ('currency', 'currency' in e), ('decor', 'decor' in e)) if has]
        category = ('weekly' if not yearly else 'pass' if 'pass' in features else 'map' if 'map' in features or 'decor' in features
                    else 'special')
        out.append({'key': key, 'name': _(e.get('name', key)), 'type': 'yearly' if yearly else 'weekly', 'time': when,
                    'category': category, 'features': features,
                    'in_calendar': per is not None, 'time_left_sec': int(per[1] - now) if per else None, 'next_day': nxt,
                    'state': st, 'enabled': (st == 'on') if st else per is not None or kept,
                    'pass_left_sec': int(run[1] - now) if kept and st != 'on' else None,
                    'description': _(EVENT_DESCRIPTIONS.get(key, '')),
                    'conflicting': sorted(_(CAL.EVENTS[j].get('name', j)) for j in CAL.CONFLICTS[key])})
    # conflict (event_calendar.resolve, _rank): of those open at the same time, the one opened by hand stays, then the one kept open by the
    # Battle Pass, otherwise the one that started first
    rows = {x['key']: x for x in out}
    on = {k for k, x in rows.items() if x['enabled']}
    keep = CAL.resolve(on, lambda k: (0 if rows[k]['state'] == 'on' else 1 if run and run[0] == k else 2, (CAL.period(k, now) or (0,))[0], k))
    for k in on - keep:
        rows[k]['enabled'] = False
        rows[k]['suppressed_by'] = next(rows[j]['name'] for j in sorted(keep, key=lambda j: rows[j]['name']) if j in CAL.CONFLICTS[k])
    out.sort(key=lambda x: (x['type'] != 'yearly', not x['enabled'], x['name'].lower()))
    return out


def day_limits(key):
    """The [smallest, largest] value of a pass length setting (days) that can be typed."""
    return [SET.BY_KEY[key]['min'], SET.BY_KEY[key]['cap']]


def pass_status(evs):
    """The Events page's pass cards from the active save's profile (season.py, battle_pass.py): the running season and Battle Pass with the
    seconds left; the Battle Pass also names the event with a pass that would start it now, or the next one by calendar."""
    import event_appearances as EG
    now, vals = time.time(), game_settings()
    days = lambda k: vals.get(k, SET.DEFAULTS[k])
    slot = SAV.active()
    season = (read_json(SAV.profile(slot), {}) if slot else {}).get('season') or {}
    s_end = season.get('start', 0) + days('season_duration') * 86400
    out = {'season': {'name': EG.season(season['period'])['name'], 'left_sec': int(s_end - now)} if season.get('period') and s_end > now else None,
           'season_days': days('season_duration'), 'pass_days': days('battle_pass_duration'), 'pass': None,
           # the cards edit the days in place (panel.js passDays; user request 2026-11-24): the settings' bounds
           'season_limits': day_limits('season_duration'), 'pass_limits': day_limits('battle_pass_duration')}
    # Voyagers' and Trinity passes: their length (0 = the calendar month) and the time to their next reset (mode_passes.py)
    import mode_passes as MP
    md = days('mode_pass_duration')
    out.update(mode_days=md, mode_left_sec=int(MP.next_reset(md, now) - now), mode_limits=day_limits('mode_pass_duration'))
    names = {e['key']: e for e in evs}
    run = running_pass(vals, vals.get('events') or {}, now)
    if run and run[0] in names:
        out['pass'] = {'name': names[run[0]]['name'], 'left_sec': int(run[1] - now), 'bought': bool(run[2].get('purchased'))}
    passes = [e for e in evs if e['category'] == 'pass']
    out['pass_open'] = next((e['name'] for e in passes if e['enabled']), None)
    soon = sorted((e for e in passes if e['next_day'] is not None and e['state'] != 'off'), key=lambda e: e['next_day'])
    out['pass_next'] = {'name': soon[0]['name'], 'days': soon[0]['next_day']} if soon else None
    return out


def events_page(evs=None):
    evs = event_list() if evs is None else evs
    return {'events': evs, 'passes': pass_status(evs)}


def seasons_api(switch=None):
    """The Season Pass seasons of the active save (season.catalog); switch: play that season (the running one is paused; profile_tool
    changes the save file after a 'before' backup). While the game uses the save the seasons can be seen (from the game when it runs on
    this save) but not changed (user request 2026-11-03): busy. Missing banners are downloaded in the background (fetch_banners)."""
    slot = SAV.active()
    if not slot:
        raise Error(_('No saves yet: create a new save on the Saves page.'))
    days = str(game_settings().get('season_duration', SET.DEFAULTS['season_duration']))
    busy = SAV.in_use(slot)
    r = None
    if MANAGER.running() and MANAGER.slot == slot:
        try:
            # the panel's length: the game reads the settings file at most once a second, so right after the length is changed in the
            # season window (user request 2026-11-24) the game's own value could still be the old one
            r = game_channel('/season?days=' + days)
        except Error:                                 # not logged in yet: the save file
            pass
    r = r or SAV.run_tool('seasons', SAV.profile(slot), days)
    if switch is not None:
        row = next((s for s in r['seasons'] if s['id'] == switch), None)
        if not row or row['state'] == 'running':
            raise Error(_('Season not found.') if not row else _('This season is already running.'))
        if row['state'] == 'finished':
            raise Error(_('%s is over for this save: its time ran out.', row['name']))
        if busy:
            raise Error(_('Close the game first: the season can only be changed while the game is closed.'))
        SAV.backup(slot, 'before', _('Before changing the season'))
        r = SAV.run_tool('season', SAV.profile(slot), switch, days)
        log('Season Pass: %s %s (%s)' % (r.get('how'), switch, row['name']))
    BANNERS['names'] = {x['id']: x['banner'] for x in r['seasons'] if x.get('banner')}
    out = season_banners()
    for x in r['seasons']:
        x['banner'] = out['banners'].get(x['id'])
    return {'seasons': r['seasons'], 'max_level': r['max_level'], 'busy': busy, 'how': r.get('how'), 'banners_loading': out['loading'],
            'days': int(days), 'days_limits': day_limits('season_duration')}       # the window edits the length (panel.js passDays)


def season_banner(name):
    """A Season Pass banner in the CDN copy (server/cdn: web.py or fetch_banners) -> path (None if absent)."""
    if not re.fullmatch(r'[\w.-]+\.jpg', name):
        return None
    p = os.path.join(SERVER, 'cdn', 'do_img', 'global', 'events', 'seasonPass', name)
    return p if os.path.isfile(p) else None


# The game server downloads a season's banner only when the game's Season Pass window asks for it (web.py cdn_fetch); the season picker
# fetches the missing ones itself from the official CDN, in the background (user request 2026-11-03). A failed one is not retried while the
# panel runs (no internet, not on the CDN).
CDN_OFFICIAL = 'https://darkorbit-22.bpsecure.com/'
BANNERS = {'names': {}, 'missing': set(), 'thread': None, 'lock': threading.Lock()}


def fetch_banners(names):
    def run():
        for n in names:
            p = os.path.join(SERVER, 'cdn', 'do_img', 'global', 'events', 'seasonPass', n + '.jpg')
            try:
                with urlopen(Request(CDN_OFFICIAL + 'do_img/global/events/seasonPass/%s.jpg' % n, headers={'User-Agent': 'Mozilla/5.0'}),
                             timeout=8) as r:
                    data = r.read()
            except Exception as e:
                BANNERS['missing'].add(n)
                log('season banner could not be downloaded: %s (%r)' % (n, e))
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + '.part', 'wb') as fh:
                fh.write(data)
            os.replace(p + '.part', p)
    BANNERS['thread'] = threading.Thread(target=run, daemon=True)
    BANNERS['thread'].start()


def season_banners():
    """Season -> banner address (None until it is in the CDN copy) and whether missing ones are still downloading; starts the download."""
    names = BANNERS['names']
    have = {sid: '/season_banner/%s.jpg' % n for sid, n in names.items() if season_banner(n + '.jpg')}
    todo = [n for sid, n in names.items() if sid not in have and n not in BANNERS['missing']]
    with BANNERS['lock']:                             # two requests at once: one thread (two wrote the same .part, one died on os.replace)
        running = bool(BANNERS['thread'] and BANNERS['thread'].is_alive())
        if todo and not running:
            fetch_banners(todo)
            running = True
    return {'banners': have, 'loading': running}


SESSION_NAMES = {'vortex': 'Vortex session', 'world_boss': 'Boss fight', 'kristallon': 'Apotheosis window',
                'mimesis': 'Mimesis run', 'title_hunt': 'Prestige title hunt', 'alien': 'Event aliens',
                'box': 'Event boxes', 'map': 'Map event'}


def api_calendar(q):
    """Event calendar (event_schedule.py): the calendar and active ranges within [bas, bit), sessions, the current or next period."""
    import event_schedule as CC
    now = time.time()
    try:
        a, b = float(q.get('start')), float(q.get('bit'))
    except (TypeError, ValueError):
        raise Error(_('Invalid date range.'))
    if not 0 < b - a <= 62 * 86400:
        raise Error(_('Invalid date range.'))
    hep = bool(game_settings().get('session_always_open'))
    evs = event_list()
    c = CC.schedule(a, b, hep, {e['key']: e['state'] for e in evs})
    out = []
    for e in evs:
        x = c[e['key']]
        session = [dict(s, name=_(SESSION_NAMES[s['uid'] if s['type'] == 'session' else s['type']])) for s in x['sessions']]
        out.append(dict(e, ranges=x['ranges'], active_ranges=x['enabled'], sessions=session,
                        next=CC.next_(e['key'], now, 400 if e['type'] == 'yearly' else 70)))
    return {'now': now, 'start': a, 'bit': b, 'always_open': hep, 'events': out}


def settings_summary(values):
    """Game settings that differ from the default [{'name', 'value'}] (the Play page's chips; settings.summary in the panel's language)."""
    d = SET.clean(values)
    out = []
    for s in SET.SCHEMA:
        v = d.get(s['key'], s['default'])
        if v == s['default']:
            continue
        if s['type'] == 'multiplier':
            text = 'x%g' % v
        elif s['type'] == 'bool':
            text = _('on') if v else _('off')
        elif s['type'] == 'number':
            text = ('%d %s' % (v, _(s['unit']) if s.get('unit') else '')).strip()
        else:
            text = _(s['options'][v])
        out.append({'name': SET.full_name(s, _), 'value': text})
    return out


def set_events(body):
    with _settings_lock:
        return _set_events(body)


def _set_events(body):
    f = settings_file()                               # once: the active save may change between the read and the write
    vals = SET.read(f)
    ev = dict(vals.get('events') or {})
    import event_calendar as CAL
    if 'all' in body:
        to = body['all']
        for k, e in CAL.EVENTS.items():
            if body.get('type') and body['type'] != ('yearly' if 'periods' in e else 'weekly'):
                continue
            if to in SET.EVENT_STATES:
                ev[k] = to
            else:
                ev.pop(k, None)
    for k, v in (body.get('changes') or {}).items():
        if k not in CAL.EVENTS:
            continue
        if v in SET.EVENT_STATES:
            ev[k] = v
        else:
            ev.pop(k, None)
        if v == 'on':                             # conflicting ones opened by hand go back to the calendar (event_calendar.CONFLICTS)
            for j in CAL.CONFLICTS[k]:
                if ev.get(j) == 'on':
                    ev.pop(j)
    vals['events'] = ev
    SET.write(f, vals)
    return event_list()


# ------------------------------------------------------------------ warnings and status
def try_migrate():
    """If there is an old single save (save/profil.json), move it to a slot; if the ports are open (it may be a server opened with that
    profile), later."""
    if not os.path.isfile(PTH.LEGACY_PROFILE) or MANAGER.running():
        return None
    table = PR.listeners()
    if any(PR.listening(p, table) for p in (8081, 8090)):
        if not STATE.get('migration_pending'):
            log('old save not moved: game ports are open (a server started by hand may be in use)')
        STATE['migration_pending'] = True
        return None
    STATE['migration_pending'] = False
    moved = SAV.migrate()
    if moved:
        log('old save (save/profil.json) moved to a slot: %s' % moved)
    return moved


def warnings(folder=False):
    out = []
    if STATE.get('migration_pending'):
        out.append({'type': 'warning', 'text': _('The old save (server/save/profil.json) is waiting to be moved into a save slot: first close the '
                                                 'server running outside the panel (Server > Ports).'), 'page': 'server'})
    if migration_error():
        out.append({'type': 'error', 'text': migration_error(), 'page': 'saves'})
    if FRD.active():
        out.append({'type': 'warning', 'text': _("You are on a friend's server (%s): Play is unavailable. Leave from the Play with Friends page.",
                                               FRD.m['address']), 'page': 'friend'})
    slot = SAV.active()
    if not slot:
        out.append({'type': 'error', 'text': _('No saves yet: create a new save on the Saves page.'), 'page': 'saves'})
    c = IST.check(client_folder() if folder is False else folder)
    if not c['valid'] and DL.running():
        out.append({'type': 'warning', 'text': _('Downloading the game client: %d%%. You can play when it is done.', _dl_pct(DL.state())),
                    'page': 'client'})
    elif not c['valid']:
        out.append({'type': 'error', 'text': _('Game client not found: %s Choose its folder or download the game on the Client page.',
                                              ' '.join(c['issues'])), 'page': 'client'})
    elif c['old']:                                                  # a new version is out: updated with one click (/api/istemci/guncelle)
        dl, sup = DL.state(), IST.supported()
        run = bool(STATE.get('old_client')) and dl['running']
        if run:
            text = _('Updating the game to version %s: %d%%. When it is done the old version is deleted and BepInEx is reinstalled.', sup, _dl_pct(dl))
        elif c['compatible']:                                       # same protocol (IST.COMPATIBLE): plays, the update is only suggested
            text = _('DarkOrbit version %s is out; your client %s still works. If you like, Update downloads and installs the new one and '
                     'deletes the old one.', sup, c['version'])
        else:
            text = _("DarkOrbit version %s is out and your client is %s: the game won't work properly unless you update. "
                     'Update downloads and installs the new one and deletes the old one.', sup, c['version'])
        if STATE.get('old_client') and dl['state'] == 'error':
            text += ' ' + dl['error']
        out.append({'type': 'warning' if c['compatible'] else 'error', 'text': text, 'progress': _dl_pct(dl) if run else None,
                    'download': dl if run else None,
                    'page': 'client',
                    'action': {'text': _('Update'), 'api': '/api/client/update', 'running': run,
                              'running_text': _('Updating…')}})
    elif not c['compatible']:
        out.append({'type': 'warning', 'text': c['issues'][-1], 'page': 'client'})
    error = RUN.find(CFG)['error']                                      # Linux and macOS: Wine or Proton (Rosetta on Apple Silicon)
    if error:
        w = {'type': 'error', 'text': error, 'page': 'client'}
        if RUN.rosetta_error():
            ros = ENG.state()['rosetta']
            w['action'] = {'text': _("Install Rosetta"), 'api': '/api/rosetta/install', 'running': ros['state'] == 'installing'}
            if ros['error']:
                w['text'] += ' ' + ros['error']
        out.append(w)
    m = ENG.state() if sys.platform == 'darwin' else None
    if m and m['running']:
        out.append({'type': 'warning', 'text': _('Downloading Wine and DXMT: %d%%. You can play when it is done.',
                                               int(100 * m['claimed'] / m['total']) if m['total'] else 0), 'page': 'client'})
    elif m and m['state'] == 'error':
        out.append({'type': 'error', 'text': _("The panel's Wine could not be installed: %s", m['error']), 'page': 'client'})
    error = PR.port_80_problem()
    if error:
        out.append({'type': 'error', 'text': error, 'page': 'server'})
    missing = [n for n in PTH.TEMPLATES if not PTH.template(n)]       # your own record or the shareable copy (data/defaults)
    if missing:
        out.append({'type': 'warning', 'text': _('Login templates are missing (%s): the game starts with a minimal login, some windows and the shop '
                                                 'may be empty.', ', '.join(missing)), 'page': 'server'})
    u = UPD.state()
    if u['state'] in ('downloading', 'installing'):
        out.append({'type': 'warning', 'text': _('The panel is updating; it restarts by itself when done.'), 'page': 'panel'})
    elif u['state'] == 'exists' and CFG.get('update') != 'off':          # found by Check now (nothing installs by itself)
        out.append({'type': 'warning', 'text': _('New version available (%s): you can install it on the Panel page.', u['last']['version'][:7]),
                    'page': 'panel'})
    elif u['state'] == 'installed':
        out.append({'type': 'warning', 'text': _('Update installed: the panel restarts when the game and servers are closed.'), 'page': 'panel'})
    alive = MANAGER.servers_alive()
    table = PR.listeners()
    foreign = [p for name, ports in PR.PORTS.items() for p in ports if not alive.get(name) and PR.listening(p, table)]
    if foreign:
        out.append({'type': 'warning', 'text': _("A process the panel didn't start is holding the game ports (%s). It may be a server left over from "
                                                 'a previous session: check the Server page.', ', '.join(map(str, foreign))),
                    'page': 'server'})
    for name, s in MANAGER.servers.items():
        if s.crashed:
            out.append({'type': 'error', 'text': _('The %s server closed unexpectedly (exit code %s). Details: Server > Logs > %s_console.log', _({'game': 'Game', 'web': 'Web'}[name]), s.proc.poll(), name),
                        'page': 'server'})
    return out


def status():
    STATE['heartbeat'] = time.monotonic()
    STATE['window_closed'] = False                  # a window is asking again (the one opened by a second launch too)
    if STATE.get('migration_pending'):
        try_migrate()
    slot = SAV.active()
    try:
        active = SAV.summary(slot) if slot else None
    except (OSError, SaveError):
        active = None
    if active:
        active['world_info'] = world_info(active.get('world'))
    vals = game_settings()
    ev = [e['name'] for e in event_list() if e['enabled'] and e['type'] == 'yearly']
    slots = SAV.slots()
    folder = client_folder()                     # client folder search (glob) once: warnings and the response
    return {'processes': MANAGER.status(), 'active': active, 'save_count': len(slots),
            'settings_summary': settings_summary(vals), 'events': ev,
            'warnings': warnings(folder), 'play': STATE['play'], 'client_folder': folder,
            'friend': {'host': MANAGER.running() and MANAGER.friend, 'guest': FRD.m['state'], 'address': FRD.m['address']},
            'multi': multi_status(slots),
            'panel': {'version': VERSION, 'window_closed': STATE['window_closed'], 'lang': CFG.get('lang'), 'platform': sys.platform,
                      'setup_done': CFG.get('setup_done'), 'updated': STATE['updated'],
                      'uptime_sec': int(time.time() - STATE['opening'])}}


# ------------------------------------------------------------------ multi-client (multi_client.py)
def multi_env():
    """The multi-client's game server settings (OO_MULTIPLAYER; multiplayer.configure): this computer only, no guests."""
    return json.dumps({'address': '127.0.0.1', 'guest': False, 'key': FRD.key, 'code': VERSION, 'local': FRD.local})


def multi_wanted(slot):
    """Should PLAY open the server in multi-session mode: the setting is on and there are at least two saves (the server of one with a
    single save stays single player), or the server is already open that way with this save."""
    return bool(CFG.get('multi_client') and len(SAV.slots()) > 1) or (MANAGER.running() and MANAGER.multi and MANAGER.slot == slot)


def multi_status(slots):
    """The Play page's Multi-client card: open extra clients, recent closings and the saves that can be opened in an extra client."""
    live = read_json(os.path.join(PTH.LOGS, 'live_status.json'), None) if MULTI.live() else None
    out = dict(MULTI.state(live), setting=CFG.get('multi_client'), max_count=CFG.get('multi_client_max'), save_count=len(slots),
               server=MANAGER.running() and (MANAGER.multi or MANAGER.friend), main=MANAGER.slot if MANAGER.running() else None, saves=[])
    if out['setting'] and len(slots) > 1:
        for s in slots:
            try:
                k = SAV.summary(s)
            except (OSError, SaveError):
                continue
            out['saves'].append({'id': s, 'name': k['name'], 'pilot': k.get('pilot'), 'level': k.get('level'), 'company': k.get('company'),
                                    'corrupt': k.get('corrupt'), 'extra': MULTI.in_use(s), 'friend': FRD.in_use(s)})
    return out


def open_extra(b):
    """Multi-client: an extra client with another save. The server must be open in multi-session mode; if it is open as single player and
    the game is closed it is restarted that way."""
    slot = str(b.get('record') or '')
    if not slot or not SAV.exists(slot):
        raise Error(_('Save not found.'))
    if not CFG.get('multi_client'):
        raise Error(_('Multi-client is off: you can turn it on on the Client page.'))
    if FRD.active():
        raise Error(_("You can't open an extra client while on a friend's server."))
    if STATE['play']['running']:
        raise Error(_('Launch in progress.'))
    if not MANAGER.running():
        raise Error(_('First start the game (or just the server) with PLAY: extra clients connect to the same server.'))
    if FRD.in_use(slot):
        raise Error(_("This save is in use on a friend's server."))
    if not (MANAGER.multi or MANAGER.friend):
        if MANAGER.client_alive() or MULTI.live():
            raise Error(_('The server started in single-player mode: for an extra client, close the game and press PLAY again.'))
        log('multi-client: restarting the server in multi-session mode')
        MANAGER.start_servers(SAV.profile(MANAGER.slot), settings_file(MANAGER.slot), control=bool(SET.read(settings_file(MANAGER.slot)).get('control')), slot=MANAGER.slot,
                          multi=multi_env(), world=world_file(MANAGER.slot), bot=bot_file(MANAGER.slot))
    return MULTI.open_(slot, client_folder(), MANAGER.slot)


def clients_closed():
    """The main client or an extra client closed: the panel's behavior if all have closed (close the servers, exit if the window closed).
    If the main client was not opened in this server session (server only) or closed early, the servers stay open."""
    if MANAGER.client_alive() or MULTI.live():
        return                                        # a client is running: the servers stay open
    game, last = MANAGER.servers.get('game'), MANAGER.last_client
    if not (game and game.alive and MANAGER.client_started and MANAGER.client_started >= game.started_at and last and not last['early']):
        return
    if CFG.get('when_client_closes') == 'close':
        MANAGER.stop_servers()
    if STATE['window_closed']:
        threading.Thread(target=shutdown, daemon=True).start()


MULTI.on_exit = clients_closed


# ------------------------------------------------------------------ play
def _step(text, state='running'):
    o = STATE['play']
    if o['steps'] and o['steps'][-1]['state'] == 'running':
        o['steps'][-1]['state'] = 'done'
    o['steps'].append({'text': text, 'state': state, 'time': time.strftime('%H:%M:%S')})


def launch(server_only=False, friend=False):
    o = STATE['play']
    try:
        _step(_('Checking'))
        if FRD.active():
            raise Error(_("You are on a friend's server: leave it first."))
        if friend and MANAGER.running() and not MANAGER.friend and MANAGER.client_alive():
            raise Error(_('Close the game first: the server must restart as a friend server.'))
        slot = SAV.active()
        if not slot:
            raise Error(_('Create a save on the Saves page first.'))
        if MULTI.in_use(slot):
            raise Error(_('The active save is open in an extra client: close that client first or make another save active.'))
        folder = client_folder()
        SM.migrate_client(folder, log)                  # files in the old version's client folder (visual dump, texts)
        if not server_only:
            c = IST.check(folder)
            if STATE.get('old_client') and DL.running():
                raise Error(_('Updating the game to version %s (%d%%). You can play when it is done.', IST.supported(), _dl_pct(DL.state())))
            if not c['valid'] and DL.running():
                raise Error(_('The game client is still downloading (%d%%). You can play when it is done.', _dl_pct(DL.state())))
            if not c['valid']:
                raise Error(_('Invalid client folder: %s', ' '.join(c['issues'])))
            if MANAGER.client_alive():
                raise Error(_('The game is already running.'))
            others = IST.running_clients(MULTI.pids())                     # the panel's extra clients do not count
            if others:
                raise Error(_('Another DarkOrbit client is running (process %s). Close it first.', ', '.join(map(str, others))))
            r = RUN.find(CFG)
            if r['type'] == 'engine' and not r['error'] and not r['route']:      # macOS: the panel's Wine is downloaded on the first PLAY (wine_engine.py)
                _step(_('Downloading Wine and DXMT'))
                ENG.wait(lambda pct: STATE['play']['steps'][-1].update(text=_('Downloading Wine and DXMT: %d%%', pct)))
            if not PATCH.installed(folder):                   # the client's fixes: on the first PLAY if BepInEx was not installed in the wizard
                _step(_('Installing BepInEx'))
                if not PATCHER.wait(folder, lambda pct: o['steps'][-1].update(text=_('Installing BepInEx: %d%%', pct))):
                    o['steps'][-1].update(text=_('BepInEx could not be installed; the game opens without the fixes: %s',
                                                    PATCHER.state(folder)['error']), state='error')
            cmd, env = IST.command(CFG, folder, os.path.join(PTH.LOGS, 'client.log'))     # if there is no Wine / Proton, an error before the servers open
            if PATCH.installed(folder) and not PATCH.ready(folder):  # BepInEx's interop assemblies before the game (client_patch.warm_up)
                _step(_('Preparing BepInEx for the first launch (about half a minute)'))
                if not PATCH.warm_up(folder, cmd, env, PTH.LOGS, lambda d: o['steps'][-1].update(progress=d)):
                    o['steps'][-1].update(text=_("BepInEx couldn't be prepared, starting the game anyway"), state='error')
        prof = SAV.profile(slot)
        same = MANAGER.running() and MANAGER.slot == slot
        friend = friend or (MANAGER.running() and MANAGER.friend)    # an open friend server is not closed by Play (so guests are not dropped)
        friend_env = FRD.host_env() if friend else None
        multi = None if friend else (multi_env() if multi_wanted(slot) else None)
        restart = MANAGER.needs_restart(prof, friend_env, multi, world_file(slot, friend), bot_file(slot, friend))
        if restart and MULTI.live():
            raise Error(_("The server can't be restarted while extra clients are open: close them first."))
        if CFG.get('backup_on_launch') and not same:
            _step(_('Backing up the save'))
            SAV.backup(slot, 'auto', _('Play (launch)'))
            STATE['last_backup'] = time.time()
        if not MANAGER.running() and CFG.get('rotate_logs'):
            import launcher
            launcher.rotate_logs(PTH.LOGS, names=('gs.log', 'http.log', 'client.log', 'game_console.log', 'web_console.log',
                                                'panel.log'))
        _step((_('Starting the friend server') if friend else _('Starting the servers'))
              if not MANAGER.running() or restart else _('Servers running'))
        MANAGER.start_servers(prof, settings_file(slot), control=bool(SET.read(settings_file(slot)).get('control')), slot=slot, friend=friend_env,
                          multi=multi, world=world_file(slot, friend), bot=bot_file(slot, friend))
        if not server_only:
            _step(_('Opening the game'))
            try:                                      # the world's quest titles (read by the plugin's QuestTexts patch)
                WLD.write_texts(folder, world_id(slot, friend))
            except OSError as e:
                log('quest texts could not be written: %s' % e)
            try:                                      # the plugin's own texts in the panel's other languages (Lang.cs, 2026-12-06)
                write_plugin_texts(folder)
            except OSError as e:
                log('plugin texts could not be written: %s' % e)
            try:                                      # the custom maps' names and backgrounds (the plugin's MapLooks patch)
                WLD.write_map_looks(folder, world_id(slot, friend))
            except (OSError, ValueError) as e:
                log('custom map looks could not be written: %s' % e)
            try:                                      # the Hermes Gate's door picture (the plugin's 12th Galaxy Gates button, GateTwelve)
                WLD.write_gate_pictures(folder)
            except (OSError, ValueError) as e:
                log('gate pictures could not be written: %s' % e)
            try:                                      # item upgrades to 30 levels (the plugin's LegacyUpgrade patch), times as the server waits
                WLD.write_upgrade_levels(folder, world_id(slot, friend), wait=wait_multiplier(slot, 'upgrade'))
            except (OSError, ValueError) as e:
                log('upgrade levels could not be written: %s' % e)
            try:                                      # Dark Dominion's reactor pictures (the plugin's ReactorVisual / ReactorWindow)
                WLD.write_reactor_pictures(folder)
            except OSError as e:
                log('reactor pictures could not be written: %s' % e)
            try:                                      # item pictures the client lacks (UGS-HP01; the plugin's MissingIcons)
                WLD.write_item_icons(folder)
            except OSError as e:
                log('item pictures could not be written: %s' % e)
            try:                                      # Dark Dominion's event pictures (the plugin's EventWindow: tickets, coin, generator)
                WLD.write_ddevent_pictures(folder)
            except OSError as e:
                log('event pictures could not be written: %s' % e)
            try:                                      # the world's ship / drone slot counts (the plugin's ItemSlots patch)
                WLD.write_item_slots(folder, world_id(slot, friend))
            except (OSError, ValueError) as e:
                log('item slots could not be written: %s' % e)
            try:                                      # ammo names with the world's damage (the plugin's AmmoNames patch)
                WLD.write_ammo_names(folder, world_id(slot, friend))
            except (OSError, ValueError, KeyError) as e:
                log('ammo names could not be written: %s' % e)
            try:                                      # the world's Assembly recipes (the plugin's AssemblyRecipes patch), times as the server waits
                WLD.write_recipe_overrides(folder, world_id(slot, friend), wait=wait_multiplier(slot, 'assembly'))
            except (OSError, ValueError, KeyError) as e:
                log('assembly recipes could not be written: %s' % e)
            try:                                      # the changed formations' texts (the plugin's AmmoNames patch, item_texts.json)
                write_item_texts(folder, slot)
            except (OSError, ValueError, KeyError) as e:
                log('item texts could not be written: %s' % e)
            try:                                      # the ship / drone / P.E.T. descriptions with the world's slots (the plugin's ItemDescriptions)
                write_item_descriptions(folder, slot, friend)
            except (OSError, ValueError, KeyError) as e:
                log('item descriptions could not be written: %s' % e)
            try:                                      # the save's settings file: the plugin's Z / X keys switch the bonus box vacuum in it
                d = os.path.join(folder, 'BepInEx', 'openorbit')
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, 'settings_path.txt'), 'w', encoding='utf8') as fh:
                    fh.write(os.path.abspath(settings_file(slot)))
                # the game server's local channel (panel_channel.json: port and key, rewritten on every server start): the plugin's
                # Galaxy Gates window asks it for the GG tokens and completes a gate with one (GateTokens.cs)
                with open(os.path.join(d, 'channel_path.txt'), 'w', encoding='utf8') as fh:
                    fh.write(os.path.abspath(os.path.join(PTH.LOGS, 'panel_channel.json')))
            except OSError as e:
                log('settings path could not be written: %s' % e)
            write_legacy_upgrade(folder, slot)
            MANAGER.start_client(folder, cmd, env)
            if MANAGER.multi or MANAGER.friend:              # there can be several clients: windows are told apart by the pilot's name
                PR.window_title(MANAGER.client.pid, 'DarkOrbit — %s' % SAV.summary(slot).get('pilot', slot))
            m = SAV.meta(slot)
            SAV.set_meta(slot, last_played=time.strftime('%Y-%m-%d %H:%M:%S'), play_count=int(m.get('play_count') or 0) + 1)
        _step(_('Ready') if server_only else _('Game started: have a good flight!'), 'done')
        o['finished'] = time.time()
    except (Error, SaveError, RuntimeError, OSError) as e:
        o['error'] = str(e)
        _step(str(e), 'error')
        log('play error: %s' % e)
    except Exception as e:
        o['error'] = _('Unexpected error: %r', e)
        _step(o['error'], 'error')
        log('play error: %s' % traceback.format_exc())
    finally:
        o['running'] = False


def migration_error():
    """The message shown to the user if the saves could not be migrated to the new format (paths.MIGRATION_ERROR), otherwise None."""
    return _('Your saves could not be moved to the new format (%s). The backup of the old saves is under '
             'server/save (v1_backup_*.zip); the servers will not start.', PTH.MIGRATION_ERROR) if PTH.MIGRATION_ERROR else None


def start_launch(server_only=False, friend=False):
    o = STATE['play']
    if migration_error():
        raise Error(migration_error())
    with _launch_lock:                                  # two requests at once (ThreadingHTTPServer) must not both pass the check
        if o['running']:
            raise Error(_('Launch in progress.'))
        o.update(running=True, steps=[], error=None, finished=None, server_only=bool(server_only))
    threading.Thread(target=launch, args=(server_only, friend), daemon=True).start()
    return o


def join_friend(b):
    """Play with Friends > Join: checks in the panel (client, open game and servers), joining in the background (friends.py)."""
    if migration_error():
        raise Error(migration_error())
    if STATE['play']['running']:
        raise Error(_('Launch in progress.'))
    slot = str(b.get('record') or '') or SAV.active()
    if not slot or not SAV.exists(slot):
        raise Error(_('Create a save on the Saves page first.'))
    folder = client_folder()
    c = IST.check(folder)
    if not c['valid']:
        raise Error(_('Invalid client folder: %s', ' '.join(c['issues'])))
    if MANAGER.client_alive() or IST.running_clients():
        raise Error(_('The game is already running.'))
    if MANAGER.running():
        raise Error(_('First stop your own server (Play > Stop server).'))
    cmd, env = IST.command(CFG, folder, os.path.join(PTH.LOGS, 'client.log'))

    def open_client():
        MANAGER.start_client(folder, cmd, env)
        m = SAV.meta(slot)
        SAV.set_meta(slot, last_played=time.strftime('%Y-%m-%d %H:%M:%S'), play_count=int(m.get('play_count') or 0) + 1)
    return FRD.killer(str(b.get('address') or ''), str(b.get('password') or ''), slot, c['version'] or IST.supported(), open_client)


def on_client_exit(early):
    if FRD.client_closed():                         # leaves the friend's server, the guest's web server closes
        return
    if early:
        return
    clients_closed()                              # if extra clients are running the servers stay open


MANAGER.on_client_exit = on_client_exit


def idle(strict=False):
    """Can an update be installed: game, servers, launch, client download, protocol tool stopped (strict: no DarkOrbit client the panel
    did not open either; tasklist works)."""
    busy = (MANAGER.running() or any(MANAGER.servers_alive().values()) or MANAGER.client_alive()      # a lone web server counts too or STATE['play']['running'] or DL.running() or ADAPTER.state()['running']
            or FRD.active() or MULTI.live() or ENG.running() or PATCHER.running() or LLM.running())
    return not busy and not (strict and IST.running_clients())


def update_tick(now):
    """After an update installed by hand (Panel page): restart once idle. No automatic GitHub check and no automatic install (user request
    2026-11-24 "удали автопроверку обновлений"): GitHub is asked only when Check now is pressed."""
    st = UPD.state()
    if not st['running'] and st['state'] == 'installed' and idle(strict=True):
        restart()


def restart():
    """Restart after an update: the new process (without opening a window) takes the same port when the old one closes; the open window
    refreshes the page."""
    STATE['closing'] = True
    args = [sys.executable, os.path.join(PANEL_DIR, 'panel.py'), '--no-window', '--updated', '--port=%d' % PORT]
    log('panel updated: restarting')
    try:
        if os.name == 'nt':
            subprocess.Popen(args, cwd=ROOT, close_fds=True, creationflags=0x00000008 | 0x00000200)   # DETACHED, new process group
        else:
            subprocess.Popen(args, cwd=ROOT, close_fds=True, start_new_session=True)
        if STATE['srv']:
            STATE['srv'].server_close()
    finally:
        os._exit(0)


def ticker():
    """Periodic backup while the game runs; exit if the window closed and no work remains; update (update_tick)."""
    while not STATE['closing']:
        time.sleep(5)
        try:
            update_tick(time.time())
            iv = CFG.get('backup_interval_min')
            if MANAGER.client_alive() and MANAGER.slot and iv and time.time() - STATE['last_backup'] >= iv * 60:
                SAV.backup(MANAGER.slot, 'auto', _('During the game'))
                STATE['last_backup'] = time.time()
            MULTI.backup(iv)                           # saves of the extra clients
            if not STATE['window_watched'] and time.monotonic() - STATE['heartbeat'] > HEARTBEAT_SEC and not STATE['window_closed']:
                STATE['window_closed'] = True
                log('panel window closed (the page no longer asks)')
                if CFG.get('when_window_closes') == 'close':
                    MANAGER.stop_client()
                    MULTI.close_all(wait=8)
            if STATE['window_closed'] and not MANAGER.client_alive() and not MULTI.live() and not STATE['play']['running']:
                shutdown()
        except Exception:
            log('timer error: %s' % traceback.format_exc())


def wait_for_client(sec=8):
    """stop_client only sends a signal: wait until the client closes (otherwise shutdown left the servers open and exited)."""
    last = time.time() + sec
    while MANAGER.client_alive() and time.time() < last:
        time.sleep(0.2)


def shutdown():
    if STATE['closing']:
        return
    STATE['closing'] = True
    log('panel shutting down')
    try:
        DL.cancel()                                   # download: extracted files stay, then it resumes from where it left off
        ENG.cancel()
        PATCH.stop_warm_up()                          # BepInEx's hidden warm-up client (window closed during PLAY)
        if not MANAGER.client_alive() and not MULTI.live():
            FRD.shutdown()                             # if on the friend's server, leave (final state to the save)
            MANAGER.stop_servers()
        w = STATE.get('windowed')
        if w and w.poll() is None:                    # the app window the panel opened closes too
            w.terminate()
    finally:
        os._exit(0)


# ------------------------------------------------------------------ window
def browser():
    """A browser that can open an app window (--app): Edge or Chrome (Chromium and Brave too on Linux and macOS) or None."""
    if sys.platform == 'darwin':
        cands = ['/Applications/%s.app/Contents/MacOS/%s' % (a, a) for a in ('Microsoft Edge', 'Google Chrome', 'Chromium', 'Brave Browser')]
    elif os.name != 'nt':
        cands = [shutil.which(n) for n in ('microsoft-edge', 'microsoft-edge-stable', 'google-chrome', 'google-chrome-stable',
                                           'chromium', 'chromium-browser', 'brave-browser')]
    else:
        cands = []
        for env in ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'LOCALAPPDATA'):
            base = os.environ.get(env)
            if base:
                cands += [os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
                          os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe')]
    return next((c for c in cands if c and os.path.isfile(c)), None)


def window_bounds(w=1360, h=880):
    """--window-size (and, when the default does not fit, --window-position) for the panel window: never larger than the screen's work
    area (the screen less the taskbar; on a 1536x864 screen the 880-high window went under the taskbar, 2026-11-13), centered in it."""
    if os.name == 'nt':
        try:
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):      # SPI_GETWORKAREA
                aw, ah = r.right - r.left, r.bottom - r.top
                if aw > 200 and ah > 200 and (w > aw or h > ah):
                    w, h = min(w, aw), min(h, ah)
                    return ['--window-size=%d,%d' % (w, h), '--window-position=%d,%d' % (r.left + (aw - w) // 2, r.top + (ah - h) // 2)]
        except Exception:
            pass
    return ['--window-size=%d,%d' % (w, h)]


def fit_saved_window():
    """The browser keeps the panel window's last bounds in the profile (browser.app_window_placement) and they win over --window-size: a
    saved window taller or wider than the work area it was saved with (its bottom under the taskbar) is moved and shrunk into it."""
    p = os.path.join(BROWSER_PROFILE, 'Default', 'Preferences')
    try:
        with open(p, encoding='utf8') as fh:
            prefs = json.load(fh)
    except (OSError, ValueError):
        return
    changed = False

    def walk(o):
        nonlocal changed
        if not isinstance(o, dict):
            return
        if all(k in o for k in ('left', 'top', 'right', 'bottom', 'work_area_left', 'work_area_top', 'work_area_right', 'work_area_bottom')):
            wl, wt, wr, wb = o['work_area_left'], o['work_area_top'], o['work_area_right'], o['work_area_bottom']
            if wr - wl > 200 and wb - wt > 200 and (o['right'] > wr or o['bottom'] > wb or o['left'] < wl or o['top'] < wt):
                w, h = min(o['right'] - o['left'], wr - wl), min(o['bottom'] - o['top'], wb - wt)
                left, top = max(wl, min(o['left'], wr - w)), max(wt, min(o['top'], wb - h))
                o.update(left=left, top=top, right=left + w, bottom=top + h)
                changed = True
            return
        for v in o.values():
            walk(v)
    walk((prefs.get('browser') or {}).get('app_window_placement'))
    walk((prefs.get('browser') or {}).get('window_placement'))
    if changed:
        try:
            with open(p, 'w', encoding='utf8') as fh:
                json.dump(prefs, fh, ensure_ascii=False, separators=(',', ':'))
            log('panel window fitted into the screen')
        except OSError:
            pass


def open_window(url):
    """App window (Edge/Chrome --app, the panel's own browser profile) -> a process that can be watched or None."""
    b = browser()
    if not b:
        import webbrowser
        webbrowser.open(url)
        return None
    old = os.path.join(os.path.dirname(BROWSER_PROFILE), 'tarayici')      # old name (before 2026-11-01): so window size and permissions stay
    if os.path.isdir(old) and not os.path.exists(BROWSER_PROFILE):
        try:
            os.replace(old, BROWSER_PROFILE)
        except OSError:
            pass                                        # old window open: opens with the new profile
    os.makedirs(BROWSER_PROFILE, exist_ok=True)
    fit_saved_window()
    return subprocess.Popen([b, '--app=%s' % url, '--user-data-dir=%s' % BROWSER_PROFILE] + window_bounds() + [
                             '--no-first-run', '--no-default-browser-check', '--disable-features=Translate,msEdgeSidebarV2',
                             '--disable-background-mode', '--disable-sync'] +
                            # no language chosen yet: the system's, so the wizard's guess (navigator.languages) is the user's, not tr-TR
                            (['--lang=%s' % D.LANGUAGES[CFG.get('lang')][1]] if CFG.get('lang') in D.LANGUAGES else []))


def watch_window(proc):
    STATE['windowed'] = proc
    if sys.platform == 'darwin':
        # on macOS when the window closes the browser (like other apps) stays open in the Dock: the process cannot be waited on. Closing
        # is detected from the page's close mark and heartbeat (/api/kapandi, ticker; the mark also arrives when the browser is quit);
        # when the panel closes this process closes too (shutdown)
        return
    STATE['window_watched'] = True
    t0 = time.time()
    proc.wait()
    STATE['window_watched'] = False
    if time.time() - t0 < HANDOVER_SEC:
        # if a browser process is open with the same profile folder, the new process hands the window over to it and exits at once (18, 20
        # and 22 Oct: as soon as the panel opened it was considered "closed" and shut down): the window is open, its closing is detected
        # from the page's heartbeat (ticker)
        STATE['heartbeat'] = time.monotonic()
        log('panel window handed over to a running browser process; watching by heartbeat')
        return
    log('panel window closed')
    if CFG.get('when_window_closes') == 'close':
        MANAGER.stop_client()
        MULTI.close_all(wait=8)                   # so the extra clients' final save is released to the server
        wait_for_client()
        shutdown()
    STATE['window_closed'] = True


SHORTCUT = re.sub(r'[\\/:*?"<>|]+', ' ', BUILD['name']).strip() + '.lnk'     # the copy's name (build.json)
OLD_SHORTCUT = 'DarkOrbit.lnk'          # one placed before 2026-10-24 (opens the removed "DarkOrbit Panel.pyw")
# the panel's own shortcut under its other names (OpenOrbit until 2026-11-13, then World of Dark Space Age; build.json chooses since
# 2026-12-06): removed on create, but only one that opens this copy's panel (another copy of the panel on the desktop keeps its own)
RENAMED_SHORTCUTS = ('OpenOrbit.lnk', 'World of Dark Space Age.lnk')


def desktop_dir():
    """Desktop folder (also if moved to OneDrive; on Linux what xdg-user-dir says)."""
    if os.name != 'nt':
        try:
            d = subprocess.run(['xdg-user-dir', 'DESKTOP'], capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            d = ''
        return d if os.path.isdir(d) else os.path.join(os.path.expanduser('~'), 'Desktop')
    import ctypes
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)      # CSIDL_DESKTOPDIRECTORY
    return buf.value or os.path.join(os.path.expanduser('~'), 'Desktop')


def old_shortcut():
    """Path of the old-named shortcut on the desktop or None: only one whose target is this panel's old launcher "DarkOrbit Panel.pyw"
    (not the game's own DarkOrbit shortcut). The shortcut is not changed automatically; when the user presses "Create shortcut" the new
    one is put in place."""
    p = os.path.join(desktop_dir(), OLD_SHORTCUT)
    try:
        with open(p, 'rb') as fh:
            return p if 'DarkOrbit Panel.pyw'.encode('utf-16-le') in fh.read() else None
    except OSError:
        return None


def mac_shortcut(script):
    """macOS: OpenOrbit.app on the desktop (a small app bundle that starts the panel in the background; no Terminal window opens, it does
    not stay in the Dock; the icon is the panel's, with sips and iconutil) -> its path. The OpenOrbit.command put by old versions is
    removed."""
    app = os.path.join(desktop_dir(), 'OpenOrbit.app')
    if os.path.isdir(app):
        shutil.rmtree(app)
    for d in ('MacOS', 'Resources'):
        os.makedirs(os.path.join(app, 'Contents', d))
    exe = os.path.join(app, 'Contents', 'MacOS', 'OpenOrbit')
    with open(exe, 'w', encoding='utf8', newline='\n') as fh:
        fh.write('#!/bin/sh\ncd %s && nohup %s %s >/dev/null 2>&1 &\n' % (shlex.quote(ROOT), shlex.quote(sys.executable),
                                                                         shlex.quote(script)))
    os.chmod(exe, 0o755)
    icon = _mac_icon(os.path.join(app, 'Contents', 'Resources', 'OpenOrbit.icns'))
    plist = {'CFBundleName': 'OpenOrbit', 'CFBundleDisplayName': 'OpenOrbit', 'CFBundleIdentifier': 'io.github.kaanumay.openorbit',
             'CFBundleExecutable': 'OpenOrbit', 'CFBundlePackageType': 'APPL', 'CFBundleShortVersionString': VERSION,
             'LSUIElement': True}
    if icon:
        plist['CFBundleIconFile'] = 'OpenOrbit.icns'
    import plistlib
    with open(os.path.join(app, 'Contents', 'Info.plist'), 'wb') as fh:
        plistlib.dump(plist, fh)
    old = os.path.join(desktop_dir(), 'OpenOrbit.command')
    try:
        with open(old, encoding='utf8') as fh:
            if shlex.quote(script) in fh.read():
                os.remove(old)
    except OSError:
        pass
    subprocess.run(['touch', app], capture_output=True)      # so Finder refreshes the icon
    return app


def _mac_icon(out):
    """The panel's icon (arayuz/icon.png, 512x512) -> .icns; None if it fails (the app opens with the generic icon)."""
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as tmp:
            big, iconset = os.path.join(UI_DIR, 'icon.png'), os.path.join(tmp, 'OpenOrbit.iconset')
            run = lambda *a: subprocess.run(list(a), capture_output=True, timeout=30).returncode == 0
            os.makedirs(iconset)
            for n in (16, 32, 128, 256, 512):
                for k, suffix in ((1, ''), (2, '@2x')):
                    run('sips', '-z', str(n * k), str(n * k), big, '--out', os.path.join(iconset, 'icon_%dx%d%s.png' % (n, n, suffix)))
            return out if run('iconutil', '-c', 'icns', iconset, '-o', out) else None
    except (OSError, subprocess.SubprocessError):
        return None


def refresh_shortcut(create=None):
    """If the desktop shortcut points to the icon path from before 2026-11-01 (server/panel/arayuz/simge.*; arayuz -> ui in the English
    migration) it is recreated; if absent or up to date it is not touched -> was it renewed."""
    if sys.platform == 'darwin':                      # OpenOrbit.app copies the icon into itself
        return False
    if os.name == 'nt':
        p, old = os.path.join(desktop_dir(), SHORTCUT), os.path.join('arayuz', 'simge.ico').encode('utf-16-le')
    else:
        p, old = os.path.join(desktop_dir(), 'openorbit.desktop'), b'arayuz/simge.png'
    if not os.path.isfile(p):
        return False
    try:
        with open(p, 'rb') as fh:
            if old not in fh.read():
                return False
        (create or create_shortcut)()
        log('shortcut renewed (icon path)')
        return True
    except Exception as e:                            # the panel works without a shortcut too
        log('shortcut could not be renewed: %s' % e)
        return False


def unix_shortcut():
    """Linux: openorbit.desktop on the desktop and in the application menu; macOS: OpenOrbit.app on the desktop (mac_shortcut) -> the path
    of the one on the desktop."""
    script = os.path.join(ROOT, 'OpenOrbit Panel.pyw')
    os.makedirs(desktop_dir(), exist_ok=True)
    if sys.platform == 'darwin':
        return mac_shortcut(script)
    text = ('[Desktop Entry]\nType=Application\nName=OpenOrbit\nComment=%s\nExec="%s" "%s"\nPath=%s\nIcon=%s\nTerminal=false\n'
            'Categories=Game;\n' % (_('OpenOrbit local server panel'), sys.executable, script, ROOT, os.path.join(UI_DIR, 'icon.png')))
    menu = os.path.join(os.path.expanduser('~'), '.local', 'share', 'applications')
    os.makedirs(menu, exist_ok=True)
    for d in (menu, desktop_dir()):
        p = os.path.join(d, 'openorbit.desktop')
        with open(p, 'w', encoding='utf8', newline='\n') as fh:
            fh.write(text)
        os.chmod(p, 0o755)
    if shutil.which('gio'):                           # GNOME does not open a desktop shortcut without treating it as "trusted"
        subprocess.run(['gio', 'set', p, 'metadata::trusted', 'true'], capture_output=True, timeout=10)
    return p


def create_shortcut():
    """OpenOrbit shortcut on the desktop; an old-named shortcut (old_shortcut), if any, is removed -> the path of the new shortcut."""
    if os.name != 'nt':
        return unix_shortcut()
    target = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    if not os.path.isfile(target):
        target = sys.executable
    script = os.path.join(ROOT, 'OpenOrbit Panel.pyw')
    icon = os.path.join(UI_DIR, 'icon.ico')
    lnk = os.path.join(desktop_dir(), SHORTCUT)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:OO_SHORTCUT); $s.TargetPath=$env:OO_TARGET; "
          "$s.Arguments=('\"'+$env:OO_SCRIPT+'\"'); $s.WorkingDirectory=$env:OO_ROOT; $s.IconLocation=($env:OO_ICON+',0'); "
          "$s.Description=$env:OO_DESCRIPTION; $s.Save()")
    env = dict(os.environ, OO_SHORTCUT=lnk, OO_TARGET=target, OO_SCRIPT=script, OO_ROOT=ROOT, OO_ICON=icon,
               OO_DESCRIPTION=BUILD['name'])
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, text=True, env=env,
                       timeout=30, creationflags=PR.NO_WINDOW, encoding='utf8', errors='replace')
    if r.returncode or not os.path.isfile(lnk):
        raise Error(_('The shortcut could not be created: %s', r.stderr.strip()[-300:]))
    old = old_shortcut()
    if old:
        os.remove(old)
        log('old shortcut removed: %s' % old)
    mine = script.encode('utf-16-le')                 # a .lnk keeps its paths in UTF-16
    for name in RENAMED_SHORTCUTS:
        renamed = os.path.join(desktop_dir(), name)
        if os.path.normcase(renamed) == os.path.normcase(lnk):
            continue
        try:
            with open(renamed, 'rb') as fh:
                if mine not in fh.read():
                    continue
            os.remove(renamed)
            log('shortcut under the old name removed: %s' % renamed)
        except OSError:
            pass
    return lnk


# ------------------------------------------------------------------ API
def screen_size():
    if sys.platform == 'darwin':                      # the main screen's point resolution (what Wine shows; half the pixels on Retina)
        try:
            r = subprocess.run(['system_profiler', 'SPDisplaysDataType', '-json'], capture_output=True, text=True, timeout=10)
            for gpu in json.loads(r.stdout).get('SPDisplaysDataType', []):
                for d in gpu.get('spdisplays_ndrvs', []):
                    m = re.match(r'\s*(\d+)\s*x\s*(\d+)', d.get('_spdisplays_resolution', ''))
                    if m and d.get('spdisplays_main') == 'spdisplays_yes':
                        return [int(m.group(1)), int(m.group(2))]
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        return None
    try:
        import ctypes
        u = ctypes.windll.user32
        u.SetProcessDPIAware()
        return [u.GetSystemMetrics(0), u.GetSystemMetrics(1)]
    except Exception:
        return None


def _schema_row(s):
    out = dict(s, name=_(s['name']), description=_(s['description']))
    if s.get('options'):
        out['options'] = [_(x) for x in s['options']]
    if s.get('option_description'):
        out['option_description'] = [_(x) for x in s['option_description']]
    if s.get('unit'):
        out['unit'] = _(s['unit'])
    if s.get('base'):
        out['base'] = [[u, _(name)] for u, name in s['base']]
    return out


def write_legacy_upgrade(folder=None, slot=None):
    """Uridium costs of the old upgrade system into the client's BepInEx folder (the plugin's EskiYukseltme patch replaces the Assembly's
    recipes with them; {} when off: the client's own ingredients). On PLAY and when settings are saved."""
    folder = folder or client_folder()
    if not folder or not os.path.isdir(os.path.join(folder, 'BepInEx')):
        return
    import upgrades as UPG
    v = SET.read(settings_file(slot))
    t = UPG.legacy_table(v.get('legacy_upgrade', SET.DEFAULTS['legacy_upgrade']),
                      v.get('legacy_upgrade_price', SET.DEFAULTS['legacy_upgrade_price']))
    try:
        WLD._write_file(os.path.join(folder, 'BepInEx', 'openorbit', 'legacy_upgrade.json'), t)
    except OSError as e:
        log('old upgrade costs could not be written: %s' % e)


def api_settings():
    ready = {k: dict(p, name=_(p['name']), description=_(p['description'])) for k, p in SET.PRESETS.items()}
    slot = SAV.active()
    return {'schema': [_schema_row(s) for s in SET.SCHEMA], 'groups': [{'key': k, 'name': _(a)} for k, a in SET.GROUPS],
            'values': game_settings(), 'default': SET.DEFAULTS, 'ready': ready, 'templates': read_json(TEMPLATES, {}),
            'server_running': MANAGER.running(), 'record': slot, 'save_name': SAV.meta(slot).get('name', slot) if slot else None,
            'saves': [{'id': s, 'name': SAV.meta(s).get('name', s)} for s in SAV.slots() if s != slot]}


def launch_command():
    """The launch command shown on the Client page (with Wine or Proton on Linux and macOS; only the client's if not found)."""
    if os.name == 'nt':
        folder = client_folder()
        return ['DarkOrbit.exe'] + IST.args(CFG, 'logs\\client.log') + (PATCH.ARGS if folder and PATCH.installed(folder) else [])
    try:
        return IST.command(CFG, client_folder() or ROOT, os.path.join(PTH.LOGS, 'client.log'), prepare=False)[0]
    except RuntimeError:
        return [IST.EXE] + IST.args(CFG, 'logs/client.log')


def api_client():
    sel = CFG.get('client_folder')
    used = client_folder()
    return {'selected': sel, 'used': used, 'control': IST.check(used), 'candidates': IST.candidates(),
            'resolutions': IST.RESOLUTIONS, 'screen': screen_size(), 'settings': CFG.all(),
            'command': launch_command(), 'runner': RUN.summary(CFG), 'supported': IST.supported(),
            'protokol': ADAPTER.state(), 'download': DL.state(), 'patch': PATCHER.state(used), 'check': client_check_state()}


def client_check_state():
    """The last check for a new client (/api/client/check), each version marked if a folder of it is already on the computer."""
    chk = STATE.get('client_check')
    if not chk:
        return None
    have = {c['version'] for c in IST.candidates() if c.get('version')}
    return dict(chk, versions=[dict(v, on_disk=v['version'] in have) for v in chk['versions']])


def check_new_client():
    """New client versions on the official download server (client_download.newer; user request 2026-11-23): newer than both the client in
    use and the server's protocol version."""
    c = IST.check(client_folder())
    base = max([v for v in (c.get('version'), IST.supported()) if v], key=IST.vkey)
    try:
        found = newer_clients(base)
    except DownloadError as e:
        raise Error(str(e))
    STATE['client_check'] = {'time': time.strftime('%Y-%m-%d %H:%M'), 'installed': c.get('version'), 'supported': IST.supported(),
                             'base': base, 'versions': found}
    log('client check: in use %s, newest %s' % (c.get('version'), found[-1]['version'] if found else base))
    return client_check_state()


def extra_logs():
    """Logs of the extra clients (logs/client_<save>.log)."""
    try:
        return tuple(sorted(f for f in os.listdir(PTH.LOGS) if EXTRA_LOG.fullmatch(f)))
    except OSError:
        return ()


def slot_arg(q):
    sid = q.get('id')
    if not sid or not SAV.exists(sid):
        raise Error(_('Save not found.'))
    return sid


def worlds_status():
    users = world_users()
    return {'entries': WLD.entries(users), 'covers': WLD.COVERS, 'server_running': MANAGER.running(),
            'server_world': MANAGER.world[0] if MANAGER.running() and MANAGER.world else None, 'saves': [
                {'id': k['id'], 'name': k.get('name'), 'pilot': k.get('pilot'), 'company': k.get('company'), 'level': k.get('level'),
                 'world': k.get('world') if k.get('world') and WLD.var(k.get('world')) else WLD.STANDARD, 'active': k.get('active')}
                for k in SAV.list()]}


def world_arg(q):
    did = q.get('world') or WLD.STANDARD
    if not WLD.var(did):
        raise Error(_('World not found.'))
    return did


def world_get(path, q):
    if path == '/api/worlds':
        return worlds_status()
    if path == '/api/world':
        did = world_arg(q)
        is_open = bool(MANAGER.running() and MANAGER.world and WLD.file_path(did) and MANAGER.world[0] == os.path.normcase(WLD.file_path(did)))
        # yeniden_gerekli: after the server opened, a change that cannot be applied while the game is open was made (shop and auction are
        # live)
        return dict(WLD.summary(did, world_users()), server_in_this_world=is_open,
                    restart_needed=is_open and PR.world_signature(WLD.file_path(did)) != MANAGER.world)
    if path == '/api/world/section':
        did, section = world_arg(q), q.get('section')
        if section == 'alien_spawns':
            return {'alien_spawns': WLD.aliens(did)}
        if section == 'maps':
            return {'maps': WLD.maps(did)}
        if section == 'quests':
            return {'quests': WLD.quests(did)}
        if section == 'shop':
            return {'categories': WLD.shop(did), 'visual': bool(game_image('dizin.json')), 'sellable': WLD.sellable_items()}
        if section == 'auction':
            return WLD.auction(did)
        if section == 'boxes':
            return WLD.boxes(did)
        if section == 'gates':
            return {'gates': WLD.gates(did), 'items': WLD.deliverable_items()}
        if section == 'economy':
            return WLD.economy(did)
        if section == 'weapons':
            return WLD.weapons(did)
        if section == 'ships':
            return WLD.ships(did)
        if section == 'cooldowns':
            return WLD.cooldowns(did)
        if section == 'assembly':
            return WLD.assembly(did)
        if section == 'designs':
            return WLD.designs(did)
        if section == 'events':
            return {'events': WLD.events(did), 'classes': WLD.MAP_CLASSES, 'dd': WLD.dd_events(did), 'items': WLD.dd_items(),
                    'spaceball': WLD.spaceball(did)}
        if section == 'reactors':                     # Dark Dominion's reactors (reactors.json)
            return WLD.reactors(did)
        if section == 'upgrades':                     # item upgrades to 30 levels (upgrade_levels.json)
            return WLD.upgrades(did)
        raise Error(_('Unknown section.'))
    if path == '/api/world/map':
        return WLD.game_map(world_arg(q), q.get('id'))
    if path == '/api/world/map_slots':               # the free client map ids a new map can use
        return {'slots': WLD.custom_slots(world_arg(q))}
    if path == '/api/world/quest':
        return WLD.quest(world_arg(q), q.get('id'))
    if path == '/api/world/items':
        return {'items': WLD.item_list()}
    raise Error(_('Unknown request.'))


def world_post(path, b):
    if path == '/api/saves/world':               # the save's default world (PLAY opens with it)
        sid, did = b.get('id'), b.get('world') or WLD.STANDARD
        if not sid or not SAV.exists(sid):
            raise Error(_('Save not found.'))
        if not WLD.var(did):
            raise Error(_('World not found.'))
        SAV.set_meta(sid, world=None if did == WLD.STANDARD else did)
        return worlds_status()
    if path == '/api/world/create':
        did = WLD.create(b.get('name'), b.get('description', ''), b.get('cover', 'nebula'), source=b.get('source'), from_draft=bool(b.get('from_draft')))
        if b.get('record') and SAV.exists(b['record']):  # when created, make it this save's default
            SAV.set_meta(b['record'], world=did)
        return dict(worlds_status(), new=did)
    if path == '/api/world/update':
        WLD.update(b.get('id'), name=b.get('name'), description=b.get('description'), cover=b.get('cover'))
        return worlds_status()
    if path == '/api/world/delete':
        did = b.get('id')
        WLD.remove(did)
        pack = BT.world_pack(did)                   # a new world reusing the id must not inherit the bot pack
        if pack:
            BT.assign(pack, None)
        for k in SAV.list():                        # saves whose default is this world go back to standard
            if k.get('world') == did:
                SAV.set_meta(k['id'], world=None)
        return worlds_status()
    if path == '/api/world/copy':
        return dict(worlds_status(), new=WLD.duplicate(b.get('id'), b.get('name')))
    if path == '/api/world/discard_draft':
        WLD.discard_draft()
        return worlds_status()
    if path == '/api/world/export':
        did = world_arg(b)
        name = re.sub(r'[^\w.-]+', '_', WLD.read(did).get('name') or did)[:40]
        dest = dialog('save', title=_('Export world'), initialfile='%s.oodunya.json' % name, defaultextension='.json',
                      filetypes=[(_('OpenOrbit world'), '*.json')])
        if not dest:
            return {'cancelled': True}
        write_json(dest, WLD.export(did))
        return {'route': dest}
    if path == '/api/world/code':                    # share code (pasted into Discord)
        return {'code': WLD.code(world_arg(b))}
    if path == '/api/world/import':                  # from a share code or a file
        if b.get('code'):
            data = WLD.from_code(b['code'])
        else:
            src = dialog('ac', title=_('Import world'), filetypes=[(_('OpenOrbit world'), '*.json'), (_('All files'), '*.*')])
            if not src:
                return {'cancelled': True}
            data = read_json(src, None)
        did, report = WLD.import_(data)
        return dict(worlds_status(), new=did, report=report)
    if path == '/api/world/patch':                   # the editor's change: file + path -> full value (to the draft in standard)
        did = world_arg(b)
        WLD.patch(did, b.get('file'), b.get('route'), b.get('value'))
        return world_get('/api/world', {'world': did})
    if path == '/api/world/new_map':                 # the editor's "New map": a free client map id -> a custom map at the end of the chain
        did = world_arg(b)
        mid = WLD.create_map(did, b.get('name'), b.get('slot'), b.get('level'), b.get('copy_from'), b.get('host'))
        return dict(world_get('/api/world', {'world': did}), new_map=mid)
    if path == '/api/world/delete_map':              # a map made in this world
        did = world_arg(b)
        WLD.delete_map(did, b.get('id'))
        return world_get('/api/world', {'world': did})
    if path == '/api/world/undo':
        did = world_arg(b)
        WLD.revert(did, b.get('file'), b.get('route'), b.get('section'))
        return world_get('/api/world', {'world': did})
    if path == '/api/world/quest':
        did = world_arg(b)
        WLD.save_quest(did, b.get('id'), b.get('changes') or {})
        return WLD.quest(did, b.get('id'))
    if path == '/api/world/new_quest':
        did = world_arg(b)
        qid = WLD.new_quest(did, b.get('name'), b.get('level'), b.get('targets') or [], b.get('rewards') or [])
        return WLD.quest(did, qid)
    if path == '/api/world/server_restart':         # from the editor: restart the server for the world's changes
        return h_post('/api/server/restart', {})
    raise Error(_('Unknown request.'))


def bots_status():
    users = world_users()
    worlds = [{'id': w['id'], 'name': w['name'], 'cover': w['cover'], 'standard': w['standard'],
                 'pilots': [u.get('pilot') or u.get('name') for u in w.get('users') or []]} for w in WLD.entries(users)]
    return {'entries': BT.entries(), 'worlds': worlds, 'bot_modes': BT.MODES, 'permissions': BT.PERMISSIONS, 'classes': BT.SIMPLE_CLASSES,
            'settings': {k: {'type': v[0], 'min_value': v[1], 'max_count': v[2], 'default': v[3]} for k, v in BT.SETTINGS.items()},
            'llm_multilingual': PRV.multilingual(), 'server_running': MANAGER.running(), 'server_pack': getattr(MANAGER, 'bot', None) and MANAGER.bot[0], 'game_settings': bot_game_settings()}


def bot_game_settings():
    """The bots' game settings profiles (bot/game_settings.py): ready profiles and the Custom profile's fields (with the names of the game
    settings)."""
    from bot import game_settings as GS
    ready = [{'id': k, 'name': SET.PRESETS[k]['name'], 'description': SET.PRESETS[k]['description']} for k in GS.PROFILES if k in SET.PRESETS]
    fields = [{'key': k, 'name': SET.BY_KEY[k]['name'], 'description': SET.BY_KEY[k]['description'], 'min_value': SET.BY_KEY[k].get('min', 0),
                'max_count': min(10, SET.BY_KEY[k].get('max', 10))} for k in GS.FIELDS]
    return {'ready': ready, 'fields': fields}


def player_names():
    return [k.get('pilot') for k in SAV.list() if k.get('pilot')]


def bot_get(path, q):
    if path == '/api/bots':
        return bots_status()
    if path == '/api/bot/llm':
        return dict(LLM.state(), provider=PRV.status())
    if path == '/api/bot/detail':                   # Roster > bot window: the live bot while the game is open, the last record while closed
        return bot_detail(q.get('id'), int(q.get('no') or 0))
    if path == '/api/bot':
        pid = q.get('id')
        d = BT.detail(pid)
        try:                                        # the clan window: the player's own clan and the stations come from the active save
            slot = SAV.active()
            prof = read_json(SAV.profile(slot), None) if slot else None
            d['clans'] = BT.clans(pid, prof)
        except Exception as e:                       # the clan window falls back to the bot clans without the save
            log('clans: the save could not be read: %r' % e)
        p = BT.file_path(pid)
        is_open = bool(MANAGER.running() and getattr(MANAGER, 'bot', None) and p and MANAGER.bot[0] == os.path.normcase(p))
        return dict(d, server_in_pack=is_open, restart_needed=is_open and PR.bot_signature(p) != MANAGER.bot)
    raise Error(_('Unknown request.'))


def bot_detail(pid, no):
    if is_pack_running(pid):
        try:
            return dict(game_channel('/bot/detail', {'no': no}), catalog=BT.edit_catalog(), live=True)
        except Error:
            # game is open but the channel did not respond: last record, cannot be edited (the game rewrites the file)
            return dict(BT.bot_detail(pid, no), catalog=BT.edit_catalog(), live=False, read_only=True)
    return dict(BT.bot_detail(pid, no), catalog=BT.edit_catalog(), live=False)


def bot_post(path, b):
    if path == '/api/bot/detail':                   # edit the bot (bot/edit.py): live while the game is open, in the file while closed
        pid, no, value = b.get('id'), int(b.get('no') or 0), b.get('changes') or {}
        if not isinstance(value, dict) or not value:
            raise Error(_('No changes.'))
        if is_pack_running(pid):
            r = game_channel('/bot/edit', {'no': no, 'changes': value})
            if r.get('error'):
                from bot import edit as ED
                raise Error(BT.edit_error(ED.EditError(r['error'], r.get('area', ''))))
            from bot import edit as ED
            if any(a in ED.ROSTER_FIELDS for a in value):
                current = PR.bot_signature(BT.file_path(pid)) == MANAGER.bot      # no other pack change is waiting for a restart
                BT.bot_personality(pid, no, value)
                if current:                                 # already live in the game: the pack file's new state needs no restart
                    MANAGER.bot = PR.bot_signature(BT.file_path(pid))
            return dict(r, catalog=BT.edit_catalog(), live=True)
        return dict(BT.edit_bot(pid, no, value), catalog=BT.edit_catalog(), live=False)
    if path == '/api/bot/llm/provider':          # provider choice: built-in model, OpenAI, Claude ... (bot/llm_provider.py)
        if b.get('uid') not in PRV.PROVIDERS:
            raise Error(_('Unknown request.'))
        if b.get('address') and not re.fullmatch(r'https?://\S+', str(b['address']).strip()):
            raise Error(_('The address must start with http:// or https://.'))
        PRV.save(b['uid'], b.get('address'), b.get('model'), b.get('key'))
        return bot_get('/api/bot/llm', {})
    if path == '/api/bot/llm/models':
        try:
            return {'models': PRV.models(b.get('uid'), b.get('address') or None, b.get('key') or None)}
        except PRV.ProviderError as e:
            raise Error(_(str(e)))
    if path == '/api/bot/llm/test' and PRV.setting()['selected'] != PRV.LOCAL:
        try:
            return dict(LLM.test_remote(), provider=PRV.status())
        except LLMS.DownloadError as e:
            raise Error(str(e))
    if path.startswith('/api/bot/llm/'):           # language model: install, stop, delete, test
        operation = {'install': LLM.start, 'stop': LLM.cancel, 'delete': LLM.remove, 'test': LLM.test}.get(path.rsplit('/', 1)[1])
        if operation is None:
            raise Error(_('Unknown request.'))
        if path.endswith('/delete') and MANAGER.running():
            raise Error(_('Close the game first.'))
        try:
            return dict(operation(), provider=PRV.status())
        except LLMS.DownloadError as e:
            raise Error(str(e))
    if path == '/api/bot/create':
        pid = BT.create(b.get('name'), b.get('description', ''), b.get('world'), b.get('mode', 'normal'), b.get('progression', 'progressive'),
                         b.get('count', 60), b.get('lang', 'mixed'), b.get('company_distribution') or (1, 1, 1), b.get('settings') or {},
                         players=player_names(), name_lang_=b.get('name_lang'), special=b.get('special') or '', name_source=b.get('name_source'))
        return dict(bots_status(), new=pid)
    pid = b.get('id')
    if path == '/api/bot/update':
        BT.update(pid, name=b.get('name'), description=b.get('description'), mode=b.get('mode'), progression=b.get('progression'), settings=b.get('settings'))
        return bot_get('/api/bot', {'id': pid})
    if path == '/api/bot/assign':                      # assign the pack to the world (that world's old pack becomes unused)
        did = b.get('world') or None
        if did and not WLD.var(did):
            raise Error(_('World not found.'))
        BT.assign(pid, did)
        return bots_status()
    if path == '/api/bot/roster':
        if is_pack_running(pid) and (b.get('regenerate') or int(b.get('count') or 0) < len(BT.read(pid)['roster'])):
            raise Error(_('This pack is open in the game: close the game first.'))     # the running game rewrites the state with the old roster
        BT.roster(pid, count=b.get('count'), lang=b.get('lang'), company_distribution=b.get('company_distribution'), regenerate=bool(b.get('regenerate')),
                 players=player_names(), name_lang_=b.get('name_lang'), special=b.get('special') or '', name_source=b.get('name_source'))
        return bot_get('/api/bot', {'id': pid})
    if path == '/api/bot/name':
        current = is_pack_running(pid) and PR.bot_signature(BT.file_path(pid)) == MANAGER.bot    # no other change waiting for a restart
        BT.bot_name(pid, int(b.get('no') or 0), b.get('name'), players=player_names())
        if is_pack_running(pid):
            try:
                game_channel('/bot/name_log', {})           # in the game at once: bot, clans, directories
                if current:                                 # live: the pack file's new name needs no restart
                    MANAGER.bot = PR.bot_signature(BT.file_path(pid))
            except Error:
                pass                                       # not entered the game: applied at the next launch
        return bot_get('/api/bot', {'id': pid})
    if path == '/api/bot/reset':
        if is_pack_running(pid):
            raise Error(_('This pack is open in the game: close the game first.'))
        BT.reset(pid)
        return bot_get('/api/bot', {'id': pid})
    if path == '/api/bot/delete':
        if is_pack_running(pid):
            raise Error(_('This pack is open in the game: close the game first.'))
        BT.remove(pid)
        return bots_status()
    if path == '/api/bot/server_restart':
        return h_post('/api/server/restart', {})
    raise Error(_('Unknown request.'))


_SUPPORTERS = {'time': 0, 'names': []}


def supporters():
    """Recent supporters of the Buy Me a Coffee page (excluding hidden ones; 10 minute cache, an empty list if there is no connection)."""
    if time.time() - _SUPPORTERS['time'] > 600:
        try:
            with urlopen(Request(DONATE_API_URL, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}), timeout=6) as r:
                data = json.load(r).get('data') or []
            _SUPPORTERS['names'] = list(dict.fromkeys(str(x.get('supporter_name') or '').strip() for x in data
                                                    if x.get('support_visibility') == 1 and x.get('supporter_name')))
            _SUPPORTERS['time'] = time.time()
        except (OSError, ValueError):
            return []                                  # offline: the strip stays hidden, retried at the next launch
    return _SUPPORTERS['names']


def h_get(path, q):
    if PP.handles(path):                            # Auto Mode (pilot_panel.py)
        return PP.get(path, q)
    if path.startswith('/api/bot'):                 # Bots (bots.py)
        return bot_get(path, q)
    if path.startswith('/api/world'):               # World Editor (worlds.py)
        return world_get(path, q)
    if path == '/api/supporters':                 # the sliding supporters strip in the sidebar (only with the author's card: build.json)
        return {'names': supporters() if BUILD['donate_author'] else []}
    if path == '/api/status':
        return status()
    if path == '/api/settings':
        return api_settings()
    if path == '/api/events':
        return events_page()
    if path == '/api/seasons':
        return seasons_api()
    if path == '/api/season_banners':                # the picker asks again while banners download
        return season_banners()
    if path == '/api/saves':
        return {'entries': SAV.list(), 'active': SAV.active(), 'trash': SAV.deleted(), 'companies': COMPANIES}
    if path == '/api/editor':                       # character editor: the save's draft (save_editor.py)
        return SAV.editor_open(slot_arg(q))
    if path == '/api/editor/catalog':               # the character editor's item catalog
        return SAV.editor_catalog()
    if path == '/api/item_info':                   # values of the item tooltip (Hangar, Shop, character editor)
        return {'items': item_info_world()}
    if path == '/api/backups':
        sid = slot_arg(q)
        return {'entries': SAV.backups(sid), 'record': SAV.summary(sid), 'settings': CFG.all()}
    if path == '/api/client':
        return api_client()
    if path == '/api/panel_settings':
        return CFG.all()
    if path == '/api/discord_rp':                   # Discord Rich Presence: the connection and the activity to show on the profile (preview)
        return {'state': RP.state, 'error': RP.error, 'event': RP.preview(), 'settings': CFG.all()}
    if path == '/api/languages':
        return {'languages': D.entries()}
    if path == '/api/calendar':                       # event calendar: ?start=&bit= (timestamp, at most 62 days)
        return api_calendar(q)
    if path == '/api/ports':
        return MANAGER.foreign_ports()
    if path == '/api/log':
        name = q.get('name', 'gs.log')
        if name not in LOGS and not EXTRA_LOG.fullmatch(name):
            raise Error(_('Unknown log.'))
        p = os.path.join(PTH.LOGS, name)
        try:
            n = min(5000, max(50, int(q.get('row', 400))))
        except ValueError:
            raise Error(_('Invalid value: %s', 'row'))
        return {'name': name, 'exists': os.path.isfile(p), 'size': os.path.getsize(p) if os.path.isfile(p) else 0,
                'lines': PR.tail(p, n), 'entries': [{'name': g, 'size': os.path.getsize(os.path.join(PTH.LOGS, g))
                                                       if os.path.isfile(os.path.join(PTH.LOGS, g)) else None}
                                                      for g in LOGS + extra_logs()]}
    if path == '/api/client/download_status':              # state of the client download (client_download.py)
        return DL.state()
    if path == '/api/engine':                        # macOS: the panel's Wine and Rosetta (wine_engine.py)
        return ENG.state()
    if path == '/api/patch':                         # BepInEx, which loads the client's fixes (client_patch.py)
        return PATCHER.state(client_folder())
    if path == '/api/update':                   # update from GitHub (updater.py)
        return dict(UPD.state(), setting=CFG.get('update'), idle=idle())
    if path == '/api/protocol':                     # state of the protocol adaptation (protocol_builds.py)
        return dict(ADAPTER.state(), enabled=IST.supported())
    if path == '/api/game/shop':                  # in-game menus: the shop's list and wallet (panel_channel.py)
        return dict(game_channel('/shop'), visual=bool(game_image('dizin.json')))
    if path == '/api/game/hangar':                  # in-game menus: ships, configs, slots and inventory (?ship=)
        return dict(game_channel('/hangar?ship=%s' % re.sub(r'\D', '', str(q.get('ship') or ''))), visual=bool(game_image('dizin.json')))
    if path == '/api/game/auction':                # in-game menus: auction (lots, rules, history, events)
        return dict(game_channel('/auction'), visual=bool(game_image('dizin.json')))
    if path == '/api/game/auction/events':        # the auction's new events (the panel's notifications)
        return game_channel('/auction/events?last=%d' % int(q.get('last') or 0))
    if path == '/api/game/skylab':                  # in-game menus: Skylab modules, storage, energy, transfer
        return dict(game_channel('/skylab'), visual=bool(game_image('dizin.json')))
    if path == '/api/game/gates':                   # in-game menus: Galaxy Gates auto-complete (tokens, gates, rewards)
        return dict(game_channel('/gates'), visual=bool(game_image('dizin.json')))
    if path == '/api/game/ddevents':                # in-game menus: Event Center (Dark Dominion's H.I.T.A.C. Generator, Spaceball Fanshop)
        return dict(game_channel('/ddevents'), visual=bool(game_image('dizin.json')))
    if path == '/api/live':                        # live status (the game server's live_status.json; live_status.py)
        p = os.path.join(PTH.LOGS, 'live_status.json')
        d = read_json(p, None)
        if not d or (not MANAGER.running() and time.time() - d.get('time', 0) > 15):    # old file: the server is closed
            return {'exists': False, 'server_running': MANAGER.running()}
        import event_calendar as CAL
        d['event_names'] = [_(CAL.EVENTS.get(k, {}).get('name', k)) for k in d.get('events', [])]
        return {'exists': True, 'server_running': True, 'age': max(0, time.time() - d.get('time', 0)), 'state': d}
    if path == '/api/friend':                      # Play with Friends: Host (server, addresses, guests) and Join (session)
        live = read_json(os.path.join(PTH.LOGS, 'live_status.json'), None) if MANAGER.running() else None
        active = SAV.active()
        return {'host': FRD.host_status(live), 'guest': FRD.state(), 'saves': SAV.list(), 'active': active,
                'client_version': IST.check(client_folder()).get('version') or IST.supported(),
                # the Host's world (World Editor): the choice ('' is the save's world), the selectable ones and the world the server will open
                'world': {'choice': CFG.get('friend_world') if WLD.var(CFG.get('friend_world') or '') else '',
                          'save_world': world_info(SAV.meta(active).get('world') if active else None), 'valid': world_info(world_id(active, True)),
                          'entries': [{'id': w['id'], 'name': w['name'], 'cover': w['cover'], 'standard': w['standard']} for w in WLD.entries()]}}
    if path == '/api/about':
        return {'version': VERSION, 'python': sys.version.split()[0], 'root': ROOT, 'server': SERVER, 'saves': PTH.SAVES,
                'logs': PTH.LOGS, 'settings': settings_file(), 'panel': PTH.PANEL, 'port': PORT, 'lang': D.current(), 'discord': DISCORD,
                'old_shortcut': bool(old_shortcut())}
    raise Error(_('Unknown request: %s', path))


def h_post(path, b):
    if migration_error() and path not in ('/api/close', '/api/update/check', '/api/update/install'):
        raise Error(migration_error())              # saves could not be migrated: no new save, setting ... is written (so it does not conflict on retry)
    if PP.handles(path):                            # Auto Mode (pilot_panel.py)
        return PP.post(path, b)
    if path.startswith('/api/bot/'):                # Bots (bots.py)
        return bot_post(path, b)
    if path.startswith('/api/world') or path == '/api/saves/world':      # World Editor (worlds.py)
        try:
            return world_post(path, b)
        except (TypeError, KeyError, AttributeError, IndexError) as e:     # a value of the wrong shape (hand-made request): 400, not 500
            log('world request refused %s: %s' % (path, traceback.format_exc()))
            raise Error(_('Invalid value: %s', e))
    if path == '/api/game/buy':                      # in-game menus: buying from the shop (by the same route as the client's request)
        return game_channel('/shop/buy', {k: b.get(k) for k in ('lootId', 'category', 'amount', 'level')})
    if path == '/api/game/shop/subscribe':            # in-game menus: booster subscription
        return game_channel('/shop/subscribe', {'lootId': b.get('lootId'), 'category': b.get('category')})
    if path == '/api/game/hangar/move':             # in-game menus: inventory <-> ship, drone or P.E.T. slot
        return game_channel('/hangar/move', {k: b.get(k) for k in ('ship', 'config', 'item', 'direction', 'target', 'drone', 'set')})
    if path == '/api/game/hangar/action':            # in-game menus: config, sale, P.E.T., CPU operations (panel_channel.OPS)
        return game_channel('/hangar/action', {k: b.get(k) for k in ('operation', 'ship', 'config', 'target_ship', 'favorite', 'items', 'drone',
                                                                    'name', 'slot', 'item', 'ammunition', 'lootId')})
    if path == '/api/game/hangar/design':          # in-game menus: the ship's look (design)
        return game_channel('/hangar/design', {'ship': b.get('ship'), 'lootId': b.get('lootId')})
    if path == '/api/game/hangar/activate':            # in-game menus: activating the ship (only at the station)
        return game_channel('/hangar/activate', {'ship': b.get('ship')})
    if path == '/api/game/skylab/action':            # in-game menus: Skylab upgrade, on/off, transfer to the ship
        return game_channel('/skylab/action', {k: b.get(k) for k in ('module', 'operation', 'mod', 'amounts')})
    if path.startswith('/api/game/auction/') and path.rsplit('/', 1)[1] in ('bid', 'all', 'instant', 'auto', 'alarm'):   # auction
        return game_channel('/auction/' + path.rsplit('/', 1)[1], {k: b.get(k) for k in ('type', 'loot', 'price', 'lots', 'maximum', 'when_outbid', 'min')})
    if path == '/api/game/skylab/robot':            # in-game menus: robot to the collector
        return game_channel('/skylab/robot', {'module': b.get('module'), 'tip': b.get('tip')})
    if path == '/api/game/gates/complete':          # in-game menus: complete a gate with an auto-complete token
        return game_channel('/gates/complete', {'gate': b.get('gate')})
    if path == '/api/game/gates/build':             # in-game menus: the builder of a gate the client's window lacks (Hermes)
        return game_channel('/gates/build', {'gate': b.get('gate'), 'op': b.get('op'), 'amount': b.get('amount'),
                                             'multiplier': bool(b.get('multiplier'))})
    if path == '/api/game/ddevents/spin':           # in-game menus: Event Center, H.I.T.A.C. Generator (dd_events.py)
        return game_channel('/ddevents/spin', {'ticket': b.get('ticket'), 'times': b.get('times')})
    if path == '/api/game/ddevents/buy':            # in-game menus: Event Center, Spaceball Fanshop
        return game_channel('/ddevents/buy', {'item': b.get('item'), 'qty': b.get('qty')})
    # ---- game and servers
    if path == '/api/play':
        return start_launch(b.get('server_only'))
    if path == '/api/friend/settings':
        world = b.get('world', CFG.get('friend_world')) or ''
        if world and not WLD.var(world):
            raise Error(_('World not found.'))
        CFG.update({'friend_password': str(b.get('password') if 'password' in b else CFG.get('friend_password') or '')[:64],
                    'friend_max': b.get('max_count', CFG.get('friend_max')), 'friend_world': world})
        return h_get('/api/friend', {})
    if path == '/api/friend/host':                 # friend server: like Play, the game server --multiplayer
        return start_launch(b.get('server_only'), friend=True)
    if path == '/api/friend/public_ip':
        return {'ip': FRD.find_public_ip()}
    if path == '/api/friend/kick':
        FRD.at(b.get('session'))
        return {}
    if path == '/api/friend/test':
        return FRD.attempt(str(b.get('address') or ''))
    if path == '/api/friend/join':
        return join_friend(b)
    if path == '/api/friend/leave':
        FRD.detach()
        return FRD.state()
    if path in ('/api/server/stop', '/api/server/restart') and STATE['play']['running']:
        raise Error(_('Launch in progress.'))      # the launch thread is starting the servers and the client (World Editor / Bots restart too)
    if path == '/api/server/stop':
        if MANAGER.client_alive():
            raise Error(_("The server can't be stopped while the game is running: close the game first."))
        if MULTI.live():
            raise Error(_("The server can't be stopped while extra clients are open: close them first."))
        MANAGER.stop_servers()
        return MANAGER.status()
    if path == '/api/server/restart':
        slot = MANAGER.slot or SAV.active()
        if not slot:
            raise Error(_('No save.'))
        if MULTI.live():
            raise Error(_("The server can't be restarted while extra clients are open: close them first."))
        if FRD.active():
            raise Error(_("You are on a friend's server: leave it first."))
        friend_env = FRD.host_env() if MANAGER.running() and MANAGER.friend else None       # the mode is kept (Host, multi-client)
        multi = None if friend_env else (multi_env() if (MANAGER.running() and MANAGER.multi) or multi_wanted(slot) else None)
        MANAGER.stop_servers()
        MANAGER.start_servers(SAV.profile(slot), settings_file(slot), control=bool(SET.read(settings_file(slot)).get('control')), slot=slot, friend=friend_env,
                          multi=multi, world=world_file(slot, bool(friend_env)), bot=bot_file(slot, bool(friend_env)))
        return MANAGER.status()
    if path == '/api/client/close':
        MANAGER.stop_client()
        return MANAGER.status()
    if path == '/api/multi/open':                     # multi-client: an extra client with another save (multi_client.py)
        return open_extra(b)
    if path == '/api/multi/close':
        MULTI.close(str(b.get('record') or ''))
        return MULTI.state()
    if path == '/api/multi/close_all':
        MULTI.close_all()
        return MULTI.state()
    if path == '/api/ports/close':
        pid = int(b.get('pid') or 0)
        info = PR.process_info(pid)
        if not (PR.is_our_server(info) or info['name'].lower() == 'darkorbit.exe'):
            raise Error(_("This process (%s) is not the panel's server; the panel won't close it. Close it yourself if needed.", info['name']))
        m = re.search(r'"--stop-file=([^"]+)"|--stop-file=(\S+)', info.get('command') or '')
        if m:                                       # the previous panel's game server: let it save first and exit on its own
            try:
                open(m.group(1) or m.group(2), 'w').close()
                end = time.time() + 6
                while time.time() < end and pid in (PR.listeners() or {}).values():
                    time.sleep(0.2)
            except OSError:
                pass
        if pid in (PR.listeners() or {}).values() or not m:
            PR.kill(pid)
        log('old process closed: %s %s' % (pid, info['name']))
        time.sleep(0.5)
        return MANAGER.foreign_ports()
    # ---- game settings
    if path == '/api/settings':
        with _settings_lock:
            f = settings_file()                       # once: the active save may change between the read and the write
            vals = SET.read(f)
            for k, v in (b.get('values') or {}).items():
                if k in SET.BY_KEY:
                    vals[k] = v
            SET.write(f, vals)
        write_legacy_upgrade()
        return api_settings()
    if path == '/api/settings/copy':             # another save's settings (event choices included) to the active save
        slot = SAV.active()
        if not slot:
            raise Error(_('No save.'))
        with _settings_lock:                          # not between another request's read and write of this file
            SAV.copy_settings(str(b.get('source') or ''), slot)
        log('settings copied: %s -> %s' % (b.get('source'), slot))
        write_legacy_upgrade()
        return api_settings()
    if path == '/api/settings/reset':
        with _settings_lock:
            f = settings_file()
            vals = SET.read(f)
            keys = b.get('keys') or list(SET.BY_KEY)
            for k in keys:
                vals.pop(k, None)
            SET.write(f, vals)
        write_legacy_upgrade()
        return api_settings()
    if path == '/api/settings/presets':
        name = b.get('name')
        user = read_json(TEMPLATES, {})
        preset = SET.PRESETS.get(name, {}).get('values') if name in SET.PRESETS else (user.get(name) or {}).get('values')
        if preset is None:
            raise Error(_('Preset not found.'))
        with _settings_lock:
            f = settings_file()
            vals = {k: v for k, v in SET.read(f).items() if k not in SET.BY_KEY}     # event choices stay
            vals.update(preset)
            SET.write(f, vals)
        write_legacy_upgrade()
        return api_settings()
    if path == '/api/settings/save_template':
        name = (b.get('name') or '').strip()[:40]
        if not name:
            raise Error(_('Give the template a name.'))
        with _settings_lock:
            user = read_json(TEMPLATES, {})
            vals = {k: v for k, v in game_settings().items() if k in SET.BY_KEY and v != SET.DEFAULTS[k]}
            user[name] = {'name': name, 'description': b.get('description') or _('Your own settings'), 'values': vals}
            write_json(TEMPLATES, user)
        return api_settings()
    if path == '/api/settings/delete_template':
        with _settings_lock:
            user = read_json(TEMPLATES, {})
            user.pop(b.get('name'), None)
            write_json(TEMPLATES, user)
        return api_settings()
    if path == '/api/events':
        return events_page(set_events(b))
    if path == '/api/seasons':
        return seasons_api(str(b.get('season') or ''))
    # ---- saves
    if path == '/api/saves/new':
        sid = SAV.create(b.get('name'), b.get('pilot'), b.get('company'), b.get('credits'), b.get('uridium'), b.get('level'), b.get('honor'),
                         b.get('laser'), b.get('rocket'), bool(b.get('progressive')), b.get('settings_source') or SAV.active(),
                         campaign=bool(b.get('campaign')))
        give_default_world(sid)
        if b.get('set_active', True):
            SAV.set_active(sid)
        log('new save: %s' % sid)
        return {'id': sid}
    if path == '/api/saves/active':
        return {'id': SAV.set_active(slot_arg(b))}
    if path == '/api/saves/rename':
        return SAV.rename(slot_arg(b), b.get('name'))
    if path == '/api/saves/note':
        return SAV.set_note(slot_arg(b), b.get('note'))
    if path == '/api/saves/copy':
        return {'id': SAV.duplicate(slot_arg(b), b.get('name'))}
    if path == '/api/saves/delete':
        return {'file': SAV.delete(slot_arg(b))}
    if path == '/api/saves/undo':
        return {'id': SAV.undelete(b.get('file'))}
    if path == '/api/saves/empty_trash':
        return {'deleted': SAV.purge(b.get('file'))}
    if path == '/api/saves/export':
        sid = slot_arg(b)
        name = '%s_%s.zip' % (sid, time.strftime('%Y%m%d'))
        dest = dialog('save', title=_('Export save'), initialfile=name, defaultextension='.zip',
                      filetypes=[(_('DarkOrbit save'), '*.zip')])
        if not dest:
            return {'cancelled': True}
        SAV.export(sid, dest, bool(b.get('with_backups', True)))
        return {'route': dest}
    if path == '/api/saves/import':
        src = dialog('ac', title=_('Import save'), filetypes=[(_('DarkOrbit save'), '*.zip *.json'), (_('All files'), '*.*')])
        if not src:
            return {'cancelled': True}
        sid = SAV.import_file(src)
        give_default_world(sid)
        return {'id': sid}
    # ---- character editor (draft: Save writes to the profile, Cancel discards)
    if path == '/api/editor/apply':
        return SAV.editor_apply(slot_arg(b), b.get('ops'))
    if path == '/api/editor/save':
        sid = slot_arg(b)
        log('character editor: %s saved' % sid)
        return {'backup': SAV.editor_commit(sid)}
    if path == '/api/editor/discard':
        SAV.editor_discard(slot_arg(b))
        return {}
    # ---- backups
    if path == '/api/backups/buy':
        return {'file': SAV.backup(slot_arg(b), 'manual', b.get('note') or '')}
    if path == '/api/backups/restore':
        return {'safety': SAV.restore(slot_arg(b), b.get('file'))}
    if path == '/api/backups/delete':
        SAV.delete_backup(slot_arg(b), b.get('file'))
        return {}
    if path == '/api/backups/note':
        SAV.set_backup_note(slot_arg(b), b.get('file'), b.get('note'))
        return {}
    if path == '/api/backups/new_save':
        return {'id': SAV.backup_as_new(slot_arg(b), b.get('file'), b.get('name'))}
    # ---- client and panel settings
    if path == '/api/panel_settings':
        CFG.update({k: v for k, v in (b.get('values') or {}).items() if k != 'active_save'})
        RP.wake_up.set()                               # if the Discord Rich Presence setting changed, at once
        return api_client()
    if path == '/api/client/select':
        start = client_folder() or ROOT
        p = dialog('folder', title=_('Choose the DarkOrbit game folder (the one with DarkOrbit.exe and DarkOrbit_Data)'), initialdir=start)
        if not p:
            return dict(api_client(), cancelled=True)
        p = os.path.normpath(p)
        c = IST.check(p)
        if not c['valid'] and os.path.basename(p).lower() == IST.DATA_DIR.lower() and IST.check(os.path.dirname(p))['valid']:
            p = os.path.dirname(p)                    # if DarkOrbit_Data was chosen, its parent folder
            c = IST.check(p)
        if not c['valid']:
            sub = [x for x in IST.candidates() if os.path.normcase(x['route']).startswith(os.path.normcase(p))]
            if sub:
                p, c = sub[0]['route'], sub[0]
            else:
                raise Error(_('The chosen folder is not a DarkOrbit client: %s', ' '.join(c['issues'])))
        CFG.update({'client_folder': p})
        return api_client()
    if path == '/api/client/use':
        p = os.path.normpath(b.get('route') or '')
        if not IST.check(p)['valid']:
            raise Error(_('The folder is not a valid client.'))
        CFG.update({'client_folder': p})
        return api_client()
    if path == '/api/client/auto':
        CFG.update({'client_folder': None})
        return api_client()
    if path == '/api/update/check':                  # the only way GitHub is asked (no automatic check)
        UPD.check()
        return h_get('/api/update', {})
    if path == '/api/update/install':
        if not idle(strict=True):
            raise Error(_('First close the game, the servers and running tasks.'))
        try:
            UPD.install_async()
        except UpdateError as e:
            raise Error(str(e))
        return h_get('/api/update', {})
    if path == '/api/client/download':                # download the game and open it in the project root (takes a while, resumes from where it left off)
        if RUN.find(CFG)['type'] == 'engine':          # macOS: the Wine that will open the game is downloaded too
            ENG.start()
        # an unfinished download resumes with its own archive; otherwise the version of the server's protocol
        return DL.start(CFG.get('fast_download'), url=None if DL.partial_url() else archive_url(IST.supported()))
    if path == '/api/client/check':                   # newer client versions on the official download server
        return {'check': check_new_client(), 'download': DL.state()}
    if path == '/api/client/download_version':        # a version the check found: into its own folder next to the client in use
        v = str(b.get('version') or '')
        if v not in {x['version'] for x in (STATE.get('client_check') or {}).get('versions', [])}:
            raise Error(_('Check for a new client first.'))
        if DL.running():
            raise Error(_('A download is already running.'))
        return DL.start(CFG.get('fast_download'), url=archive_url(v))
    if path == '/api/client/update':             # old client: download the new version, delete the old one; BepInEx is reinstalled into the new folder
        if MANAGER.client_alive() or IST.running_clients():
            raise Error(_('Close the game first'))
        old = client_folder()
        if not IST.check(old)['old']:
            raise Error(_('The client is already up to date.'))
        new_ = next((c['route'] for c in IST.candidates() if c['compatible'] and not c['old']), None)
        if new_:                                    # already on the computer
            CFG.update({'client_folder': new_})
            delete_old_client(old, new_)
            PATCHER.start(new_)
            return DL.state()
        STATE['old_client'] = old
        return DL.start(CFG.get('fast_download'), url=archive_url(IST.supported()))
    if path == '/api/engine/install':
        return ENG.start()
    if path == '/api/patch/install':
        return PATCHER.start(client_folder())
    if path == '/api/patch/stop':
        PATCHER.cancel()
        return PATCHER.state(client_folder())
    if path == '/api/engine/stop':
        return ENG.cancel()
    if path == '/api/rosetta/install':                  # macOS's administrator dialog opens
        return ENG.install_rosetta()
    if path == '/api/client/download_stop':
        return DL.cancel()
    if path == '/api/client/download_delete':            # temporary folder of a partial download
        try:
            return DL.discard()
        except DownloadError as e:
            raise Error(str(e))
    if path == '/api/protocol/generate':                # generate the protocol from the new client and report the difference (does not touch the active files)
        try:
            return ADAPTER.generate(os.path.normpath(b.get('route') or client_folder() or ''))
        except RuntimeError as e:
            raise Error(str(e))
    if path == '/api/protocol/apply':              # make the generated version active (when the game server is restarted)
        if MANAGER.running():
            raise Error(_('Stop the game server first: the protocol is loaded at startup.'))
        try:
            return ADAPTER.activate(b.get('version'))
        except RuntimeError as e:
            raise Error(str(e))
    if path == '/api/log/clear':
        name = b.get('name')
        if name not in LOGS and not EXTRA_LOG.fullmatch(str(name or '')):
            raise Error(_('Unknown log.'))
        try:
            open(os.path.join(PTH.LOGS, name), 'w').close()
        except OSError:
            raise Error(_('The log is open in a server right now; stop the server and try again.'))
        return {}
    if path == '/api/open_folder':
        what = b.get('what')
        paths = {'project': ROOT, 'saves': PTH.SAVES, 'logs': PTH.LOGS, 'client': client_folder() or ROOT,
                 'server': SERVER}
        if what in ('record', 'backup'):
            sid = slot_arg(b)
            p = SAV.dir(sid) if what == 'record' else SAV.backup_dir(sid)
            os.makedirs(p, exist_ok=True)
            open_folder(p)
        elif what in paths:
            os.makedirs(paths[what], exist_ok=True) if what in ('saves', 'logs') else None
            open_folder(paths[what])
        else:
            raise Error(_('Unknown folder.'))
        return {}
    if path == '/api/discord':                      # the invite in the default browser (the panel window's profile is not signed in to Discord)
        import webbrowser
        webbrowser.open(DISCORD)
        return {}
    if path == '/api/donate':                        # the support page in the default browser (Buy Me a Coffee; 'crysis': the second card's link)
        import webbrowser
        if b.get('who') == 'crysis':
            if not BUILD['crysis']['url']:
                raise Error(_('The support link is not set yet.'))
            webbrowser.open(BUILD['crysis']['url'])
            return {}
        webbrowser.open(DONATE_URL)
        return {}
    if path == '/api/shortcut':
        return {'route': create_shortcut()}
    if path == '/api/close':
        if STATE['play']['running'] and not b.get('force'):
            raise Error(_('Launch in progress.'))      # exiting now would leave BepInEx's hidden warm-up client (client_patch.warm_up) running
        if (MANAGER.client_alive() or MULTI.live()) and not b.get('force'):
            raise Error(_('The game is running: close the game first.'))
        MANAGER.stop_client()
        threading.Thread(target=lambda: (MULTI.close_all(wait=8), wait_for_client(), shutdown()), daemon=True).start()
        return {}
    raise Error(_('Unknown request: %s', path))


TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'application/javascript; charset=utf-8',
         '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.webp': 'image/webp', '.woff2': 'font/woff2'}


class Handler(BaseHTTPRequestHandler):
    server_version = 'DarkOrbitPanel/' + VERSION

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        if 'Cache-Control' not in (extra or {}):
            self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        try:
            self.end_headers()
            self.wfile.write(data)
        except (ConnectionError, OSError):          # the window was refreshed / closed: nobody is waiting for the response
            pass

    def _host_ok(self):
        host = (self.headers.get('Host') or '').split(':')[0]
        return host in ('127.0.0.1', 'localhost')

    def _api(self, fn, arg):
        if self.headers.get('X-Panel-Token') != TOKEN:
            return self._send(403, {'error': _('Invalid token: reopen the panel.')})
        try:
            out = fn(urlparse(self.path).path, arg)
        except (Error, SaveError, FriendError, MultiClientError, RuntimeError, ValueError) as e:
            return self._send(400, {'error': str(e)})
        except Exception as e:
            log('API error %s: %s' % (self.path, traceback.format_exc()))
            return self._send(500, {'error': _('Unexpected error: %r', e)})
        return self._send(200, out)

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {'error': 'host'})
        u = urlparse(self.path)
        if u.path == '/api/ping':
            return self._send(200, {'panel': 'darkorbit', 'version': VERSION, 'pid': os.getpid()})
        if u.path.startswith('/api/'):
            return self._api(h_get, {k: v[0] for k, v in parse_qs(u.query).items()})
        if u.path.startswith('/season_banner/'):
            p = season_banner(u.path[len('/season_banner/'):])
            if not p:
                return self._send(404, b'none', 'text/plain')
            return self._send(200, open(p, 'rb').read(), 'image/jpeg', {'Cache-Control': 'max-age=3600'})
        if u.path.startswith('/game_images/'):
            p = game_image(u.path[len('/game_images/'):])
            if not p:
                return self._send(404, b'none', 'text/plain')
            if p.endswith('.png'):                  # atlas pages are large and do not change; the index and names change on a new dump: no cache
                return self._send(200, open(p, 'rb').read(), 'image/png', {'Cache-Control': 'max-age=3600'})
            return self._send(200, open(p, 'rb').read(), 'application/json; charset=utf-8')
        name = 'index.html' if u.path in ('/', '/index.html') else u.path.lstrip('/')
        p = os.path.normpath(os.path.join(UI_DIR, name))
        if not p.startswith(UI_DIR + os.sep) or not os.path.isfile(p):
            return self._send(404, b'none', 'text/plain')
        data = open(p, 'rb').read()
        if name == 'index.html':
            data = data.replace(b'{{BELIRTEC}}', TOKEN.encode())
            # this copy's name and support cards (build.json): the page's own text is the default, so an older panel still running
            # serves a page that looks as before
            for key, value in (('<title>World of Dark Space Age</title>', '<title>%s</title>' % html_text(BUILD['name'])),
                               ('<div class="brand-name">WORLD OF DARK<br>SPACE AGE</div>',
                                '<div class="brand-name">%s</div>' % brand_html(BUILD['name'])),
                               ('<meta name="panel-build" content="">',
                                '<meta name="panel-build" content="%s">' % html_text(json.dumps(build_public(), ensure_ascii=False)))):
                data = data.replace(key.encode('utf8'), value.encode('utf8'))
        self._send(200, data, TYPES.get(os.path.splitext(p)[1], 'application/octet-stream'),
                   {'Content-Security-Policy': "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"})

    def do_POST(self):
        origin = self.headers.get('Origin')         # a browser sends it on every POST: another site's page may not use the token-free routes either
        if not self._host_ok() or (origin and origin != 'http://' + self.headers.get('Host')):
            return self._send(403, {'error': 'host'})
        u = urlparse(self.path)
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b''
        if u.path == '/api/show':                  # second launch: reopen the window
            threading.Thread(target=open_window, args=('http://127.0.0.1:%d/' % PORT,), daemon=True).start()
            return self._send(200, {})
        if u.path == '/api/closed':                 # the page is closing (sendBeacon): so the heartbeat drops early if the window is not being watched
            if not STATE['window_watched']:
                STATE['heartbeat'] = time.monotonic() - HEARTBEAT_SEC + 8
            return self._send(200, {})
        try:
            body = json.loads(raw.decode('utf8') or '{}')
        except ValueError:
            return self._send(400, {'error': _('Not JSON')})
        return self._api(h_post, body if isinstance(body, dict) else {})


class Server(ThreadingHTTPServer):
    # HTTPServer enables SO_REUSEADDR; on Windows this lets a second process bind to the listening port too: the second launch opened a
    # second panel on the same port without seeing the open panel (live round 2). While closed it cannot bind, and has the open panel's
    # window opened (main). On macOS and Linux SO_REUSEADDR still rejects a second listener, but without it TIME_WAIT connections left
    # from the open window's requests hold the port for half a minute: after an update the new panel could not get the port and opened on
    # another port (the window cannot find it)
    allow_reuse_address = os.name != 'nt'
    # the page opens ~40 connections in one burst (HTTP/1.0: one per file) while the window keeps polling; with socketserver's backlog of 5
    # Windows refuses the overflow (ERR_CONNECTION_REFUSED) and one script of the page never loads: its pages stay empty until a refresh
    request_queue_size = 128


def main():
    global PORT
    PORT = next((int(a.split('=', 1)[1]) for a in sys.argv if a.startswith('--port=') and a.split('=', 1)[1].isdigit()), PORT)
    srv = None
    if STATE['updated']:                          # after an update: wait until the old process releases the port
        for _k in range(75):
            try:
                srv = Server(('127.0.0.1', PORT), Handler)
                break
            except OSError:
                time.sleep(0.2)
    try:
        srv = srv or Server(('127.0.0.1', PORT), Handler)
    except OSError:
        try:                                          # is the panel already open?
            with urlopen('http://127.0.0.1:%d/api/ping' % PORT, timeout=2) as r:
                if json.load(r).get('panel') == 'darkorbit':
                    for show in ('/api/show', '/api/goster'):      # /api/goster: a panel of an older version still open
                        try:
                            urlopen(Request('http://127.0.0.1:%d%s' % (PORT, show), data=b'{}', method='POST'), timeout=5).read()
                            break
                        except HTTPError as e:
                            if e.code != 404:
                                raise
                    return
        except Exception:
            pass
        srv = Server(('127.0.0.1', 0), Handler)       # the port is in use by another program: a free port
        PORT = srv.server_address[1]
    srv.daemon_threads = True
    STATE['srv'] = srv
    log('panel opened: http://127.0.0.1:%d/ (python %s)%s' % (PORT, sys.version.split()[0], ' (after update)' if STATE['updated'] else ''))
    try_migrate()
    try:
        SM.migrate_client(client_folder(), log)         # files in the old version's client folder
    except OSError as e:
        log('client folder could not be moved: %s' % e)
    threading.Thread(target=refresh_shortcut, daemon=True).start()
    if not CFG.get('active_save') and SAV.slots():
        CFG.update({'active_save': SAV.slots()[0]})
    try:
        apply_default_world()
    except Exception as e:                            # the panel works without it
        log('default world not given: %s' % e)
    threading.Thread(target=ticker, daemon=True).start()
    RP.launch()
    if not {'--no-window', '--pencere-yok'} & set(sys.argv):     # old names: the updater from before 2026-11-01 restarts with these
        proc = open_window('http://127.0.0.1:%d/' % PORT)
        if proc:
            threading.Thread(target=watch_window, args=(proc,), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        shutdown()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        log('panel could not start: %s' % traceback.format_exc())
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, _('The panel could not start. Details: server\\logs\\panel.log\n\n%s',
                                                  traceback.format_exc()[-900:]), BUILD['name'], 0x10)
        except Exception:
            pass
        raise
