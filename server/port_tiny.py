"""Data-only codec for the compact 1219756 dock protocol (Python 2)."""
import struct

def dumps(value):
    def head(kind, n):
        if n < 31:
            return chr(n*8+kind)
        raise ValueError('Oversized TinyPickle field')
    def encode(v):
        if type(v) is bool: return '\x09' if v else '\x01'
        if isinstance(v,(int,long)):
            n=abs(v)
            size=max(1,(n.bit_length()+7)//8)
            if size>4: raise ValueError('Dock integer out of range')
            return chr((size-1)*8 + (32 if v<0 else 0))+struct.pack('<I',n)[:size]
        if isinstance(v,unicode):v=v.encode('utf-8')
        if isinstance(v,str):return head(3,len(v))+v
        if isinstance(v,(list,tuple)):return head(4,len(v))+''.join(map(encode,v))
        if isinstance(v,dict):return head(5,len(v))+''.join(encode(k)+encode(s) for k,s in v.items())
        raise ValueError('Invalid dock data')
    return encode(value)

def loads(data):
    cursor=[0]
    def take(n):
        start=cursor[0]
        if start+n>len(data):raise ValueError('Truncated dock message')
        cursor[0]+=n
        return data[start:start+n]
    def decode(depth=0):
        if depth>25:raise ValueError('Deep dock message')
        tag=ord(take(1))
        kind,n=tag&7,tag>>3
        if kind==0 and n<8:
            magnitude=struct.unpack('<I',take(1+(n&3)).ljust(4,'\0'))[0]
            return -magnitude if n&4 else magnitude
        if kind==1 and n<2:return bool(n)
        if kind==3:return take(n)
        if kind==4:return [decode(depth+1) for _ in xrange(n)]
        if kind==5:
            result={}
            for _ in xrange(n):
                key=decode(depth+1)
                if type(key) not in (int,long,str) or key in result:raise ValueError('Invalid key')
                result[key]=decode(depth+1)
            return result
        raise ValueError('Unsupported dock tag %02x'%tag)
    result=decode()
    if cursor[0]!=len(data):raise ValueError('Trailing dock data')
    return result
