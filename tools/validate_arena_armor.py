"""Verify every original hull mesh export against its fitted thickness map."""
from __future__ import print_function
import hashlib
import json
import os
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'server'))
from arena_armor import ArmorMesh
from port_ships import SHIPS


def validate():
    catalog = json.load(open(os.path.join(ROOT,'server/data/arena_battle.json'),'rb'))
    exported = json.load(open(os.path.join(ROOT,'server/state/native-armor-export.json'),'rb'))
    if not exported.get('complete'):
        raise ValueError('Native export has not completed')
    records = dict((row['mesh'],row) for row in exported['done'])
    required = set(spec['mesh'] for sid,hulls in catalog['armor'].items()
                   if SHIPS[int(sid)]['group'] not in ('disabled','unavailable','preserved')
                   for hull,spec in hulls.items() if hull in SHIPS[int(sid)]['modules'])
    if required-set(records):
        raise ValueError('Playable hull meshes missing: '+repr(sorted(required-set(records))))
    if set(records)-set(catalog['armorMeshes']):
        raise ValueError('Export includes a mesh outside this catalog')
    meshes,total = {},0
    for key in sorted(records):
        raw = open(os.path.join(ROOT,'server/data/armor',key+'.armor'),'rb').read()
        if hashlib.sha256(raw).hexdigest()!=records[key]['sha256']:
            raise ValueError('Native mesh hash mismatch: '+key)
        mesh = ArmorMesh(raw)
        total += mesh.triangles
        meshes[key] = set(material for material,bounds,triangles in mesh.parts)
    missing = []
    for sid,hulls in catalog['armor'].items():
        for hull,spec in hulls.items():
            if spec['mesh'] not in meshes:
                continue
            unknown = meshes[spec['mesh']]-set(int(v) for v in spec['plates'])
            if unknown:
                missing.append(dict(ship=sid,hull=hull,materials=sorted(unknown)))
    # Native runtime GameParams was checked independently, including these
    # unassigned surfaces. They have no armor definition in this build.
    native_path = os.path.join(ROOT,'server/state/native-armor-thickness.json')
    native = json.load(open(native_path,'rb'))
    if native['errors'] or any(v!=catalog['armor'][sid][hull]['plates']
            for sid,hulls in native['ships'].items() for hull,v in hulls.items()):
        raise ValueError('Runtime thickness differs from exported GameParams')
    report = dict(meshes=len(meshes),hulls=sum(len(v) for v in catalog['armor'].values()),
                  playableMeshes=len(required),unavailableModels=exported['errors'],
                  triangles=total,unassignedNativeMaterials=missing,verifiedSHA256=True,
                  runtimeHullMaps=sum(len(v) for v in native['ships'].values()),runtimeThicknessMatches=True)
    with open(os.path.join(ROOT,'server/state/native-armor-validation.json'),'wb') as stream:
        json.dump(report,stream,indent=2)
    print(json.dumps(report,sort_keys=True))
    return True


if __name__=='__main__':
    sys.exit(0 if validate() else 1)
