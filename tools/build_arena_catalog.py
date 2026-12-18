"""Collect native model HUD health values from the provided 1219756 dump."""
import json
import sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
source=Path(sys.argv[1]) if len(sys.argv)>1 else root/'inputs/research/rts-0712-params.full.json'
params=json.loads(source.read_text(encoding='utf8'))
out={}
motion={}
for name,ship in params.items():
    if ship.get('typeinfo',{}).get('type')!='Ship':continue
    hp={}
    for key,row in ship['ShipUpgradeInfo'].items():
        if not isinstance(row,dict) or row.get('ucType')!='_Hull':continue
        hulls=row.get('components',{}).get('hull',[])
        if not hulls:continue
        hull=ship[hulls[0]]
        mid=str(params[key]['id'])
        hp[mid]=int(hull['health'])
        motion.setdefault(str(ship['id']),{})[mid]=[float(hull[k]) for k in ('maxSpeed','turningRadius','rudderTime')]
    if hp:out[str(ship['id'])]=hp
# 00_CO_ocean/space.ubersettings has Default, Storm and Cloudy, no Sunny.
assert len(out)>=350 and params['PCOW003_Cloudy']['id']==4291086256
(root/'server/data/arena.json').write_text(json.dumps(dict(health=out,motion=motion,weather=params['PCOW003_Cloudy']['id']),
    sort_keys=True,separators=(',',':')),encoding='ascii')
print('Ships with a native HUD configuration',len(out))
