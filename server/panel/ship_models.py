"""The 3D ship preview's data (panel): the models the plugin dumps from the client (plugin/ShipModels.cs) and the client's ship list that says
which model and textures a ship or a design uses.

<client>/BepInEx/openorbit/models/ (written by the plugin in the panel's "Prepare the game images" start, once per client version; index.json last):
  lib_ships.xml          the client's Assets/Bundles/XML/data/lib_ships.xml. Every ship and design is an <asset id="<lootId>">; most take a
                         <template> through <reference selector="template WHERE id==...">, then change it with <replace selector="display3D>mesh"
                         attributes="glow,diffuse" values="..."> (a design is usually only another texture: ship_sentinel_design_sentinel-lava ->
                         goliath-sentinel_design_lava) or another geometry (the Neon designs have their own mesh). <append> adds a rim light shader
                         (<reference selector="shader WHERE id==legend">) or particles (not shown).
  <prefab>.bin           mesh: float32 xyz, normal xyz, uv per vertex, then uint32 triangle indices (index.json: counts and bounds)
  tex/<name>_diffuse.jpg, tex/<name>_glow.jpg
The mesh's geometry name -> prefab: ship_ + the name with '-' as '_' (goliath-sentinel -> ship_goliath_sentinel, ship_cyborg-frost -> ship_cyborg_frost),
as the client's Assets/Res/Prefabs/Ships/**/ship_*_3D.prefab are named. NPC geometries have no ship prefab: no preview.
The P.E.T.: lib_ships.xml's pet-basic-1 .. pet-basic-20 (one asset per level) use the geometries pet-1 .. pet-15 (levels 16-20 keep pet-15) and
the texture pet; their prefabs are Assets/Res/Prefabs/Pets/pet_<n>_3D.prefab, dumped as pet_<n>."""
import json, os, re
import xml.etree.ElementTree as ET

FOLDER = os.path.join('BepInEx', 'openorbit', 'models')
_CACHE = {}


def folder(client):
    return os.path.join(client, FOLDER) if client else None


def file(client, name):
    """A dumped file (mesh, texture) -> path, None if absent or not a dump file name."""
    if not client or not re.fullmatch(r'(tex/)?[\w.-]+\.(bin|jpg)', name):
        return None
    p = os.path.join(folder(client), *name.split('/'))
    return p if os.path.isfile(p) else None


class Library:
    def __init__(self, path):
        root = ET.parse(os.path.join(path, 'lib_ships.xml')).getroot()
        with open(os.path.join(path, 'index.json'), encoding='utf-8') as fh:
            index = json.load(fh)
        self.models = index.get('models', {})
        self.textures = set(index.get('textures', []))
        self.by = {}
        for e in root:
            if e.get('id') is not None:
                self.by[(e.tag, e.get('id'))] = e

    def _target(self, selector):
        m = re.fullmatch(r'\s*(\w+) WHERE id==(.+?)\s*', selector or '')
        return self.by.get((m.group(1), m.group(2))) if m else None

    def _rim(self, elem):
        """<shader><rimLight color strength power/></shader> directly or through a <reference> to a <shader id>."""
        for ch in elem:
            if ch.tag == 'reference':
                t = self._target(ch.get('selector'))
                if t is not None:
                    r = self._rim(t)
                    if r:
                        return r
            elif ch.tag == 'shader':
                r = ch.find('rimLight')
                if r is not None:
                    return dict(r.attrib)
                r = self._rim(ch)
                if r:
                    return r
        return None

    def _apply(self, mesh, op):
        if op.get('selector') not in ('display3D>mesh', 'display3D>container>mesh'):
            return
        if op.tag == 'replace':
            for a, v in zip((op.get('attributes') or '').split(','), (op.get('values') or '').split(',')):
                mesh[a.strip()] = v.strip()
        elif op.tag == 'append':
            r = self._rim(op)
            if r:
                mesh['_rim'] = r

    def mesh(self, elem, depth=0):
        """The asset's (or template's) display3D mesh attributes after its references and replaces."""
        out = {}
        if depth > 12:
            return out
        for ch in elem:
            if ch.tag == 'reference':
                t = self._target(ch.get('selector'))
                if t is None:
                    continue
                base = self.mesh(t, depth + 1)
                for op in ch:
                    self._apply(base, op)
                out.update(base)
            elif ch.tag == 'display3D':
                m = ch.find('mesh')
                if m is None:
                    m = ch.find('container/mesh')
                if m is not None:
                    out.update(m.attrib)
                    r = self._rim(m)
                    if r:
                        out['_rim'] = r
            elif ch.tag in ('replace', 'append'):
                self._apply(out, ch)
        return out

    def _texture(self, name, kind):
        k = '%s_%s' % ((name or '').lower(), kind)
        return 'tex/%s.jpg' % k if k in self.textures else None

    def resolve(self, loot):
        """lootId -> {model, bin, counts, bounds, diffuse, glow, rim, scale}; None if the client has no 3D model for it."""
        e = self.by.get(('asset', loot))
        if e is None:
            return None
        m = self.mesh(e)
        geo = (m.get('geometry') or '').lower().replace('-', '_')
        model = geo if geo.startswith(('ship_', 'pet_')) else 'ship_' + geo
        info = self.models.get(model)
        if not geo or not info:
            return None
        tex = m.get('texture') or m.get('geometry')
        diffuse = self._texture(m.get('diffuse') or tex, 'diffuse') or self._texture(tex, 'diffuse')
        if not diffuse:                                     # the client has no texture for it: a white ship would be shown
            return None
        return {'lootId': loot, 'model': model, 'bin': model + '.bin', 'vertices': info[0], 'indices': info[1], 'bounds': info[2:8],
                'diffuse': diffuse,
                'glow': self._texture(m.get('glow') or tex, 'glow') or self._texture(tex, 'glow'),
                'rim': m.get('_rim'), 'scale': float(m.get('scale') or 1)}


def library(client):
    """The parsed dump of the client (cached until index.json changes); None if there is no dump."""
    d = folder(client)
    try:
        stamp = os.path.getmtime(os.path.join(d, 'index.json'))
    except (OSError, TypeError):
        return None
    c = _CACHE.get(d)
    if not c or c[0] != stamp:
        c = _CACHE[d] = (stamp, Library(d))
    return c[1]


def base_ship(loot):
    """The ship of a design lootId (ship_sentinel_design_sentinel-lava -> ship_sentinel); a ship's own lootId as it is."""
    return loot.split('_design_')[0]


def preview(client, loot):
    """The API's answer for one ship: the design's model and the plain ship's (for the with / without design switch)."""
    lib = library(client)
    if not lib:
        return {'ready': False}
    loot = str(loot or '')
    base = base_ship(loot)
    return {'ready': True, 'design': lib.resolve(loot) if loot != base else None, 'base': lib.resolve(base)}
