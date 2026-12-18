"""Read-only smoke test against the current isolated local port."""
from __future__ import print_function
import os,json,glob,struct,binascii,zlib,httplib


def read(path):
    with open(path,'rb') as fp:
        return json.loads(fp.read().decode('utf-8-sig'))


def documents(state,folder,extension,server,login):
    pattern = os.path.join(state,folder,'%d-*.'%server['pid']+extension)
    for path in glob.glob(pattern):
        try:
            if os.path.getmtime(path)<server['startedUnix']:
                continue
            item=read(path)
        except (IOError,OSError):
            if not os.path.isfile(path):continue
            raise
        if item['serverPid']==server['pid'] and item['loginNumber']==login:
            yield item


def check_streams(sent,responses,requests):
    """Match acks to bytes sent, including updated campaigns and battle results."""
    def expected(items):
        for item in items:
            if 'resourceId' in item:
                payload=binascii.unhexlify(item['data'])
                yield item['resourceId'],len(payload),zlib.crc32(payload) & 0xffffffff
    initial=set(expected(sent))
    assert len(initial)==len(set(k[0] for k in initial))==9
    known=initial.copy()
    for response in responses:
        known.update(expected(response.get('sequence',[])))
    received=set()
    for item in requests:
        if item['entityType']!=3 or item['methodId']!=150:
            continue
        num,ok,want,got,crc1,crc2=struct.unpack('<HBIIii',binascii.unhexlify(item['payload']))
        signature=(num,got,crc2 & 0xffffffff)
        assert ok==1 and want==got and crc1==crc2 and signature in known,signature
        received.add(signature)
    assert received==known,known-received
    return len(known-initial)


def main():
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    state='server/state/'
    server=read(state+'ready.json')
    worker=read(state+'worker-ready.json')
    assert worker['serverPid']==server['pid'] and worker['startedUnix']==server['startedUnix']
    for route in ('shop','armory','roster','inventory','profile','guide','results','settings','port.js','port.css','art/bg-base.jpg'):
        conn=httplib.HTTPConnection('127.0.0.1:20714',timeout=6)
        conn.request('GET','/'+route)
        response=conn.getresponse()
        assert response.status==200 and len(response.read())>100,route
        conn.close()
    print('PASS local 1219756 worker, 8 pages, styles, script and packaged image')
    ready=read(state+'port-ready.json')
    assert server['pid']==ready['serverPid'] and ready['unix']>=server['startedUnix']
    assert ready['event']=='client-ready' and ready['build']=='0.7.12.1219756'
    assert server['bind']=='127.0.0.1:20712' and server['baseTransportBind']=='127.0.0.1:20713'
    sent=read('server/data/native-bootstrap.json')['sequence']
    assert [i['name'] for i in sent if 'name' in i]==['curVersion_release_7_12_0_1219756','setServerTime','onAccountReallyCreated','onGetMapsList','onGetDisabledMapsList','getNationForTutorial','receiveActiveShip']
    ipc=server.get('nativeIpcDirectory',state)
    received='processed' if ipc!=state else 'native-responses'
    updates=check_streams(sent,documents(ipc,received,'processed',server,ready['loginNumber']),
                           documents(ipc,'native-requests','json',server,ready['loginNumber']))
    assert any(p['accountCreated'] and p['authenticated'] and p['secondsSinceHeard']<10 for p in read(state+'native-transport-diagnostics.json')['peers'])
    print('PASS 1219756 client-ready, 9 initial streams and %d update streams with length and CRC'%updates)


if __name__=='__main__':
    main()
