"""Point the independent client's embedded service pages at the local QA backend."""
import os
from xml.etree import ElementTree as ET
path=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  'server/client/bin/1219756/res_mods/0.7.12.0/gui_urls.xml')
routes={'metaShop':'armory','shopInGame':'shop','warehouseInGame':'inventory','buyGoldInGame':'shop',
        'newsInGame':'guide','portalInGame':'guide','guidesInGame':'guide','playerStats':'profile',
        'clansInGame':'roster','clanInvites':'roster','personal':'profile','buyGold':'shop','buyPrem':'shop',
        'localSettings0712':'settings'}
tree=ET.parse(path)
for region in tree.getroot():
    if region.find('localSettings0712') is None:
        region[-1].tail='\n        '
        ET.SubElement(region,'localSettings0712')
    region[-2].tail='\n        '
    region.find('localSettings0712').tail='\n    '
    for node in region:
        route=routes.get(node.tag)
        if node.tag.startswith('guide'):route='guide'
        if route:
            node.attrib.clear()
            node.text='http://127.0.0.1:20714/'+route
        elif node.tag=='forbiddenInGame':
            node.attrib.clear()
            node.text='about:blank'
tree.write(path,encoding='utf-8')
