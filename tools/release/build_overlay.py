"""Build the release overlay in a private directory, without touching either live client."""
from __future__ import print_function
import sys, os, json, hashlib, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT,'tools'))
import native_rts_controls as controls

stage = (os.path.abspath(sys.argv[1]) if len(sys.argv)>1 else
         os.path.join(ROOT,'server','state','superships','release'))
if not os.path.isdir(stage) or len(controls.PATCHES)!=26:
    raise ValueError('Missing output directory or XI controls')
markers = ('[XI QA]', '[XI display]', '[XI Integration]', 'xi-integration-test.xml', 'exercise_local_service')
if any(marker in source for marker in markers for source in controls.PATCHES.values()):
    raise ValueError('Test instrumentation is not allowed in the release overlay')
archive = controls.archive_bytes()
dest = os.path.join(stage, 'overlay.zip')
with open(dest+'.tmp','wb') as out:
    out.write(archive)
with zipfile.ZipFile(dest+'.tmp','r') as check:
    if check.testzip() or set(controls.PATCHES)-set(check.namelist()):
        raise ValueError('Incomplete local controls overlay')
    for key in controls.PATCHES:
        if any(marker in check.read(key) for marker in markers):
            raise ValueError('Lab-only module supplied')
if os.path.exists(dest):
    os.remove(dest)
os.rename(dest+'.tmp',dest)
with open(os.path.join(stage,'overlay.json'),'wb') as out:
    json.dump(dict(modules=sorted(controls.PATCHES),sha256=hashlib.sha256(archive).hexdigest()),out,indent=2)
print('Release controls:',len(controls.PATCHES),'modules,',len(archive),'bytes')

