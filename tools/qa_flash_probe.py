"""Install/remove one exact reversible Flash callback diagnostic override."""
import hashlib
import json
import os
import sys
from native_rts_controls import ROOT,BUILD
DEST = os.path.join(BUILD,'res_mods/0.7.12.0/gui/flash/gameloading.swf')
MANIFEST = os.path.join(ROOT,'server/state/qa-flash-probe-installed.json')


def install():
    if os.path.exists(DEST) or os.path.exists(MANIFEST):
        raise ValueError('Existing Flash override must be reviewed')
    data = open(os.path.join(ROOT,'server/state/gameloading-probe.swf'),'rb').read()
    if len(data)<100000 or data[:3] not in ('CWS','FWS','ZWS'):
        raise ValueError('Missing compiled Flash diagnostic')
    if not os.path.isdir(os.path.dirname(DEST)):
        os.makedirs(os.path.dirname(DEST))
    with open(DEST,'wb') as stream:
        stream.write(data)
    json.dump(dict(path=DEST,sha256=hashlib.sha256(data).hexdigest()),open(MANIFEST,'wb'),indent=2)


def remove():
    record = json.load(open(MANIFEST,'rb'))
    allowed = [DEST,os.path.join(BUILD,'res_mods/0.7.12.0/gui/flash/battle_new.swf')]
    if record['path'] not in allowed or hashlib.sha256(open(record['path'],'rb').read()).hexdigest()!=record['sha256']:
        raise ValueError('Flash diagnostic changed; preserve for review')
    os.remove(record['path'])
    os.remove(MANIFEST)


if __name__=='__main__':
    {'install':install,'remove':remove}[sys.argv[1]]()
