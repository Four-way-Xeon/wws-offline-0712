"""Optional 1219756 terrain intersections for airborne torpedoes. Python 2.7 / 3."""
from array import array
import base64
from collections import OrderedDict
import math
import sys
import zlib


def _cuts(x,z,dx,dz):
    """Fractions where a segment crosses integer grid lines, including negatives."""
    cuts = [0.,1.]
    for start,delta in ((x,dx),(z,dz)):
        lo,hi = sorted((start,start+delta))
        for edge in range(int(math.floor(lo))+1,int(math.ceil(hi))):
            cuts.append((edge-start)/delta)
    cuts.sort()
    return cuts


def _cell_hit(a,b,c,d,x,z,dx,dz,y,odd):
    """First submerged-to-solid crossing on the two faces of one grid cell."""
    # Reflect alternate cells so both diagonals use the same calculation.
    if odd:
        z,dz = 1.-z,-dz
        a,b,c,d = c,d,a,b
    cross = a-b-c+d

    def height(t):
        u,v = x+t*dx,z+t*dz
        return a-y+(b-a)*u+(c-a)*v+cross*min(u,v)

    left = height(0.)
    if left>=0.:
        return 0.
    right = height(1.)
    start = 0.
    # A diagonal ridge can cut the track even with both endpoints in water.
    t = (z-x)/float(dx-dz) if dx!=dz else 0.
    if 0.<t<1.:
        middle = height(t)
        if middle>=0.:
            return t*(-left)/(middle-left)
        start,left = t,middle
    if right>=0.:
        return start+(1.-start)*(-left)/(right-left)
    return None


def _tile_hit(tile,x,z,dx,dz,y):
    cells,grid = tile
    n = cells+1
    cuts = _cuts(x,z,dx,dz)
    for lo,hi in zip(cuts,cuts[1:]):
        if hi<=lo:
            continue
        mid = .5*(lo+hi)
        i = max(0,min(int(x+mid*dx),cells-1))
        j = max(0,min(int(z+mid*dz),cells-1))
        k = i+j*n
        a,b,c,d = grid[k],grid[k+1],grid[k+n],grid[k+n+1]
        if a<y and b<y and c<y and d<y:
            continue
        t = _cell_hit(a,b,c,d,x+dx*lo-i,z+dz*lo-j,dx*(hi-lo),dz*(hi-lo),y,(i+j)%2)
        if t is not None:
            return lo+t*(hi-lo)
    return None


class AirCoast(object):
    """Lazy cache of sparse 100-unit tiles. Heights are signed millimetres."""
    def __init__(self,records):
        self.tiles = dict((tuple(map(int,key.split(','))),v) for key,v in records.items())
        self.cache = OrderedDict()

    def _tile(self,key):
        if key not in self.tiles:
            return None
        if key in self.cache:
            tile = self.cache.pop(key)
        else:
            cells,encoded = self.tiles[key]
            if cells not in (128,256):
                raise ValueError('Unexpected air torpedo coast resolution')
            raw = zlib.decompress(base64.b64decode(encoded))
            data = array('i')
            if hasattr(data,'frombytes'):
                data.frombytes(raw)
            else:
                data.fromstring(raw)
            if data.itemsize!=4 or len(data)!=(cells+1)**2:
                raise ValueError('Invalid air torpedo coast tile')
            if sys.byteorder!='little':
                data.byteswap()
            tile = cells,data
        self.cache[key] = tile
        if len(self.cache)>12:
            self.cache.popitem(last=False)
        return tile

    def contact(self,start,end):
        """First contact at constant torpedo depth, including the entry point."""
        x,z = start[0]/100.,start[2]/100.
        dx,dz = (end[0]-start[0])/100.,(end[2]-start[2])/100.
        cuts = _cuts(x,z,dx,dz)
        for lo,hi in zip(cuts,cuts[1:]):
            if hi<=lo:
                continue
            mid = .5*(lo+hi)
            i,j = int(math.floor(x+mid*dx)),int(math.floor(z+mid*dz))
            tile = self._tile((i,j))
            if tile is None:
                continue
            n = tile[0]
            t = _tile_hit(tile,(x+lo*dx-i)*n,(z+lo*dz-j)*n,
                          dx*(hi-lo)*n,dz*(hi-lo)*n,start[1]*1000.)
            if t is not None:
                fraction = lo+(hi-lo)*t
                return tuple(a+(b-a)*fraction for a,b in zip(start,end))
        return None
