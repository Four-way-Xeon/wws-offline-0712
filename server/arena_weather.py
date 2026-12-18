"""Per-battle global weather for the native 1219756 scene and visibility rules."""
import json
import os
import random

from arena_codec import select
from arena_effects import CATALOG

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'data','arena_weather.json'),'rb') as stream:
    PRESETS = json.load(stream)['presets']

# Local rotation policy. Only graphics present in the selected scene are eligible.
CYCLONE_MAPS = frozenset((
    '14_Atlantic','15_NE_north','16_OC_bees_to_honey','18_NE_ice_islands',
    '19_OC_prey','20_NE_two_brothers','22_tierra_del_fuego','25_sea_hope',
    '37_Ridge','38_Canada','40_Okinawa','42_Neighbors','44_Path_warrior',
    '45_Zigzag','46_Estuary'))
CYCLONE_CHANCE = .10
DEFAULT = CATALOG['weatherRules']


def choose(spec,tier,seed,duration):
    rng = random.Random(seed)
    graphics = spec['weather']
    fair = [p for name,p in sorted(PRESETS.items()) if p['graphics'] in graphics
            and not p['adverse'] and p['graphics'] not in ('Snow','Storm','Night')]
    base = spec['defaultWeatherId']
    alternative = [p['id'] for p in fair if p['id']!=base]
    if alternative and rng.random()<.35:
        base = rng.choice(alternative)
    adverse = [p for name,p in sorted(PRESETS.items()) if p['adverse'] and p['graphics'] in graphics]
    if (tier>=7 and spec['key'] in CYCLONE_MAPS and adverse and duration>=900 and
            rng.random()<CYCLONE_CHANCE):
        return Forecast(base,duration,cyclone=rng.choice(adverse),period=rng.randint(300,420))
    # Early rain-like storms and snowfall here are graphics only. Rain_Logic
    # is not interchangeable with a fair preset, even when the map has Rain.
    intro = [p['id'] for name,p in sorted(PRESETS.items()) if not p['adverse']
             and p['graphics'] in graphics and p['graphics'] in ('Snow','Storm')]
    opening = rng.choice(intro) if intro and rng.random()<.22 else None
    return Forecast(base,duration,opening=opening)


def params(w,conditions=None):
    values = w.default(dict(kind='WEATHER_LOGIC_PARAMS'))
    for key in values:
        values[key] = DEFAULT.get(key,values[key])
    if conditions:
        values['bad'],values['maxShipVisionDistance'],values['maxPlaneVisionDistance'] = conditions
    return values


class Forecast(object):
    """One independent schedule on the elapsed battle clock (not port/countdown)."""
    def __init__(self,base,duration,opening=None,cyclone=None,period=360,
                 start=420,fade=30,warning=300,clearing=120):
        self.base = base
        self.initial = opening or base
        self.cyclone = cyclone
        self.start,self.end = start,start+period
        self.fade = fade
        self.notices = []
        self.items = []
        if opening and opening!=base:
            self.items.append((0,opening,base,fade))
            self.items.append((fade,base,base,duration))
        if cyclone:
            bad = cyclone['id']
            if not (0<=start-warning and 0<fade<period-clearing and self.end+fade<=duration):
                raise ValueError('Weather transitions outside the battle')
            self.notices = [(start-warning,bad,start),(self.end-clearing,base,self.end)]
            self.items.extend(((start,base,bad,start+fade),
                               (start+fade,bad,bad,self.end),
                               (self.end,bad,base,self.end+fade),
                               (self.end+fade,base,base,duration)))
        self.current = self.announced = self.conditions = None
        self.last_second = -1

    def limits(self,t):
        if not self.cyclone or t<self.start or t>=self.end+self.fade:
            return None
        f = min(1.,float(t-self.start)/self.fade,float(self.end+self.fade-t)/self.fade)
        def limit(field,source):
            return self.cyclone[field]+(1.-f)*(DEFAULT[source]-self.cyclone[field])
        return 1.,limit('sea','maxShipVisionDistance'),limit('air','maxPlaneVisionDistance')

    def update(self,w,logic,duel,second):
        if second<=self.last_second:
            return []
        self.last_second = second
        if not self.items:
            return []
        out = []
        # One nested change per field. Sending an old transition after a
        # delayed tick would start an already finished native interpolation.
        state = {'weather':{'globalWeather':{}}}
        def notify(key,value):
            out.append(w.nested_state('BattleLogic',state,('weather','globalWeather',key),value))
        for at,preset,due in self.notices:
            if at<=second<due and self.announced!=due:
                self.announced = due
                notify('notification',dict(param=preset,time=due))
        active = next((item for item in reversed(self.items) if second>=item[0]),None)
        if active and active!=self.current:
            self.current = active
            a,source,target,b = active
            notify('item',dict(fromParam=source,toParam=target,startTime=a,endTime=b))
        if out:
            out = [select(logic)]+out+[select()]
        conditions = self.limits(second)
        if self.conditions!=conditions:
            self.conditions = conditions
            duel.sight.set_weather(conditions)
            duel.map_at = 0.
            out += [select(),w.property('Avatar','weatherParams',params(w,conditions))]
        return out
