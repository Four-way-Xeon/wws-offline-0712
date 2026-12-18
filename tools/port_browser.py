"""Set one portal URL in the supplied independent 1219756 client. Python 2.7."""
import os,sys,zipfile,marshal,ctypes,hashlib,json,shutil,base64,zlib

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER=os.path.join(ROOT,'server')
ARCHIVE=os.path.join(SERVER,'client/bin/1219756/res/scripts.zip')
ENTRY='scripts/ma65aa996/mfde46ae8.pyc'
SAVE=os.path.join(SERVER,'state','port-browser')
BACKUP=os.path.join(SAVE,'before.zip')
MANIFEST=os.path.join(SAVE,'installed.json')
ORIGINAL='2dedf2fccb22e3c9952695472082b4fef87607243ebc15b0a88958d594ee743c'
LOCAL='http://127.0.0.1:20714/'

def digest(path):
    with open(path,'rb') as f:return hashlib.sha256(f.read()).hexdigest()

def portal(data):
    # Use the project's offline resource editor for the supplied client format.
    import native_script_codec as fmt
    module=fmt.decode(data)
    browser=module.co_consts[32]
    settings=browser.co_consts[21]
    urls=list(settings.co_consts)
    if urls[6]!='http://img.youtube.com' or 'setUrlWhiteList' not in settings.co_names:
        raise ValueError('Unexpected 1219756 portal list')
    urls[6]=LOCAL
    def substitute(code,index,value):
        values=list(code.co_consts)
        values[index]=value
        return fmt.replace_code(code,constants=tuple(values))
    changed=substitute(module,32,substitute(browser,21,fmt.replace_code(settings,constants=tuple(urls))))
    first=marshal.loads(data[8:])
    second=fmt.unpack_stage2(first)
    table=fmt.mapping(second)
    decoded=''.join(chr(table[ord(c)]) for c in first.co_code)[::-1]
    third=marshal.loads(decoded)
    tail=decoded[len(marshal.dumps(third)):]
    if not decoded.startswith(marshal.dumps(third)) or len(tail)!=38:
        raise ValueError('Unexpected resource format')
    payload=base64.b64encode(zlib.compress(marshal.dumps(changed)))[::-1]
    updated=fmt.replace_code(third,third.co_code.split('<<<>>>')[0]+'<<<>>>'+payload)
    inverse=dict((v,k) for k,v in table.items())
    body=''.join(chr(inverse[ord(c)]) for c in (marshal.dumps(updated)+tail)[::-1])
    fields=list(first.co_consts)
    fields[3]=''.join(chr(ord(c)^ord(body[i%len(body)])) for i,c in enumerate(base64.b64encode(zlib.compress(marshal.dumps(second)))))
    result=data[:8]+marshal.dumps(fmt.replace_code(first,body,tuple(fields)))
    if marshal.dumps(fmt.decode(result))!=marshal.dumps(changed):
        raise ValueError('Failed to verify the local portal setting')
    return result

def install(restore=False):
    if not os.path.isdir(SAVE):os.makedirs(SAVE)
    current=digest(ARCHIVE)
    if current!=ORIGINAL:
        with open(MANIFEST) as f:info=json.load(f)
        if current!=info['sha256'] or digest(BACKUP)!=ORIGINAL:
            raise ValueError('Preserving unknown client changes')
        if not restore:
            print('Local port already installed')
            return
    elif restore:
        print('Original client already installed')
        return
    temp=ARCHIVE+'.port-tmp'
    if restore:
        shutil.copyfile(BACKUP,temp)
    else:
        if not os.path.exists(BACKUP):shutil.copyfile(ARCHIVE,BACKUP)
        if digest(BACKUP)!=ORIGINAL:raise ValueError('Original archive backup mismatch')
        with zipfile.ZipFile(BACKUP) as src:
            page=portal(src.read(ENTRY))
            with zipfile.ZipFile(temp,'w') as out:
                for entry in src.infolist():
                    out.writestr(entry,page if entry.filename==ENTRY else src.read(entry.filename))
        with zipfile.ZipFile(BACKUP) as src,zipfile.ZipFile(temp) as dst:
            if src.namelist()!=dst.namelist() or dst.testzip() or dst.read(ENTRY)!=page:
                raise ValueError('Archive verification failed')
            if any(src.read(k)!=dst.read(k) for k in src.namelist() if k!=ENTRY):
                raise ValueError('Unexpected additional change')
        with open(MANIFEST,'w') as f:
            json.dump(dict(sha256=digest(temp),original=ORIGINAL,entry=ENTRY,local=LOCAL),f,indent=2)
    if digest(ARCHIVE)!=current:raise ValueError('Client was updated')
    if not ctypes.windll.kernel32.MoveFileExW(unicode(temp),unicode(ARCHIVE),9):
        raise ctypes.WinError()
    print('Restored original archive' if restore else 'Installed local port address')

if __name__=='__main__':install('--restore' in sys.argv)

