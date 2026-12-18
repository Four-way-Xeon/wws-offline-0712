"""Adapt the supplied XI permanent paint layouts for the 1219756 material reader."""
from collections import defaultdict
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET
import hashlib
import json
import re

from ship_asset_builder import CACHE, ROOT, Packages, add, check, dds_convert, dds_levels, write


STAGE = CACHE / 'package'
TEXTURES = 'content/gameplay/xi/camouflage/'
BASE_NAME = 'camo_permanent_1'
PARTS = ('Hull', 'DeckHouse', 'Gun', 'Bulge')


def field(node, key):
    return ' '.join((node.findtext(key) or '').split())


def serialized(items):
    result = []
    for element in items:
        ET.indent(element, space='\t', level=2)
        result.append('\t\t' + ET.tostring(element, encoding='unicode'))
    return ('\n'.join(result)+'\n').replace('\n', '\r\n').encode('utf-8')


def generate(stage=STAGE):
    """Only emit XI additions. Stock textures shared by both builds stay local."""
    old = Packages(ROOT / 'server/client', '1219756', ('system_data', 'camouflage'))
    modern = Packages(includes=('system_data', 'camouflage'))
    raw = old.get('camouflages.xml')
    stock = ET.fromstring(raw)
    source = ET.fromstring(modern.get('camouflages.xml'))
    catalog = json.loads((stage/'data/ship-extensions.json').read_bytes())
    names = {catalog['port'][s]['name'] for s in catalog['superShips']}
    check(len(names)==23 and all(n.encode() not in raw for n in names), 'Wrong XI manifest')
    check(all(catalog['port'][s]['permoflages']==[4167593904] for s in catalog['superShips']),
          'Check PCEP121 ownership before changing the client material')
    groups = defaultdict(list)
    available = {field(g,'name') for g in stock.find('ShipGroups')}
    # Legacy generic tiled paint also needs membership in a local national group.
    # Four new groups have no direct equivalent. Use the old national group.
    aliases = {'EUR_group_2':'EUR_group_1', 'IJN_group_7':'IJN_group_1',
               'RUS_group_7':'RUS_group_1', 'ITA_group_4':'ITA_group_2'}
    for group in source.find('shipgroups.xml'):
        members = set(field(group,'ships').split()) & names
        if members:
            key = aliases.get(group.tag, group.tag)
            check(key in available, key)
            groups[key].extend(sorted(members))
    check(sorted(n for g in groups.values() for n in g)==sorted(names), 'XI ship groups')
    for key, members in sorted(groups.items()):
        pattern = rb'(<name>\s*'+key.encode()+rb'\s*</name>\s*<ships>[^<]*)(</ships>)'
        raw, count = re.subn(pattern, lambda m:m[1]+b' '+(' '.join(members)).encode()+m[2], raw)
        check(count==1, key)

    schemes = {field(row,'name'):row for row in source.find('colorschemes.xml')}
    palettes, textures, paints = {}, {}, {}
    for c in source.iter('camouflage'):
        ship = field(c,'targetShip')
        if ship not in names or field(c,'name') != BASE_NAME:
            continue
        check(ship not in paints and field(c,'useColorScheme').lower()=='true', ship)
        check(field(c,'tiled').lower() in ('','false'), ship)
        row = paints[ship] = ET.Element('camouflage')
        add(row,'annotation','XI '+ship)
        add(row,'name',BASE_NAME)
        add(row,'targetShip',ship)
        add(row,'tiled','false')
        uv = ET.SubElement(row,'UV')
        for transform in c.find('UV'):
            if transform.tag in PARTS + ('Tile',):
                check(not any(float(n) for n in field(transform,'offset').split()) and
                      not float(field(transform,'rotate') or 0), 'Unsupported transform on '+ship)
        add(uv,'Tile',field(c,'UV/Tile/scale') or field(c,'UV/Hull/scale') or '1 1')
        for tag in ('Gun','DeckHouse','Bulge'):
            scale = field(c,'UV/'+tag+'/scale')
            if scale:
                add(uv,tag,scale)
        atlas = ET.SubElement(row,'Textures')
        for tag in PARTS:
            name = field(c,'Textures/'+tag)
            if not name:
                continue
            check(name.startswith('content/gameplay/common/camouflage/textures/') and
                  re.fullmatch(r'[A-Za-z0-9_ .-]+\.dds',PurePosixPath(name).name), name)
            if name in old and old.get(name)==modern.get(name):
                target = old.paths[name.lower()]
            else:
                target = TEXTURES + PurePosixPath(name).name
                check(textures.get(target,name)==name, target)
                textures[target] = name
            add(atlas,tag,target)
        check(field(atlas,'Hull'), ship)
        for key in c.findall('colorSchemes'):
            origin = key.text.strip()
            # Avoid overriding a same-named X-tier palette from another client version.
            unique = 'colorSchemeXI_' + origin
            if unique not in palettes:
                palette = palettes[unique] = ET.Element('colorScheme')
                add(palette,'name',unique)
                for i in range(4):
                    channel = 'color'+str(i)
                    vals = field(schemes[origin], channel)
                    check(len(vals.split())==4, (origin, channel))
                    add(palette, channel, vals)
            add(row,'colorSchemes',unique)
        check(1<=len(row.findall('colorSchemes'))<=2, ship)
    check(set(paints)==names and len(palettes)==42, 'Missing XI exterior data')
    for key, contents in ((b'ColorSchemes',palettes), (b'Camouflages',paints)):
        close = b'</'+key+b'>'
        check(raw.count(close)==1, key)
        raw = raw.replace(close, serialized(contents[n] for n in sorted(contents))+b'\t'+close)
    merged = ET.fromstring(raw)
    check(len(merged.find('Camouflages'))==len(stock.find('Camouflages'))+23, 'Legacy paint count')
    result = {}
    for path, source_name in sorted(textures.items()):
        image = dds_convert(modern, source_name, 2048)
        levels = list(dds_levels(image))
        check(levels[-1][:2]==(1,1) and levels[0][2]==b'DXT1', path)
        write(stage/path,image)
        result[path] = hashlib.sha256(image).hexdigest()
    if catalog.get('azurCrews'):
        from azur_bundles import resources
        raw = resources(stage,catalog,raw)
    write(stage/'camouflages.xml',raw)
    result['camouflages.xml'] = hashlib.sha256(raw).hexdigest()
    write(stage/'xi-paint.json',json.dumps(result,indent=2,sort_keys=True).encode('ascii'))
    print('XI paint:',len(paints),'ships,',len(palettes),'palettes,',len(textures),'converted textures')
    return result


if __name__ == '__main__':
    generate()
