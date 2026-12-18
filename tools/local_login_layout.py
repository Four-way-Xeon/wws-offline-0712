"""Add local registration to the installed 1219756 login layout."""
import argparse
import os
import struct
import zlib


RESOURCE = 'gui/unbound/login.xml'


def installed_layout(client):
    with open(os.path.join(client, 'bin/1219756/idx/gui.idx'), 'rb') as stream:
        index = stream.read()
    if index[:4] != b'ISFP':
        raise ValueError('Unexpected GUI package index')
    names, count, volumes, _, names_at, files_at, volumes_at = struct.unpack_from('<4I3Q', index, 16)
    if volumes != 1:
        raise ValueError('Unexpected number of GUI volumes')
    start = 16 + volumes_at
    length, offset, volume = struct.unpack_from('<3Q', index, start)
    filename = index[start+offset:start+offset+length-1].split(b'/')[-1].decode('ascii')
    paths = {}
    for i in range(names):
        row = 16 + names_at + 32*i
        length, relative, identity, parent = struct.unpack_from('<4Q', index, row)
        paths[identity] = index[row+relative:row+relative+length-1].decode('utf-8'), parent
    for i in range(count):
        row = struct.unpack_from('<3Q4IQ', index, 16+files_at+48*i)
        identity, source, offset, compression, _, packed, crc, length = row
        name, parent = paths[identity]
        if name != 'login.xml':
            continue
        while parent in paths:
            folder, parent = paths[parent]
            name = folder + '/' + name
        if name != RESOURCE:
            continue
        if source != volume or compression not in (0, 5):
            raise ValueError('Unexpected login layout storage')
        with open(os.path.join(client, 'res_packages', filename), 'rb') as stream:
            stream.seek(offset)
            data = stream.read(packed)
        if compression:
            data = zlib.decompress(data, -15)
        if len(data) != length or zlib.crc32(data) & 0xffffffff != crc:
            raise ValueError('Login layout checksum mismatch')
        return data
    raise ValueError('Login layout is missing from the local client')


def patch(data, registering):
    crlf = b'\r\n' in data
    data = data.replace(b'\r\n', b'\n')
    show_social = b'(loginScreenState == 1) &amp;&amp; realmConstants.externalLogin.length &gt; 0'
    footer = b'''\t\t<block>\n\t\t\t<styleClass value="$MiddleAligned"/>\n\t\t\t<style>\n\t\t\t\t<position value="absolute"/>\n\t\t\t\t<bottom value="15px"/>\n\t\t\t\t<width value="1000px"/>'''
    logo_link = b'''\t\t<block>\n\t\t\t<bind name="action" value="'click'; 'gotoUrlByIdent'; {ident: URL.WARGAMING_NET}"/>'''
    publisher = b'value="realmConstants.showKongzhong"'
    register = b'''<bind name="instance" value="'LinkText'; {\t_label: 'IDS_EMAIL_REGISTRATION', _urlIdent: URL.REGISTER,
\t\t\t\t\t\t\t\t\t\t\t\t_tooltipText: 'IDS_REGISTER_NEW_PLAYER', _name: 'ButtonRegister'}"/>'''
    reset = b'''<bind name="instance" value="'LinkText'; {\t_label: 'IDS_QUESTION_PASSWORD_FORGET', _urlIdent: URL.PASSWORD_RECOVERY,'''
    login_label = b'''<bind name="text" value="(loginScreenState == 2)'''
    for marker in (show_social, footer, logo_link, publisher, register, reset, login_label):
        if data.count(marker) != 1:
            raise ValueError('Unexpected login block in the 1219756 layout')
    data = data.replace(show_social, b'false')
    for marker in (footer, logo_link):
        hidden = marker.replace(b'<block>\n', b'<block>\n\t\t\t<bind name="visible" value="false"/>\n', 1)
        data = data.replace(marker, hidden)
    data = data.replace(publisher, b'value="false"')
    data = data.replace(register, b'<bind name="visible" value="false"/>')
    data = data.replace(reset, b'<bind name="visible" value="false"/>\n\t\t\t\t\t'+reset)
    if registering:
        first = data.index(login_label)
        last = data.index(b'"/>', first) + 3
        data = data[:first] + b'<text value="IDS_EMAIL_REGISTRATION"/>' + data[last:]
    return data.replace(b'\n', b'\r\n') if crlf else data


def install(client, registering, test_profile=False):
    mods = os.path.join(client, 'bin/1219756/res_mods/0.7.12.0')
    target = os.path.join(mods, *RESOURCE.split('/'))
    folder = os.path.dirname(target)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    data = patch(installed_layout(client), registering)
    with open(target, 'wb') as stream:
        stream.write(data)
    mode = '<offline_login><register>%s</register><qa>%s</qa></offline_login>'
    with open(os.path.join(mods, 'offline-login-mode.xml'), 'wb') as stream:
        stream.write((mode % (str(registering).lower(), str(test_profile).lower())).encode('ascii'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--register', action='store_true')
    parser.add_argument('--test-profile', action='store_true')
    args = parser.parse_args()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    install(os.path.join(root, 'server', 'client'), args.register, args.test_profile)
