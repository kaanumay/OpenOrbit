# Making mods

A mod changes the game without changing OpenOrbit's files: textures and sounds, balance, new aliens, new game modes, new behaviour of the client.
Players install it on the panel's **Mods** page, from a GitHub repository, a `.zip` file or a folder, and switch it on and off there.

Use the first layer that does the job. The upper ones survive updates of OpenOrbit best; the lower ones can do anything.

| Layer | On the server | In the client |
|---|---|---|
| 1. Files, no code | `data/*.json`, `assets/do_img/` | `assets/`: textures, sprites, sounds |
| 2. Settings | `settings` in `mod.json`, edited in the panel | the same values |
| 3. Data with code | `data.py` | `OnTexture`, `OnSprite`, `OnSound` |
| 4. Events and modes | `mod.on(...)`, `Mode`, chat commands | `OnUpdate`, `OnMessage` |
| 5. The protocol | `mod.on_request`, `mod.on_message` | `OnServerLine` |
| 6. Any function | `mod.patch('world.World.hit_npc')` | Harmony |

[example_mod/](example_mod) is a complete small mod (a wave mode with its own alien, a setting and a chat command). The tests run it.

## The folder

```
mod.json            required
data/npc.json       changes to server/data/npc.json
data.py             changes to any data file with code
server.py           code on the game server
client/MyMod.dll    code in the client
assets/             images and sounds
```

```json
{
  "id": "openorbit-hd",
  "name": "OpenOrbit HD",
  "version": "1.0.0",
  "api": 1,
  "author": "You",
  "description": "Upscaled textures.",
  "requires": [],
  "settings": {
    "strength": {"type": "number", "default": 1, "min": 0.5, "max": 10, "name": "Alien strength", "help": "Shown under the name."}
  }
}
```

- `id`: 2 to 40 characters of `a-z 0-9 - _`. It never changes: the folder, the settings and the data in saves belong to it.
- `api`: the version of this API, now `1`.
- `requires`: ids of mods that must be on. They are applied before this one.
- `settings`: types `bool`, `number` (`min`, `max`), `text` and `choice` (`choices`). A change applies when the server and the client restart.

To try a mod without GitHub, import its folder with the upload button on the **Mods** page. This makes a copy: import it again after a change
(settings and the on switch stay). Links and names with a leading dot (`.git`) are left out. To work without a copy, put the
folder into `server/save/mods/<id>/` (the folder button on the same page); it appears there at once.

Order: the game's data, then the mods from top to bottom of the page (the lower one wins), then the world of the World Editor, then the game settings.

## Textures, sprites and sounds (a texture pack)

The client asks for its assets by address. A file at the same address under `assets/` replaces it. No code is needed, so the player has nothing to allow.

```
assets/Texture/goliath_diffuse.dds          every size of Texture/goliath_diffuse_128.png, _256.png, _512.png
assets/Texture/goliath_normal_512.dds       only this size
assets/combatSounds/<name>.wav
assets/do_img/global/...                    images the client gets from the web server
```

- **Addresses:** 3D models use `Texture/<model>_<diffuse|glow|normal|specular|alpha>_<128|256|512>.png`; the number is the player's texture quality. The
  list of all addresses is in the client's own Addressables catalog (`DarkOrbit_Data/StreamingAssets/aa/catalog.json`: the texts in `m_KeyDataString`,
  which is base64; `m_InternalIds` are the paths inside the bundles, not the addresses). The extension of your file does not matter,
  nor does upper or lower case.
- **Without a size** in the name, one file serves every quality setting. This is what an HD pack wants: the largest texture, whatever the setting.
- **Use DDS for 3D textures.** BC7 (or BC1, BC3, BC4, BC5) with mip levels takes 4 to 8 times less memory than PNG and loads without a pause. Unity
  stores rows from bottom to top, so flip them: `texconv -f BC7_UNORM -m 0 -vflip -o out in.png` (DirectXTex). PNG and JPG work too; do not flip those.
- **Color and data:** whether a texture is color (sRGB) or data (normal map, mask) is taken from the one it replaces. `_UNORM` or `_UNORM_SRGB` makes no difference.
- **Sprites** keep their size on the screen; more pixels only make them sharper. Sounds are `.wav` (PCM or 32-bit float).
- **Memory is the limit.** The client is a 32-bit program with about 4 GB for everything. A 2048×2048 BC7 texture with mip levels is 5.3 MB, a 4096×4096 one 21 MB.
  1024 for small ships and drones and 2048 for large ships is a good start. Past the limits (`BepInEx/config/openorbit.patch.cfg`, `[Mods]`:
  `TextureMB` 1024, `AddressSpaceMB` 3000) the client's own textures are used, and `BepInEx/LogOutput.log` says so.
- **Not covered** by this: textures built into prefabs and scenes (map backgrounds, planets), the 2D ship atlases and the atlases of the interface. A DLL can
  reach them with Harmony.
- **Rights:** textures made from the game's own are still the game publisher's. Check what you may publish.

## Data

`data/<file>.json` has patches to `server/data/<file>.json` in the World Editor's format: a [JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901) and the full new value.

```json
{
  "/types/84/hp": 1200,
  "/types/my_alien": {"name": "My Alien", "model": "84", "npc_id": 1, "hp": 4000, "...": "..."},
  "/types/71/cargo": {"$delete": true}
}
```

A new alien needs `model`: the type of an alien or ship that the client has (it cannot draw a type it does not know).

A path that does not exist is skipped and named in `gs.log`. The protocol tables cannot be patched.

`data.py` does the same with code. It gets every file before the game reads it, after the mod's own JSON patches:

```python
def change(file, data):
    if file == 'npc.json':
        for alien in data['types'].values():
            alien['hp'] = int(alien.get('hp', 0) * 1.5)
```

It runs more than once per file, so the result must depend only on `data`.

## Server code

`server.py` has `setup(mod)`, called once when the server starts. All classes and their comments are in [server/mods.py](../../server/mods.py).

```python
from mods import Mode

def setup(mod):
    @mod.on('kill')
    def bounty(player, npc):
        if npc.tip == '84':
            player.gain(uridium=5)

    @mod.command('heal')                             # /heal in the chat
    def heal(player, args):
        player.say('Not today')

    @mod.on_request('ChangeClanFirmaRequest')        # a message of the client; False: the game does not get it
    def no_company_change(player, fields):
        return False

    @mod.on_message('ShipCreateCommand')             # a message to the client; change its fields or return False
    def rename(player, fields):
        fields['userName'] = fields['userName'].upper()

    @mod.patch('world.World.hit_npc')                # any function of the server
    def hit(original, world, uid, damage, *a, **kw):
        return original(world, uid, damage * 2, *a, **kw)
```

**Events** (`mod.on`, or a method `on_<event>` of a `Mode`):

| Event | Values |
|---|---|
| `join`, `leave` | |
| `map` | `map_id`: the ship is on the map |
| `tick` | `now`, about once a second |
| `kill` | `npc` |
| `hit` | `damage, killer, player_id`: the player's ship is hit |
| `death` | `killer, player_id` |
| `action` | `kind, values`: what quests and achievements count (`box`, `loot`, `shot`, `jump`, `gate`, `level`, `spend` ...) |
| `client` | `text` from the mod's DLL |
| `"<mod id>:<name>"` | what a mod sends with `player.fire(...)` |

**A player** (`Player`, the first argument; a `Mode` object is one too): `name`, `pilot`, `map_id`, `position`, `store` (the mod's own data in the save, then `save()`),
`gain`, `give`, `say`, `send`, `send_client`, `spawn`, `waves`, `portal`, `travel`, `home`, `after`, `fire`, and `world` and `session`, the server's own objects.

**A game mode** is a class of `Mode`, one object per player: see [example_mod/server.py](example_mod/server.py).

**The mod** (`mod`): `settings`, `data(file)`, `players()`, `other(id).exports`, `folder`, `log(text)`.

Good to know:

- The functions run on the server's threads. Do not wait or download in them; use `player.after(...)` for later.
- An error in your function goes to `gs.log` with the mod's name, and the game goes on. If a patch fails, the original function runs.
- `mod.patch` and everything reached through `world` and `session` are the server's insides, not part of the API. They can change with any update.
- The maps of the game's own modes send a player without a match home (81 and 82, for example, are Team Deathmatch). For a mode of your own take a
  map that nothing uses, such as 474.
- A patch does not reach a module that already copied the function (`from x import f`): patch it there (`that_module.f`).
- Only the Python standard library is available. Other files of the mod are imported with `from . import name`.

## Client code

A DLL in `client/` is loaded by OpenOrbit's BepInEx plugin. A public class with `IClientMod` gets a `ModContext`; its members are described in
[Modding.cs](../../server/panel/plugin/Modding.cs).

```csharp
using OpenOrbit;
using HarmonyLib;

public class MyMod : IClientMod
{
    public void Load(ModContext mod)
    {
        mod.OnMessage += text => mod.Log.LogInfo("from server.py: " + text);
        mod.OnTexture((address, texture) => null);          // another texture, or null for no change
        if (mod.Setting("greet", true))
            mod.Send("hello");                              // on_client in server.py
        mod.Harmony.PatchAll(typeof(MyMod).Assembly);
    }
}
```

Build a `net6.0` class library with references (not copied) to `OpenOrbitPatch.dll`, `BepInEx/core/*.dll` and the `BepInEx/interop/*.dll` you need, from your own
client folder. Do not publish the interop files. How to find a method in the client and what a patch can do:
[docs/reverse-engineering](../reverse-engineering/README.md), above all [plugin.md](../reverse-engineering/plugin.md).

## Publishing on GitHub

1. Put the mod into a public repository and add the topic **`openorbit-mod`**. The Mods page finds it by this topic.
2. Make a release with a tag (`v1.0.0`). Attach one `.zip` with `mod.json` at its top or in one folder. A small mod can leave this out: then the
   release's source code archive is installed.
3. For an update, make a new release. Players see it on the Mods page and install it with one click; their settings stay.

Texture files do not belong in the repository's history: attach them only to the release (up to 2 GB per file).

## Safety

Python files and DLLs run with the player's own rights; nothing limits them. The panel therefore asks the player once before a mod's code runs, and
again when an update changes any `.py`, `.dll` or other program file. The client loads a DLL only if it is still the approved one. Data and assets are never asked about. On a friend's server the Host's
`data` and `server.py` count, and every player uses their own `assets` and `client`; nothing is sent from one to the other.
