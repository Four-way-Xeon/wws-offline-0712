"""Read the ordered 1219756 result fields. For maintainers, not used by the game."""
from __future__ import print_function

import json
import os
import sys
import zipfile


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, 'server', 'client', 'bin', '1219756', 'res', 'scripts.zip')
TARGET = os.path.join(ROOT, 'server', 'data', 'arena_afterbattle.json')


def export(archive, read_constants):
    # BattleResultsShared builds CLIENT_PUBLIC_RESULTS by concatenating
    # PLAYER_INFO, VEH_COMMON_RESULTS, VEH_CLIENT_RESULTS and SubRibbon names.
    # The order of these tuples matters, including the camelCase fields.
    shared = read_constants(archive.read('scripts/m93d821fc.pyc')).co_consts
    names = read_constants(archive.read('scripts/m68fb4aba.pyc')).co_consts
    ribbons = [v for v in names if isinstance(v, str) and v.startswith('RIBBON_')]
    if len(ribbons) != 24 or ribbons[5] != 'RIBBON_FRAG':
        raise ValueError('Unexpected 1219756 SubRibbon table')
    tables = dict(common=shared[462], interaction=shared[463], initial=shared[472],
                  costs=shared[473], subtotal=shared[474], private=shared[475],
                  player=shared[470]+shared[465]+shared[469]+tuple(ribbons))
    for key, size, first, last in (
            ('common', 16, 'arena_id', 'pve_info'),
            ('interaction', 88, 'is_primary_spotted_by_ship', 'planes_killed'),
            ('initial', 5, 'credits', 'credits_compensation'),
            ('costs', 32, 'auto_repair_list', 'aogas_online'),
            ('subtotal', 6, 'elite_exp', 'acc_level'),
            ('private', 31, 'team_id', 'individual_tasks'),
            ('player', 199, 'account_db_id', 'RIBBON_BOMB_RICOCHET')):
        fields = tables[key]
        if (len(fields) != size or len(set(fields)) != size or fields[0] != first
                or fields[-1] != last or not all(isinstance(s,str) for s in fields)):
            raise ValueError('Unexpected 1219756 fields for '+key)
    return dict(build='0.7.12.1219756',fields=tables)


if __name__ == '__main__':
    import native_script_codec as reader
    with zipfile.ZipFile(ARCHIVE) as source:
        data = export(source,reader.decode)
    with open(TARGET,'wb') as out:
        out.write(json.dumps(data,sort_keys=True,indent=2,separators=(',',': '))+'\n')
    print('Ocean post-battle fields', sorted((k,len(v)) for k,v in data['fields'].items()))
