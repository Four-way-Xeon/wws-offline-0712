"""Ship selection for the 15.11 import into 0.7.12."""

TECH_GROUPS = ('start', 'upgradeable', 'superShip', 'earlyAccess')
GOLD_GROUPS = ('premium', 'special', 'specialUnsellable', 'ultimate')


def category(group, species, tier, gold, tags):
    if group in GOLD_GROUPS:
        if tier >= 8 and gold > 0 and 'catalogueHidden' not in tags:
            return 'gold'
    elif group in TECH_GROUPS:
        if group == 'superShip' and tier == 11:
            return species
        if species in ('AirCarrier', 'Submarine'):
            return species
        if tier >= 9 and species in ('Cruiser', 'Battleship'):
            return species
    return None
