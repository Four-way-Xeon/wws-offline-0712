"""Native 1219756 research, purchases, fitted modules and ship sales."""
import json
import os
import struct
from ship_extensions import PACKAGE

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'ships.json'), 'rb') as f:
    SHIPS = {int(k): v for k, v in json.load(f).items()}
SHIPS.update((int(sid), ship) for sid, ship in PACKAGE.get('port', {}).items())

SUPERSHIPS = {int(sid): row for sid, row in PACKAGE.get('superShips', {}).items()}
AZUR_CREWS = {int(sid): row for sid, row in PACKAGE.get('azurCrews', {}).items()}

ROOT_GROUPS = ('start', 'upgradeableExclusive')
TREE_GROUPS = ROOT_GROUPS + ('upgradeable',)
RESEARCH = ('ExploreRootShip', 'ExploreShip', 'ExploreShipWOFreeXP')
MODULE_RESEARCH = ('ExploreUserComponent', 'ExploreUserComponentWOFreeXP')
INSTALL = ('InstallUserComponent', 'BuyAndInstallUserComponent')
SELL = ('SellShip', 'FullSellShip')
SLOT_COST = 300
# The ship catalog contains the shared group. On the NA realm the client
# applies groupCustom.NA='premium' to these 1219756 entries before creating
# the research tree (ShipCategories.AUTO_EXPLORE and CAN_BUY).
NA_PREMIUM = frozenset("""
    PASB508 PASB705 PASC507 PASD029 PASD508 PBSB002 PBSB507 PFSB506
    PFSB508 PFSC506 PGSB002 PGSB507 PGSC506 PGSD508 PISB508 PISC506
    PISC507 PJSB008 PJSB506 PJSB507 PJSC038 PJSD518 PRSB505 PRSC001
    PRSC506 PRSD505 PRSD507 PUSC506 PWSD501 PZSC506 PZSD506 PZSD508
""".split())


def _stock(ship):
    return {m['type']: int(mid) for mid, m in ship['modules'].items() if not m['prev']}


def seed(state):
    # ExploringAndStorage treats a key with count zero as researched.
    for sid, data in state['ships']:
        for mid in _stock(SHIPS[sid]).values():
            state['storage'].setdefault(mid, 0)
    return state


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _number(args, key):
    value = args.get(key)
    _require(type(value) in (int, long) and 0 < value <= 0xffffffff, 'Invalid ' + key)
    return value


def _replace(state, sid, data):
    for index, (existing, _) in enumerate(state['ships']):
        if existing == sid:
            state['ships'][index] = (sid, data)
            return
    state['ships'].append((sid, data))


def _unfitted(owned=False, xp=0):
    return (owned, xp, '', [[], ([], 0, []), ([], 0), []])


def unlock_branch(state, sid):
    """Unlock a tree ship and its incoming path without buying ships or modules."""
    if SHIPS[sid]['group'] not in TREE_GROUPS:
        raise ValueError('Not a technology tree ship')
    incoming = {}
    for parent, ship in SHIPS.iteritems():
        if ship['group'] not in TREE_GROUPS:
            continue
        for mid, module in ship['modules'].iteritems():
            for next_ship in module['nextShips']:
                incoming.setdefault(next_ship, []).append((not module['prev'],parent,int(mid)))
    known = dict(state['ships'])
    storage = state['storage']

    def unlock(target, visiting):
        ship = SHIPS[target]
        if target in visiting:
            raise ValueError('Cycle in technology tree')
        if target in SUPERSHIPS:
            parent = SUPERSHIPS[target]['predecessor']
            if parent:
                unlock(parent, visiting | {target})
                for mid in SUPERSHIPS[target].get('prerequisiteModules', []):
                    for ancestor in _chain(SHIPS[parent]['modules'], mid):
                        storage.setdefault(ancestor, 0)
        elif ship['group'] not in ROOT_GROUPS:
            options = incoming.get(target, ())
            if not options and str(target) in PACKAGE.get('port', {}):
                from port_tech_tree import editor_parents
                options = editor_parents(target)
            if not options:
                raise ValueError('Missing technology tree branch')
            _,parent,mid = max(options, key=lambda row: (row[1] in known, row[0], -row[1], -row[2]))
            unlock(parent, visiting | {target})
            for ancestor in _chain(SHIPS[parent]['modules'], mid):
                storage.setdefault(ancestor, 0)
        if target not in known:
            known[target] = row = _unfitted()
            state['ships'].append((target, row))
        for mid in _stock(ship).values():
            storage.setdefault(mid, 0)

    unlock(sid, set())


def seed_premium(state):
    """Expose the NA client premium tree as researched without granting ownership."""
    known = dict(state['ships'])
    for sid, ship in sorted(SHIPS.items()):
        if ship['index'] not in NA_PREMIUM or ship['group'] != 'special':
            continue
        if sid not in known:
            state['ships'].append((sid, _unfitted()))
        for mid in _stock(ship).values():
            state['storage'].setdefault(mid, 0)
    return state


def buy_special(state, sid):
    """Purchase a catalog special ship from the local shop or NA premium tree."""
    _require(type(sid) in (int, long), 'Invalid ship ID')
    ship = SHIPS.get(sid)
    _require(ship and ship['group'] == 'special' and ship['costGold'] > 0,
             'Not a purchasable special ship')
    _require(state['slots'] > 0, 'No free ship slot')
    _require(state['wallet']['gold'] >= ship['costGold'], 'Insufficient gold')
    # In this build the native finish is first, except HSF Harekaze where
    # PJES508 is second. Permanent finishes are held separately per ship.
    camo = ship['permoflages'][1 if ship['index'] == 'PJSD708' else 0]
    grant_bundle_ship(state, sid, camo)
    if sid in AZUR_CREWS:
        import port_crew
        port_crew.deliver_azur(state, sid)
    state['wallet']['gold'] -= ship['costGold']
    state['slots'] -= 1
    return True


def grant_bundle_ship(state, sid, camo):
    """Deliver the ship and its finish. The caller accounts for cost and berth."""
    ship = SHIPS.get(sid)
    _require(ship and camo in ship['permoflages'], 'Invalid ship finish')
    old = dict(state['ships']).get(sid)
    _require(not old or not old[0], 'Ship already owned')
    _require(sid not in state.get('locked', {}) and sid not in state.get('battleLocked', {})
             and sid not in state.get('rents', {}), 'Ship locked or rented')
    data = _unfitted(True, old[1] if old else 0)
    data[3][1][0].append(camo)
    state.setdefault('hold', {}).setdefault(sid, {})[camo] = 1
    for key, module in ship['modules'].items():
        mid = int(key)
        # Free alternate configurations are included with a special ship.
        state['storage'][mid] = max(state['storage'].get(mid, 0), int(bool(module['prev'])))
    _replace(state, sid, data)


def _pay_xp(state, sid, xp, free):
    wallet = state['wallet']
    source = dict(state['ships']).get(sid)
    use = min(source[1], xp) if source else 0
    deficit = xp - use
    _require(not deficit or free and deficit <= wallet['freeXP'], 'Insufficient XP')
    if use:
        _replace(state, sid, (source[0], source[1] - use, source[2], source[3]))
    wallet['freeXP'] -= deficit


def _explore(state, op, args, sid, ship):
    prev = None
    if op == 'ExploreRootShip':
        _require(ship['group'] in ROOT_GROUPS, 'Not a root ship')
    else:
        prev = _number(args, 'prevShipID')
        _require(prev in dict(state['ships']), 'Previous ship not researched')
        _require(any(sid in module['nextShips'] and
                     (not module['prev'] or int(key) in state['storage'])
                     for key, module in SHIPS[prev]['modules'].items()),
                 'Missing research path or prerequisite module')
    complete_research(state, sid, prev, ship['costXP'], not op.endswith('WOFreeXP'))


def complete_research(state, sid, previous, xp, free):
    _require(sid not in dict(state['ships']), 'Ship already researched')
    _pay_xp(state, previous, xp, free)
    _replace(state, sid, _unfitted())
    for mid in _stock(SHIPS[sid]).values():
        state['storage'].setdefault(mid, 0)


def purchase(state, sid, credits):
    import port_clan
    ship = SHIPS[sid]
    data = dict(state['ships']).get(sid)
    _require(data and not data[0], 'Ship already owned or unresearched')
    _require(sid not in state.get('locked', {}) and sid not in state.get('battleLocked', {}),
             'Ship locked')
    _require(state['slots'] > 0, 'No free ship slot')
    price = port_clan.purchase_cost(state, ship['level'], credits)
    _require(0 <= price <= state['wallet']['credits'], 'Insufficient credits')
    state['wallet']['credits'] -= price
    state['slots'] -= 1
    _replace(state, sid, _unfitted(True, data[1]))


def _installed(ship, packed):
    config = _stock(ship)
    _require(len(packed) % 4 == 0, 'Invalid fitted module data')
    for mid in struct.unpack('<%dI' % (len(packed) // 4), packed):
        module = ship['modules'].get(str(mid))
        _require(module, 'Fitted module absent from this ship')
        config[module['type']] = mid
    return config


def _chain(modules, mid):
    while mid:
        yield mid
        mid = modules[str(mid)]['prev']


def _fit(ship, current, mid):
    """Fit required earlier branches and remove upgrades invalidated by a downgrade."""
    modules = ship['modules']
    result = current.copy()
    requested = modules[str(mid)]['type']
    result[requested] = mid
    for ancestor in _chain(modules, mid):
        kind = modules[str(ancestor)]['type']
        if ancestor not in _chain(modules, result[kind]):
            result[kind] = ancestor
    stock = _stock(ship)
    for kind, fitted in list(result.items()):
        for ancestor in _chain(modules, fitted):
            needed = modules[str(ancestor)]['type']
            if ancestor not in _chain(modules, result[needed]):
                result[kind] = stock[kind]
                break
    return result


def _module(state, op, args, sid, ship, data):
    mid = _number(args, 'ucID')
    module = ship['modules'].get(str(mid))
    _require(module, 'Module not available on this ship')
    storage = state['storage']
    if op in MODULE_RESEARCH:
        prev = module['prev']
        # The old dock can include a free base module again in a research batch.
        if not prev and not module['costXP'] and mid in storage:
            return
        _require(mid not in storage, 'Module already researched')
        if prev:
            _require(not ship['modules'][str(prev)]['prev'] or prev in storage, 'Missing earlier module')
        _pay_xp(state, sid, module['costXP'], not op.endswith('WOFreeXP'))
        storage[mid] = 0
        return
    _require(data[0], 'Ship not owned')
    current = _installed(ship, data[2])
    _require(mid not in current.values(), 'Module already fitted')
    fitted = _fit(ship, current, mid)
    changes = storage.copy()
    price = 0
    for kind, new_id in fitted.items():
        old_id = current[kind]
        if old_id == new_id:
            continue
        item = ship['modules'][str(new_id)]
        _require(not item['prev'] or new_id in storage, 'Module not researched')
        if changes.get(new_id, 0):
            changes[new_id] -= 1
        else:
            _require(op == 'BuyAndInstallUserComponent', 'Module not in storage')
            price += item['costCR']
        changes[old_id] = changes.get(old_id, 0) + 1
    _require(price <= state['wallet']['credits'], 'Insufficient credits')
    state['wallet']['credits'] -= price
    storage.update(changes)
    packed = struct.pack('<%dI' % len(fitted), *sorted(fitted.values()))
    _replace(state, sid, (True, data[1], packed, data[3]))


def _sell(state, op, sid, ship, data):
    remaining = [key for key, row in state['ships'] if key != sid and row[0]]
    _require(data[0] and remaining, 'Cannot sell last ship or unowned ship')
    _require(sid not in state['crews'][2][0].values(), 'Crew still assigned')
    _require(sid not in state.get('rents', {}), 'Cannot sell rented ship')
    installed = _installed(ship, data[2])
    storage = state['storage'].copy()
    base = ship['costCR'] + 1500 * ship['costGold']
    # Stock components belong to the hull. Unfitted stock is consumed on sale.
    for kind, mid in _stock(ship).items():
        fitted = installed[kind]
        if fitted != mid:
            if storage.get(mid, 0):
                storage[mid] -= 1
            else:
                base -= ship['modules'][str(mid)]['costCR']
            storage[fitted] = storage.get(fitted, 0) + 1
    upgrades = 0
    if op == 'FullSellShip':
        for key, module in ship['modules'].items():
            mid = int(key)
            if module['prev'] and storage.get(mid, 0):
                upgrades += module['costCR']
                storage[mid] -= 1
    mods = [mid for mid in data[3][0] if mid]
    mod_cost = 0
    if mods:
        from port_items import ITEMS
        for mid in mods:
            _require(mid in ITEMS, 'Unknown modernization')
            mod_cost += max(0, ITEMS[mid]['costCR']) + 1500 * max(0, ITEMS[mid]['costGold'])
    state['wallet']['credits'] += max(0, base) // 2 + upgrades // 2 + mod_cost // 2
    state['storage'].update(storage)
    _replace(state, sid, _unfitted(False, data[1]))
    state['slots'] += 1
    if state['activeShip'] == sid:
        state['activeShip'] = remaining[0]


def apply(state, op, args):
    if op == 'BuySlot':
        _require(state['wallet']['gold'] >= SLOT_COST, 'Insufficient gold')
        state['wallet']['gold'] -= SLOT_COST
        state['slots'] += 1
        return True
    if op not in RESEARCH + MODULE_RESEARCH + INSTALL + SELL + ('BuyShip',):
        return False
    sid = _number(args, 'shipID')
    ship = SHIPS.get(sid)
    _require(ship and ship['group'] in TREE_GROUPS + ('special',), 'Unsupported ship')
    data = dict(state['ships']).get(sid)
    if ship['group'] == 'special':
        if op == 'BuyShip':
            _require(ship['index'] in NA_PREMIUM, 'Ship available in local shop only')
            return buy_special(state, sid)
        _require(op not in RESEARCH and data and data[0], 'Special ship not owned')
    if op in RESEARCH:
        _require(not data, 'Ship already researched')
        _explore(state, op, args, sid, ship)
        return True
    _require(data, 'Ship not researched')
    _require(sid not in state.get('locked', {}) and sid not in state.get('battleLocked', {}),
             'Ship locked')
    if op == 'BuyShip':
        purchase(state, sid, ship['costCR'])
    elif op in SELL:
        _sell(state, op, sid, ship, data)
    else:
        _module(state, op, args, sid, ship, data)
    return True
