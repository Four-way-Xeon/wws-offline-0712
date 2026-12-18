"""Exercise the final installer in a new private folder, never on the user's desktop or profile."""
from pathlib import Path
import os, sys, re, time, subprocess, shutil, zipfile, json, hashlib, uuid, collections
from pack_offline import (BASE,ROOT,OUT,STAGE,SRC,BIN,CLIENT,MOD,HERE,PAYLOAD,read,clean,filehash,require,sha,
                          guide,collect_art,base_files,Packages,xi_files)
FOLDER='WWS-Offline-0712'
EXE=OUT/'Candidate.exe'
QA=OUT/'Check.exe'
FLAG='.run-install-tests'
LOG=OUT/'verification.log'
destination=ROOT.parent/'离线测试 0712'
def output(*args):
    print(*args,flush=True)
    with LOG.open('a',encoding='utf8') as log:print(*args,file=log)
def call(cmd,work=OUT):
    env=os.environ.copy()
    env.pop('WWS0712_UI_TEST',None)
    p=subprocess.run([str(s) for s in cmd],cwd=work,env=env,capture_output=True)
    raw=p.stdout+p.stderr
    try:txt=raw.decode('utf8')
    except UnicodeDecodeError:txt=raw.decode('mbcs','replace')
    if p.returncode:
        output(txt[-3200:])
        raise ValueError('Test process exited '+str(p.returncode))
    return txt
def private(root):
    require(destination.is_dir() and not destination.is_junction() and (destination/FLAG).is_file(),'Private QA root missing')
    require(root.resolve().parent==destination.resolve() and not root.exists(),root)
    root.mkdir()
    (root/FLAG).touch(exist_ok=False)
def audit_payload():
    audit=read(OUT/'audit.json')
    head=(OUT/'Setup.exe').read_bytes()
    with EXE.open('rb') as f:
        require(f.read(len(head))==head and head[:2]==b'MZ','Wrong installer stub')
        require(hashlib.file_digest(f,'sha256').hexdigest()==audit['hash']==filehash(PAYLOAD),'Unexpected installer data')
    require('蟑螂锅锅'.encode('utf-16-le') in head and '完全免费'.encode('utf-16-le') in head,'Missing installer notice')
    require(all(x not in head for x in (b'CheckPackage',b'TestUpdate',b'.run-install-tests',b'TEST-ONLY')),'Internal QA mode shipped')
    for scale in (100,125,150,200):
        for name in ('preview','upgrade'):
            require((OUT/('%s-%s.png'%(name,scale))).stat().st_size>50000,'Missing preview')
    with zipfile.ZipFile(EXE) as archive:
        names=archive.namelist()
        require(len(set(n.casefold() for n in names))==len(names),'Duplicate archive entry')
        rows=[r.split('\t') for r in archive.read('_meta/manifest.tsv').decode('utf8').splitlines()]
        require(collections.Counter(r[0] for r in rows)==audit['files'],'Manifest length')
        base={r[1]:(int(r[2]),r[3]) for r in rows if r[0]=='B'}
        require(base_files()==base,'Original game files differ')
        from update_20261216 import META,ALT
        require({r[1] for r in rows if r[0]=='A'} | {r[4]for r in rows if r[0]=='P'} | META |
                {'_meta/manifest.tsv','_meta/overlay.json'} == set(names),'Unlisted payload')
        updates=[s.split('\t')for s in archive.read('_meta/upgrade.tsv').decode().splitlines()]
        before=dict(s.split('\t')for s in archive.read('_meta/previous.tsv').decode().splitlines())
        added={r[1]:r for r in rows if r[0] in ('A','P')}
        require(len(updates)==len(before)==audit['upgrade']['count'] and set(before)=={r[1]for r in updates},'Upgrade manifest length')
        require(sum(v=='-'for v in before.values())==audit['upgrade']['added'],'Upgrade additions')
        require(all(r[:4]==added[r[1]][:4] and (r[0]=='A' or r[4] in names) for r in updates),'Divergent update target')
        require([r[1]for r in updates if r[0]=='P' and r[4]==ALT]==[CLIENT+MOD+'scripts.zip'],'Missing overlay delta')
        require(archive.read('离线端说明.txt')==guide(),'Guide differs')
        for path,data in xi_files():
            require(archive.read(CLIENT+MOD+path)==data, 'Incorrect XI resource '+path)
        tables=[r for r in rows if r[0]=='P' and len(r)==10]
        require(len(tables)==1 and tables[0][1]==CLIENT+MOD+'camouflages.xml' and
                tables[0][3]==filehash(STAGE/'camouflages.xml') and
                tables[0][1] not in names, 'Unexpected paint delta')
        require({n for n in names if n.lower().endswith('.swf')}==
                {CLIENT+MOD+'PnFMods/OfflineXI/Main.swf',CLIENT+MOD+'gui/flash/xi_ship_row.swf'}, 'Unexpected mod movie')
        require(any(r[0]=='P' and r[1]==CLIENT+MOD+'gui/battle_elements.xml' and
                    r[3]==filehash(STAGE/'gui/battle_elements.xml') for r in rows), 'Missing XI layout patch')
        require(archive.read('_meta/overlay.json') and not any(
           n.endswith(('.pdb','.bak','.log','.pem','.pubkey','.sqlite','.sqlite3','.pkg','.pyc','.zip','.dmp','.mdmp','.lnk','.db','.reg'))
           or n.startswith(('server/saves/','server/network-sessions/','server/state/','_lab/','tests/'))
           or any(part in n.casefold() for part in ('worldofwarships.exe','native-bootstrap.json','/profile/','preferences.xml','/gameplay/qa/','/login.xml','/loginapp.pubkey','/cef/','/idx/','/res/','/offline_xi.swf'))
           for n in names),'Unexpected base game, state or private file in archive')
        require(all(not n.startswith(CLIENT) or n.startswith(CLIENT+MOD) for n in names),'Bundled stock client')
        key={k.lower() for k in collect_art()}
        stock=Packages(BASE,'1219756',('vehicles','system_data','basecontent','spaces_dock'))
        assets=stock.get('content/assets.bin').lower()
        references=0
        # Match each loadable reference against distributed contents or the user's unmodified client.
        forbidden=[s.encode() for s in ('@local.test','registration-check','xi-check@',Path.home().name.lower(),'c:\\users\\',str(ROOT).lower(),ROOT.as_posix().lower())]
        allhashes={r[1]:r[3] for r in rows if r[0]=='A'}
        for name in names:
            clean(name)
            raw=archive.read(name) # CRC is checked by ZipFile
            if name in allhashes:require(sha(raw)==allhashes[name],name)
            if name.endswith(('.visual','.model','.mfm')):
                for m in re.finditer(rb'<(\w+)>(content/gameplay/[^<\r\n]+)</',raw):
                    path=m[2].decode().lower()+{b'nodefullVisual':'.visual',b'parent':'.model'}.get(m[1],'')
                    require(path in key or path in stock or (path.endswith('.mfm') and Path(path).name.encode() in assets),path)
                    references+=1
                if name.endswith('.visual') and (b'<geometry>' in raw or b'<vertices>' in raw):
                    require(name[:-7]+'.primitives' in allhashes,name)
            if name.endswith(('.dds','.primitives','.png','.splash')):continue
            data=raw.lower()
            require(all(x not in data and x.decode().encode('utf-16-le') not in data for x in forbidden),name)
        output('Archive SHA-256 verified. Entries',len(names),'references checked',references,'stock package bytes excluded',audit['base_size'])
        return rows
def check_install(lab,rows):
    folder=lab/FOLDER
    expected={CLIENT+r[1] if r[0]=='B' else r[1]:r for r in rows}
    generated={'.offline-0712','server/state/native-rts-controls-installed.json'}
    actual={f.relative_to(folder).as_posix() for f in folder.rglob('*') if f.is_file()}
    require(actual==set(expected)|generated,('Wrong output set',list(actual-set(expected)-generated)[:3],list(set(expected)-actual)[:3]))
    hardlinks=0
    for name,row in expected.items():
        f=folder/name
        require(not f.is_symlink() and f.stat().st_size==int(row[2]),name)
        if row[3]=='-':
            require(os.path.samefile(f,BASE/row[1]),name)
            hardlinks+=1
        else:
            if row[0]=='B':require(not os.path.samefile(f,BASE/row[1]),name)
            require(filehash(f)==row[3],name)
    require(hardlinks==89,'Wrong package count')
    require((folder/'.offline-0712').read_text().strip().splitlines()[1]==filehash(PAYLOAD),'Wrong install marker')
    require(not list((folder/'server/saves').iterdir()),'Non-empty saves')
    info=read(folder/'server/state/native-rts-controls-installed.json')
    require(Path(info.pop('path'))==folder/CLIENT/MOD/'scripts.zip','Unexpected path in installed metadata')
    require(info==read(OUT/'overlay.json'),'Incorrect overlay')
    require(filehash(folder/CLIENT/MOD/'scripts.zip')==filehash(OUT/'overlay.zip'),'Control archive')
    require(filehash(folder/CLIENT/BIN/'res/scripts.zip')==filehash(SRC/'client'/BIN/'res/scripts.zip'),'Portal archive')
    with zipfile.ZipFile(BASE/BIN/'res/scripts.zip') as stock, zipfile.ZipFile(folder/CLIENT/MOD/'scripts.zip') as mod:
        require(mod.testzip() is None and mod.namelist()==stock.namelist(),'Overlay failed CRC')
        changed=[i.filename for i in stock.infolist() if mod.getinfo(i.filename).CRC!=i.CRC]
        require(len(info['modules'])==26 and {'scripts/BattleDefinitions.pyc','scripts/mca50224e.pyc',
                'scripts/m1e87076c/m9a2b27b5/m9b80e341.pyc',
                'scripts/md4b64024/SoundSystem.pyc',
                'scripts/me7c090e8/m5f84071a.pyc'}<=set(info['modules'])
                and set(changed)==set(info['modules'])|
                {'scripts/ma65aa996/mfde46ae8.pyc'},'Unexpected script changes')
    require(filehash(folder/CLIENT/MOD/'camouflages.xml')==filehash(STAGE/'camouflages.xml'),'XI paint reconstruction')
    voice='banks/OfficialMods/Azur_Lane/mod.xml'
    require(filehash(folder/CLIENT/MOD/voice)==filehash(STAGE/voice),'AL voice table reconstruction')
    require(filehash(folder/CLIENT/MOD/'gui/battle_elements.xml')==filehash(STAGE/'gui/battle_elements.xml'),
            'XI battle layout reconstruction')
    require((folder/'离线端说明.txt').read_bytes()==guide(),'Wrong documentation')
    output('Verified',len(actual),'paths, including',hardlinks,'same-file resources, original binaries isolated, no login or saves')
def test_worker(lab):
    ps=shutil.which('pwsh.exe')
    require(ps,'Use PowerShell 7 to run the QA harness')
    text=call([ps,'-NoProfile','-NonInteractive','-File',HERE/'smoke.ps1','-Lab',lab])
    require(text.count('PASS smoke')==2 and 'PASS service restart and clean stop' in text,'Service smoke')
    output('\n'.join(l for l in text.splitlines() if l.startswith('PASS')))
    target=lab/FOLDER
    result=call([target/'tools/python2-2.7.18/tools/python.exe','-B','-E','-s',HERE/'verify_new_dock.py'],target)
    require('PASS daily save and client data' in result,'Fresh daily profile differs from client data')
    output(result.strip())
def tests(lab):
    # Tests are copied into the disposable install only after its entire clean file set is verified.
    folder=lab/FOLDER
    (folder/'tests').mkdir()
    for f in (ROOT/'tests').glob('*.py'):
        content=f.read_bytes()
        if f.name=='test_clan.py':
            # Only adjust the test's Python 2 sys.path literal for the Chinese test directory.
            content=content.replace(b"os.path.abspath(__file__))), 'server')",b"os.path.abspath(__file__))), b'server')")
        (folder/'tests'/f.name).write_bytes(content)
    shutil.copytree(ROOT/'tests/fixtures',folder/'tests/fixtures')
    for name in ('native_arms_race_ui.py','native_rts_controls.py','native_script_codec.py','native_ship_import.py','native_slot_controls.py',
                 'native_supership_controls.py','native_xi_effects.py'):
        shutil.copyfile(ROOT/'tools'/name,folder/'tools'/name)
    # The generated build input is needed only while running overlay tests.
    spec=folder/'server/state/superships/package/xi-command.json'
    spec.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(STAGE/spec.name,spec)
    result=call([folder/'tools/python2-2.7.18/tools/python.exe','-B','-E','-s','-m','unittest','discover','-s','tests'],folder)
    (OUT/'installed-test-suite.log').write_text(result,encoding='utf8')
    run=re.search(r'(?m)^Ran (\d+) tests in ',result)
    require(run and int(run.group(1))>=331 and re.search(r'(?m)^OK\s*$',result),'Python regression suite')
    require('25 passed; 0 failed' in (OUT/'server-test.log').read_text(encoding='utf-8-sig'),'Rust regression suite')
    output(run.group(1)+' packaged runtime tests, 25 local backend tests passed')
def exercise(lab,rows):
    target=lab/FOLDER
    def run(mode,expected,src=BASE,exe=EXE):
        text=call([QA,mode,exe,src,lab])
        require(expected in text,mode)
        output(mode,'->',text.strip().splitlines()[-1])
    run('wrong','WRONG SOURCE REJECTED',OUT)
    target.mkdir()
    reserved=target/'user-file.txt'
    reserved.write_text('keep',encoding='ascii')
    run('occupied','UNRELATED FOLDER PROTECTED')
    require(reserved.read_bytes()==b'keep','Occupied folder modified')
    reserved.unlink();target.rmdir()
    damaged=lab/'corrupt-test.bin'
    shutil.copyfile(EXE,damaged)
    with damaged.open('r+b') as f:
        f.seek(-5000,os.SEEK_END)
        b=f.read(1);f.seek(-1,os.SEEK_CUR);f.write(bytes([b[0]^1]))
    run('damage','CORRUPT INSTALLER REJECTED',exe=damaged)
    damaged.unlink()
    fake=lab/'copy'
    # Length-equivalent edited file in a private isolated mirror. Never edit any linked file.
    for row in rows:
        if row[0]!='B':continue
        name=row[1];dest=fake/name
        dest.parent.mkdir(exist_ok=True,parents=True)
        original=BASE/name
        if name==BIN+'paths.xml':
            raw=original.read_bytes()
            dest.write_bytes(b'!'+raw[1:])
        elif row[3]=='-':os.link(original,dest)
        else:shutil.copyfile(original,dest)
    run('badstock','MODIFIED SOURCE REJECTED',src=fake)
    run('cancel','CANCEL OK')
    require(not target.exists() and not list(lab.glob('.w71-*')),'Temporary staging not cleared')
    placeholder=lab/'Desktop/战舰世界 0.7.12 离线端.lnk'
    placeholder.write_bytes(b'preserve existing shortcut')
    run('install','INSTALL OK')
    require(placeholder.read_bytes()==b'preserve existing shortcut' and len(list((lab/'Desktop').glob('*.lnk')))==2,'Desktop shortcut replaced')
    check_install(lab,rows)
    test_worker(lab)
    local_save=target/'server/saves/qa-0712.sqlite3'
    before=filehash(local_save)
    run('duplicate','EXISTING INSTALL PROTECTED')
    require(filehash(local_save)==before and len(list((lab/'Desktop').glob('*.lnk')))==2,'Duplicate install modified saves')
    tests(lab)
    require(base_files()=={r[1]:(int(r[2]),r[3]) for r in rows if r[0]=='B'},'User client was changed')
def main():
    LOG.write_text('',encoding='utf8')
    if not destination.exists():
        destination.mkdir()
        (destination/FLAG).touch(exist_ok=False)
    # Odd UTF-8 byte count before a backslash triggered PowerShell 5.1's
    # ANSI decoding failure on the original installer. Exercise that name.
    lab=destination/(uuid.uuid4().hex[:6]+' 0.7.12客户端')
    private(lab)
    output('QA run',lab)
    digest=filehash(EXE)
    rows=audit_payload()
    exercise(lab,rows)
    require(digest==filehash(EXE),'Installer changed while testing')
    (OUT/'verified.json').write_text(json.dumps({'status':'PASS','exe':digest,'digest':filehash(PAYLOAD),'stock':len([r for r in rows if r[0]=='B'])},indent=2),encoding='utf8')
    output('PASS',digest)
if __name__=='__main__':main()
