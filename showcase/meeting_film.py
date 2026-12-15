"""A one-minute, three-chapter promo using the real Friday retrospective demo."""
from functools import lru_cache
import argparse
import json
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter

from meeting_audio import OUT,CUES

W,H,FPS=1920,1080,30
DARK="#0b332f"
WHITE="#fffdf5"
PALE="#c1dad2"
LINE="#40655d"
SUN="#ffd273"
ACC=["#fce0a2","#9de3bd","#a9cfff","#ffcf78"]
COL=["#174f45","#11614b","#184580","#743f0d"]
NAMES=["资料库","知识蒸馏","项目蒸馏","企业能力蒸馏"]
RESULT=["会议纪要","行动清单","项目方案","决策规则"]
ICON=Image.open(OUT/"icon/AppIcon.iconset/icon_512x512.png").convert("RGBA")
SHOTS=OUT/"shots"
BOX=json.loads((SHOTS/"rects.json").read_text())
FONTS=Path("/System/Library/Fonts")
cv2.setNumThreads(4)


@lru_cache(None)
def font(size,face):
    f,idx={"han":("Hiragino Sans GB.ttc",0),"bold":("Hiragino Sans GB.ttc",2),
           "serif":("Supplemental/Georgia Bold.ttf",0),"song":("Supplemental/Songti.ttc",0),
           "mono":("SFNSMono.ttf",0)}[face]
    return ImageFont.truetype(str(FONTS/f),size,index=idx)


def label(d,x,y,s,size,c=WHITE,face="bold",anchor="lm"):
    d.text((round(x),round(y)),s,font=font(size,face),fill=c,anchor=anchor)


def ease(t):
    t=max(0,min(t,1))
    return t*t*(3-2*t)


def rise(t):
    return (1-ease(t))**2


def smooth_path(draw,points,color,width,t=1):
    # Draw the visible part of a path at uniform speed.
    lengths=[math.dist(a,b) for a,b in zip(points,points[1:])]
    remaining=sum(lengths)*t
    for a,b,ln in zip(points,points[1:],lengths):
        if remaining<=0: return
        frac=min(1,remaining/max(ln,.01))
        end=tuple(round(q+(r-q)*frac) for q,r in zip(a,b))
        draw.line([a,end],color,width)
        remaining-=ln


def mark(draw,x,y,k,size,color):
    def p(u,v): return round(x+u*size/100),round(y+v*size/100)
    stroke=max(3,round(size*.063))
    def line(points): draw.line([p(*i) for i in points],fill=color,width=stroke,joint="curve")
    def rect(a,b,c,d): draw.rounded_rectangle((*p(a,b),*p(c,d)),radius=round(.06*size),outline=color,width=stroke)
    if k==1:
        for yy in (8,39,70):
            line([(4,yy+8),(13,yy+17),(28,yy+1)])
            line([(42,yy+9),(94,yy+9)])
    if k==2:
        rect(2,8,97,93)
        line([(6,30),(92,30)])
        line([(35,30),(35,91)])
        line([(65,30),(65,91)])
        for j,h in enumerate([26,17,38]):
            draw.rounded_rectangle((*p(12+30*j,42),*p(25+30*j,42+h)),radius=stroke//2,fill=color)
    if k==3:
        line([(50,2),(71,23),(50,44),(29,23),(50,2)])
        line([(50,44),(50,56)])
        line([(20,72),(20,56),(80,56),(80,72)])
        rect(3,71,36,96)
        rect(64,71,97,96)


def canvas():
    y,x=np.ogrid[0:H,0:W]
    light=np.exp(-((x-1590)/770)**2-((y-220)/680)**2)
    side=np.exp(-((x-110)/730)**2-((y-710)/470)**2)
    grid=np.dstack([7+17*light+5*side,35+53*light+18*side,36+43*light+12*side])
    grain=np.random.default_rng(115).normal(0,.94,(H,W,1))
    return Image.fromarray((grid+grain).clip(0,255).astype('uint8'))


BASE=canvas()


def paste(img,piece,x,y):
    img.paste(piece,(round(x),round(y)),piece)


@lru_cache(12)
def head(section,extra=""):
    im=BASE.copy()
    d=ImageDraw.Draw(im)
    paste(im,ICON.resize((81,81),Image.Resampling.LANCZOS),62,25)
    label(d,155,66,"DistillDesk",43,WHITE,"serif")
    d.line((419,43,419,86),LINE,3)
    label(d,442,67,"蒸馏器",36,ACC[1],"song")
    if section in (1,2,3):
        for i,x in enumerate([718,1012,1303],1):
            c=ACC[i] if i==section else "#aec9be"
            label(d,x,67,f"0{i}",25,c,"mono")
            label(d,x+48,67,NAMES[i],33,c,"bold" if i==section else "han")
            if i==section:
                d.rounded_rectangle((x,103,x+47,108),radius=2,fill=c)
    elif section==4:
        label(d,963,66,"一份纪要，三种成果",32,PALE,"han","mm")
    if extra:
        label(d,1840,65,extra,26,PALE,"han","rm")
    return im


@lru_cache(8)
def caption(n):
    im=BASE.crop((0,916,W,H))
    d=ImageDraw.Draw(im)
    d.line((79,14,1841,14),LINE,2)
    label(d,960,86,CUES[n][1],48,WHITE,"bold","mm")
    return np.array(im)


def composited(card,blur=17,depth=20):
    edge=blur*2+depth+4
    img=Image.new("RGBA",(card.width+2*edge,card.height+2*edge))
    alpha=Image.new("L",img.size)
    alpha.paste(card.getchannel("A"),(edge+5,edge+depth))
    matte=Image.new("RGBA",img.size,(0,16,18,0))
    matte.putalpha(alpha.filter(ImageFilter.GaussianBlur(blur)).point(lambda p:round(p*.35)))
    matte.alpha_composite(card,(edge,edge))
    return matte


@lru_cache(4)
def sheet(k):
    im=Image.new("RGBA",(522,508))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((0,0,521,507),radius=30,fill=WHITE)
    d.rounded_rectangle((36,34,147,145),radius=22,fill=ACC[k])
    mark(d,57,56,k,69,COL[k])
    label(d,469,88,f"0{k}",46,COL[k],"serif","rm")
    label(d,42,215,RESULT[k],68,DARK,"song")
    d.line((44,283,473,283),"#c6d9d0",3)
    for j,s in enumerate([[],["谁负责、何时交、交什么","散会前请负责人复述"],["首版范围、验收用例","团队按同一标准交付"],["换人和改期分别由谁决定","写明例外与确认人"]][k]):
        label(d,44,342+j*59,s,31,DARK if not j else "#426a60","bold" if not j else "han")
    label(d,43,462,NAMES[k],27,COL[k],"bold")
    d.ellipse((444,443,478,477),fill=ACC[k])
    smooth_path(d,[(451,460),(458,467),(471,452)],COL[k],4)
    return composited(im)


@lru_cache(1)
def memo():
    im=Image.new("RGBA",(607,573))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((0,0,606,572),radius=29,fill=WHITE)
    d.rounded_rectangle((41,39,112,110),radius=13,fill=DARK)
    for y,w in [(59,36),(73,36),(87,24)]:
        d.rounded_rectangle((58,y,58+w,y+4),radius=2,fill=WHITE)
    label(d,137,76,"周五项目复盘会",35,DARK)
    d.line((41,143,559,143),"#c3cdc2",2)
    label(d,42,215,"周五交方案",56,DARK,"song")
    for j,(l,v) in enumerate([("交付物","方案"),("截止时间","周五"),("负责人","待确认")]):
        y=309+94*j
        if j==2: d.rounded_rectangle((34,y-37,568,y+38),radius=14,fill="#ffe39c")
        label(d,55,y,l,33,"#365a51","han")
        label(d,539,y,v,37,"#7d3b10" if j==2 else DARK,"bold","rm")
        if j==0: d.line((54,y+48,548,y+48),"#cdded6",2)
    return composited(im)


@lru_cache(3)
def backing(k):
    pad=Image.new("RGBA",(607,573))
    d=ImageDraw.Draw(pad)
    d.rounded_rectangle((0,0,606,572),radius=30,fill=ACC[k])
    return composited(pad,10,9)


def float_page(im,page,x,y,deg):
    layer=page.rotate(deg,Image.Resampling.BICUBIC,expand=True)
    paste(im,layer,x-layer.width/2,y-layer.height/2)


def fan(im,t):
    s=ease(t/.82)
    for j,k in enumerate((2,1)):
        float_page(im,backing(k),1440+40*s*(1-j),480-23*(1-j)*s+30*(1-s),
                   (-13+10*j)*s+math.cos(t*1.6+j)*.8)
    float_page(im,memo(),1414-33*s,512+8*math.cos(t*1.8),3+3.4*s+1.4*math.sin(t*1.8))


def opening(t):
    im=head(0,"v0.10.0   /   虚构案例").copy()
    d=ImageDraw.Draw(im)
    label(d,91,264,"项目复盘会",40,ACC[1])
    d.line((88,319,215,319),ACC[1],7)
    label(d,73,465+34*rise(t/.55),"会开完了，",145,WHITE,"song")
    label(d,73,670+64*rise((t-.22)/.68),"谁来跟进？",158,SUN,"song")
    label(d,90,850,"三个人，都以为有人在做。",42,PALE,"han")
    fan(im,t)
    return np.array(im)


def results(t,poster=False):
    im=head(0,"v0.10.0   /   本机演示" if poster else "虚构案例   /   成果摘编").copy()
    d=ImageDraw.Draw(im)
    label(d,960,225,"一份会议纪要，三种成果。",82,WHITE,"song","mm")
    for k,x in enumerate([103,699,1295],1):
        p=ease((t-(k-1)*.6)/.62)
        layer=sheet(k)
        paste(im,layer,x-58,337-58+650*(1-p))
    if poster:
        label(d,960,955,"知识蒸馏      /      项目蒸馏      /      企业能力蒸馏",36,PALE,"han","mm")
    return np.array(im)


def close(t):
    im=BASE.copy()
    d=ImageDraw.Draw(im)
    for j in range(4):
        r=310+75*j+int(15*math.sin(t*.85+j))
        d.ellipse((960-r,457-r,960+r,457+r),outline="#286058",width=2)
    size=275+int(42*ease(t/.87))
    paste(im,ICON.resize((size,size),Image.Resampling.LANCZOS),960-size/2,294-size/2)
    label(d,960,536,"蒸馏器",111,WHITE,"song","mm")
    label(d,960,661,"DistillDesk",63,ACC[1],"serif","mm")
    label(d,960,799,"书籍    /    课程    /    访谈    /    项目复盘",39,WHITE,"han","mm")
    return np.array(im)


def checks(t):
    im=head(1,"虚构示例").copy()
    d=ImageDraw.Draw(im)
    label(d,90,298,"散会前",95,WHITE,"song")
    label(d,90,439,"问清三件事",87,ACC[1],"song")
    label(d,98,666,"把模糊的约定",40,PALE,"han")
    label(d,98,734,"写成一条可执行的任务。",40,PALE,"han")
    for j,(question,value) in enumerate([("谁负责？","小林"),("什么时候交？","周五"),("交付什么？","方案")]):
        p=ease((t-[.02,.81,1.77][j])/.4)
        y=246+j*230
        x=713+round(150*(1-p))
        d.rounded_rectangle((x,y-86,x+1023,y+91),radius=25,fill=WHITE if p>.38 else "#325850")
        c=DARK if p>.38 else PALE
        label(d,x+151,y,question,50,c)
        d.rounded_rectangle((x+48,y-30,x+110,y+32),radius=13,outline=COL[1] if p>.4 else PALE,width=5)
        if p>.38:
            smooth_path(d,[(x+59,y-1),(x+76,y+15),(x+104,y-21)],COL[1],7,(p-.38)/.62)
            label(d,x+959,y,value,56,COL[1],"bold","rm")
    return np.asarray(im).copy()

# Time, recorded state, section, annotation, camera start/end (CSS center x/y + width).
CUT=[
    (0,"intro",0,"",None,None),
    (4,"home",0,"",(680,306,1360),(622,364,720)),
    (6,"source",0,"source",(606,564,723),(585,593,660)),
    (8,"knowledge",1,"module",(790,316,1096),(536,318,535)),
    (12,"kcard",1,"",(680,448,818),(550,447,608)),
    (14,"proof",1,"",(680,377,825),(674,361,605)),
    (16,"checks",1,"",None,None),
    (19.6,"sop",1,"sop",(629,354,766),(535,387,516)),
    (22,"project",2,"module",(790,332,1094),(536,323,535)),
    (26,"scope",2,"",(732,365,968),(675,338,807)),
    (29.8,"scope",2,"scope",(638,359,766),(592,432,653)),
    (32,"test",2,"test",(655,430,800),(527,389,549)),
    (36,"enterprise",3,"module",(796,344,1108),(1015,407,668)),
    (40,"decision",3,"team",(752,567,967),(598,565,648)),
    (43,"rule",3,"client",(771,498,1016),(630,485,672)),
    (47.3,"review",3,"review",(681,460,731),(681,460,711)),
    (48.85,"assets",3,"",(718,237,981),(621,248,719)),
    (50,"tasks",4,"",(760,485,1052),(696,507,868)),
    (51.35,"results",4,"",None,None),
    (56,"end",4,"",None,None)
]
NOTES={
 "source":("周五复盘会","同一份纪要","三个问题","怎么做  ·  做什么  ·  谁决定"),
 "sop":("可复用的 SOP","行动清单","负责人复述","说清楚，再记下。"),
 "scope":("首版范围","先做","登记和查询","自动提醒留到后续。"),
 "test":("验收用例  01","负责人为空","阻止提交","预期结果  /  尚未执行"),
 "team":("判断条件  01","交期不变","组长安排","只调整组内分工。"),
 "client":("判断条件  02","影响交期","负责人确认","先确认，再回复客户。"),
 "review":("能力资产库","人工审核","保留依据","本次为模拟审核。")
}
QUESTIONS=["","下次怎么做？","首版做什么？","出了例外谁决定？"]
FORMS=["","经验变成操作步骤","想法变成可验收的方案","判断变成可复用的规则"]
NOTICES={"home":"虚构案例","source":"虚构案例","test":"演示用例","review":"模拟审核","assets":"模拟审核",
         "tasks":"同源示例","proof":"会议原文","kcard":"示例结果"}


@lru_cache(5)
def grabbed(name):
    x=cv2.imread(str(SHOTS/(name+".png")))
    assert x.shape[:2]==(1840,2720)
    return cv2.cvtColor(x,cv2.COLOR_BGR2RGB)


@lru_cache(6)
def mask(w,h):
    im=Image.new("L",(w,h))
    ImageDraw.Draw(im).rounded_rectangle((0,0,w-1,h-1),radius=25,fill=255)
    return np.array(im)


@lru_cache(24)
def plate(name,ch,side):
    im=head(ch,NOTICES.get(name,"预填示例" if side=="module" else "本机演示")).copy()
    d=ImageDraw.Draw(im)
    if side=="module":
        d.rounded_rectangle((84,245,210,371),radius=28,fill=ACC[ch])
        mark(d,110,271,ch,74,COL[ch])
        label(d,72,487,NAMES[ch],92 if ch!=3 else 79,WHITE,"song")
        label(d,84,620,QUESTIONS[ch],56,ACC[ch])
        label(d,87,722,FORMS[ch],33,PALE,"han")
    elif side:
        top,h,a,b=NOTES[side]
        label(d,87,285,top,34,ACC[ch])
        d.rounded_rectangle((90,350,179,356),radius=2,fill=ACC[ch])
        label(d,81,468,h,78 if len(h)<6 else 70,WHITE,"song")
        label(d,81,586,a,68,ACC[ch],"bold")
        label(d,87,744,b,32 if len(b)<13 else 29,PALE,"han")
    return np.array(im)


CUR=np.int32([(0,0),(4,45),(15,35),(25,56),(36,50),(25,29),(43,31)])


def view(i,t):
    start,name,ch,side,begin,end=CUT[i]
    dt=t-start
    p=dt/(CUT[i+1][0]-start)
    out=plate(name,ch,side).copy()
    left=670 if side=="module" else 576 if side else 75
    y0=142
    w,h=W-75-left,752
    amt=ease((p-.07)/.76)
    cx,cy,span=[a+(b-a)*amt for a,b in zip(begin,end)]
    scale=w/span
    x=max(0,min(1360-span,cx-span*.5))
    y=max(0,min(920-h/scale,cy-h*.5/scale))
    matrix=np.array([[scale*.5,0,-x*scale],[0,scale*.5,-y*scale]],float)
    screen=cv2.warpAffine(grabbed(name),matrix,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    def at(a,b): return (round((a-x)*scale),round((b-y)*scale))
    def underline(a,b,length,delay=.29,duration=.58):
        if dt<=delay:return
        cv2.line(screen,at(a,b),at(a+length*ease((dt-delay)/duration),b),(227,150,36),5,cv2.LINE_AA)
    if name=="kcard": underline(292,440,221)
    if name=="knowledge": underline(292,370,150,1.33)
    if name=="project": underline(292,371,183,1.37)
    if name=="enterprise": underline(727,493,427,1.36)
    if name=="source": underline(309,537,361)
    if name=="test": underline(412,511,194,1.1)
    if name=="sop": underline(316,432,190,.62)
    if name=="scope": underline(316 if not side else 394,282 if not side else 477,501 if not side else 335)
    if name=="rule": underline(434,481,515,.49)
    if name=="decision": underline(610,625,235,.6)
    if name=="assets": underline(292,358,262,.17,.43)
    if name in ("home","kcard","review"):
        b=BOX[name]
        pt=at(b["x"]+b["width"]*.75,b["y"]+b["height"]*.72)
        q=(p-.31)/.64
        if 0<q<1.08:
            f=1-ease(q/.81)
            px,py=round(pt[0]+92*f),round(pt[1]+65*f)
            if q>.76: cv2.circle(screen,(px,py),int(12+36*ease((q-.76)/.28)),(226,145,29),4,cv2.LINE_AA)
            poly=CUR+np.int32([px,py])
            cv2.fillPoly(screen,[poly],(8,42,40),lineType=cv2.LINE_AA)
            cv2.polylines(screen,[poly],True,(255,255,255),3,cv2.LINE_AA)
    cv2.copyTo(screen,mask(w,h),out[y0:y0+h,left:left+w])
    if side=="module":
        bar=round(465*ease((dt-.18)/.68))
        cv2.line(out,(86,794),(86+bar,794),tuple(bytes.fromhex(ACC[ch][1:])),5,cv2.LINE_AA)
    return out


def raw(i,t):
    start,name,*_=CUT[i]
    if name=="intro":return opening(t)
    if name=="checks":return checks(t-start)
    if name=="results":return results(t-start)
    if name=="end":return close(t-start)
    return view(i,t)


@lru_cache(1)
def boundary(i):
    return raw(i-1,CUT[i][0]-1/FPS)


def frame(t):
    i=max(n for n,cut in enumerate(CUT) if t>=cut[0])
    at,name,k,*_=CUT[i]
    out=raw(i,t)
    dt=t-at
    if dt<.34 and at in (4,8,22,36,50,56):
        x=round((W+97)*ease((dt+.03)/.35))
        out[:916,x:]=boundary(i)[:916,x:]
        color=tuple(bytes.fromhex((ACC[k] if k<4 else ACC[1])[1:]))
        cv2.rectangle(out,(max(0,x-88),0),(x,915),color,-1)
    j=max(n for n,c in enumerate(CUES) if t>=c[0])
    out[916:]=caption(j)
    cv2.line(out,(0,H-4),(round(W*t/60),H-4),(251,202,106),7)
    return out


def preview():
    base=OUT/"frames"
    base.mkdir(exist_ok=True)
    Image.fromarray(results(5,True)).save(base/"open.png")
    sheet=Image.new("RGB",(4*460,5*286),"#0a2221")
    for i,(start,name,*_) in enumerate(CUT):
        end=CUT[i+1][0] if i+1<len(CUT) else 60
        t=start+.83*(end-start)
        im=Image.fromarray(frame(t))
        im.save(base/f"{i:02d}-{name}.jpg",quality=95)
        x=i%4*460
        y=i//4*286
        sheet.paste(im.resize((456,256),Image.Resampling.LANCZOS),(x,y))
        label(ImageDraw.Draw(sheet),x+5,y+270,f"{t:.2f} {name}",16,WHITE,"mono")
    sheet.save(OUT/"preview.jpg",quality=94)


def render(path):
    command=["ffmpeg","-n","-v","error","-f","rawvideo","-s","1920x1080","-pix_fmt","rgb24",
        "-r",str(FPS),"-i","pipe:0","-i",str(OUT/"mix.wav"),"-map","0:v:0","-map","1:a:0",
        "-c:v","libx264","-preset","fast","-crf","16","-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709",
        "-color_primaries","bt709","-colorspace","bt709","-color_trc","bt709","-pix_fmt","yuv420p",
        "-c:a","aac","-ar","48000","-b:a","224k","-movflags","+faststart","-metadata",
        "title=蒸馏器 DistillDesk · 一份会议纪要，三种成果","-metadata",
        "comment=知识蒸馏、项目蒸馏与企业能力蒸馏 · 虚构案例 · v0.10.0",str(path)]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as process:
        for n in range(60*FPS):
            process.stdin.write(frame(n/FPS).tobytes())
            if n%(10*FPS)==0:print(n//FPS,"seconds",flush=True)
        process.stdin.close()
        if process.wait():raise RuntimeError("encode failed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--file",default="DistillDesk-60s.mp4")
    args=parser.parse_args()
    if args.preview:preview()
    else:render(OUT/args.file)
