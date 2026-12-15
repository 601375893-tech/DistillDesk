"""DistillDesk 0.10 · local 60 s walkthrough, from captured application states."""
import argparse
import json
import math
import subprocess
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from reel_narration import LINES, OUT

W,H,FPS=1920,1080,30
SHOTS=OUT/"shots"
RECT=json.loads((SHOTS/"rects.json").read_text())
REG=json.loads((SHOTS/"regions.json").read_text())
PAPER="#fff9e9"
MINT="#9ae5c2"
YELLOW="#ffce63"
INK="#123c39"
FOG="#b2d0c4"
LINE="#39645c"
FONTS=Path("/System/Library/Fonts")
ICON=Image.open(OUT/"icon/AppIcon.iconset/icon_512x512.png").convert("RGBA")
cv2.setNumThreads(4)
# Seconds, UI state, chapter, space for a left note, focus at start/end, click time.
# Coordinates are CSS pixels in the original 1360x920 viewport, never reconstructed UI.
CUT=[
(0,"open",0,None,None,None,0),
(5,"home",1,None,(680,327,1360),(801,422,610),7.28),
(7.5,"gallery",1,None,(800,280,1110),(635,264,760),8.37),
(8.53,"search_blank",1,None,(635,264,760),(635,264,760),0),
(9.04,"search_one",1,None,(635,264,760),(635,264,760),0),
(9.32,"search",1,None,(635,264,760),(634,413,744),11.04),
(11.25,"example",1,None,(680,256,850),(680,251,806),11.98),
(12.13,"original",1,None,(680,265,806),(680,279,786),0),
(13.65,"original",1,None,(680,679,820),(680,747,805),14.79),
(15,"task",2,("04","知识卡片","示例已预填结果","这次看第三张"),(732,401,913),(642,535,758),0),
(18.75,"card",2,None,(746,462,983),(609,457,704),22.30),
(22.5,"proof",2,("00:54","听清例外","上次由主管特批","这次仍要核查"),(678,477,709),(680,480,620),0),
(28.15,"missing",2,None,(713,460,920),(597,460,688),0),
(31.65,"sop",3,None,(755,425,1000),(661,509,810),0),
(35.5,"review",3,("V1","人工审核","仅作流程演示","污损处理人待补"),(680,460,829),(680,459,821),38.8),
(39,"approved",3,None,(749,342,1040),(690,342,855),40.31),
(40.5,"export",3,None,(680,462,1002),(680,459,710),0),
(42.5,"handover",3,None,None,None,0),
(46.25,"skill",4,None,(680,498,890),(680,514,750),49.86),
(50.25,"apply",4,None,(680,676,856),(680,700,775),51.96),
(52.15,"studio",4,None,(800,367,1116),(664,407,847),0),
(55,"close",5,None,None,None,0)]
LABELS=["选模板","核对原文","审核导出","换成你的资料"]
POINTER=np.int32([[0,0],[4,48],[15,37],[25,56],[36,51],[26,32],[43,31]])


@lru_cache(None)
def font(size,style):
    path,idx={"book":("Hiragino Sans GB.ttc",0),"bold":("Hiragino Sans GB.ttc",2),
              "song":("Supplemental/Songti.ttc",0),"serif":("Supplemental/Georgia Bold.ttf",0),
              "mono":("SFNSMono.ttf",0)}[style]
    return ImageFont.truetype(str(FONTS/path),size,index=idx)


def text(d,x,y,s,size,color=PAPER,style="bold",anchor="lm"):
    d.text((round(x),round(y)),s,font=font(size,style),anchor=anchor,fill=color)


def smooth(f):
    f=min(1,max(f,0))
    return f*f*(3-2*f)


def back():
    y,x=np.ogrid[:H,:W]
    m=np.clip(1-((x-1600)/1470)**2-((y-160)/1330)**2,0,1)
    a=np.dstack([10+11*m,42+42*m,41+33*m])
    noise=np.random.default_rng(1328).normal(0,.72,(H,W,1))
    return Image.fromarray((a+noise).clip(0,255).astype(np.uint8))


BG=back()


def place(im,piece,position,shadow=False):
    if shadow:
        mask=piece.getchannel("A").filter(ImageFilter.GaussianBlur(12)).point(lambda v:v*.26)
        im.paste((0,23,21),(position[0]+8,position[1]+18,
                 position[0]+8+piece.width,position[1]+18+piece.height),mask)
    im.paste(piece,position,piece)


@lru_cache(None)
def tag():
    im=Image.new("RGBA",(480,638))
    d=ImageDraw.Draw(im)
    d.polygon([(0,103),(100,0),(380,0),(479,103),(479,637),(0,637)],PAPER)
    d.line([(18,112),(108,19),(372,19),(460,112),(460,616),(18,616),(18,112)],"#bed1bd",3)
    for r,c in ((32,YELLOW),(23,"#c59945"),(17,INK)):
        d.ellipse((240-r,73-r,240+r,73+r),fill=c)
    text(d,240,158,"S A M P L E",31,INK,"mono","mm")
    shirt=[(185,220),(137,237),(79,315),(147,361),(172,326),(165,449),(316,449),(308,326),
           (334,361),(401,315),(343,237),(295,220)]
    d.polygon(shirt,fill="#9edfc0")
    d.line(shirt,INK,8,joint="curve")
    d.pieslice((185,177,295,262),0,180,fill=PAPER,outline=INK,width=6)
    d.arc((169,165,311,279),0,180,fill=INK,width=4)
    d.line((86,304,153,348),INK,4)
    d.line((325,348,393,304),INK,4)
    d.line((166,431,313,431),INK,4)
    for x in range(54,424,16): d.line((x,487,x+7,487),"#95ac9f",3)
    rng=np.random.default_rng(26)
    x=66
    while x<412:
        w=int(rng.choice([2,3,5,7]))
        d.rectangle((x,516,x+w,558),fill=INK)
        x+=w+int(rng.integers(2,8))
    text(d,240,585,"D D   /   0 0 5 4",22,INK,"mono","mm")
    return im


def swinging_tag(im,t):
    # A short damped pendulum arc about the tether at the top of the frame.
    angle=math.radians(9+11*math.exp(-t*.61)*math.cos(t*3.55))
    cx=round(1377+556*math.sin(angle))
    cy=round(-52+556*math.cos(angle))
    paper=tag().rotate(math.degrees(angle),Image.Resampling.BICUBIC,expand=True)
    place(im,paper,(cx-paper.width//2,cy-paper.height//2),True)
    x,y=cx-246*math.sin(angle),cy-246*math.cos(angle)
    d=ImageDraw.Draw(im)
    for shift in (-1,8):
        d.line((1377+shift,-52,x+shift,y),fill=YELLOW,width=4)
    d.ellipse((x-6,y-6,x+10,y+10),fill=YELLOW)
    qx,qy=cx+163,cy+140
    d.ellipse((qx-88,qy-88,qx+88,qy+88),fill=YELLOW,outline=INK,width=6)
    text(d,qx,qy-1,"?",109,INK,"serif","mm")


def logo(im):
    place(im,ICON.resize((74,74),Image.Resampling.LANCZOS),(71,30))
    d=ImageDraw.Draw(im)
    text(d,158,66,"DistillDesk",42,PAPER,"serif")
    d.line((418,46,418,87),LINE,2)
    text(d,440,66,"蒸馏器",35,MINT,"song")


@lru_cache(10)
def layout(chapter,note):
    im=BG.copy()
    d=ImageDraw.Draw(im)
    if chapter in (0,5):
        for i in range(3):
            r=353+58*i
            d.ellipse((1457-r,493-r,1457+r,493+r),outline="#32635a",width=2)
        logo(im)
        text(d,87,245,"岗位带教    /    虚构案例" if not chapter else "本机版    /    v0.10.0",33,MINT,"bold")
        d.line((88,294,188,294),YELLOW,6)
    else:
        logo(im)
        for i,title in enumerate(LABELS):
            x=[676,914,1182,1448][i]
            active=i==chapter-1
            d.ellipse((x,47,x+40,87),fill=YELLOW if active else "#315b54")
            text(d,x+20,66,str(i+1),22,INK if active else FOG,"mono","mm")
            text(d,x+55,66,title,31,PAPER if active else FOG,"bold" if active else "book")
        if note:
            code,head,a,b=note
            text(d,88,337,code,89 if len(code)>3 else 115,YELLOW,"serif")
            d.line((92,439,172,439),MINT,6)
            text(d,85,527,head,63,PAPER,"song")
            text(d,92,654,a,34,MINT,"book")
            text(d,92,711,b,34,MINT,"book")
    return im


@lru_cache(5)
def screen(name):
    img=cv2.imread(str(SHOTS/(name+".png")))
    assert img.shape[:2]==(1840,2720)
    return cv2.cvtColor(img,cv2.COLOR_BGR2RGB)


@lru_cache(4)
def mask(w,h):
    m=Image.new("L",(w,h))
    ImageDraw.Draw(m).rounded_rectangle((0,0,w-1,h-1),28,fill=255)
    return np.asarray(m)


def pointer(im,x,y,p):
    if p<0 or p>1: return
    f=smooth(p/.82)
    x=int(x+108*(1-f)); y=int(y+83*(1-f))
    if p>.78:
        radius=int(10+42*smooth((p-.78)/.22))
        cv2.circle(im,(x,y),radius,(235,145,25),5,cv2.LINE_AA)
    poly=POINTER+[x,y]
    cv2.fillPoly(im,[poly.astype(np.int32)],(9,57,50),cv2.LINE_AA)
    cv2.polylines(im,[poly.astype(np.int32)],True,(255,255,246),3,cv2.LINE_AA)


def highlight(view,x,y,w,h,p):
    if p<=0: return
    color=(223,135,22)
    x,y,w,h=map(int,(x,y,w,h))
    length=int(w*smooth(p))
    cv2.line(view,(x,y+h),(x+length,y+h),color,5,cv2.LINE_AA)


def ui(i,t):
    start,name,ch,note,a,b,click=CUT[i]
    length=CUT[i+1][0]-start
    dt=t-start
    p=dt/length
    out=np.array(layout(ch,note))
    x0=515 if note else 76
    y0=135
    w,h=1920-76-x0,760
    amount=smooth((p-.025)/(.78 if name not in ("gallery","search") else .67))
    cx,cy,span=[u+(v-u)*amount for u,v in zip(a,b)]
    scale=w/span
    left=max(0,min(1360-span,cx-span/2))
    top=max(0,min(920-h/scale,cy-h/2/scale))
    matrix=np.array([[scale/2,0,-left*scale],[0,scale/2,-top*scale]],float)
    view=cv2.warpAffine(screen(name),matrix,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    def pt(x,y): return ((x-left)*scale,(y-top)*scale)
    def line(x,y,width,phase):
        highlight(view,*pt(x,y),width*scale,0,phase)
    if name=="card": line(292,439,172,(dt-.35)/.72)
    if name=="missing": line(294,579,268,(dt-.98)/.61)
    if name=="sop":
        line(332,434,218,(dt-.26)/.55)
        line(773,558,82,(dt-1.96)/.56)
    if name=="export": line(518,553,164,(dt-.36)/.5)
    if name=="studio": line(292,561,488,(dt-.61)/.64)
    if name=="task": line(292,660,98,(dt-2.08)/.5)
    if name=="original" and not click: line(400,359,514,(dt-.25)/.55)
    if click:
        rect=REG[name]["original"] if name=="example" else REG[name]["example"] if name=="original" else RECT[name]
        if name=="gallery": x,y=506,193
        elif name=="search": x,y=561,509
        elif name=="example": x,y=421,235
        else: x=rect["x"]+rect["width"]*.8; y=rect["y"]+rect["height"]*.75
        duration=min(.95,length*.84)
        pointer(view,*pt(x,y),1+(t-click-.1)/duration)
    cv2.copyTo(view,mask(w,h),out[y0:y0+h,x0:x0+w])
    return out

def opening(t,close=False):
    im=layout(5 if close else 0,None).copy()
    d=ImageDraw.Draw(im)
    if close:
        text(d,72,416,"从一段访谈，",123,PAPER,"song")
        text(d,72,598,"到一份可用的 SOP。",115,YELLOW,"song")
        text(d,90,797,"知识蒸馏    /    项目蒸馏    /    企业能力蒸馏",37,MINT,"book")
        side=442+round(smooth(t/.85)*60)
        piece=ICON.resize((side,side),Image.Resampling.LANCZOS)
        place(im,piece,(1442-side//2,487-side//2+round(6*math.sin(t*2))),True)
    else:
        text(d,73,423,"没有吊牌，",146,PAPER,"song")
        text(d,73,620,"样衣能借吗？",156,YELLOW,"song")
        text(d,89,803,"一段带教录音，怎样变成岗位 SOP？",44,MINT,"book")
        swinging_tag(im,t)
    return np.asarray(im).copy()


def handover(t):
    im=layout(3,None).copy()
    d=ImageDraw.Draw(im)
    text(d,88,290,"SOP.md",38,MINT,"mono")
    d.line((88,354,181,354),YELLOW,6)
    text(d,80,475,"样衣借还",95,PAPER,"song")
    text(d,85,607,"新人检查单",60,YELLOW,"song")
    text(d,88,770,"根据本例导出内容整理",30,FOG,"book")
    d.rounded_rectangle((690,163,1816,858),radius=35,fill=PAPER)
    text(d,763,245,"样衣借出与归还核对",48,INK,"bold")
    text(d,1735,248,"示例摘编",28,"#57736d","book","rm")
    d.line((763,305,1738,305),"#b3c8bb",2)
    for n,(title,detail) in enumerate([("交衣前","核对吊牌上的单件编号和借样单。"),
          ("无吊牌","先放待核架，交给主管核查。"),("交接时","核对记录，双方签字后交衣。")]):
        y=392+n*171
        amount=smooth((t-.19-.53*n)/.47)
        if n==1:
            d.rounded_rectangle((726,y-71,1774,y+75),radius=20,fill="#ffe29b")
        x=756
        d.ellipse((x,y-31,x+62,y+31),fill=INK)
        text(d,x+31,y-2,str(n+1),34,PAPER,"mono","mm")
        text(d,850,y-4,title,39,INK,"bold")
        text(d,1041,y-2,detail,36,INK,"book")
        if amount:
            d.line((1041,y+40,1041+round(amount*(456 if n==1 else 519)),y+40),"#bc8a39" if n==1 else "#72b699",4)
    return np.asarray(im).copy()


@lru_cache(4)
def lower(i):
    im=BG.crop((0,906,W,H))
    d=ImageDraw.Draw(im)
    d.line((77,17,1843,17),LINE,2)
    text(d,960,93,LINES[i][1],50,PAPER,"bold","mm")
    return np.asarray(im)


def timeline(t):
    i=max(j for j,cut in enumerate(CUT) if cut[0]<=t)
    name=CUT[i][1]
    elapsed=t-CUT[i][0]
    if name=="open": out=opening(t)
    elif name=="close": out=opening(elapsed,True)
    elif name=="handover": out=handover(elapsed)
    else: out=ui(i,t)
    if name in ("handover","close","home") and elapsed<.43:
        p=smooth(elapsed/.43)
        last=timeline(CUT[i][0]-.035)
        x=round((W+90)*p)
        last[:906,:x]=out[:906,:x]
        cv2.rectangle(last,(max(0,x-84),0),(x,905),(255,206,99),-1)
        out=last
    n=max(j for j,(time,_) in enumerate(LINES) if time<=t)
    out[906:]=lower(n)
    cv2.line(out,(0,1076),(round(W*t/60),1076),(255,206,99),7)
    return out


def preview():
    folder=OUT/"frames"
    folder.mkdir(exist_ok=True)
    Image.fromarray(opening(1.85)).save(folder/"open.png")
    board=Image.new("RGB",(4*455,6*278),"#0d2221")
    for i,(t,name,*_) in enumerate(CUT):
        end=CUT[i+1][0] if i+1<len(CUT) else 60
        stamp=t+(end-t)*.82
        im=Image.fromarray(timeline(stamp))
        im.save(folder/f"{i:02d}-{name}.jpg",quality=93)
        x,y=i%4*455,i//4*278
        board.paste(im.resize((448,252),Image.Resampling.LANCZOS),(x,y))
        text(ImageDraw.Draw(board),x+4,y+264,f"{stamp:.2f} {name}",15,FOG,"mono")
    board.save(OUT/"preview.jpg",quality=93)


def render(out):
    args=["ffmpeg","-n","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r",str(FPS),
          "-i","pipe:0","-i",str(OUT/"mix.wav"),"-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","fast",
          "-pix_fmt","yuv420p","-crf","16","-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709",
          "-color_primaries","bt709","-colorspace","bt709","-color_trc","bt709","-c:a","aac","-b:a","224k",
          "-ar","48000","-movflags","+faststart","-metadata","title=蒸馏器 0.10.0 · 从带教录音到岗位 SOP",
          "-metadata","comment=DistillDesk | 本机版 · 虚构案例演练",str(out)]
    with subprocess.Popen(args,stdin=subprocess.PIPE) as p:
        for i in range(60*FPS):
            p.stdin.write(timeline(i/FPS).tobytes())
            if i%(FPS*10)==0: print(i//FPS,"seconds",flush=True)
        p.stdin.close()
        if p.wait(): raise SystemExit("FFmpeg failed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--file",default="DistillDesk-60s.mp4")
    args=parser.parse_args()
    if args.preview: preview()
    else: render(OUT/args.file)
