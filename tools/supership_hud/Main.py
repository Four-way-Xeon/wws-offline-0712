API_VERSION = 'API_v1.0'
MOD_NAME = 'OfflineXI'


def _end_battle(*args):
    flash.call('offlineXI.state', ['', 0, False, False, False, 0, 0, False])


events.onBattleQuit(_end_battle)
