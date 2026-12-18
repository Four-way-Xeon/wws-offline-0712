"""Make a standalone patch installer. Never walk the live saves, profile or QA tree."""
from pathlib import Path, PurePosixPath
import hashlib, sys, json, os, shutil, struct, zipfile, subprocess, re, collections, io, argparse
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from ship_asset_builder import Packages

BASE = Path(os.environ['WWS0712_STOCK'])
SRC = ROOT / 'server'
QA = SRC / 'state/superships'
OUT = QA / 'release'
STAGE = QA / 'package'
ART = QA / 'resources'
BIN = 'bin/1219756/'
MOD = BIN + 'res_mods/0.7.12.0/'
CLIENT = 'server/client/'
PUB = ROOT / 'dist'
NAME = '战舰世界_0.7.12_离线端_蟑螂锅锅_20261216_安装更新一体版'
ASSETS = OUT / 'ships.zip'
PAYLOAD = OUT / 'payload.zip'
OUT.mkdir(parents=True,exist_ok=True)
sha = lambda data: hashlib.sha256(data).hexdigest()
def require(cond,msg):
    if not cond: raise ValueError(msg)
def filehash(f):
    with open(f,'rb') as s: return hashlib.file_digest(s,'sha256').hexdigest()
def clean(path):
    p = PurePosixPath(path)
    require(not p.is_absolute() and path == p.as_posix() and not {'','.','..'}.intersection(p.parts)
            and '\\' not in path and ':' not in path and '\t' not in path and '\n' not in path, path)
    return path
def read(f):
    return json.loads(f.read_bytes())
def add(z,name,raw,level=5):
    info = zipfile.ZipInfo(clean(name), (2026,12,16,0,0,0))
    info.create_system = 0
    info.external_attr = 0x20
    z.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=level)
def collect_art():
    entries=read(QA/'assets-report.json')['files']
    from supership_effects import COMMAND_FILES
    require(COMMAND_FILES.issubset(entries) and len(entries.keys()-COMMAND_FILES)==7881
            and len(set(n.casefold() for n in entries))==len(entries),'Incomplete XI conversion')
    return entries
def ships():
    entries=collect_art()
    stock=Packages(BASE,'1219756')
    sizes={}
    ext={'.dds','.model','.visual','.primitives','.mfm','.splash'}
    with zipfile.ZipFile(ASSETS.with_suffix('.new'),'w') as z:
        for fn,digest in sorted(entries.items()):
            require(clean(fn).startswith('content/gameplay/') and Path(fn).suffix in ext and fn not in stock,fn)
            data=(ART/fn).read_bytes()
            require(sha(data)==digest,fn)
            add(z,CLIENT+MOD+fn,data,4)
            sizes[fn]=len(data)
    ASSETS.with_suffix('.new').replace(ASSETS)
    (OUT/'art.json').write_text(json.dumps({'files':entries,'size':sizes,'archive':filehash(ASSETS)}), encoding='utf8')
    print('Verified XI art',len(sizes),sum(sizes.values()),ASSETS.stat().st_size,flush=True)

def copy_blocks(a,b,iszip):
    if iszip:
        def sections(doc):
            archive=zipfile.ZipFile(io.BytesIO(doc))
            bounds=[r.header_offset for r in archive.infolist()]+[archive.start_dir]
            return {r.filename:(i,j) for r,i,j in zip(archive.infolist(),bounds,bounds[1:])}
        before=sections(a)
        for k,(i,j) in sections(b).items():
            old=before.get(k)
            if old and a[old[0]:old[1]]==b[i:j]:
                yield i,old[0],j-i
            elif old:
                # The vendor's ZIP64 local headers have an extra field in front of each member.
                def packed_at(buf, header):
                    return header+30+sum(struct.unpack_from('<HH',buf,header+26))
                p,q=packed_at(a,old[0]),packed_at(b,i)
                if j>q and a[p:old[1]]==b[q:j]:
                    yield q,p,j-q
        return
    n=32
    refs={}
    for i in range(0,len(a)-n+1,n):
        refs.setdefault(a[i:i+n],i)
    i=0
    while i<=len(b)-n:
        pos=refs.get(b[i:i+n])
        if pos is None:
            i+=1
            continue
        sz=n
        while a[pos+sz:pos+sz+4096]==b[i+sz:i+sz+4096] and i+sz+4096<=len(b):
            sz+=4096
        while pos+sz<len(a) and i+sz<len(b) and a[pos+sz]==b[i+sz]:
            sz+=1
        yield i,pos,sz
        i+=sz
def patch(a,b,iszip=False):
    # The base is supplied by the recipient. Only changed regions and copy offsets are stored.
    data=bytearray(b'WDX1')
    at=0; so=sz=total=0
    def emit(off,size):
        if size: data.extend(struct.pack('<ii',size,off))
    def literal(x):
        if x: data.extend(struct.pack('<i',-len(x))+x)
    for start,offs,n in copy_blocks(a,b,iszip):
        if start==at and sz and so+sz==offs: sz+=n
        else:
            emit(so,sz)
            literal(b[at:start])
            so,sz=offs,n
        total+=n
        at=start+n
    emit(so,sz)
    literal(b[at:])
    data.extend(struct.pack('<i',0))
    if iszip: require(total>len(b)*.90,'Base archive not suitable for delta')
    if len(b)>1000000: require(total>len(b)*.55,('Expected a small delta',len(b),total))
    return bytes(data)

def base_files():
    root=BASE/BIN
    files=[BASE/'steam_api.dll']
    files.extend(f for f in root.iterdir() if f.is_file() and
                 (f.suffix.lower() in ('.dll','.exe') or f.name in ('Licenses.txt','paths.xml','monitor_config.json')))
    for dn in ('res','idx','cef'):
        files.extend(f for f in (root/dn).rglob('*') if f.is_file())
    files.extend((BASE/'res_packages').glob('*.pkg'))
    result={}
    for f in sorted(files):
        rel=clean(f.relative_to(BASE).as_posix())
        require(not any(v in rel.lower() for v in ('preferences','logs/','cache/','profiles/','res_mods/')),rel)
        linked=f.suffix=='.pkg'
        result[rel]=(f.stat().st_size,'-' if linked else filehash(f))
    require(len([k for k in result if k.endswith('.pkg')])==89,len(result))
    require(result[BIN+'res/scripts.zip'][1]=='2dedf2fccb22e3c9952695472082b4fef87607243ebc15b0a88958d594ee743c','Unexpected stock client')
    return result


def guide():
    plain=(HERE/'离线端说明.txt').read_text(encoding='utf-8-sig')
    require(all(v in plain for v in ('离线端作者','蟑螂锅锅','本离线端完全免费，禁止收费','向 B 站用户「蟑螂锅锅」提交')), 'Notice missing')
    return plain.replace('\n','\r\n').encode('utf-8-sig')

def licenses():
    metadata=json.loads(subprocess.check_output(['cargo','metadata','--locked','--offline','--filter-platform',
        'x86_64-pc-windows-msvc','--format-version=1'], cwd=SRC))
    nodes={node['id']:node for node in metadata['resolve']['nodes']}
    included=set()
    def walk(key):
        if key in included:return
        included.add(key)
        for dep in nodes[key]['deps']:
            if any(kind['kind']!='dev' for kind in dep['dep_kinds']):walk(dep['pkg'])
    walk(metadata['resolve']['root'])
    text=['Third-party components included in the local service','Python license: tools/python2-2.7.18/tools/LICENSE','']
    for pkg in metadata['packages']:
        if pkg['id'] not in included or pkg['name']=='wws-local-server':continue
        folder=Path(pkg['manifest_path']).parent
        if pkg['name']=='wg-toolkit':folder=folder.parent
        targets=sorted(f for f in folder.iterdir() if f.is_file() and f.name.upper().startswith(('LICENSE','COPYING','NOTICE','UNLICENSE','LICENCE')))
        text.extend(['='*60,pkg['name']+' '+pkg['version']+'   '+str(pkg.get('license') or ''),str(pkg.get('repository') or ''),''])
        for f in targets:
            text.append(f.read_text(encoding='utf-8-sig',errors='replace'))
    return '\n'.join(text).encode('utf-8-sig')

def local_script(f):
    """Resolve Python 2 __file__ using the Windows file system encoding before joining JSON names.
    Also keeps sqlite3 from interpreting CP936 byte strings as UTF-8.
    """
    body=f.read_bytes()
    if f.suffix=='.py':
        body=body.replace(b'os.path.abspath(__file__)',
            b"os.path.abspath(__file__.decode('mbcs' if os.name=='nt' else 'utf-8') if isinstance(__file__,bytes) else __file__)")
    return body

def xi_files():
    """Only staged XI additions. The stock XML is rebuilt from a delta."""
    paint=read(STAGE/'xi-paint.json')
    hud=read(STAGE/'xi-hud.json')
    require(len(paint)==35 and 'camouflages.xml' in paint, 'Incomplete XI camouflage table')
    require(set(hud)=={'PnFModsLoader.py','PnFMods/OfflineXI/Main.py','PnFMods/OfflineXI/Main.swf',
                      'gui/flash/xi_ship_row.swf','gui/battle_elements.xml'},
            'Unexpected XI HUD files')
    for name,digest in sorted(paint.items()):
        require(name=='camouflages.xml' or re.fullmatch(r'content/gameplay/xi/camouflage/[A-Za-z0-9_-]+\.dds',name),
                'Unexpected XI camouflage path')
        require(filehash(STAGE/name)==digest, 'XI camouflage changed '+name)
        if name!='camouflages.xml':
            data=(STAGE/name).read_bytes()
            require(data[:4]==b'DDS ',name)
            yield name,data
    for name,digest in sorted(hud.items()):
        data=(STAGE/name).read_bytes()
        require(sha(data)==digest, 'XI HUD changed '+name)
        if name!='gui/battle_elements.xml':
            yield name,data
    from azur_bundles import XML, BANK
    extra=read(STAGE/'azur-files.json')
    require(XML in extra and sum(n.endswith('.wem') for n in extra)==403 and
            sum(n.endswith('.png') for n in extra)==3 and sum(n.endswith('.dds') for n in extra)==5,
            'Incomplete AL resources')
    for name,digest in sorted(extra.items()):
        require(name==XML or re.fullmatch(re.escape(BANK)+r'[a-zA-Z0-9_]+\.wem',name) or
                re.fullmatch(r'gui/crew_commander/base/(Germany|Italy|USA)/Azur_[a-zA-Z]+\.png',name) or
                re.fullmatch(r'content/gameplay/azur/camouflage/(PASB918|PISB708|PGSC890)_(Hull|DeckHouse)\.dds',name),
                'Unexpected AL path '+name)
        data=(STAGE/name).read_bytes()
        require(sha(data)==digest, 'AL resource changed '+name)
        if name!=XML:
            require(data[:4]=={'.wem':b'RIFF','.png':b'\x89PNG','.dds':b'DDS '}[name[-4:]],name)
            yield name,data

def source_files():
    for f in ('Start-0712.cmd','Start-0712.vbs','Start-Fleet0712.cmd','tools/local_login_layout.py'):
        yield f,local_script(ROOT/f)
    # The packaged overlay is validated on every launch. The developer build tools are never needed.
    ps=(ROOT/'Start-0712.ps1').read_text(encoding='utf-8-sig')
    ps=ps.replace(',[switch]$SetLocalLogin','')
    ps=ps[:ps.index('$loginSetup=')]+ps[ps.index('$verifierName='):]
    i=ps.index('# Install the selection fix')
    j=ps.index('& $runtime -B -E -s (Join-Path $root',i)
    ps=ps[:i]+ps[j:]
    ps=ps.replace('AddSeconds(12)','AddSeconds(60)').replace('AddSeconds(10)','AddSeconds(60)')
    require(all('-Encoding UTF8' in line for line in ps.splitlines()
                if 'Get-Content' in line and 'ConvertFrom-Json' in line), 'Explicit JSON encoding required')
    yield 'Start-0712.ps1',ps.replace('\n','\r\n').encode('utf-8-sig')
    yield '离线端说明.txt', guide()
    yield 'licenses/ThirdParty.txt',licenses()
    for fn in sorted(SRC.glob('*.py')):
        if fn.name.startswith('build_') or fn.name in ('native_schema.py','ship_migration_scope.py'):continue
        yield 'server/'+fn.name,local_script(fn)
    for name in ('port.js','port.css','network/NetworkGuard.exe','network/NetworkProbe.exe','network/Start-GuardedGame.ps1','network/Watch-NetworkGuard.ps1'):
        yield 'server/'+name,(SRC/name).read_bytes()
    server=(SRC/'target/release/wws-local-server.exe').read_bytes()
    require(b'vcruntime140.dll' not in server.lower(),'Use static CRT for server')
    yield 'server/target/debug/wws-local-server.exe', server
    names=('arena.json','arena_afterbattle.json','arena_air.json','arena_battle.json','arena_maps.json','arena_terrain.json','arena_visual_slots.json','arena_weather.json',
           'armor-materials.json','arena_sections.json','arena_main_slots.json','arena_skills.json','campaigns.json','clan.json','items.json','modern-tech-tree.json','native-port-methods.json',
           'native-schema.json','ship-extensions.json','ships.json')
    for name in names:
        root=STAGE if name in ('arena_battle.json','ship-extensions.json','modern-tech-tree.json') else SRC
        yield 'server/data/'+name,(root/'data'/name).read_bytes()
    yield CLIENT+MOD+'content/offline_ships.json',(STAGE/'content/offline_ships.json').read_bytes()
    for name,data in xi_files():
        yield CLIENT+MOD+name,data
    for dn in ('ship_bars','ship_dead_icons','ship_icons','ship_own_icons','ship_previews','ship_previews_ds','lobby','permoflages'):
        for f in sorted((STAGE/'gui'/dn).rglob('*')):
            if f.is_dir(): continue
            require(f.suffix in ('.png','.xml'),f)
            yield CLIENT+MOD+f.relative_to(STAGE).as_posix(),f.read_bytes()
    python='tools/python2-2.7.18/tools/'
    folder=ROOT/python
    for name in ('LICENSE','python.exe','python27.dll'):
        yield python+name,(folder/name).read_bytes()
    runtime={'msvcr90.dll':'93f30d067897dba001b9f7ada68c1c50b1de40a8ed9f34905af43537009a0aa6',
             'Microsoft.VC90.CRT.manifest':'088cd114a35aa0030f8ac809402c7c22c708f7f58e615ec41785d7e33cb5c87b'}
    for name,hashcode in runtime.items():
        f=OUT/'py-runtime'/name
        require(filehash(f)==hashcode, name)
        yield python+name,f.read_bytes()
    for f in sorted((folder/'DLLs').glob('*')):
        if f.suffix=='.pyd' or f.name=='sqlite3.dll':yield python+'DLLs/'+f.name,f.read_bytes()
    skip={'lib-tk','site-packages','__pycache__','lib2to3','distutils','pip','test','tests','idlelib','ensurepip'}
    for f in sorted((folder/'Lib').rglob('*.py')):
        if not skip.intersection(f.relative_to(folder).parts):
            yield python+f.relative_to(folder).as_posix(),f.read_bytes()

def deltas():
    script=BIN+'res/scripts.zip'
    for sub,source in ((script,SRC/'client'/script),(MOD+'scripts.zip',OUT/'overlay.zip')):
        yield CLIENT+sub, source, script,0,(BASE/script).read_bytes(),None
    for name in ('scripts_config.xml','gui_urls.xml','locale_config.xml','texts/zh_cn/LC_MESSAGES/global.mo'):
        key=BIN+'res/'+name
        source=STAGE/name if '/' in name else SRC/'client'/MOD/name
        yield CLIENT+MOD+name,source,key,0,(BASE/key).read_bytes(),None
    pk=Packages(BASE,'1219756',('gui','system_data'))
    for name in ('gui/sfm/main.txt','gui/sfm/lobby.txt','gui/sfm/login.txt',
                 'gui/unbound/dock.xml','gui/battle_elements.xml'):
        path,offset,size,codec,crc,length=pk.files[name]
        require(not codec and size==length,name)
        source=STAGE/name if name.endswith('.xml') else SRC/'client'/MOD/name
        yield CLIENT+MOD+name,source,path.relative_to(BASE).as_posix(),offset,pk.get(name),None
    name='camouflages.xml'
    path,offset,size,codec,crc,length=pk.files[name]
    original=pk.get(name)
    require(codec==5 and length==len(original) and 0<size<length,'Unexpected stock paint table')
    yield CLIENT+MOD+name,STAGE/name,path.relative_to(BASE).as_posix(),offset,original,size
    from azur_bundles import XML
    sound=Packages(BASE,'1219756',('sound_mods_official',))
    path,offset,size,codec,_,length=sound.files[XML.lower()]
    require(not codec and size==length,'Unexpected stock voice table')
    yield CLIENT+MOD+XML,STAGE/XML,path.relative_to(BASE).as_posix(),offset,sound.get(XML),None

def sections():
    # Each row points into the recipient's existing resources. No original mesh is distributed.
    pk=Packages(BASE,'1219756',('vehicles',))
    catalog=read(STAGE/'data/arena_battle.json')['armorMeshes']
    exported=sorted((SRC/'data/armor').glob('*.armor'))
    require(len(exported)==382,'Incomplete local catalog')
    extras=read(STAGE/'data/ship-extensions.json')['battle']['armorMeshes']
    require(len(extras)==23,'Expected 23 additional models')
    for f in exported:
        key=f.stem
        name=catalog[key][:-6]+'.primitives'
        path,offset,size,codec,crc,length=pk.files[name.lower()]
        body=f.read_bytes()
        start=pk.get(name).find(body)
        require(start>=0 and codec in (0,5),name)
        if not codec: offset+=start; size=length=len(body);start=0
        yield ('S','server/data/armor/'+f.name,len(body),sha(body),CLIENT+path.relative_to(BASE).as_posix(),offset,size,codec,length,start)
    for key,name in sorted(extras.items()):
        rel=name[:-6]+'.primitives'
        body=(STAGE/'data/armor'/(key+'.armor')).read_bytes()
        start=(ART/rel).read_bytes().find(body)
        require(start>=0,name)
        yield ('S','server/data/armor/'+key+'.armor',len(body),sha(body),CLIENT+MOD+rel,start,len(body),0,len(body),0)

def payload():
    art=read(OUT/'art.json')
    require(art['files']==collect_art() and art['archive']==filehash(ASSETS),'Rebuild ship assets')
    overlay=read(OUT/'overlay.json')
    require(overlay['sha256']==filehash(OUT/'overlay.zip') and len(overlay['modules'])==26 and
            {'scripts/GameParams.pyc','scripts/BattleDefinitions.pyc','scripts/md4b64024/SoundSystem.pyc',
             'scripts/m1e87076c/m9a2b27b5/m9b80e341.pyc',
             'scripts/mca50224e.pyc','scripts/me7c090e8/m5f84071a.pyc',
             'scripts/mccdca58d/mad603723/m301f260b.pyc'}<=set(overlay['modules']),
            'Rebuild controls')
    base=base_files()
    rows=[('B',k,n,s) for k,(n,s) in base.items()]
    rows.extend(('A',CLIENT+MOD+k,art['size'][k],v) for k,v in sorted(art['files'].items()))
    shutil.copyfile(ASSETS,PAYLOAD)
    with zipfile.ZipFile(PAYLOAD,'a') as z:
        for name,body in source_files():
            for value in ('@local.test',Path.home().name.lower(),str(ROOT).lower(),ROOT.as_posix().lower(),'c:\\users\\','registration-check','battle-check@','xi-check@'):
                require(value.encode() not in body.lower() and value.encode('utf-16-le') not in body.lower(),(name,value))
            add(z,name,body,7)
            rows.append(('A',name,len(body),sha(body)))
        for index,(name,source,stock,offset,original,packed) in enumerate(deltas()):
            # Only the source span in the recipient's package is compressed.
            # Check and patch the decoded bytes so the stock table is not bundled.
            span=packed or len(original)
            require(stock in base and offset+span<=base[stock][0],stock)
            body=source.read_bytes()
            delta=patch(original,body,name.endswith('scripts.zip'))
            entry='_patch/%02d.wdx'%index
            add(z,entry,delta,8)
            rows.append(('P',name,len(body),sha(body),entry,stock,offset,span,sha(original))+
                        ((len(original),) if packed else ()))
            print(name.split('1219756/')[-1],len(body),'->',len(delta))
        rows.extend(sections())
        names=[clean(r[1]).lower() for r in rows if r[0]!='B']
        require(len(names)==len(set(names)),'Case-insensitive duplicate file')
        require(max(map(len,names))<=180, max(map(len,names)))
        require(not any(v in name for name in names for v in ('preferences.xml','/saves/','/state/','/network-sessions/','loginapp.pubkey','/native-bootstrap.json','.sqlite','.pem','.pdb','worldofwarships.exe','.pkg','offline_xi.swf')), 'Unexpected payload file')
        # Only the delta for the XI layout belongs here. Never add the stock XML.
        layout=[r for r in rows if r[0]!='B' and PurePosixPath(r[1]).name.lower()=='battle_elements.xml']
        require(len(layout)==1 and layout[0][0]=='P' and layout[0][1]==CLIENT+MOD+'gui/battle_elements.xml'
                and layout[0][3]==filehash(STAGE/'gui/battle_elements.xml')
                and layout[0][1] not in z.namelist(), 'Expected one XI layout delta')
        manifest=''.join('\t'.join(map(str,row))+'\n' for row in rows).encode('utf8')
        add(z,'_meta/manifest.tsv',manifest,6)
        add(z,'_meta/overlay.json',json.dumps(overlay,sort_keys=True).encode('ascii'))
        (OUT/'manifest.tsv').write_bytes(manifest)
        import update_20261216
        upgrade=update_20261216.embed(sys.modules[__name__],z)
    groups=collections.Counter(r[0] for r in rows)
    written=sum(r[2] for r in rows if r[3]!='-')
    audit=dict(files=groups,bytes=PAYLOAD.stat().st_size,hash=filehash(PAYLOAD),disk=written,
               longest=max(map(len,names)),base_size=sum(n for n,h in base.values() if h=='-'),upgrade=upgrade)
    print(audit,flush=True)
    (OUT/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf8')


def compile_app(qa=False, headless=False):
    audit=read(OUT/'audit.json')
    require(PAYLOAD.stat().st_size==audit['bytes'] and filehash(PAYLOAD)==audit['hash'],'Invalid payload')
    fields=audit['files']
    upgrade=audit['upgrade']
    code='''using System.Reflection;
[assembly:AssemblyTitle("战舰世界 0.7.12 离线端安装与更新")]
[assembly:AssemblyCompany("蟑螂锅锅")]
[assembly:AssemblyProduct("战舰世界 0.7.12 离线端")]
[assembly:AssemblyDescription("离线端作者 蟑螂锅锅。本离线端完全免费，禁止收费。如被收费，请向 B 站用户「蟑螂锅锅」提交证据。")]
[assembly:AssemblyCopyright("离线端作者 蟑螂锅锅  |  免费使用，禁止收费")]
[assembly:AssemblyVersion("0.7.12.3")]
[assembly:AssemblyFileVersion("2026.12.16.2")]
namespace Offline0712 {
    internal static class BuildInfo {
        public const long Length = %dL;
        public const string Hash = "%s";
        public const string Previous = "%s", SameGame = "%s";
        public const int Changes = %d, ChangesDelta = %d;
        public const int Stock = %d, Files = %d, Deltas = %d, Sections = %d, MaxRoot = %d;
    }
}
'''%(audit['bytes'],audit['hash'],upgrade['old'],upgrade['same'],upgrade['count'],upgrade['deltas'],
      fields['B'],fields['A'],fields['P'],fields['S'],min(78,247-audit['longest']))
    info=OUT/'BuildInfo.cs'
    info.write_text(code,encoding='utf-8-sig')
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    dest=OUT/('Check.exe' if qa else 'Setup.exe')
    cmd=[str(csc),'/nologo','/codepage:65001','/platform:x64','/optimize+','/warn:4','/warnaserror+',
         '/target:'+('exe' if qa else 'winexe'),'/out:'+str(dest),
         '/win32manifest:'+str(HERE/'installer.manifest'),'/win32icon:'+str(OUT/'nautical.ico')]
    cmd+=['/r:'+lib+'.dll' for lib in ('System','System.Core','Microsoft.CSharp','System.Drawing','System.Windows.Forms','System.IO.Compression','System.IO.Compression.FileSystem')]
    cmd+=[str(info),str(HERE/'Install.cs'),str(HERE/'Upgrade.cs'),str(HERE/'Detect.cs')]
    if qa:cmd+=['/main:Offline0712.CheckPackage',str(HERE/'Check.cs'),str(HERE/'TestUpdate.cs')]
    if not headless:
        if qa:cmd+=['/define:GRAPHICS']
        cmd+=['/resource:'+str(OUT/'banner.png')+',Banner.png',str(HERE/'Interface.cs')]
    subprocess.run(cmd,cwd=OUT,check=True)
    return dest

def join(stub,where):
    temp=where.with_suffix('.partial')
    with temp.open('wb') as out:
        for f in (stub,PAYLOAD):
            with f.open('rb') as src:shutil.copyfileobj(src,out,1024*1024)
    require(temp.stat().st_size==stub.stat().st_size+PAYLOAD.stat().st_size,'Incomplete executable')
    temp.replace(where)
    return where

def build():
    if not (OUT/'banner.png').is_file() or not (OUT/'nautical.ico').is_file():
        import artwork
        artwork.paint(OUT,STAGE)
    exe=join(compile_app(),OUT/'Candidate.exe')
    qa=compile_app(True)
    subprocess.run([qa,'render',str(OUT)],cwd=OUT,check=True)
    print(exe.name,exe.stat().st_size,filehash(exe))

def publish():
    exe=OUT/'Candidate.exe'
    digest=filehash(exe)
    verification=read(OUT/'verified.json')
    require(verification['exe']==digest and verification['status']=='PASS','The final installer must pass a clean install before publishing')
    PUB.mkdir(exist_ok=True)
    pkg=PUB/(NAME+'.exe')
    pkg_temp=PUB/(NAME+'.partial')
    shutil.copyfile(exe,pkg_temp)
    require(filehash(pkg_temp)==digest,'Copy failed')
    pkg_temp.replace(pkg)
    (PUB/(NAME+'_说明.txt')).write_bytes(guide())
    (PUB/(NAME+'.sha256')).write_bytes((digest+'  '+pkg.name+'\r\n').encode('utf8'))
    from PIL import Image
    with Image.open(OUT/'preview-100.png') as first,Image.open(OUT/'upgrade-100.png') as second:
        preview=Image.new('RGB',(first.width+second.width+12,max(first.height,second.height)),(7,20,32))
        preview.paste(first,(0,0))
        preview.paste(second,(first.width+12,0))
        preview.save(PUB/(NAME+'_安装界面.png'))
    print(pkg,pkg.stat().st_size,digest)

