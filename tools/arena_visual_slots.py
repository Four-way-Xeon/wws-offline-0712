"""Build the offline mount layouts for 1219756 and staged XI visuals.

The client enumerates slots in sorted component-name order. The base scene
stores a separate node order for the visual matrices. Indexing that array
by sorted name would assign some left-side flashes to right-side nodes.
"""
import argparse
import json
import math
import struct
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path, PurePosixPath

from convert_superships import Converter, PARAMS, STAGE
from ship_asset_builder import CACHE, PARTS, ROOT, Packages, check, read


def legacy_nodes(with_height=False):
    client = ROOT / 'server/client'
    raw = Packages(client,'1219756',('basecontent','system_data'),extensions=('.bin',)).get('content/assets.bin')
    check(raw[:4]==b'BDWB' and read('H',raw,12)[0]==32,'Need local 1219756 visuals')
    _,buckets,values,_,base=read('5Q',raw,16)
    text={}
    for i,(key,valid) in enumerate(struct.iter_unpack('<II',memoryview(raw)[16+buckets:16+values])):
        if valid:
            start=16+base+read('I',raw,16+values+i*4)[0]
            if raw.startswith(b'HP_',start):
                text[key]=raw[start:raw.index(0,start)].decode()
    names={}
    n,start=read('QQ',raw,80)
    for i,entry in enumerate(struct.iter_unpack('<4Q',memoryview(raw)[80+start:80+start+n*32])):
        key,_,size,off=entry
        place=80+start+i*32+16+off
        name=raw[place:place+size-1]
        if name.lower().endswith(b'_ports.visual'):
            names[key]=name.decode().lower()
    _,buckets,values=read('3Q',raw,56)
    count,offset=read('2Q',raw,96)
    check(count==7,'Unexpected client visual format')
    directory=16+offset+24
    block=directory+read('Q',raw,directory+16)[0]
    length,first=read('QQ',raw,block)
    entries=block+first
    check(read('Q',raw,entries+8)[0]==length*48,'Unexpected node table stride')
    result={}
    for i,(key,valid) in enumerate(struct.iter_unpack('<QQ',memoryview(raw)[56+buckets:56+values])):
        if not valid or key not in names:continue
        rec=read('I',raw,56+values+i*4)[0]
        if (rec&255)//4!=1:continue
        a=entries+48*(rec>>8)
        num,refs,indices,_,matrices,_=read('6Q',raw,a)
        slot={}
        for ref,pos in zip(read(str(num)+'I',raw,a+refs),read(str(num)+'H',raw,a+indices)):
            if ref in text:
                check(pos<num,'Visual node out of bounds')
                m=read('16f',raw,a+matrices+pos*64)
                slot[text[ref]]=(m[12],m[14],m[8],m[10])+((m[13],) if with_height else ())
        if slot:
            result[names[key]]=slot
    return result


def staged_nodes(file,with_height=False):
    result={}
    for node in ET.fromstring(file.read_bytes()).iter('node'):
        name=node.findtext('identifier')
        if name and name.startswith('HP_'):
            x,_,z=map(float,node.findtext('transform/row2').split())
            across,height,along=map(float,node.findtext('transform/row3').split())
            result[name]=(across,along,x,z)+((height,) if with_height else ())
    return result


def supplemental():
    source=json.loads((STAGE/'content/offline_ships.json').read_bytes())['records']
    c=Converter.__new__(Converter)
    c.gp=json.loads(PARAMS.read_bytes())
    for name,row in source.items():
        if row.get('typeinfo',{}).get('type')=='Ship':
            obj=c.gp[row.get('$template',row.get('$base'))].copy()
            for k in row.get('$remove',[]):obj.pop(k,None)
            obj.update(row)
            obj.update(c.expand(row.get('$components',{})))
            c.gp[name]=obj
        else:
            c.gp[name]=row
    return c.gp


def main_slots(ship,rows,gp,layout):
    parts={str(gp[k]['id']):r['components'] for k,r in ship['ShipUpgradeInfo'].items()
           if isinstance(r,dict) and r.get('ucType') in ('_Hull','_Artillery') and 'components' in r}
    for hull,modules in sorted(rows.items()):
        body=parts[hull]
        model=ship[body['hull'][0]]['model']
        visual=layout(model)
        for module,mount in sorted(modules.items()):
            if 'launchers' in mount:continue
            ref=next(r for r in parts[module]['artillery'] if r in body['artillery'])
            ordered=[(name,g) for name,g in sorted(ship[ref].items()) if isinstance(g,dict) and g.get('ammoList')]
            key='/'.join((str(ship['id']),hull,module))
            check(len(ordered)==mount['count']<=32,(key,'main slot count'))
            slots=[]
            for idx,(name,g) in enumerate(ordered):
                check(mount['mountBarrels'][idx]==g['numBarrels'],(key,name,'main slot order'))
                check(name in visual,(key,name,'main slot missing'))
                across,along,x,z=visual[name]
                rotation=round(math.degrees(math.atan2(x,z)),3)
                check(g['rotationSpeed'][0]>0,(key,name,'turn rate'))
                slots.append([round(across,4),round(along,4),rotation,g['rotationSpeed'][0]]+
                             g['horizSector']+g.get('deadZone',[]))
            yield key,slots


def build(main=False):
    gp=supplemental()
    addon=json.loads((STAGE/'data/ship-extensions.json').read_bytes())
    base=json.loads((STAGE/'data/arena_battle.json').read_bytes())
    field='ships' if main else 'secondaries'
    catalog=dict(base[field],**addon['battle'][field])
    ships={str(o['id']):o for o in gp.values() if isinstance(o,dict) and 'ShipUpgradeInfo' in o and 'id' in o}
    legacy=legacy_nodes()

    @lru_cache(maxsize=None)
    def layout(model):
        slots={}
        path=PurePosixPath(model)
        for part in PARTS:
            file=path.stem+'_'+part+'_ports.visual'
            staged=CACHE/'resources'/path.parent/file
            slots.update(staged_nodes(staged) if staged.exists() else legacy.get(file.lower(),{}))
        return slots

    missing=[]
    result={}
    for sid,rows in sorted(catalog.items()):
        ship=ships[sid]
        if main:
            result.update(main_slots(ship,rows,gp,layout))
            continue
        hulls={str(gp[k]['id']):r['components'] for k,r in ship['ShipUpgradeInfo'].items()
               if isinstance(r,dict) and r.get('ucType')=='_Hull' and 'components' in r}
        for hull,slots in sorted(rows.items()):
            if not slots:continue
            components=hulls[hull]
            model=ship[components['hull'][0]]['model']
            visual=layout(model)
            ordered=[(name,g) for ref in components['atba'] for name,g in sorted(ship[ref].items())
                     if isinstance(g,dict) and g.get('ammoList')]
            check(len(ordered)==len(slots)<=32,(sid,hull,'visual count'))
            masks=[]
            for (name,g),slot in zip(ordered,slots):
                check(slot['barrels']==g['numBarrels'],(sid,hull,name,'slot order'))
                if name not in visual:
                    missing.append((ship['index'],model,name))
                    continue
                across,along,x,z=visual[name]
                if abs(across)<.01:across=0
                rotation=round(math.degrees(math.atan2(x,z)),3)
                masks.append([round(across,4),round(along,4),rotation]+g['horizSector']+g.get('deadZone',[]))
            result[sid+'/'+hull]=masks
    check(not missing,('Missing visual slots',len(missing),missing[:5]))
    print('Validated',len(catalog),'ships,',len(result),'layouts with',sum(map(len,result.values())),'slots')
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--main',action='store_true',help='Export hull and main module combinations')
    args=cli.parse_args()
    args.out.write_bytes(json.dumps(build(args.main),separators=(',',':'),sort_keys=True).encode('ascii'))
