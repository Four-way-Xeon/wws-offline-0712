"""Keep the 1219756 dock responsive if an offline match cannot start."""
from pathlib import Path
from packages import package_files


def install():
    client = Path(__file__).resolve().parents[1]/'server/client'
    _, path, raw = package_files(client, '1219756', 'gui', ['lobby.txt'])['lobby.txt']
    old = 'leave on [cnxt.enterBalancer cnxt.failEnqueue]'
    text = raw.decode('utf8')
    if path != 'gui/sfm/lobby.txt' or text.count(old) != 1:
        raise ValueError('Unexpected 1219756 queue state')
    text = text.replace(old, 'leave on [cnxt.enterBalancer cnxt.failEnqueue key.ESCAPE.down gui.btn_cancel]\n'
                             '\t\t\ton cnxt.failEnqueue send cnxt.showNotification \'{"title":"本次未能创建离线对局，请检查所选战舰与模式。","type":1}\'')
    options = '\t\ton up.openOptions Options [Options]'
    if text.count(options) != 1:
        raise ValueError('Unexpected 1219756 dock settings state')
    text = text.replace(options, options + '''
		{
			on key.F9.down send up.openLocalSettings0712
			leave on key.F9.down
		}

		on [key.F9.down up.openLocalSettings0712] LocalSettings0712 [WebBrowser]
		{
			data '{ "browserTextureName" : "BrowserRender", "url": "localSettings0712", "fullInput": true }'
		}''')
    guide = '"url": "guidesInGame"'
    if text.count(guide) != 1:
        raise ValueError('Unexpected 1219756 port guide browser')
    text = text.replace(guide, guide + ', "fullInput": true')
    target = client/'bin/1219756/res_mods/0.7.12.0'/path
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(text.encode('utf8'))


if __name__ == '__main__':
    install()
