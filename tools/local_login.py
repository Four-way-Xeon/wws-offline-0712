"""Create or replace the verifier for this project's local native login."""
from __future__ import print_function

import argparse
import ctypes
import getpass
import hashlib
import json
import os
import re
import tempfile


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUNDS = 600000


def document(account, password):
    salt = os.urandom(16)
    verifier = hashlib.pbkdf2_hmac('sha256', password, salt, ROUNDS)
    return dict(schema=1, account=account, salt=salt.encode('hex'), verifier=verifier.encode('hex'))


def valid_account(account):
    if len(account) > 100:
        return False
    if '@' in account:
        return bool(re.match(r'^[a-zA-Z0-9_.+\-]+@[a-zA-Z0-9\-]+(?:\.[a-zA-Z0-9\-]+)+\Z', account))
    return bool(re.match(r'^[a-zA-Z0-9_.+\-]*[a-zA-Z0-9][a-zA-Z0-9_.+\-]*\Z', account))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test-profile', action='store_true')
    args = parser.parse_args()
    if not os.isatty(0):
        parser.error('Open the launcher in an interactive terminal to set the local password.')
    account = raw_input('Local account [offline@local.test]: ').strip() or 'offline@local.test'
    if not valid_account(account):
        parser.error('Enter an account name using letters, digits, dots, underscores, plus signs or hyphens, or use an email address.')
    password = getpass.getpass('New local password (8-64 characters): ')
    if not 8 <= len(password) <= 64 or any(ord(char) < 32 or ord(char) > 126 for char in password):
        parser.error('Use 8-64 printable ASCII characters.')
    if getpass.getpass('Confirm local password: ') != password:
        parser.error('The passwords differ.')
    name = 'local-login-test.json' if args.test_profile else 'local-login.json'
    folder = os.path.join(ROOT, 'server', 'state')
    path = os.path.join(folder, name)
    verifier = document(account, password)
    if os.path.isfile(path):
        with open(path, 'rb') as source:
            previous = json.load(source)
        if previous.get('playerName'):
            verifier['playerName'] = previous['playerName']
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
        temporary = stream.name
        json.dump(verifier, stream)
    try:
        if not ctypes.windll.kernel32.MoveFileExW(unicode(temporary), unicode(path), 1):
            raise ctypes.WinError()
    finally:
        if os.path.isfile(temporary):
            os.remove(temporary)
    print('Saved the local account verifier for %s.' % account)


if __name__ == '__main__':
    main()
