"""1219756 local QA daily containers. Rewards are fixed local test grants."""
import binascii
import cPickle
import struct
import time

# GameEconomicParams._LOOT_PRICES_LIST stores increments. The client adds
# the cumulative price of previously claimed containers to the remaining XP.
PRICES = (2000, 10500, 24500)
ZULU, EQUAL_SPEED, SIERRA_MIKE = 4293750704, 4291653552, 4289556400
DAMAGE_CONTROL, REPAIR_PARTY, DEFENSIVE_AA = 4284653488, 4283604912, 4282556336
CREDITS, FREE_XP = 0, 16
REWARDS = {
    1: (('ResAdd', CREDITS, 50000), ('ResAdd', FREE_XP, 500), ('Item', ZULU, 3)),
    2: (('Item', ZULU, 4), ('Item', EQUAL_SPEED, 4), ('Item', SIERRA_MIKE, 4)),
    3: (('Item', DAMAGE_CONTROL, 3), ('Item', REPAIR_PARTY, 3), ('Item', DEFENSIVE_AA, 3)),
    4: (('ResAdd', FREE_XP, 750),),
    34: (('ResAdd', FREE_XP, 500), ('Item', EQUAL_SPEED, 3), ('Item', ZULU, 3)),
}


def seed(state,grant_test=False):
    """Initialize the timer. Only a new, explicitly isolated QA dock gets free claims."""
    if state.get('qaBoxesInitialized'):
        return state
    boxes = state['lootboxes']
    if grant_test and not boxes['boughtToday'] and not boxes['inStorage']:
        boxes['lootExp'] = max(boxes['lootExp'], sum(PRICES))
    if not boxes['dropAt']:
        tomorrow = time.localtime(time.time() + 86400)
        boxes['dropAt'] = int(time.mktime(tomorrow[:3] + (0, 0, 0, 0, 0, -1)))
    state['qaBoxesInitialized'] = True
    return state


def _queue(state):
    boxes = state['lootboxes']
    queue = state.get('boxQueue', [boxes['curBoxType']] * boxes['inStorage'])
    if len(queue) != boxes['inStorage'] or (queue and queue[-1] != boxes['curBoxType']):
        raise ValueError('Inconsistent container storage')
    return queue


def _store(state, queue):
    state['boxQueue'] = queue
    current = queue[-1] if queue else 0
    state['lootboxes'].update(inStorage=len(queue), curBoxType=current, isLucky=current == 4)


def apply(state, op, args):
    if op != 'BuyLootbox':
        return False
    kind = args.get('type')
    if type(kind) not in (int, long) or kind not in REWARDS:
        raise ValueError('Unavailable container type')
    boxes = state['lootboxes']
    bought = boxes['boughtToday']
    if not 0 <= bought < len(PRICES) or boxes['lootExp'] < PRICES[bought]:
        raise ValueError('Insufficient container XP or daily limit reached')
    _store(state, _queue(state) + [kind])
    boxes['lootExp'] -= PRICES[bought]
    boxes['boughtToday'] += 1
    return True


def _call(name, data):
    return dict(name=name, data=binascii.hexlify(data))


def changes(before, after):
    if before['lootboxes'] != after['lootboxes']:
        return {'lootboxes': after['lootboxes'].copy()}
    return {}


def notifications(before, after):
    boxes = after['lootboxes']
    if boxes['inStorage'] > before['lootboxes']['inStorage']:
        return [_call('onChangeLootbox', struct.pack('<4pBB', 'add', boxes['curBoxType'],
                                                      boxes['isLucky']))]
    # onGetLootboxRewards plays the opening animation. A simultaneous
    # 'remove' notification would lower the platform before it can open.
    return []


def _response(kind, rewards):
    data = cPickle.dumps((kind, rewards), 2)
    if len(data) >= 254:
        raise ValueError('Container callback exceeds single byte frame')
    return [_call('onGetLootboxRewards', chr(len(data)) + data)]


def handle(state, gateway, command, args):
    if (gateway, command) != (1, 25):
        return None
    queue = _queue(state)
    # The client takes a transaction lock before cmdI1, even for a stale
    # selection. A None rewards payload releases it and reports the failure.
    if (not queue or len(args) != 1 or type(args[0]) not in (int, long)
            or args[0] != queue[-1] or args[0] not in REWARDS):
        return _response(0, None)
    kind = queue[-1]
    rewards = [(tag, {'idx' if tag == 'Item' else 'type': key, 'count': count})
               for tag, key, count in REWARDS[kind]]
    calls = _response(kind, rewards)
    for tag, key, count in REWARDS[kind]:
        if tag == 'Item':
            storage = state['storage']
            storage[key] = storage.get(key, 0) + count
        else:
            state['wallet'][{CREDITS: 'credits', FREE_XP: 'freeXP'}[key]] += count
    _store(state, queue[:-1])
    return calls
