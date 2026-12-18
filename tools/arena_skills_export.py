"""Extract battle skill parameters from the provided 1219756 and XI catalogs."""
import json
from functools import lru_cache
from pathlib import Path

from arena_sections_export import DATA, EXTRAS, ROOT, read_boxes
from arena_visual_slots import supplemental, legacy_nodes, staged_nodes, PARTS
from ship_asset_builder import Packages


def commanders(params):
    # The three supplemental commanders inherit an existing personality.
    rows = {}
    for row in params.values():
        if row.get('typeinfo', {}).get('type') != 'Crew':
            continue
        source = params[row['$base']] if '$base' in row else row
        skills = {str(s['skillType']): {k: v for k, v in s.items()
                                      if k not in ('skillType', 'column', 'tier', 'typeinfo')}
                  for s in source['Skills'].values() if isinstance(s, dict) and 'skillType' in s}
        if len(skills) != 32:
            raise ValueError('Unexpected commander %s' % row['id'])
        rows[str(row['id'])] = skills
    base = rows['4293044208']
    delta = {k: {s: v for s, v in row.items() if v != base[s]} for k, row in rows.items()}
    return dict(default=base, overrides={k: v for k, v in delta.items() if v})


def selected(part):
    """Fraction of each original aura eligible for manual AA control."""
    result = []
    for _, zone in sorted(part.items()):
        if not isinstance(zone, dict) or 'isJoint' not in zone:
            continue
        guns = [part[k] for k in zone['guns']]
        total = sum(g.get('antiAirAuraStrength', 0.) for g in guns)
        eligible = sum(g.get('antiAirAuraStrength', 0.) for g in guns if g.get('barrelDiameter', 0.) > .085)
        result.append(round(eligible / total, 7) if total else 0.)
    return result


def module(loc, boxes, own=None, node=None):
    if not loc or not any(loc.get('critProb', ())):
        return None
    bounds = [boxes[k] for k in loc.get('splashBoxes', ()) if k in boxes]
    if not bounds and loc['hlType']=='engine_hitlocation':
        # Some converted stock hulls use engine_1_1 instead of engine1_1.
        bounds = [box for k,box in sorted(boxes.items()) if k.startswith('CM_SB_engine')]
    if not bounds and own and node:
        # A component can supply its own local box instead of referencing
        # a hull box. Translate through the corresponding named visual node.
        x,z,s,c,y = node
        for b in own.values():
            points = [(x+dx*c+dz*s,z+dz*c-dx*s) for dx in (b[0],b[3]) for dz in (b[2],b[5])]
            xs,zs = zip(*points)
            bounds.append([round(v,6) for v in (min(xs),y+b[1],min(zs),max(xs),y+b[4],max(zs))])
    if not bounds:
        return None
    return dict(boxes=bounds, time=loc['autoRepairTime'], hp=loc['maxHP'],
                chance=loc['critProb'], limits=loc['critProbHP'])


def mounts(part):
    return [g for _, g in sorted(part.items()) if isinstance(g, dict) and g.get('ammoList')]


def small(g):
    return bool(g['smallGun']) if g.get('smallGun') is not None else g['barrelDiameter'] <= .139


def profile(ship, params, body, boxes, visual, model_boxes):
    hull = ship[body['hull'][0]]
    secondaries = [g for ref in body.get('atba', ()) for g in mounts(ship[ref])]
    aa = [v for field in ('atba', 'airDefense') for ref in body.get(field, ()) for v in selected(ship[ref])]
    row = dict(aa=aa, secondary=[small(g) for g in secondaries], rudder=module(hull.get('SG'), boxes),
               engine={}, guns={}, tubes={})
    for name, spec in ship['ShipUpgradeInfo'].items():
        if not isinstance(spec, dict) or 'components' not in spec:
            continue
        for field, key, location in (('artillery', 'guns', 'HitLocationArtillery'),
                                     ('torpedoes', 'tubes', 'HitLocationTorpedo'),
                                     ('engine', 'engine', 'HitLocationEngine')):
            if spec.get('ucType') != '_' + field.capitalize():
                continue
            refs = [ref for ref in spec['components'].get(field, ())
                    if field == 'engine' or ref in body.get(field, ())]
            if not refs:
                continue
            mid = str(params[name]['id'])
            part = ship[refs[0]]
            if field == 'engine':
                row[key][mid] = dict(location=module(part.get(location), boxes),
                                     power=1. + part.get('damagedEnginePowerMultiplier', -.6),
                                     delay=part.get('damagedEnginePowerTimeMultiplier', 1.))
            else:
                guns = mounts(part)
                if guns:
                    item = dict(locations=[module(g.get(location), boxes, model_boxes(g['model']), visual.get(n))
                                           for n,g in sorted(part.items()) if isinstance(g,dict) and g.get('ammoList')])
                    if field == 'artillery':
                        item.update(aa=selected(part), small=small(guns[0]))
                    row[key][mid] = item
    return row


def export():
    params = supplemental()
    out = commanders(params)
    out['planes'] = {str(p['id']): [p.get('level', 0), p.get('passiveAntiAirAura', 0.)]
                     for p in params.values() if p.get('typeinfo', {}).get('type') == 'Aircraft'}
    packages = Packages(ROOT / 'server/client', '1219756', ('vehicles',), ('.splash',))
    legacy = legacy_nodes(with_height=True)

    @lru_cache(maxsize=None)
    def model_boxes(model):
        ref = Path(model).with_suffix('.splash').as_posix()
        path = EXTRAS / 'resources' / ref
        raw = path.read_bytes() if path.is_file() else packages.get(ref) if ref in packages else None
        return read_boxes(raw) if raw else {}

    @lru_cache(maxsize=None)
    def layout(model):
        slots = {}
        path = Path(model)
        for part in PARTS:
            file = path.stem+'_'+part+'_ports.visual'
            staged = EXTRAS/'resources'/path.parent/file
            slots.update(staged_nodes(staged,with_height=True) if staged.exists() else legacy.get(file.lower(),{}))
        return slots

    rows = out['hulls'] = {}
    for ship in params.values():
        if ship.get('typeinfo', {}).get('type') != 'Ship':
            continue
        for name, spec in ship['ShipUpgradeInfo'].items():
            if not isinstance(spec, dict) or spec.get('ucType') != '_Hull' or 'components' not in spec:
                continue
            body = spec['components']
            if not body.get('hull'):
                continue
            hull = ship[body['hull'][0]]
            key = '%s/%s' % (ship['id'], params[name]['id'])
            model = hull['model']
            rows[key] = profile(ship, params, body, model_boxes(model), layout(model), model_boxes)
    return out


if __name__ == '__main__':
    data = export()
    (DATA / 'arena_skills.json').write_bytes(json.dumps(data, sort_keys=True, separators=(',', ':')).encode('ascii'))
    print('Battle skills', len(data['default']), 'hulls', len(data['hulls']), 'planes', len(data['planes']))
