"""Adapt the supplied 15.11 superships to the local 1219756 port and arena.

Run with Python 3 from this installation. Generated resources are staged outside
the live installation. Apply them with install_superships.py after validation.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import re
from pathlib import Path

from ship_asset_builder import (ROOT, SOURCE, CACHE, PARTS, MOUNT_FIELDS, RTS_PARKING,
                                paths_for, target_model, first_hull, check, write)
import arena_battle_export
import arena_air_export

DATA = ROOT/'server/data'
STAGE = CACHE/'package'
PARAMS = SOURCE/'research/rts-0712-params.full.json'
MODERN = SOURCE/'server/data/params-local.raw.json'
PERMANENT = 'PCEP121_Permo_11_lvl'
# Select compatible 0.7.12 parameter schemas. No geometry comes from these ships.
COMPATIBLE = {
    'PASA111':'PASA015', 'PJSA111':'PJSA017', 'PBSA111':'PASA015',
    'PGSB111':'PGSB110', 'PISB011':'PFSB110', 'PISC111':'PGSC110',
    'PRSB111':'PJSB018', 'PRSC111':'PRSC110', 'PRSD111':'PRSD110',
    'PWSD111':'PASD013',
}
HULL_COMPONENTS = ('hull',)+MOUNT_FIELDS
DECK_TYPES = ('_FlightControl','_DiveBomber','_TorpedoBomber','_Fighter')
PLAIN = (bool, int, float)
MAPPING = {'Europe':'Poland'}
ALIAS = {'PJSB111':'萨摩','PJSC021':'鞍马','PJSD111':'山雾','PJSA111':'赤龙',
         'PBSB111':'毁灭','PRSD111':'佐尔基','PZSD111':'昆明','PRSB111':'乌沙科夫海军上将'}


def encode(document):
    return (json.dumps(document,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode('ascii')


def read(path):
    return json.loads(path.read_bytes())


def stage_inputs():
    tech=read(DATA/'modern-tech-tree.json')['ships']
    ships={code:entry for code,entry in tech.items() if entry['group']=='superShip'}
    check(len(ships)==23 and all(v['tier']==11 for v in ships.values()),'Expected 23 XI ships')
    raw=MODERN.read_bytes()
    def get(key):
        token=b'"'+key.encode('ascii')+b'":{'
        # A module may appear inside multiple ShipUpgradeInfo tables before its definition.
        start=0
        while True:
            offset=raw.index(token,start)+len(token)-1
            value=json.JSONDecoder().raw_decode(raw[offset:offset+4194304].decode('utf8','ignore'))[0]
            if value.get('name')==key and 'id' in value:
                return value
            start=offset+1
    subset={}
    for code,spec in ships.items():
        ship=get(spec['name'])
        check(ship['id']==spec['id'] and ship['level']==11,code)
        subset[ship['name']]=ship
        for key in spec['modules']:
            subset[key]=get(key)
        for pos,entry in ship.items():
            if not isinstance(entry,dict):
                continue
            for key in entry.get('SwitchableModeArtilleryModule',{}).get('secondaryAmmoList',()):
                subset[key]=get(key)
            for hp,part in entry.items():
                if not hp.startswith('HP_') or not isinstance(part,dict):
                    continue
                for key in part.get('ammoList',()):
                    subset[key]=get(key)
    write(CACHE/'selected.json',encode(subset))
    write(CACHE/'permo.json',encode(get(PERMANENT)))
    return subset


def info(source):
    types=dict(source['typeinfo'])
    types['nation']=MAPPING.get(types['nation'],types['nation'])
    return types


def identity(source):
    return dict(name=source['name'],id=source['id'],index=source['index'],typeinfo=info(source))


def fields(current,source,skip=()):
    result={}
    for k,v in source.items():
        if k not in current or k in skip or v==current[k]:
            continue
        if isinstance(v,PLAIN) and isinstance(current[k],PLAIN):
            result[k]=v
        elif isinstance(v,list) and isinstance(current[k],list) and all(isinstance(x,PLAIN) for x in v):
            result[k]=v
    return result


def entries(ship,kind=None):
    for name,row in ship['ShipUpgradeInfo'].items():
        if isinstance(row,dict) and row.get('ucType') and (not kind or row['ucType']==kind):
            yield name,row


def get_parts(ship,kind):
    return list(dict.fromkeys(n for key,v in entries(ship) for n in v['components'].get(kind,[])))


def mounts(part):
    return [k for k in part if k.startswith('HP_') and isinstance(part[k],dict) and part[k].get('model')]


def data_source(dictionary, source, patch, drop=()):
    obj=dictionary
    for key in source:
        obj=obj[key]
    result=dict(obj)
    for key in drop:
        del result[key]
    result.update(patch)
    return result,{'$derive':list(source),'$set':patch,'$drop':list(drop)}


class Converter:
    def __init__(self):
        self.gp=read(PARAMS)
        self.stocks={v['index']:v for v in read(DATA/'ships.json').values()}
        self.tech=read(DATA/'modern-tech-tree.json')['ships']
        self.modern=read(CACHE/'selected.json')
        self.client=read(CACHE/'baseline-offline_ships.json')
        self.package=read(CACHE/'baseline-ship-extensions.json')
        self.records=self.client['records']
        self.models=read(CACHE/'assets-report.json')['models']
        self.orig=set(self.gp)
        self.objects={}
        self.sources=defaultdict(list)
        self.areas=defaultdict(list)
        self.hardpoints=defaultdict(list)
        self.compatibility={}
        self.used=set()
        self.server_armor={}
        self.package['superShips']={}
        for code,stock in self.stocks.items():
            if stock['level']<5 or stock['species']=='Submarine':
                continue
            ship=self.gp[stock['name']]
            for kind in HULL_COMPONENTS+('engine','fireControl'):
                for ref in get_parts(ship,kind):
                    node=ship[ref]
                    path=(ship['name'],ref)
                    self.sources[kind].append(path)
                    for hp in mounts(node):
                        self.hardpoints[kind].append(path+(hp,))
                    for k,v in node.items():
                        if isinstance(v,dict) and 'isJoint' in v and 'guns' in v:
                            self.areas[v['type']].append(path+(k,))

    def at(self,path):
        obj=self.gp
        for key in path:
            obj=obj[key]
        return obj

    def derive(self,source,patch,drop=()):
        return data_source(self.gp,source,patch,drop)[1]

    def expand(self,value):
        if isinstance(value,dict):
            if '$derive' in value:
                return data_source(self.gp,value['$derive'],self.expand(value['$set']),value['$drop'])[0]
            return {k:self.expand(v) for k,v in value.items()}
        return value

    def put(self,source,base,values,components=None,remove=()):
        name=source['name']
        check(name not in self.gp and name not in self.records,'Duplicate record '+name)
        row=identity(source)
        row.update(values)
        base_name=base['name']
        obj=dict(base)
        for k in remove:
            del obj[k]
        obj.update(row)
        record={'$template':base_name,**row}
        if components:
            record['$components']=components
            obj.update(self.expand(components))
        if remove:
            record['$remove']=list(remove)
        self.gp[name]=obj
        self.records[name]=record
        self.objects[name]=obj
        return obj

    def projectiles(self):
        available=defaultdict(list)
        for obj in self.gp.values():
            ti=obj.get('typeinfo',{})
            if ti.get('type')=='Projectile':
                available[ti.get('species'),obj.get('ammoType')].append(obj)
        for name,item in sorted(self.modern.items()):
            species=item['typeinfo']['species']
            if item['typeinfo']['type']!='Projectile' or species not in ('Artillery','Torpedo'):
                continue
            if name in self.gp:
                check(item['id']==self.gp[name]['id'],name)
                continue
            is_torp=species=='Torpedo'
            kind='torpedo' if is_torp else 'HE' if item['ammoType']=='CS' else item['ammoType']
            def rank(v):
                return (v.get('model')!=item.get('model') if is_torp else False,
                        v.get('isDeepWater',False)!=item.get('isDeepWater',False),
                        v['typeinfo']['nation']!=item['typeinfo']['nation'],
                        abs(v.get('bulletDiametr',0)-item.get('bulletDiametr',0)),v['name'])
            base=min(available[species,kind],key=rank)
            changes=fields(base,item,('ground','water','createDepthCharge','shellModelScale','useSpecialShellModel'))
            changes['ammoType']=kind
            if item['ammoType']=='CS':
                changes['burnProb']=0.
                changes['alphaPiercingHE']=item.get('alphaPiercingCS',item.get('alphaPiercingHE',0.))
            self.put(item,base,changes)

    def permo(self):
        obj=read(CACHE/'permo.json')
        base=self.gp['PCEP120_Permo_Upgr_10_lvl']
        self.put(obj,base,dict(costGold=obj['costGold']))
        self.package['items'][str(obj['id'])]=dict(kind='Permoflage',index=obj['index'],name=PERMANENT,
            canBuy=True,costCR=0,costGold=obj['costGold'],hidden=False)

    def part_base(self,base,kind,slot=0):
        choices=get_parts(base,kind)
        if choices:
            return (base['name'],choices[min(slot,len(choices)-1)])
        return max(self.sources[kind],key=lambda p:(self.gp[p[0]]['level'],
                   self.gp[p[0]]['typeinfo']['nation']==base['typeinfo']['nation'],p))

    def hit_location(self,path,source):
        old=self.at(path)
        patch=fields(old,source)
        if 'splashBoxes' in source:
            patch['splashBoxes']=source['splashBoxes']
        for key in ('guns','parentHL'):
            if key in old and key in source:
                patch[key]=source[key]
        return self.derive(path,patch)

    def hull(self,path,source):
        old=self.at(path)
        attrs=fields(old,source,('deckHeight','burnNodes','shipBodySunkDifferenceCoeff',
                                'shipBodySunkStartMassCoeff','shipPartSunkDifferenceCoeff',
                                'shipPartSunkStartMassCoeff','sinkTime','sinkStartTime','numOfParts'))
        attrs.update(armor=source['armor'],model=target_model(source['model']),customMiscs={})
        check(attrs['model'] in self.models,attrs['model'])
        remap=self.models[attrs['model']].get('materialMap',{})
        attrs['armor']={str(remap.get(k,k)):v for k,v in source['armor'].items()}
        check(len(attrs['armor'])==len(source['armor']) and all(int(k)&65535<=110 for k in attrs['armor']),path)
        attrs['burnNodes']=[[q[0]]+list(v)+[q[4]] for v,q in zip(source['burnNodes'],old['burnNodes'])]
        check(len(attrs['burnNodes'])==len(source['burnNodes']),path)
        drop=[]
        for name,row in old.items():
            if isinstance(row,dict) and 'armorCoeff' in row and name not in source:
                drop.append(name)
        for name,row in source.items():
            if not isinstance(row,dict) or 'armorCoeff' not in row:
                continue
            ref=path if name in old else next(r for r in self.sources['hull'] if name in self.at(r))
            attrs[name]=self.hit_location(ref+(name,),row)
        return self.derive(path,attrs,drop)

    def mount(self,kind,path,tag,unit):
        oldpart=self.at(path)
        candidates=mounts(oldpart)
        def score(ref):
            obj=self.at(ref)
            return (obj['typeinfo']['species']!=unit['typeinfo']['species'],
                    obj.get('numBarrels')!=unit.get('numBarrels'),
                    abs(obj.get('barrelDiameter',0)-unit.get('barrelDiameter',0)),
                    ref[-1]!=tag,ref)
        paths=[path+(n,) for n in candidates] or self.hardpoints[kind]
        origin=min(paths,key=score)
        old=self.at(origin)
        changes=fields(old,unit,('miscFilter','angle'))
        changes.update(identity(unit))
        changes['model']=target_model(unit['model'])
        check(changes['model'] in self.models,changes['model'])
        # Do not inherit the historical template's ship-specific joint names.
        if 'gunNode' in old:
            changes['gunNode']=unit.get('gunNode','')
        if 'linkedGunName' in old:
            changes['linkedGunName']=unit.get('linkedGunName')
        if 'deadMesh' in old:
            changes['deadMesh']=changes['model']
        if 'ammoList' in unit:
            ammo=unit['ammoList']
            check(all(a in self.gp for a in ammo),ammo)
            changes['ammoList']=ammo
            self.used.update(ammo)
        for key in ('deadZone','armor','torpedoAngles','shootSector'):
            if key in old and key in unit:
                changes[key]=unit[key]
        for key,part in old.items():
            if key.startswith('HitLocation') and key in unit and isinstance(part,dict):
                changes[key]=self.hit_location(origin+(key,),unit[key])
        return self.derive(origin,changes)

    def part(self,kind,path,source,carrier):
        if kind=='hull':
            return self.hull(path,source)
        old=self.at(path)
        if kind=='airArmament' and carrier:
            deck={n:self.hit_location(path+(n,),source[n]) for n in ('fdck','hangar_1')
                  if n in source and n in old}
            deck['deckPlaceCount']=RTS_PARKING[self.current_code][0]
            return self.derive(path,deck)
        changes=fields(old,source)
        drop=mounts(old)+[k for k,v in old.items() if isinstance(v,dict) and 'isJoint' in v]
        for tag in mounts(source):
            changes[tag]=self.mount(kind,path,tag,source[tag])
        active=set()
        for key,area in source.items():
            if not isinstance(area,dict) or 'isJoint' not in area or 'guns' not in area or 'bubble' in key.lower():
                continue
            names=[name for name in area['guns'] if name in changes and name not in active]
            bases=self.areas[area['type']]
            origin=max(bases,key=lambda ref:(ref[:2]==path,self.at(ref)['isJoint']==area['isJoint'],
                                             self.gp[ref[0]]['level'],ref))
            by_range=defaultdict(list)
            for tag in names:
                by_range[source[tag]['antiAirAuraDistance']].append(tag)
            for i,(_,members) in enumerate(sorted(by_range.items())):
                active.update(members)
                changes[key if not i else key+'_'+str(i)]=self.derive(origin,{'guns':members,'isJoint':area['isJoint']})
        return self.derive(path,changes,sorted(set(drop)-set(changes)))

    def compatible_upgrades(self):
        """Allow each XI hull by name, leaving the stock level lists intact."""
        allowed = defaultdict(list)
        specials = {'PCM036':'speedBoosters','PCM037':'smokeGenerator','PCM038':'scout',
                    'PCM040':'airDefenseDisp','PCM041':'sonar','PCM042':'rls'}
        for sid, spec in self.package['superShips'].items():
            ship = self.package['port'][sid]
            hull = self.gp[ship['name']]
            abilities = {self.gp[ref][variant]['consumableType']
                         for slot in hull['ShipAbilities'].values() for ref,variant in slot['abils']}
            slots = set()
            for name, item in self.gp.items():
                if item.get('typeinfo',{}).get('type')!='Modernization' or item['slot']<0:
                    continue
                code = item['index']
                if ship['name'] in item['excludes']:
                    continue
                if code in specials:
                    if specials[code] not in abilities:
                        continue
                else:
                    if not (10 in item['shiplevel'] and ship['species'] in item['shiptype'] and
                            ship['nation'] in item['nation'] and ship['group'] in item['group']):
                        continue
                    if code in ('PCM012','PCM019') and not get_parts(hull,'atba'):
                        continue
                    if code=='PCM014' and not get_parts(hull,'torpedoes'):
                        continue
                    if code=='PCM033' and ship['nation']=='USA' and ship['species']=='Battleship':
                        continue
                    if code=='PCM015' and ((ship['nation']=='USA' and ship['species']=='Battleship')
                                          or spec['schema'] in item['excludes']):
                        continue
                    if code=='PCM024' and spec['schema'] in item['excludes']:
                        continue
                allowed[name].append(ship['name'])
                slots.add(item['slot'])
            check(slots==set(range(6)),(sid,slots))
        self.client['xiUpgrades'] = self.package['xiUpgrades'] = {
            key:sorted(value) for key,value in allowed.items()}

    def surface_abilities(self,base):
        # The modern 'fake' launch pad is metadata for an off-map effect. Do not
        # give a 1219756 ship an empty catapult or attach a plane to a missing
        # hardpoint. Keep all non-plane options (e.g. radar) in native order.
        root=(base['name'],'ShipAbilities')
        slots=base['ShipAbilities']
        rows=[]
        for slot in sorted(slots.values(),key=lambda r:r['slot']):
            keep=[[key,variant] for key,variant in slot['abils']
                  if self.gp[key][variant]['consumableType'] not in ('scout','fighter')]
            if keep:
                rows.append(keep)
        rows.extend([[] for _ in range(len(slots)-len(rows))])
        changed={k:self.derive(root+(k,),{'abils':rows[v['slot']]}) for k,v in slots.items()
                 if rows[v['slot']]!=v['abils']}
        return self.derive(root,changed),[[self.gp[n]['id'] for n,v in row] for row in rows]

    def upgrades(self,base,ship):
        costs=ship['ShipUpgradeInfo']
        root=(base['name'],'ShipUpgradeInfo')
        changes={k:costs[k] for k in ('costCR','costXP','costSaleGold','costGold')}
        removed=[name for name,_ in entries(base)]
        modules={}
        for name,row in entries(ship):
            kind=row['ucType']
            opts=list(entries(base,kind))
            old_key,former=next(((k,v) for k,v in opts if not v['prev']),opts[0])
            if kind in DECK_TYPES:
                # The 0.7.12 ship entity owns RTS squadrons. Retain compatible native
                # air groups and flight controls, with the XI ship's own unit IDs.
                refs=former['components']
            else:
                refs={k:v for k,v in row['components'].items() if k in HULL_COMPONENTS+('engine','fireControl')}
            if 'airArmament' in refs:
                refs['airArmament']=[k for k in refs['airArmament'] if ship[k].get('launchpadType')!='fake']
            changes[name]=self.derive(root+(old_key,),dict(components=refs,prev=row['prev'],nextShips=[]))
            unit=self.modern[name]
            check(unit['ucType']==kind,name)
            self.put(unit,self.gp[old_key],dict(costCR=unit['costCR'],costXP=unit['costXP']))
            modules[str(unit['id'])]=dict(name=name,costCR=unit['costCR'],costXP=unit['costXP'],
                prev=self.modern[row['prev']]['id'] if row['prev'] else 0,type=kind,nextShips=[])
        return self.derive(root,changes,removed),modules

    def ship(self,code):
        self.current_code=code
        spec=self.tech[code]
        src=self.modern[spec['name']]
        sid=str(src['id'])
        parent,=spec['parents']
        schema=COMPATIBLE.get(code,parent)
        stock=self.stocks[schema]
        base=self.gp[stock['name']]
        species=src['typeinfo']['species']
        carrier=species=='AirCarrier'
        check(species==stock['species'],code)
        upgrades,modules=self.upgrades(base,src)
        components={'ShipUpgradeInfo':upgrades}
        abilities=stock['abilities']
        if any(src[key].get('launchpadType')=='fake' for key in get_parts(src,'airArmament')):
            components['ShipAbilities'],abilities=self.surface_abilities(base)
        preserved=set()
        for key,row in entries(base):
            if row['ucType'] in DECK_TYPES and not row['prev']:
                preserved.update(n for v in row['components'].values() for n in v)
        for kind in HULL_COMPONENTS+('engine','fireControl'):
            for i,ref in enumerate(get_parts(src,kind)):
                if kind=='airArmament' and src[ref].get('launchpadType')=='fake':
                    continue
                components[ref]=self.part(kind,self.part_base(base,kind,i),src[ref],carrier)
        old_refs={ref for key,row in entries(base) for names in row['components'].values() for ref in names}
        remove=sorted(old_refs-preserved-set(components))
        changes={k:src[k] for k in ('level','maxEquippedFlags','isPaperShip','canEquipCamouflage',
                                     'steerAngle','steerDist','flagsScale','nationFlagScale','navalFlag')}
        if src['typeinfo']['nation']=='Europe':
            changes['navalFlag']='poland'
        changes.update(group='upgradeable',groupCustom={},permoflages=[PERMANENT],nativePermoflage='')
        components['battleLevels']={'PVP':[11],'COOPERATIVE':[11]}
        obj=self.put(src,base,changes,components,remove)
        ship=dict(abilities=abilities,costCR=spec['credits'],costXP=spec['xp'],costGold=0,
                  name=src['name'],index=code,group=changes['group'],level=11,nation=info(src)['nation'],
                  maxEquippedFlags=src['maxEquippedFlags'],species=species,modules=modules,
                  permoflages=[self.gp[PERMANENT]['id']])
        self.package['port'][sid]=ship
        self.package['items'][sid]=dict(kind='Ship',maxFlags=ship['maxEquippedFlags'],camo=True)
        mpath=paths_for(src)
        models=[target_model(f) for f in mpath]
        files=[]
        for model in models:
            record=self.models[model]
            check(record['source'] in mpath,model)
            files.extend([model,model[:-6]+'.primitives',model[:-6]+'.visual'])
            if model[:-6].split('_')[-1] in PARTS:
                files.extend([model[:-6]+'_ports.model',model[:-6]+'_ports.visual'])
        self.package['assets'][sid]=sorted(files)
        native=self.tech[parent]
        data=dict(schema=base['name'],parent=parent,predecessor=native['native'] or native['historical'],
                  title=spec['title'],alias=ALIAS.get(code,''),hull=models[0],
                  shipName=src['name'].split('_',1)[-1].replace('_',' '))
        burst=src.get('A_Artillery',{}).get('SwitchableModeArtilleryModule')
        if burst:
            data['burst']=dict(burst)
            if burst.get('secondaryAmmoList'):
                items=[self.gp[key] for key in burst['secondaryAmmoList']]
                data['burst']['alternate']=[[r['id'],r['bulletSpeed'],0,0] for r in items]
        commands=src.get('A_Specials',{}).get('RageMode')
        if commands:
            data['instructions']=commands
        if native['native']:
            predecessor=self.stocks[parent]['modules']
            data['prerequisiteModules']=[mid for mid in spec['parents'][parent] if str(mid) in predecessor]
        self.package['superShips'][sid]=data
        for name,row in entries(obj,'_Hull'):
            h=obj[row['components']['hull'][0]]
            mid=str(self.gp[name]['id'])
            self.package['arena']['health'][sid]={mid:int(h['health'])}
            self.package['arena']['motion'][sid]={mid:[float(h[k]) for k in ('maxSpeed','turningRadius','rudderTime')]}
            model=h['model']
            binary=(CACHE/'resources'/model.replace('.model','.primitives')).read_bytes()
            armor=read_sections(binary)['CM_PA_united.armor']
            check(hashlib.sha256(armor).hexdigest()==self.models[model]['armorSha256'],model)
            digest=hashlib.sha256(model.encode()).hexdigest()
            write(STAGE/'data/armor'/(digest+'.armor'),armor)
        return obj

    def add_spread(self,old,battle):
        """Keep unrelated fields and IDs, including old AA ordering and local variants."""
        base_ids={sid:str(self.gp[self.records[row['name']]['$base']]['id'])
                  for sid,row in self.package['port'].items() if sid not in self.package['superShips']}
        for catalog in (old,self.package['battle']):
            for sid,hulls in catalog['ships'].items():
                source=battle['ships'][base_ids.get(sid,sid)]
                for hull,options in hulls.items():
                    for mid,gun in options.items():
                        if 'mountBarrels' in gun:
                            actual=source[hull][mid]
                            check(gun['mountBarrels']==actual['mountBarrels'],(sid,mid))
                            gun['dispersion']=actual['dispersion']
                            gun['fireControl']=actual['fireControl']
            for sid,hulls in catalog['secondaries'].items():
                source=battle['secondaries'][base_ids.get(sid,sid)]
                for hull,guns in hulls.items():
                    check(len(guns)==len(source[hull]),(sid,hull))
                    for gun,src in zip(guns,source[hull]):
                        check(gun['ammo']==src['ammo'],(sid,hull))
                        gun['dispersion']=src['dispersion']
        write(STAGE/'data/arena_battle.json',encode(old))

    def build(self):
        self.projectiles()
        self.permo()
        for code,spec in sorted(self.tech.items()):
            if spec['group']=='superShip':
                self.ship(code)
        self.compatible_upgrades()
        ships=self.package['superShips']
        ids=[v['id'] for v in self.records.values()]
        check(len(ids)==len(set(ids)),'Duplicate extension IDs')
        if (CACHE/'legacy-check.json').is_file():
            existing=set(read(CACHE/'legacy-check.json')['ids'])
            check(not existing.intersection(o['id'] for o in self.objects.values()),'Unexpected client overlap')
        old=read(DATA/'arena_battle.json')
        battle=arena_battle_export.export(self.gp)
        original=read(PARAMS)
        stock_mods={str(entry['id']) for entry in original.values() if 'id' in entry}
        for key,values in battle['fittingModifiers'].items():
            if key in stock_mods:
                old['fittingModifiers'][key]=values
        for tag,rows in battle.items():
            if tag=='weatherRules':
                continue
            additions={key:v for key,v in rows.items() if key not in old[tag]}
            if additions:
                self.package['battle'].setdefault(tag,{}).update(additions)
        for sid in ships:
            for hull in self.package['battle']['ships'].get(sid,{}).values():
                for unit in hull.values():
                    if len(unit['ammo'])<2 or unit['ammoTypes'][0]!='torpedo':
                        continue
                    by_id={r['id']:r for r in self.objects.values()}
                    unit['ammoPower']=[int(round(by_id[key]['alphaDamage']/3.+by_id[key]['damage']))
                                       for key,_,_,_ in unit['ammo']]
        self.add_spread(old,battle)
        air=arena_air_export.export(self.gp)
        for sid in ships:
            check(sid in self.package['battle']['armor'] and self.package['battle']['antiAir'][sid],sid)
            if self.package['port'][sid]['species']=='AirCarrier':
                self.package['air'][sid]=air[sid]
        tree=read(DATA/'modern-tech-tree.json')
        for entry in tree['ships'].values():
            if entry['group']=='superShip':
                entry['scope']=entry['species']
        write(STAGE/'data/modern-tech-tree.json',encode(tree))
        from azur_bundles import parameters
        parameters(self.client, self.package)
        payload=encode(self.client)
        self.package['clientSha256']=hashlib.sha256(payload).hexdigest()
        write(STAGE/'content/offline_ships.json',payload)
        write(STAGE/'data/ship-extensions.json',encode(self.package))
        print('XI ships',len(ships),'entries',len(self.objects),'air groups',len(set(ships)&set(air)),
              'burst',sum('burst' in r for r in ships.values()),'instructions',sum('instructions' in r for r in ships.values()))
        return self.package


def read_sections(data):
    import struct
    check(data[:4]==b'eN\xa1B','Expected primitives')
    end=len(data)-4
    off=end-struct.unpack_from('<I',data,end)[0]
    start=4
    sections={}
    while off<end:
        size,n=struct.unpack_from('<I16xI',data,off)
        off+=24
        key=data[off:off+n].decode()
        off+=(n+3)&~3
        sections[key]=data[start:start+size]
        start+=(size+3)&~3
    check(off==end,'Invalid primitives')
    return sections


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--select',action='store_true')
    args=cli.parse_args()
    if args.select:
        stage_inputs()
    else:
        Converter().build()

