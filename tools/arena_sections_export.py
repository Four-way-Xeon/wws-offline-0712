"""Export hull-specific damage locations for the offline game from local client assets."""
from pathlib import Path
from collections import Counter, defaultdict
import argparse
import json
import math
import struct

from ship_asset_builder import Packages

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'server/data'
EXTRAS = ROOT / 'server/state/superships'
PARTS = ('Hull', 'Bow', 'St', 'SS', 'Cas', 'SSC', 'OCit', 'Cit')


def read_boxes(data):
    """Only position ranges. These auxiliary boxes never establish a hit."""
    size = len(data)
    cursor = 4
    boxes = {}
    for _ in range(struct.unpack_from('<I', data)[0]):
        length = struct.unpack_from('<I', data, cursor)[0]
        cursor += 4
        if not 0 < length <= 1024 or cursor + length + 24 > size:
            raise ValueError('Malformed ship location table')
        name = data[cursor:cursor + length].decode('ascii')
        cursor += length
        coords = struct.unpack_from('<6f', data, cursor)
        cursor += 24
        if (name in boxes or not all(map(math.isfinite, coords)) or
                any(coords[i] > coords[i + 3] for i in range(3))):
            raise ValueError('Invalid location ' + name)
        boxes[name] = [round(value, 6) for value in coords]
    if cursor != size:
        raise ValueError('Trailing data in location table')
    return boxes


def profile(ship, spec, boxes, stats):
    hull = ship[spec['ref']]
    parts = {}
    for name in PARTS:
        location = hull.get(name)
        if not location:
            continue
        if name == 'Cit' and location['hlType'] != 'citadel_hitlocation':
            raise ValueError('Unexpected citadel reference ' + ship['name'])
        refs = location.get('splashBoxes', ())
        bounds = [boxes[box] for box in refs if box in boxes]
        stats['missing optional bounds'] += len(refs) - len(bounds)
        parts[name] = dict(hp=int(location['maxHP']), coeff=location['volumeCoeff'],
                           heal=location['regeneratedHPPart'], parent=location['parentHL'],
                           transmit=location.get('transmitHPDamageToParentFactor', 1.),
                           boxes=bounds)
    if 'Hull' not in parts or any(part['parent'] not in (None, 'Hull') for part in parts.values()):
        raise ValueError('Invalid location hierarchy ' + ship['name'])
    return dict(mesh=spec['mesh'], apLimit=ship.get('apDamageLimitCoeff', 0.), parts=parts)


def export(params, extensions):
    ships = json.loads(params.read_bytes())
    catalogs = [json.loads((DATA / 'arena_battle.json').read_bytes())]
    if extensions:
        ships.update(json.loads((EXTRAS / 'selected.json').read_bytes()))
        catalogs.append(json.loads(extensions.read_bytes())['battle'])
    ships = {str(row['id']): row for row in ships.values() if isinstance(row, dict) and 'id' in row}
    packages = Packages(ROOT / 'server/client', '1219756', ('vehicles',), ('.splash',))
    stats = Counter()
    profiles = {}
    donors = defaultdict(list)
    aliases = []
    for origin, catalog in enumerate(catalogs):
        for sid, hulls in catalog['armor'].items():
            for module, spec in hulls.items():
                key = sid + '/' + module
                if sid not in ships:
                    aliases.append((key, module, spec))
                    continue
                model = catalog['armorMeshes'][spec['mesh']]
                ref = str(Path(model).with_suffix('.splash')).replace(chr(92), '/')
                if origin:
                    path = EXTRAS / 'resources' / ref
                    raw = path.read_bytes() if path.is_file() else None
                else:
                    raw = packages.get(ref) if ref in packages else None
                if raw is None:
                    stats['hulls without auxiliary file'] += 1
                boxes = read_boxes(raw) if raw else {}
                profiles[key] = profile(ships[sid], spec, boxes, stats)
                donors[spec['mesh']].append((module, spec, key))
    for key, module, spec in aliases:
        # Copies share an existing fitted hull. Equal mesh alone is insufficient.
        matches = [src for mod, row, src in donors[spec['mesh']] if mod == module and row == spec]
        if len(matches) > 1:
            # Ranger's event clone shares both module IDs with the tech-tree ship.
            regular = [src for src in matches if ships[src.split('/')[0]].get('group') == 'upgradeable']
            if regular:
                matches = regular
        if not matches or any(profiles[src] != profiles[matches[0]] for src in matches):
            raise ValueError('Missing or ambiguous donor ' + key)
        profiles[key] = profiles[matches[0]]
    stats['profiles'] = len(profiles)
    stats['copies'] = len(aliases)
    stats['citadels'] = sum('Cit' in row['parts'] for row in profiles.values())
    print(dict(stats))
    return profiles


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--params', type=Path, default=ROOT / 'inputs/research/rts-0712-params.full.json')
    parser.add_argument('--extensions', type=Path, default=EXTRAS / 'package/data/ship-extensions.json')
    parser.add_argument('--stock-only', action='store_true')
    parser.add_argument('--output', type=Path, default=DATA / 'arena_sections.json')
    args = parser.parse_args()
    result = export(args.params, None if args.stock_only else args.extensions)
    lines = [json.dumps(key) + ':' + json.dumps(row, sort_keys=True, separators=(',', ':'))
             for key, row in sorted(result.items())]
    args.output.write_bytes(('{\n' + ',\n'.join(lines) + '\n}\n').encode('ascii'))

