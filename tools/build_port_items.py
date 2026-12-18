"""Extract the 1219756 dock compatibility and price subset from local GameParams JSON."""
import json,sys
from pathlib import Path
out=Path(__file__).resolve().parents[1]/'server'/'data'
gp=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
items={}
for name,v in gp.items():
    t=v.get('typeinfo',{})
    kind=t.get('type')
    if kind not in ('Ability','Modernization','Exterior','DogTag','Ship'):continue
    if kind=='Ship':
        items[v['id']]=dict(kind='Ship',maxFlags=v['maxEquippedFlags'],camo=v['canEquipCamouflage'])
        continue
    row={k:v[k] for k in ('index','group','ships','excludes','shiptype','shiplevel','slot','nation','itemType','freeOfCharge','canBuy','hidden') if k in v}
    row.update(name=name,kind=t['species'] if kind in ('Exterior','DogTag') else kind,
               costCR=max(0,v.get('costCR',0)),costGold=max(0,v.get('costGold',0)))
    items[v['id']]=row
(out/'items.json').write_text(json.dumps(items,sort_keys=True,separators=(',',':')),encoding='utf8')
