from PIL import Image, ImageDraw, ImageFilter, ImageChops
import numpy as np, math
S=2048; C=1024; R=900
BG=(10,8,20)
def grad(c1,c2,angle=45):
    y,x=np.mgrid[0:S,0:S]/S
    a=math.radians(angle); t=(x*math.cos(a)+y*math.sin(a)); t=(t-t.min())/(t.max()-t.min())
    arr=np.zeros((S,S,3))
    for i in range(3): arr[...,i]=c1[i]+(c2[i]-c1[i])*t
    return Image.fromarray(arr.astype(np.uint8))
def disc(r=R):
    m=Image.new("L",(S,S),0); ImageDraw.Draw(m).ellipse((C-r,C-r,C+r,C+r),fill=255); return m
def glow(img,mask,col,rad=60,k=0.7):
    g=Image.composite(col,Image.new("RGB",(S,S),0),mask).filter(ImageFilter.GaussianBlur(rad))
    return ImageChops.add(img,Image.eval(g,lambda v:int(v*k)))
def gloss(img,r=R):
    hl=Image.new("L",(S,S),0); ImageDraw.Draw(hl).ellipse((C-r*0.75,C-r*0.92,C+r*0.75,C-r*0.05),fill=60)
    hl=ImageChops.multiply(hl,disc(r)).filter(ImageFilter.GaussianBlur(40))
    img.paste((255,255,255),(0,0),hl); return img
def save(img,n): img.resize((1024,1024),Image.LANCZOS).save(n)

# 1) chill face orb
img=Image.new("RGB",(S,S),BG); g=grad((90,220,255),(255,90,200),45); d=disc()
img=glow(img,d,g,70,0.6); img.paste(g,(0,0),d)
f=Image.new("L",(S,S),0); fd=ImageDraw.Draw(f)
fd.arc((560,700,880,940),200,340,fill=255,width=64)
fd.arc((1168,700,1488,940),200,340,fill=255,width=64)
fd.arc((760,900,1288,1400),25,155,fill=255,width=70)
img.paste((28,18,48),(0,0),f)
blush=Image.new("L",(S,S),0); bd=ImageDraw.Draw(blush)
bd.ellipse((470,1000,690,1110),fill=90); bd.ellipse((1358,1000,1578,1110),fill=90)
img.paste((255,120,170),(0,0),blush.filter(ImageFilter.GaussianBlur(20)))
save(gloss(img),"round-1-chillface.png")

# 2) wave-split orb (two capsule colours meeting in a calm wave)
img=Image.new("RGB",(S,S),BG); d=disc()
top=Image.new("L",(S,S),0); td=ImageDraw.Draw(top)
pts=[(x, C+110*math.sin((x-C)/290)) for x in range(0,S+8,8)]
td.polygon([(0,0),(S,0)]+pts[::-1],fill=255)
top=top.rotate(-30,resample=Image.BICUBIC,center=(C,C))
gt=grad((80,230,255),(120,120,255),30); gb=grad((255,110,200),(255,170,90),30)
bot=ImageChops.subtract(d,top); topm=ImageChops.multiply(top,d)
img=glow(img,d,grad((120,170,255),(255,120,180),45),70,0.6)
img.paste(gt,(0,0),topm); img.paste(gb,(0,0),bot)
line=Image.new("L",(S,S),0); ImageDraw.Draw(line).line(pts,fill=255,width=26)
line=ImageChops.multiply(line.rotate(-30,resample=Image.BICUBIC,center=(C,C)),d)
img.paste((255,250,235),(0,0),line)
save(gloss(img),"round-2-wavesplit.png")

# 3) calm waves disc (sunset)
img=Image.new("RGB",(S,S),BG); d=disc()
bgd=grad((40,20,90),(20,10,40),90); img.paste(bgd,(0,0),d)
w=Image.new("L",(S,S),0); wd=ImageDraw.Draw(w)
for k in range(16):
    y0=280+k*100
    wd.line([(x,y0+55*math.sin(x/210+k*0.6)) for x in range(0,S,8)],fill=255,width=34)
w=ImageChops.multiply(w,disc(R-70))
g=grad((255,210,100),(170,80,255),90)
img=glow(img,w,g,40,0.7); img.paste(g,(0,0),w)
rim=Image.new("L",(S,S),0); ImageDraw.Draw(rim).ellipse((C-R,C-R,C+R,C+R),outline=255,width=40)
gr=grad((255,190,120),(150,100,255),45)
img=glow(img,rim,gr,50,0.8); img.paste(gr,(0,0),rim)
save(img,"round-3-calmwaves.png")
