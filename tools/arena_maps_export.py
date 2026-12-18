"""Export map metadata and map-authored objects from the local 1219756 client."""

import argparse
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree

from packages import package_files


ROOT = Path(__file__).resolve().parents[1]
BUILD = '1219756'
CHUNK_SIZE = 100
FILES = {'space.settings', 'space.ubersettings', 'customData.gd', 'ffff0000o.chunk'}
MAP_NUMBER = re.compile(r'^(\d+)_')
CHUNK_NAME = re.compile(r'^c([0-9a-f]{4})([0-9a-f]{4})o$', re.I)
BORDER_NAME = re.compile(r'map_border_(\d+)x(\d+)\.model$', re.I)
SHIP_CLASSES = ('Battleship', 'AirCarrier', 'Cruiser', 'Destroyer', 'Submarine', 'Auxiliary')

# Seconds and geometry come from the locally shipped map objects below. These
# bands select maps for a same-tier offline fleet. Later game balance and
# matchmaking do not supply a 1219756 server map-list packet.
ROTATION = {
    '00_CO_ocean': {'standard': (9, 11), 'domination': (9, 11)},
    '01_solomon_islands': {'standard': (3, 5), 'domination': (3, 5)},
    '04_Archipelago': {'standard': (3, 5), 'domination': (3, 5)},
    '05_Ring': {'standard': (4, 6), 'domination': (4, 6)},
    '08_NE_passage': {'standard': (4, 6), 'domination': (4, 6)},
    '10_NE_big_race': {'standard': (3, 5)},
    '13_OC_new_dawn': {'standard': (4, 7), 'domination': (4, 7)},
    '14_Atlantic': {'standard': (9, 11), 'domination': (9, 11)},
    '15_NE_north': {'standard': (6, 11), 'domination': (6, 11)},
    '16_OC_bees_to_honey': {'standard': (8, 11), 'domination': (8, 11), 'arms_race': (9, 11)},
    '17_NA_fault_line': {'standard': (5, 7), 'domination': (5, 7)},
    '18_NE_ice_islands': {'standard': (8, 11), 'domination': (8, 11), 'arms_race': (9, 11)},
    '19_OC_prey': {'domination': (8, 11)},
    '20_NE_two_brothers': {'standard': (6, 11), 'domination': (6, 11)},
    '22_tierra_del_fuego': {'standard': (8, 11), 'domination': (8, 11), 'arms_race': (9, 11)},
    '23_Shards': {'domination': (7, 9)},
    '25_sea_hope': {'domination': (8, 11)},
    '28_naval_mission': {'standard': (9, 11), 'domination': (9, 11)},
    # Keep the existing offline option of playing Domination at tiers I–II.
    '33_new_tierra': {'standard': (1, 3), 'domination': (1, 3)},
    '34_OC_islands': {'standard': (1, 3), 'domination': (1, 3)},
    '35_NE_north_winter': {'standard': (8, 11), 'domination': (8, 11)},
    '37_Ridge': {'standard': (8, 11), 'domination': (8, 11), 'arms_race': (9, 11)},
    '38_Canada': {'standard': (9, 11), 'domination': (9, 11)},
    '40_Okinawa': {'standard': (9, 11), 'domination': (9, 11)},
    '41_Conquest': {'standard': (6, 11), 'domination': (6, 11)},
    '42_Neighbors': {'standard': (6, 9), 'domination': (6, 9)},
    '44_Path_warrior': {'domination': (7, 11), 'arms_race': (9, 11)},
    '45_Zigzag': {'domination': (9, 11), 'arms_race': (9, 11)},
    '46_Estuary': {'standard': (7, 9), 'domination': (7, 9)},
    '47_Sleeping_Giant': {'domination': (9, 11), 'arms_race': (9, 11)},
    '50_Gold_harbor': {'standard': (7, 11), 'domination': (7, 11)},
}

# Each identifier selects an existing object in that map's customData.gd.
# Scenario configs are server-side. Where similar variants coexist, the local
# queue picks one compatible non-overlapping layout of the original objects.
STANDARD_FLAGS = {
    '00_CO_ocean': ('2FF9EB7F', '74C5B727'),
    '01_solomon_islands': ('F09961F0', '96548D00'),
    '08_NE_passage': ('3186944E', '8343E87A'),
    '10_NE_big_race': ('5F1749C4', 'B4ACA40A'),
    '13_OC_new_dawn': ('3F8DBE28', '1D9F2637'),
    '14_Atlantic': ('0AFE57FE', '74D1BFCE'),
    '15_NE_north': ('E747FA6C', 'D95ED247'),
    '16_OC_bees_to_honey': ('71C583B7', '227B87B4'),
    '17_NA_fault_line': ('99282C35', 'D590E6F6'),
    '19_OC_prey': ('19F8FBE2', 'A651068A'),
    '20_NE_two_brothers': ('BE5440F2', '01AC8A38'),
    '22_tierra_del_fuego': ('23079C14', 'E0398863'),
    '25_sea_hope': ('23079C14', 'E0398863'),
    '28_naval_mission': ('38BC471B', '4D419B94'),
    '35_NE_north_winter': ('E747FA6C', 'D95ED247'),
    '38_Canada': ('DC8577E4', 'B93E785B'),
    '40_Okinawa': ('439DC19B', '486C4466'),
    '41_Conquest': ('F40836CE', '8B3BE1E2'),
    '46_Estuary': ('99282C35', 'D590E6F6'),
    '50_Gold_harbor': ('C9E65359', '041502E8'),
}
DOMINATION_AREAS = {
    '00_CO_ocean': ('FE72BCF2', '1D24DA16', '5B6849A6'),
    '01_solomon_islands': ('574477E0', 'CDAAEED5', 'F7A97114'),
    '08_NE_passage': ('0294640B', '446B62E9', '232A926D'),
    '13_OC_new_dawn': ('DF2CF7F0', '455EFA8A', 'A911800D'),
    '14_Atlantic': ('2E34581A', '9248A5FA', '3D71E437'),
    '15_NE_north': ('A6EC3FDB', 'DC32D554', '0F409F4B'),
    '16_OC_bees_to_honey': ('46C9C217', '2B70AC43', '365660A0'),
    '17_NA_fault_line': ('96CB1C0D', '1730903E', '88BB4ACB'),
    '19_OC_prey': ('CDAC0073', '07606969', '29D12F19'),
    '20_NE_two_brothers': ('652DDA73', '94A44F3E', '794B62BF', '3532286E'),
    '22_tierra_del_fuego': ('46C9C217', '2B70AC43', '365660A0'),
    '23_Shards': ('BDC31356', '08FE0F40', '5463372F'),
    '25_sea_hope': ('252FD4E9', '46C9C217', '37E9BB59'),
    '28_naval_mission': ('A90A5FF3', '46F66488', '358D3219'),
    '35_NE_north_winter': ('A6EC3FDB', 'A17F8E25', 'DC32D554', '0F409F4B'),
    '38_Canada': ('D34F2499', '8A9DB0C3', 'AD1FCB9A'),
    '40_Okinawa': ('FE2A07ED', 'FA8A9809', '3532286E'),
    '41_Conquest': ('DA93A001', '1D77166A', '65D274FD'),
    '45_Zigzag': ('46C9C217', '2B70AC43', '365660A0'),
    '46_Estuary': ('96CB1C0D', '7CD02184', '6E84E311', '88BB4ACB'),
    '50_Gold_harbor': ('0F2BF06A', 'CAB96DEF', 'FE22D3A6', 'C38A525C'),
}

# The first three maps have original PowerUP objects from the 0.7.9 test.
# For the four later additions, the same map geometry is present in 1219756
# and safe supply positions will be generated from its terrain by the server.
ARMS_RACE_CENTERS = {
    '18_NE_ice_islands': ('DC060AC7', None),
    '37_Ridge': ('99D8E3D6', None),
    '44_Path_warrior': ('97E2D00C', None),
    '16_OC_bees_to_honey': ('2B70AC43', None),
    '22_tierra_del_fuego': ('2B70AC43', None),
    # Shift less than 30 units from each stock center to the closest whole-
    # unit navigable point with at least 20 world units of hull clearance.
    '45_Zigzag': ('2B70AC43', (-29, 0, -3)),
    '47_Sleeping_Giant': ('BE7BCBAA', (16, 0, 10)),
}


def get_xml(files, name):
    return ElementTree.fromstring(files[name][2])


def vector(text):
    x, y, z = map(float, text.split())
    return x, y, z


def chunk_coordinate(hex_number):
    return int.from_bytes(bytes.fromhex(hex_number), byteorder='big', signed=True)


def parse_objects(root):
    spawns, points = [], []
    for chunk in root:
        match = CHUNK_NAME.fullmatch(chunk.tag)
        objects = [o for o in chunk.findall('UserDataObject')
                   if o.findtext('type', '').strip() in ('SpawnPoint', 'ControlPoint')]
        if not match:
            if objects:
                raise ValueError('Unexpected object chunk: ' + chunk.tag)
            continue
        chunk_x, chunk_z = map(chunk_coordinate, match.groups())
        for obj in objects:
            kind = obj.findtext('type').strip()
            props = obj.find('properties')
            if props is None:
                props = ElementTree.Element('properties')
            x, y, z = vector(obj.findtext('transform/row3'))
            row = dict(guid=obj.findtext('guid').strip(), chunk=chunk.tag,
                       position=[round(x + chunk_x * CHUNK_SIZE, 4), y,
                                 round(z + chunk_z * CHUNK_SIZE, 4)],
                       team=int(props.findtext('team', '0' if kind == 'SpawnPoint' else '-1')),
                       tag=props.findtext('tag', '').strip(),
                       description=props.findtext('description', '').strip())
            if kind == 'SpawnPoint':
                forward_x, _, forward_z = vector(obj.findtext('transform/row2'))
                levels = props.find('shipLevels')
                row.update(yaw=round(math.atan2(forward_x, forward_z), 6),
                           shipLevels=[int(item.text) for item in levels] if levels is not None
                           else list(range(1, 11)),
                           priorities={ship: int(props.findtext('priority_' + ship, '0' if ship == 'Auxiliary' else '1'))
                                       for ship in SHIP_CLASSES})
                spawns.append(row)
            else:
                capture_time = props.findtext('captureTime')
                row.update(name=props.findtext('name', '').strip(),
                           radius=float(props.findtext('radius', '10.0')),
                           captureTime=int(capture_time) if capture_time else None,
                           controlPointType=props.findtext('controlPointType', '').strip(),
                           buoyModel=props.findtext('buoy_model', 'LMY003').strip(),
                           buoys=int(props.findtext('buoys', '10')),
                           baked=props.findtext('baked', '0').strip() in ('1', 'true'),
                           next=[ref.text.strip() for ref in props.findall('next/item/guid') if ref.text])
                points.append(row)
    spawns.sort(key=lambda row: (row['team'], row['tag'].lower(), row['description'].lower(), row['position'], row['guid']))
    points.sort(key=lambda row: (row['position'], row['guid']))
    return spawns, points


def bounds(files):
    chunk_bounds = get_xml(files, 'space.settings').find('bounds')
    limits = [int(chunk_bounds.get(k) or chunk_bounds.findtext(k))
              for k in ('minX', 'minY', 'maxX', 'maxY')]
    terrain = [(value + int(index >= 2)) * CHUNK_SIZE for index, value in enumerate(limits)]
    border = get_xml(files, 'ffff0000o.chunk')
    models = [(model, BORDER_NAME.search(model.findtext('resource', '').strip()))
              for model in border.findall('model')]
    model, marker = next((model, marker) for model, marker in models if marker)
    x, _, z = vector(model.findtext('transform/row3'))
    half_x, half_z = [int(v) * CHUNK_SIZE // 2 for v in marker.groups()]
    x, z = round(x - CHUNK_SIZE), round(z)
    return [x - half_x, z - half_z, x + half_x, z + half_z], terrain


def map_weather(root, weather_ids):
    available = {node.attrib.get('user_name', 'Default') for node in root.iter('Weather')}
    variants = {name: weather_ids.get(name, 0 if name == 'Default' else None)
                for name in sorted(available)}
    choice = next((variants[name] for name in ('Cloudy', 'Sunny', 'Dull', 'Morning', 'Evening')
                   if variants.get(name)), 0)
    return variants, choice


def selected_points(key, points, identifiers):
    matches = [point for point in points if point['guid'].split('.', 1)[0] in identifiers]
    if len(matches) != len(identifiers):
        raise ValueError('Missing or duplicate point on %s: %s' % (key, ', '.join(identifiers)))
    return matches


def curated_layouts(key, points):
    """Curate from editor objects. The original scenario config is server-side."""
    standard_source, domination_source = [], []
    if key in ('34_OC_islands', '33_new_tierra'):
        standard_source = [p for p in points if p['team'] in (0, 1) and p['captureTime'] == 180]
        domination_source = [p for p in points if p['team'] == -1 and p['captureTime'] == 45]
        if key == '33_new_tierra':
            # Use the authored east-west trio of the two overlapping variants.
            domination_source = [p for p in domination_source if abs(p['position'][2]) < 1.]
    elif key == '04_Archipelago':
        standard_source = [p for p in points if p['team'] in (0, 1) and p['description'] == 'default']
        # The map includes an intact three-circle ranked layout. Reuse its
        # positions and radii for the local Domination rules.
        domination_source = [p for p in points if p['team'] == -1 and p['description'] == 'ranked']
    elif key == '47_Sleeping_Giant':
        standard_source = [p for p in points if p['team'] in (0, 1) and p['captureTime'] == 180]
        # The original three-point variant uses the three 110-unit neutral zones.
        # The separate 70-unit pair belongs to a different scenario layout.
        domination_source = [p for p in points if p['team'] == -1 and p['radius'] == 110]
    elif key in ('18_NE_ice_islands', '42_Neighbors'):
        standard_source = [p for p in points if not p['tag'] and p['team'] in (0, 1)
                           and p['description'].lower() in ('default', 'default_ranked')]
        domination_source = [p for p in points if not p['tag'] and p['team'] == -1
                             and p['description'].lower() == 'default']
    elif key == '05_Ring':
        # A flag from the original map uses a different capture duration. Use
        # matched 180-second capture timers for the local two-base scenario.
        standard_source = [dict(p, captureTime=180) for p in points if p['team'] in (0, 1)]
        # Both map-authored 110-unit flanks surround the 80-unit center.
        # The client keeps one flank in a ranked variant, so this pairing is local.
        domination_source = [p for p in points if p['team'] == -1 and not p['tag']
                             and (p['radius'] == 110 or p['position'] == [0., 0., 0.])]
    elif key == '44_Path_warrior':
        standard_source = [p for p in points if p['team'] in (0, 1) and not p['tag'] and not p['description']]
        # 1219756 includes alternatives with the same radius. Use the
        # lengthwise, three-area layout, leaving the other points in the catalog.
        native_ids = {'4E214CEB.4FE0A54C.B132579A.B977C887', 'C0259283.44704D9C.15B90C91.40A74518',
                      '2B70AC43.4D0FAD2A.376317B2.A05A731D'}
        domination_source = [p for p in points if p['guid'] in native_ids]
    elif key == '37_Ridge':
        standard_source = [p for p in points if p['description'] == 'Standart' and p['team'] in (0, 1)]
        domination_source = [p for p in points if p['description'] == 'Domination' and p['radius'] == 135]

    if key in STANDARD_FLAGS:
        standard_source = selected_points(key, points, STANDARD_FLAGS[key])
    if key in DOMINATION_AREAS:
        domination_source = selected_points(key, points, DOMINATION_AREAS[key])
    if key == '13_OC_new_dawn':
        # Match the two Standard base timers while keeping the stock variants in controlPoints.
        standard_source = [dict(point, captureTime=180) for point in standard_source]

    layouts = {}
    if len(standard_source) == 2 and {p['team'] for p in standard_source} == {0, 1}:
        layouts['standard'] = sorted(standard_source, key=lambda p: p['team'])
    if len(domination_source) >= 3:
        by_position = {tuple(p['position']): p for p in reversed(domination_source)}
        layouts['domination'] = [by_position[pos] for pos in sorted(by_position)]
    pickups = sorted((p for p in points if p['tag'].lower() == 'powerup'), key=lambda p: (p['name'], p['guid']))
    if key in ARMS_RACE_CENTERS:
        layouts['arms_race'] = pickups
    return layouts


def make_map(package, files, weather_ids, artwork):
    resource = files['customData.gd'][1].rsplit('/', 1)[0]
    key = resource.split('/')[-1]
    number = MAP_NUMBER.match(key)
    # Other mapIds are assigned by Account.onGetMapsList, not by map resources.
    map_id = 0 if key == '00_CO_ocean' else None
    play, terrain = bounds(files)
    weather, default_weather = map_weather(get_xml(files, 'space.ubersettings'), weather_ids)
    spawns, points = parse_objects(get_xml(files, 'customData.gd'))
    layouts = curated_layouts(key, points)
    rotation = ROTATION.get(key, {})
    if set(rotation) - set(layouts):
        raise ValueError('Missing rotation layout for ' + key)
    layout_sources = {mode: 'authored objects selected for local rules' for mode in layouts}
    if key in ('05_Ring', '13_OC_new_dawn'):
        layout_sources['standard'] = 'authored bases with matched local capture timers'
    if key == '04_Archipelago':
        layout_sources['domination'] = 'authored ranked zones selected for local Domination'
    center = None
    if key in ARMS_RACE_CENTERS:
        guid, local_position = ARMS_RACE_CENTERS[key]
        point, = selected_points(key, points, (guid,))
        center = dict(position=local_position or point['position'], radius=point['radius'])
        layout_sources['arms_race'] = ('authored PowerUP objects' if layouts['arms_race']
                                       else 'local placement on authored terrain')
    return dict(key=key, resource=resource, package=package, mapId=map_id,
                sourceMapNumber=int(number[1]) if number else None,
                playBounds=play, terrainBounds=terrain, weather=weather, defaultWeatherId=default_weather,
                artwork=artwork, rotation=rotation, layoutSources=layout_sources,
                armsRaceCenter=center, spawns=spawns, controlPoints=points, layouts=layouts)


def export(client, weather_ids):
    maps = {}
    directory = client / 'bin' / BUILD / 'idx'
    for index in sorted(directory.glob('spaces_*.idx')):
        package = index.stem
        if package.startswith('spaces_dock'):
            continue
        files = package_files(client, BUILD, package, FILES)
        resource = files['customData.gd'][1].rsplit('/', 1)[0]
        key = resource.split('/')[-1]
        artwork = {'minimap': resource + '/minimap.png',
                   'minimapWater': resource + '/minimap_water.png',
                   'background': 'gui/maps_bg/%s.png' % key,
                   'loading': 'gui/bg/maps_bg_blur/%s.jpg' % key}
        if key not in ('s05_Dunkirk', 's06_Atoll'):
            artwork['screen'] = resource + '/screen.png'
        if key != 's09_LePVE':
            artwork['preview'] = 'gui/bg/training_room_maps_preview/%s.jpg' % key
        maps[key] = make_map(package, files, weather_ids, artwork)
    missing = set(ROTATION) - set(maps)
    if missing:
        raise ValueError('Missing 1219756 map packages: ' + ', '.join(sorted(missing)))
    return {'build': int(BUILD), 'maps': maps, 'layoutsAreCurated': True}


def weather_catalog(params):
    # PCOW names do not always match the scene (Snowstorm uses Snow).
    # Bind the scene's graphics key, never a local effect or event preset.
    presets = {}
    for key, row in sorted(params.items()):
        if not key.startswith('PCOW') or row.get('typeinfo', {}).get('species') != 'GlobalWeather':
            continue
        if not 1 <= int(key[4:7]) <= 11:
            continue
        logic = row['logic']
        presets[key[8:]] = dict(id=row['id'], graphics=row['graphics'],
                                adverse=bool(logic['bad']),
                                sea=logic['maxShipVisionDistance'],
                                air=logic['maxPlaneVisionDistance'])
    return dict(build=int(BUILD),presets=presets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', type=Path, default=ROOT / 'server/client')
    parser.add_argument('--params', type=Path, default=ROOT / 'inputs/research/rts-0712-params.full.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'server/data/arena_maps.json')
    parser.add_argument('--weather-only', action='store_true')
    args = parser.parse_args()
    params = json.loads(args.params.read_text(encoding='utf8'))
    args.output.with_name('arena_weather.json').write_text(
        json.dumps(weather_catalog(params),sort_keys=True,indent=2)+'\n',encoding='ascii')
    if args.weather_only:
        return
    weather_ids = {key.split('_', 1)[1]: row['id'] for key, row in params.items()
                   if key.startswith('PCOW') and row.get('typeinfo', {}).get('species') == 'GlobalWeather'}
    data = export(args.client, weather_ids)
    args.output.write_text(json.dumps(data, sort_keys=True, separators=(',', ':')) + '\n', encoding='ascii')
    print('Exported %d map packages' % len(data['maps']))


if __name__ == '__main__':
    main()
