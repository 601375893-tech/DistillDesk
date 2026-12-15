"""Render a one-minute local walkthrough. Source screens are recorded by capture.py."""
from functools import lru_cache
import argparse
import json
import math
from pathlib import Path
import subprocess

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist/showcase"
SHOTS = OUT / "shots"
COORDS = json.loads((SHOTS / "rects.json").read_text())
FPS, W, H = 24, 1920, 1080
PAPER = "#fbf9ee"
MINT = "#b9f3d9"
GOLD = "#ffda7c"
DEEP = "#103c3b"
CURSOR = np.array([[0,0],[5,44],[15,34],[24,53],[34,48],[24,30],[40,30]], np.int32)
# Each frame uses a real state, enlarging only the key content inside the viewport.
# time, capture, step, heading, detail, subtitle, start/end crop in CSS pixels, pointer
SHOTS_LIST = [
 (0,"open",0,"","","四份资料，怎样变成一份可复查的操作清单？",None,None,False),
 (5,"home",1,"从案例开始","打开本机资料库","双击打开蒸馏器，进入「案例与模板」。",(680,460,1360),(826,411,768),True),
 (8.75,"gallery",1,"选一个问题","实测案例  /  开源项目","我们要查清，下载的发布包和源码是否一致。",(755,405,1190),(808,331,1085),True),
 (12.5,"example",2,"先看任务","开源发布复核","点「打开案例任务」，载入四份记录和示范结果。",(680,455,1040),(680,576,788),True),
 (16.25,"task",2,"四份资料","合并成一份待审任务","标签、校验清单、文件比对和测试配置，都在同一任务里。",(805,370,1090),(766,478,980),False),
 (20,"card",3,"核对结论","知识卡片  /  第 3 条","点击「核对原文」，看看 108 个文件的结论从哪里来。",(744,458,973),(598,460,706),True),
 (25,"proof",3,"回到原文","来源 03  /  文件比对","原文确认路径和内容一致。测试是否通过，还得查运行记录。",(680,463,895),(680,533,667),False),
 (30,"sop",4,"写成步骤","发布复核清单","每一步都写明谁来做、怎样检查、失败后怎么办。",(706,373,914),(626,537,745),False),
 (35,"review",4,"人工审核","模拟审核  /  仅限本例","核对证据，写明适用范围，再批准这一版。",(680,462,810),(695,504,664),True),
 (38.75,"approved",4,"批准后导出","只导出已审核版本","在任务里选择「导出知识与能力包」。",(766,380,1000),(687,361,848),True),
 (41.25,"export",4,"下载清单","SOP.md","下载 SOP，交给下一位复核人使用。",(680,459,835),(680,475,657),True),
 (45,"kits",5,"换个场景","六个行业模拟案例","比如服饰电商，顾客在两个尺码之间，该怎么追问？",(797,500,1128),(600,468,702),True),
 (48.75,"apply",5,"替换问题","套用到自己的资料","按需改写模板，再点「用我的资料套用」。",(680,436,908),(680,602,710),True),
 (51.25,"studio",5,"选择原文","案例材料不会带入","带入的是问题，原文由你自己选。",(781,446,1116),(695,442,917),False),
 (53.125,"skills",5,"复用 Skill","知识  /  项目  /  企业能力","三套 Skill 可下载，按需安装。",(805,644,1136),(805,683,1080),True),
 (55,"close",6,"","","打开蒸馏器，从一个想解决的问题开始。",None,None,False)]
FONTS = Path("/System/Library/Fonts")
@lru_cache(None)
def font(face, px):
    spec = {"han":("Hiragino Sans GB.ttc",0),"bold":("Hiragino Sans GB.ttc",2),
            "song":("Supplemental/Songti.ttc",0),"serif":("Supplemental/Georgia Bold.ttf",0),
            "mono":("SFNSMono.ttf",0)}
    name,i=spec[face]
    return ImageFont.truetype(str(FONTS / name),px,index=i)


def label(draw, xy, text, size, color=PAPER, face="bold", anchor="lm"):
    draw.text(xy,text,font=font(face,size),fill=color,anchor=anchor)


def ease(v):
    v=max(0,min(1,v))
    return v*v*(3-2*v)


@lru_cache(3)
def grab(name):
    return cv2.cvtColor(cv2.imread(str(SHOTS / f"{name}.png")),cv2.COLOR_BGR2RGB)


def canvas():
    y,x=np.ogrid[0:H,0:W]
    shine=np.clip(1-np.sqrt(((x-1520)/1500)**2+((y-120)/1130)**2),0,1)
    rgb=np.dstack([10+15*shine,44+47*shine,44+36*shine]).astype(np.uint8)
    frame=Image.fromarray(rgb)
    draw=ImageDraw.Draw(frame)
    for x in range(25,W,32):
        for y in range(28,H-140,32):
            if x > 770:
                draw.ellipse((x,y,x+2,y+2),fill="#397069")
    return frame


BASE=canvas()
LOGO=Image.open(OUT / "icon/AppIcon.iconset/icon_512x512.png").convert("RGBA")


@lru_cache(5)
def board(i):
    start,name,step,heading,desc,caption,*_=SHOTS_LIST[i]
    im=BASE.copy()
    d=ImageDraw.Draw(im)
    if step in (0,6):
        label(d,(110,152),"DistillDesk",58,MINT,"serif")
        label(d,(477,156),"蒸馏器",38,PAPER,"song")
        label(d,(1800,153),"LOCAL   /   0.9",26,MINT,"mono","rm")
        d.line((111,230,1809,230),fill="#4e7772",width=2)
        if step==0:
            label(d,(112,371),"实测案例    /    开源发布复核",32,MINT)
            label(d,(103,532),"四份资料，",122,PAPER,"song")
            label(d,(103,694),"一份复核清单。",122,GOLD,"song")
            label(d,(116,863),"从逐字核对到审核导出，60 秒看完整个过程。",35,PAPER,"han")
        else:
            label(d,(113,385),"知识蒸馏     /     项目蒸馏     /     企业能力蒸馏",32,MINT)
            label(d,(100,524),"下一份清单，",106,PAPER,"song")
            label(d,(100,670),"用你的资料来做。",106,GOLD,"song")
            label(d,(113,841),"双击 DistillDesk    →    案例与模板",41,PAPER)
        label(d,(114,983),"本机运行     ·     保留原文     ·     人工审核",28,MINT,"han")
    else:
        im.paste(LOGO.resize((86,86),Image.Resampling.LANCZOS),(71,43),LOGO.resize((86,86),Image.Resampling.LANCZOS))
        label(d,(172,85),"DistillDesk",43,PAPER,"serif")
        label(d,(1829,83),"本机操作演示    /    示例任务",26,MINT,"han","rm")
        label(d,(87,299),f"0{step} / 05",35,MINT,"mono")
        d.line((90,357,168,357),fill=GOLD,width=6)
        label(d,(78,471),heading,80,PAPER,"song")
        label(d,(89,581),desc,32,MINT,"han")
        for k in range(1,6):
            left=92+(k-1)*76
            d.rounded_rectangle((left,784,left+58,790),radius=3,fill=GOLD if k==step else "#62958b" if k<step else "#2a554f")
        label(d,(958,983),caption,42,PAPER,"bold","mm")
        d.line((87,909,1832,909),fill="#4e7772",width=2)
    return im


def frame(i,t):
    start,name,step,heading,desc,caption,begin,end,pointer=SHOTS_LIST[i]
    until=SHOTS_LIST[i+1][0] if i+1<len(SHOTS_LIST) else 60
    phase=(t-start)/(until-start)
    if name in ("open","close"):
        im=board(i).copy()
        dr=ImageDraw.Draw(im)
        cx,cy=1495,575
        for k in range(3):
            radius=255+46*k+round(6*math.sin(phase*5+k))
            dr.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),outline="#40796e",width=2)
            a=phase*1.5+k*1.9
            x=cx+radius*math.cos(a)
            y=cy+radius*math.sin(a)
            dr.ellipse((x-8,y-8,x+8,y+8),fill=GOLD if k==1 else MINT)
        size=int(395+80*ease(phase*4))
        logo=LOGO.resize((size,size),Image.Resampling.LANCZOS)
        im.paste(logo,(cx-size//2,cy-size//2+round(7*math.sin(t*1.6))),logo)
        out=np.array(im)
        if name=="open":
            amount=ease((t+.08)/.52)
            cv2.addWeighted(out,amount,np.asarray(BASE),1-amount,0,dst=out)
    else:
        out=np.array(board(i))
        sw,sh=1216,714
        x0,y0=613,157
        factor=ease((phase-.06)/.78)
        cx,cy,span=[a+(b-a)*factor for a,b in zip(begin,end)]
        h=span*sh/sw
        left=max(0,min(1360-span,cx-span/2))
        top=max(0,min(920-h,cy-h/2))
        scale=sw/span
        matrix=np.array([[scale/2,0,-left*scale],[0,scale/2,-top*scale]],dtype=float)
        view=cv2.warpAffine(grab(name),matrix,(sw,sh),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        box=COORDS[name]
        if pointer and phase>.40:
            p=ease((phase-.40)/.43)
            x=int((box["x"]+.68*box["width"]-left)*scale+120*(1-p))
            y=int((box["y"]+.62*box["height"]-top)*scale+63*(1-p))
            click=ease((phase-.83)/.13)
            if click>0:
                cv2.circle(view,(x,y),int(15+32*click),(235,170,52),4,cv2.LINE_AA)
            poly=CURSOR+np.array([x,y],dtype=np.int32)
            cv2.fillPoly(view,[poly],(16,57,56),lineType=cv2.LINE_AA)
            cv2.polylines(view,[poly],True,(255,252,239),3,cv2.LINE_AA)
        dest=out[y0:y0+sh,x0:x0+sw]
        cv2.copyTo(view,MASK,dest)
    cv2.line(out,(0,H-4),(int(W*t/60),H-4),(254,216,119),7)
    return out


MASK=np.zeros((714,1216),np.uint8)
for x in (20,1195):
    for y in (20,693):
        cv2.circle(MASK,(x,y),20,255,-1)
MASK[20:694,:]=255
MASK[:,20:1196]=255


def when(t):
    return f"00:{int(t)//60:02d}:{int(t)%60:02d},{round(t*1000)%1000:03d}"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    args=parser.parse_args()
    cv2.setNumThreads(4)
    out=OUT/"frames"
    out.mkdir(exist_ok=True)
    titles=[]
    for i,(a,name,_,_,_,line,*_) in enumerate(SHOTS_LIST):
        b=SHOTS_LIST[i+1][0] if i+1<len(SHOTS_LIST) else 60
        titles.append(f"{i+1}\n{when(a)} --> {when(b)}\n{line}\n")
        Image.fromarray(frame(i,a+(b-a)*.75)).save(out/f"{name}.png")
    (OUT/"DistillDesk-60s.zh.srt").write_text("\n".join(titles),encoding="utf-8")
    if args.preview:
        return
    cmd=["ffmpeg","-n","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080","-r",str(FPS),
         "-i","pipe:0","-i",str(OUT/"score.wav"),"-map","0:v:0","-map","1:a:0","-c:v","libx264",
         "-pix_fmt","yuv420p","-preset","veryfast","-crf","17","-c:a","aac","-b:a","192k",
         "-movflags","+faststart","-metadata","title=DistillDesk · 四份资料，一份复核清单",
         str(OUT/"DistillDesk-60s.mp4")]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        idx=0
        for n in range(60*FPS):
            t=n/FPS
            if idx+1<len(SHOTS_LIST) and t>=SHOTS_LIST[idx+1][0]:
                idx+=1
            render=frame(idx,t)
            dt=t-SHOTS_LIST[idx][0]
            if idx and dt<.18:
                prev=frame(idx-1,SHOTS_LIST[idx][0]-1/FPS)
                weight=ease((dt+.03)/.20)
                cv2.addWeighted(prev,1-weight,render,weight,0,dst=render)
            proc.stdin.write(render.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise SystemExit("FFmpeg failed")


if __name__ == "__main__":
    main()
