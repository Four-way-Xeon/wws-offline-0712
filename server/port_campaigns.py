"""1219756 CampaignsCommon port data and native task selection callbacks."""
import binascii
import json
import os
import struct


# campaigns.json is the 1219756 GameParams subset for PCQC001/002/006/010.
# These use the permanent default schedule, without historical regional dates.
# Original task text, conditions and rewards are read by the client itself.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'campaigns.json'), 'rb') as f:
    CAMPAIGNS = json.load(f)
CAMPAIGN_IDS = {c['id'] for c in CAMPAIGNS}
TASK_MISSIONS = {task: m for c in CAMPAIGNS for m in c['missions'] for task in m['tasks']}
LOCKED, OPENED, ACTIVATED, DONE, OPENED_BOSS, COMPLETED = range(6)


def initial(state):
    """CampaignsCommon expects None for a full dump, then four ID-keyed maps."""
    saved = state.get('campaigns', {})
    viewed = saved.get('viewed', [])
    active = saved.get('activeTasks', [])
    unlocked = saved.get('unlockedTasks', [])
    done = saved.get('doneTasks', [])
    looted = saved.get('lootedTasks', [])
    parameters, campaigns, missions, tasks = {}, {}, {}, {}
    for campaign in CAMPAIGNS:
        cid = campaign['id']
        parameters[cid] = (True, False, cid in viewed, 0, 0)
        # Every permanent campaign has exactly one initial mission. Each main
        # task unlocks the next mission in allMissions order after reward claim.
        opened = True
        for mission in campaign['missions']:
            mid, main = mission['id'], mission['main']
            stars = saved.get('missionStars', {}).get(mid, 0)
            status = LOCKED
            if opened:
                status = ACTIVATED
                if main in unlocked:
                    status = OPENED_BOSS
                if main in looted:
                    status = COMPLETED
            missions[mid] = (status, stars, 0)
            for tid in mission['tasks']:
                status = LOCKED
                if opened and (tid != main or tid in unlocked):
                    status = OPENED
                    if tid in active:
                        status = ACTIVATED
                    if tid in done:
                        status = DONE
                    if tid == main and tid in looted:
                        status = COMPLETED
                tasks[tid] = (status, tid in looted, saved.get('taskProgress', {}).get(tid, 0))
            opened = opened and main in looted
        campaigns[cid] = (COMPLETED if opened else OPENED, 0)
    return None, parameters, campaigns, missions, tasks


def _callback(name, tid, status=None):
    data = struct.pack('<I', tid)
    if status is not None:
        data += struct.pack('<B', status)
    return [dict(name=name, data=binascii.hexlify(data))]


def handle(state, gateway, command, args):
    if gateway != 18 or command not in (1, 2, 3, 4, 5, 6):
        return None
    if command == 1:
        from native_bootstrap import stream
        return [stream('onGetCampaigns', initial(state))]
    if len(args) != 1 or type(args[0]) not in (int, long):
        raise ValueError('Expected one campaign or task ID')
    item = args[0]
    if command == 6:
        if item not in CAMPAIGN_IDS:
            raise ValueError('Unknown campaign')
        viewed = state.setdefault('campaigns', {}).setdefault('viewed', [])
        if item not in viewed:
            viewed.append(item)
        return []
    if item not in TASK_MISSIONS:
        raise ValueError('Unknown campaign task')
    if command == 4:
        # Only the battle evaluator can establish progress and award loot.
        raise ValueError('Campaign reward unavailable without a verified result')
    snapshot = initial(state)
    status = snapshot[4][item][0]
    saved = state.get('campaigns', {})
    active = saved.get('activeTasks', [])
    if command == 2:
        if status == ACTIVATED:
            return _callback('onActivateTask', item)
        if status != OPENED:
            raise ValueError('Campaign task unavailable')
        wallet = state['wallet']
        premium = wallet.get('premiumLeft', 0) > 0 or wallet.get('wowsPremiumLeft', 0) > 0
        if len(active) >= (3 if premium else 2):
            raise ValueError('No vacant campaign task slot')
        state.setdefault('campaigns', {}).setdefault('activeTasks', []).append(item)
        return _callback('onActivateTask', item)
    if command == 3:
        if status not in (ACTIVATED, OPENED):
            raise ValueError('Campaign task cannot be cancelled')
        if item in active:
            active.remove(item)
            saved.get('taskProgress', {}).pop(item, None)
        return _callback('onDeactivateTask', item, OPENED)
    mission = TASK_MISSIONS[item]
    mission_state, stars, _ = snapshot[3][mission['id']]
    if item != mission['main'] or mission_state not in (ACTIVATED, OPENED_BOSS):
        raise ValueError('Invalid main task or locked mission')
    if stars < mission['stars']:
        raise ValueError('Not enough campaign stars')
    if status == LOCKED:
        state.setdefault('campaigns', {}).setdefault('unlockedTasks', []).append(item)
    elif status != OPENED:
        raise ValueError('Main task already active or completed')
    return _callback('onUnlockTask', item)
