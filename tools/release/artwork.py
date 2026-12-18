"""Painter for the installer's local nautical chart, companion icon and ship header."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageOps, ImageFont
import math, random

def paint(out,stage):
    def make_icon():
        factor=4
        icon=Image.new('RGBA',(256*factor,)*2)
        d=ImageDraw.Draw(icon)
        def points(v):return [(int(x*factor),int(y*factor))for x,y in v]
        def box(v):return tuple(int(x*factor)for x in v)
        def arc(x,w1,w2):
            d.arc(box(x),15,165,'#55dcd0',width=w1*factor)
            d.arc(box(x),195,345,'#e2b874',width=w2*factor)
        d.rounded_rectangle(box((6,6,250,250)),56*factor,fill='#0a263c',outline='#2d6171',width=6*factor)
        arc((35,35,221,221),8,6)
        d.polygon(points([(157,65),(146,131),(97,191),(110,122)]), fill='#fff1d2')
        d.polygon(points([(157,65),(146,131),(127,128)]),fill='#f1b968')
        d.polygon(points([(110,122),(127,128),(146,131),(97,191)]),fill='#41c9bd')
        for x,y in [(34,128),(222,128),(128,34),(128,222)]:
            d.ellipse(box((x-6,y-6,x+6,y+6)),fill='#e8e4c6')
        d.ellipse(box((117,117,137,137)), fill='#0e3944',outline='white',width=3*factor)
        icon=icon.resize((256,256),Image.Resampling.LANCZOS)
        icon.save(out/'nautical.ico',sizes=[(n,n)for n in(16,20,24,32,40,48,64,96,128,256)])
    make_icon()
    w,h=760,154
    s=3
    random.seed(712)
    im=Image.new('RGB',(w*s,h*s))
    px=im.load()
    for j in range(h*s):
        y=j/s
        for i in range(w*s):
            x=i/s
            a=math.exp(-((x-589)/212)**2-((y-105)/88)**2)
            q=y/h
            noise=random.gauss(0,1.5)
            px[i,j]=tuple(int(max(0,min(255,base+inc*a+q*dy+noise))) for base,inc,dy in ((9,32,3),(28,84,12),(48,81,9)))
    def ink():return ImageDraw.Draw(im,'RGBA')
    d=ink()
    def line(v,c,n=0.7):d.line([(round(x*s),round(y*s))for x,y in v],fill=c,width=max(1,int(n*s)))
    def circ(x,y,r,c,n=.55):
        d.ellipse(tuple(int(v*s)for v in (x-r,y-r,x+r,y+r)),outline=c,width=max(1,round(n*s)))
    def polar(x,y,r,t):return (x+r*math.cos(math.radians(t)),y+r*math.sin(math.radians(t)))
    for i in range(0,w,32):line([(i,0),(i,h)],(159,211,215,14),.45)
    for j in range(0,h,32):line([(0,j),(w,j)],(159,211,215,14),.45)
    x,y=578,98
    for r in (30,60,90,115,119,146,180):
        circ(x,y,r,(180,230,218,81 if r in (115,119) else 41))
    for t in range(-180,180,2):
        major=t%10==0
        line([polar(x,y,119,t),polar(x,y,130 if t%30==0 else 126 if major else 122,t)],(206,238,226,135 if major else 70),.98 if major else .6)
    for t in range(0,360,30):
        line([polar(x,y,0,t),polar(x,y,180,t)],(184,224,221,28),.5)
    # Faint contour lines at the two margins.
    for j in range(8):
        points=[]
        for i in range(0,196):
            px0=318+i*.64+j*9+math.sin(i*.06)*10+math.cos(i*.123)*4
            points.append((px0,160-i))
        line(points,(140,224,208,20),.55)
        line([(x+372,y)for x,y in points],(126,215,205,42),.55)
    path=[(260,146),(404,76),(489,91),(654,32),(760,58)]
    for (x1,y1),(x2,y2) in zip(path,path[1:]):
        length=math.hypot(x2-x1,y2-y1)
        for j in range(0,int(length),8):
            line([(x1+(x2-x1)*p/length,y1+(y2-y1)*p/length) for p in(j,j+4.0)],(223,198,140,116),.9)
    for x0,y0 in (path[1],path[3]):
        circ(x0,y0,2.2,(255,219,163,230),1.7)
        circ(x0,y0,5.6,(255,219,163,90),.8)
    # Atmospheric low clouds and a broken horizon.
    fog=Image.new('RGBA',im.size)
    fd=ImageDraw.Draw(fog)
    for _ in range(39):
        cx=random.randint(338,w);cy=random.randint(70,111)
        rx=random.randint(10,110)
        fd.ellipse(((cx-rx)*s,(cy-4)*s,(cx+rx)*s,(cy+4)*s),fill=(204,235,225,random.randint(2,38)))
    im.paste(fog.filter(ImageFilter.GaussianBlur(radius=9*s)),mask=fog.getchannel('A').filter(ImageFilter.GaussianBlur(radius=10*s)))
    d=ink()
    for py in range(107*s,h*s):
        alpha=int(33+(py/s-107)*3.1)
        d.line((0,py,w*s,py),fill=(5,24,42,alpha))
    for _ in range(545):
        x0=random.uniform(340,775);y0=random.uniform(107,154)
        alpha=max(0,int(random.random()*77*(1-(y0-107)/67)*min(1,(x0-340)/150)))
        line([(x0,y0),(x0+random.uniform(2,29),y0+random.uniform(-0.8,0.8))],(135,207,209,alpha),random.uniform(.3,1))
    vessel=Image.open(stage/'gui/ship_previews/PJSB111.png').convert('RGBA')
    vessel=vessel.crop((12,39,211,106))
    vessel=ImageEnhance.Contrast(vessel).enhance(1.07)
    vessel=ImageEnhance.Brightness(vessel).enhance(1.08)
    vessel=vessel.resize((290*s,98*s),Image.Resampling.LANCZOS)
    alpha=vessel.getchannel('A')
    for py in range(88*s,98*s):
        value=max(0,min(1,(95*s-py)/(6*s)))
        alpha.paste(alpha.crop((0,py,290*s,py+1)).point(lambda v:v*value),(0,py))
    vessel.putalpha(alpha)
    im.paste(vessel,(437*s,18*s),vessel)
    d=ink()
    for _ in range(200):
        xa=random.uniform(410,723);ya=random.uniform(107,117)
        line([(xa,ya),(xa+random.uniform(2,13),ya+random.uniform(-.6,.6))],(206,243,239,random.randint(5,74)),random.uniform(.3,1.2))
    for i in range(10,760,10):
        n=6 if i%50==0 else 2
        line([(i,154-n),(i,154)],(111,191,186,86),.8)
    im.save(out/'banner.png',optimize=True)

if __name__=='__main__':
    base=Path(__file__).resolve().parents[2]/'server/state/superships'
    paint(base/'release',base/'package')

