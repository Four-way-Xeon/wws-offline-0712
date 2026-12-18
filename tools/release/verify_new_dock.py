"""Read the installed daily save and the first client streams with the shipped runtime."""
from __future__ import print_function
import json
import os
import pickle
import sqlite3
import sys
import zlib


def check():
    home = os.getcwdu()
    if (os.path.basename(home) != 'WWS-Offline-0712' or
            not os.path.isfile(os.path.join(os.path.dirname(home), '.run-install-tests')) or
            not os.path.isfile(os.path.join(home, '.offline-0712'))):
        raise ValueError('Use only the private verification install')
    server = os.path.join(home, 'server')
    sys.path.insert(0, server)
    import port_store
    folder = os.path.join(server, 'saves')
    assert not os.path.exists(os.path.join(folder, 'qa-0712-ui-test.sqlite3'))
    path = os.path.join(folder, 'qa-0712.sqlite3')
    assert os.path.isfile(path)
    db = sqlite3.connect(path)
    try:
        db.execute('PRAGMA query_only=ON')
        state = port_store.read(db)
        assert db.execute('SELECT count(*) FROM receipts').fetchone() == (0,)
    finally:
        db.close()
    assert state['accountPoints'] == 0 and not state.get('arenaHistory')
    assert state['activeShip'] == 4293834736
    with open(os.path.join(server, 'data', 'native-bootstrap.json'), 'rb') as source:
        sequence = json.load(source)['sequence']

    def unpack(resource_id):
        data, = [record['data'] for record in sequence if record.get('resourceId') == resource_id]
        return pickle.loads(zlib.decompress(str(data).decode('hex')))

    stats = unpack(0x10d)[1][1]
    assert (stats['accTier'], stats['accPoints'], stats['accSeen']) == (1, 0, 1)
    for dock in (state, unpack(0x52a)):
        assert [sid for sid, row in dock['ships'] if row[0]] == [4293834736]
        assert dock['slots'] == 3 and dock['wallet']['credits'] == 10000
        assert all(dock['wallet'][k] == 0 for k in ('gold','freeXP','eliteXP','coal','steel'))
        assert not any(dock['storage'].values())
        assert dock['lootboxes']['lootExp'] == dock['lootboxes']['inStorage'] == 0
        assert [crew[4] for crew in dock['crews'][1]] == [1]
        assert dock['crews'][2][0] == {1:4293834736}
    print('PASS daily save and client data agree on level 1, Erie, 3 slots, 10000 credits, no test grants')


if __name__ == '__main__':
    check()
