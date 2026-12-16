"""Render vertical scam-alert videos from videos/*.json.  python make.py [--no-voice]"""
import sys, json, math, wave, glob, os, subprocess, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS, SR = 1080, 1920, 30, 24000
GOLD=(255,196,61); RED=(255,82,82); GREEN=(52,211,153); WHITE=(248,250,252); GREY=(160,172,200); INK=(11,16,32)
FONT = '/usr/share/fonts/truetype/freefont/FreeSansBold.ttf'
NO_VOICE = '--no-voice' in sys.argv
_fonts = {}
def font(s): return _fonts.setdefault(s, ImageFont.truetype(FONT, s))
def ease(x): x=min(1,max(0,x)); return 1-(1-x)**3
def pop(x): x=min(1,max(0,x)); return 1+2.7*(x-1)**3+1.7*(x-1)**2

# ---------- audio ----------
_tts = None
def speak(text, voice):
    if NO_VOICE:
        return np.zeros(int(SR*max(2.0, len(text)*0.075)), np.float32)
    global _tts
    if _tts is None:
        from kokoro import KPipeline
        _tts = KPipeline(lang_code='h')
    parts = [np.asarray(a, np.float32) for _, _, a in _tts(text, voice=voice, speed=1.05)]
    a = np.concatenate(parts)
    return a / max(1e-6, np.abs(a).max()) * 0.9

rng = np.random.default_rng(7)
def t_(d): return np.arange(int(SR*d))/SR
def whoosh():
    t=t_(0.35); n=np.convolve(rng.standard_normal(len(t)), np.ones(12)/12, 'same')
    return n*np.sin(np.pi*t/0.35)**2*0.45
def ding():
    t=t_(0.5); return (np.sin(2*np.pi*1320*t)+0.5*np.sin(2*np.pi*1980*t))*np.exp(-t*9)*0.18
def ring():
    t=t_(1.4); on=((t%0.7)<0.45)
    return (np.sin(2*np.pi*440*t)+np.sin(2*np.pi*480*t))*on*0.13
def boom():
    t=t_(0.9); f=90*np.exp(-t*2)+35
    return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*4)*0.8
SFX = {'call':ring, 'chat':whoosh, 'big':boom, 'steps':whoosh, 'end':ding}

def music(total):
    t=t_(total); out=np.zeros_like(t)
    chords=[(110,130.8,164.8),(87.3,110,130.8),(98,123.5,146.8),(82.4,103.8,123.5)]
    for i in range(int(total//2)+1):
        a,b=i*2*SR, min(len(t),(i+1)*2*SR)
        if a>=len(t): break
        s=t[a:b]-t[a]
        out[a:b]=sum(np.sin(2*np.pi*f*s) for f in chords[i%4])*np.minimum(1,s*8)*np.minimum(1,(2-s)*8)*0.028
    beat=t%0.5
    out+=np.sin(2*np.pi*55*t)*np.exp(-beat*22)*0.12
    hat=(t+0.25)%0.5
    out+=rng.standard_normal(len(t))*np.exp(-hat*90)*0.025
    return out*np.minimum(1,(total-t)/1.0)

def mix(dst, src, at, gain=1.0):
    i=int(at*SR); j=min(len(dst), i+len(src))
    if j>i: dst[i:j]+=src[:j-i]*gain

# ---------- visuals ----------
def background(accent):
    y=np.linspace(0,1,H)[:,None,None]
    top=np.array(INK,float); bot=np.array(INK,float)*0.55+np.array(accent,float)*0.16
    img=Image.fromarray(np.repeat((top*(1-y)+bot*y),W,axis=1).astype(np.uint8),'RGB')
    d=ImageDraw.Draw(img)
    for x in range(0,W,90): d.line([x,0,x,H], fill=(24,31,54), width=1)
    for yy in range(0,H,90): d.line([0,yy,W,yy], fill=(24,31,54), width=1)
    return img.convert('RGBA')

def glow(color, r):
    im=Image.new('RGBA',(r*4,r*4),(0,0,0,0))
    ImageDraw.Draw(im).ellipse([r,r,r*3,r*3], fill=color+(95,))
    return im.filter(ImageFilter.GaussianBlur(r*0.45))

random.seed(3)
DOTS=[(random.random()*W, random.random()*H, 20+random.random()*60, random.randint(2,6)) for _ in range(45)]

def fit(d, text, size, width=W-140):
    while size>20 and max(d.textlength(l,font=font(size)) for l in text.split('\n'))>width: size-=4
    return size

def center(d, y, text, size, color, p=1.0, width=W-140):
    if p<=0: return
    s=fit(d,text,size,width); f=font(s)
    for i,line in enumerate(text.split('\n')):
        x=(W-d.textlength(line,font=f))/2; yy=y+i*s*1.28+(1-ease(p))*70
        a=int(255*ease(p))
        d.text((x+5,yy+6), line, font=f, fill=(0,0,0,int(a*0.6)))
        d.text((x,yy), line, font=f, fill=color+(a,))

def card(d, box, fill, outline):
    x0,y0,x1,y1=box
    d.rounded_rectangle([x0+10,y0+14,x1+10,y1+14], 40, fill=(0,0,0,110))
    d.rounded_rectangle(box, 40, fill=fill, outline=outline, width=5)

def warning(d, cx, cy, r, color):
    d.polygon([(cx,cy-r),(cx+r*1.1,cy+r*.8),(cx-r*1.1,cy+r*.8)], fill=color+(255,))
    d.rounded_rectangle([cx-r*.09,cy-r*.45,cx+r*.09,cy+r*.25], 8, fill=INK)
    d.ellipse([cx-r*.11,cy+r*.4,cx+r*.11,cy+r*.62], fill=INK)

def person(d, cx, cy, r):
    d.ellipse([cx-r,cy-r,cx+r,cy+r], fill=(62,76,120,255))
    d.ellipse([cx-r*.33,cy-r*.55,cx+r*.33,cy+r*.11], fill=GREY)
    d.chord([cx-r*.62,cy+r*.18,cx+r*.62,cy+r*1.3], 180, 360, fill=GREY)

def draw_scene(d, sc, t, dur):
    k=sc['type']; head=sc.get('title','')
    if k=='call':
        center(d,200,head,108,WHITE,t/.35)
        shake=math.sin(t*55)*12 if (t%0.7)<0.45 and t<1.6 else 0
        x=270+shake; y=640+(1-pop(t/.6))*600
        for i in range(3):
            q=(t*0.9+i/3)%1; r=300+q*260
            d.ellipse([540-r,y+430-r,540+r,y+430+r], outline=RED+(int(120*(1-q)),), width=6)
        card(d,[x,y,x+540,y+900],(24,33,62,255),(90,106,155,255))
        person(d,x+270,y+210,120)
        for i,(line,s,c) in enumerate([(sc.get('label','VIDEO CALL'),56,WHITE),(sc['caller'],52,GOLD),('unknown number',38,GREY)]):
            f=font(fit(d,line,s,480)); d.text((x+270-d.textlength(line,font=f)/2, y+380+i*85), line, font=f, fill=c)
        for cx,c in ((x+150,RED),(x+390,GREEN)):
            d.ellipse([cx-70,y+690,cx+70,y+830], fill=c+(255,))
            d.arc([cx-38,y+742,cx+38,y+800], 200, 340, fill=WHITE, width=18)
    elif k=='chat':
        center(d,250,head,76,GOLD,t/.3)
        gap=min(1.2,(dur-.8)/len(sc['items']))
        for i,msg in enumerate(sc['items']):
            p=(t-.3-i*gap)/.4
            if p<=0: continue
            y=480+i*250; side=60 if i%2==0 else 150
            x=side-(1-pop(p))*900*(1 if i%2==0 else -1)
            card(d,[x,y,x+870,y+190],(66,30,52,255),RED+(255,))
            f=font(fit(d,msg,62,780)); d.text((x+435-d.textlength(msg,font=f)/2, y+62), msg, font=f, fill=WHITE)
    elif k=='big':
        r=150*pop(t/.5)
        warning(d,540,480,max(1,r),GOLD)
        center(d,760,head,112,WHITE,(t-.25)/.4)
        if sc.get('sub'): center(d,1280,sc['sub'],62,GREY,(t-1.2)/.4)
    elif k=='steps':
        center(d,250,head,104,GOLD,t/.3)
        gap=min(1.3,(dur-.8)/len(sc['items']))
        for i,msg in enumerate(sc['items']):
            p=(t-.3-i*gap)/.4
            if p<=0: continue
            y=520+i*270+(1-ease(p))*120
            card(d,[60,y,1020,y+210],(20,52,58,255),GREEN+(255,))
            r=62*pop(p); d.ellipse([170-r,y+105-r,170+r,y+105+r], fill=GREEN+(255,))
            n=str(i+1); d.text((170-d.textlength(n,font=font(76))/2, y+68), n, font=font(76), fill=INK)
            d.text((270,y+74), msg, font=font(fit(d,msg,62,710)), fill=WHITE)
    elif k=='end':
        center(d,520,head,108,WHITE,t/.35)
        p=(t-.6)/.4
        if p>0:
            w=330*pop(p); card(d,[540-w,1080,540+w,1240],GOLD+(255,),WHITE+(255,))
            center(d,1122,'FOLLOW KARO',68,INK,p)
        center(d,1400,'Coin & Crown',88,GOLD,(t-.9)/.4)

ACCENT={'call':RED,'chat':RED,'big':GOLD,'steps':GREEN,'end':GOLD}

def render(path):
    v=json.load(open(path,encoding='utf-8'))
    name=os.path.splitext(os.path.basename(path))[0]
    voices=[speak(s['say'], v.get('voice','hm_omega')) for s in v['scenes']]
    durs=[max(3.0, len(a)/SR+0.55) for a in voices]
    total=sum(durs)
    audio=music(total)*(1.0 if NO_VOICE else 0.6)
    at=0
    for s,a,dur in zip(v['scenes'],voices,durs):
        mix(audio,whoosh(),at,0.7); mix(audio,SFX[s['type']](),at+0.05,0.8); mix(audio,a,at+0.25)
        if s['type'] in ('chat','steps'):
            gap=min(1.2 if s['type']=='chat' else 1.3,(dur-.8)/len(s['items']))
            for i in range(len(s['items'])): mix(audio,ding(),at+.3+i*gap,0.6)
        at+=dur
    audio=np.clip(audio,-1,1)
    os.makedirs('out',exist_ok=True)
    wav=f'out/{name}.wav'
    with wave.open(wav,'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((audio*32767).astype('<i2').tobytes())
    proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-',
        '-i',wav,'-c:v','libx264','-preset','medium','-crf','21','-pix_fmt','yuv420p','-af','loudnorm=I=-15:TP=-1.5','-ar','48000','-c:a','aac','-b:a','160k',
        '-shortest','-movflags','+faststart',f'out/{name}.mp4'], stdin=subprocess.PIPE)
    done=0; shots=[]
    for s,dur in zip(v['scenes'],durs):
        base=background(ACCENT[s['type']]); blob=glow(ACCENT[s['type']],230)
        n=round(dur*FPS)
        for k in range(n):
            t=k/FPS; g=(done+k)/FPS
            im=base.copy()
            im.alpha_composite(blob,(int(-350+math.sin(g*.7)*160), int(150+math.cos(g*.5)*200)))
            im.alpha_composite(blob,(int(420+math.cos(g*.6)*160), int(1150+math.sin(g*.8)*180)))
            layer=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(layer)
            for x,y,sp,r in DOTS:
                yy=(y-g*sp)%H; d.ellipse([x-r,yy-r,x+r,yy+r], fill=(255,255,255,55))
            draw_scene(d,s,t,dur)
            d.rounded_rectangle([40,50,40+max(16,(W-80)*g/total),66], 8, fill=GOLD+(255,))
            f=font(36); d.text((W-d.textlength('Coin & Crown',font=f)-48,92),'Coin & Crown',font=f,fill=(255,255,255,130))
            im.alpha_composite(layer)
            frame=im.convert('RGB')
            if k<6:  # punch-in on each new scene
                z=1+0.09*(1-k/6); zw,zh=int(W/z),int(H/z)
                frame=frame.crop(((W-zw)//2,(H-zh)//2,(W+zw)//2,(H+zh)//2)).resize((W,H))
            proc.stdin.write(frame.tobytes())
            if k==n-8: shots.append(frame.resize((360,640)))
        done+=n
    proc.stdin.close()
    if proc.wait(): sys.exit('ffmpeg failed')
    sheet=Image.new('RGB',(360*len(shots),640))
    for i,s in enumerate(shots): sheet.paste(s,(360*i,0))
    sheet.save(f'out/{name}.jpg',quality=85); os.remove(wav)
    print(name, f'{total:.1f}s')

for p in sorted(glob.glob('videos/*.json')): render(p)
