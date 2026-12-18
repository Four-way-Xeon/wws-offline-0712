"""Prepare loose overrides for the supplied 1219756 client under this copy only."""
from pathlib import Path
from xml.etree import ElementTree as ET
from packages import package_files

root = Path(__file__).resolve().parents[1]/'server'
client = root/'client'
build = client/'bin/1219756'
mods = build/'res_mods/0.7.12.0'
(mods/'gui/sfm').mkdir(parents=True,exist_ok=True)
config = ET.parse(build/'res/scripts_config.xml')
config.getroot().set('checkPing','false')
server = config.find('server')
server.clear()
server.set('online','true')
host = ET.SubElement(server,'host',alias='Offline 0.7.12',realm='na',ids='IDS_US',
                     csis='http://127.0.0.1:20714/',wgnrurl='http://127.0.0.1:20714/')
ET.SubElement(host,'master',addr='127.0.0.1:20712')
config.find('scriptProfiler').set('enabled','false')
config.write(mods/'scripts_config.xml',encoding='utf-8')
locale = ET.parse(build/'res/locale_config.xml')
locale.find('locale_id').text='zh_cn'
locale.write(mods/'locale_config.xml',encoding='utf-8')
urls=ET.parse(build/'res/gui_urls.xml')
for element in urls.iter():
    if element.text and '://' in element.text:
        element.text='http://127.0.0.1:20714/'
urls.write(mods/'gui_urls.xml',encoding='utf-8')
import configure_port_web
import local_login_layout
import port_queue
port_queue.install()
local_login_layout.install(str(client))
(mods/'loginapp.pubkey').write_bytes((root/'state/local-login-public.pem').read_bytes())
for name,(_,path,raw) in package_files(client,'1219756','gui',('main.txt','login.txt')).items():
    if path!='gui/sfm/'+name:
        raise ValueError(path)
    (mods/path).write_bytes(raw)


