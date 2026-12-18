from pathlib import Path
import os, hashlib, re, json
root=Path(__file__).resolve().parents[1]/'server'
files={}
for manifest in Path(os.environ['WWS0712_STOCK']).glob('manifest_*.txt'):
    for line in manifest.read_text('utf-8-sig').splitlines():
        m=re.fullmatch(r'\s*(\d+)\s+\d+\s+([\da-fA-F]{40})\s+\d+\s+(.+?)\s*',line)
        if m and int(m[2],16) and (m[3].startswith(('bin\\1219756\\','res_packages\\')) or m[3]=='steam_api.dll'):
            files[m[3]]=(int(m[1]),m[2].lower())
if len(files)!=356:raise SystemExit('Missing or incomplete 1219756 manifest')
errors=[]
overrides=[]
browser=root/'state/port-browser'
for name,(size,digest) in files.items():
    p=root/'client'/name
    if name.lower()==r'bin\1219756\res\scripts.zip' and p.is_file() and (browser/'installed.json').is_file():
        settings=json.loads((browser/'installed.json').read_text('utf8'))
        with p.open('rb') as f:current=hashlib.file_digest(f,'sha256').hexdigest()
        if current==settings['sha256'] and settings['local']=='http://127.0.0.1:20714/':
            p=browser/'before.zip'
            overrides.append(dict(file=name,entry=settings['entry'],sha256=current,backup=p.name))
    if not p.is_file() or p.stat().st_size!=size:
        errors.append(name)
        continue
    with p.open('rb') as f:
        if hashlib.file_digest(f,'sha1').hexdigest()!=digest: errors.append(name)
report=dict(files=len(files),bytes=sum(size for size,_ in files.values()),failed=errors,packages=sum(k.endswith('.pkg') for k in files),localOverrides=overrides)
print(report)
(root/'state'/'client-verification.json').write_text(json.dumps(report,indent=2))
if errors or len(files)!=356: raise SystemExit(1)
