"""Make Mandarin commentary, mix and subtitle cues locally for the three-module film."""
import os
import json
from pathlib import Path
import sys
import wave

import numpy as np
from reel_narration import load_audio, subtitle

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"dist/meeting"
RATE=48000
CUES=[
 (0, "会开完了，怎么又没人跟进？"),
 (4, "把这份复盘纪要放进蒸馏器，看看三种用法。"),
 (8, "知识蒸馏，把经验写成能照着做的步骤。"),
 (12, "点开知识卡，就能核对当时的原话。"),
 (16, "谁负责？什么时候交？交付什么？"),
 (19.6, "散会前，逐项确认。"),
 (22, "项目蒸馏，把想法变成能验收的方案。"),
 (26, "比如跟进看板，首版只做登记和查询。"),
 (29.8, "自动提醒，留到以后。"),
 (32, "怎么验收？没填负责人，就不能提交。"),
 (36, "企业能力蒸馏，留下团队判断的依据。"),
 (40, "换人不改交期，组长就能定。"),
 (43, "要改答应客户的交期，先请项目负责人确认。"),
 (47.3, "规则经人审核，再入库复用。"),
 (50, "一份纪要，留下执行清单、项目方案和决策规则。"),
 (56, "蒸馏器，让这次的经验，下次用得上。"),
]


def span(i):
    return CUES[i][0],CUES[i+1][0] if i+1<len(CUES) else 60


def write_wav(dst,x):
    with wave.open(str(dst),"wb") as w:
        w.setparams((2,2,RATE,0,"NONE","NONE"))
        w.writeframes(np.rint(x.clip(-1,1)*32767).astype("<i2").tobytes())


def speak():
    import sherpa_onnx as sh
    target=OUT/"voice"
    target.mkdir(parents=True,exist_ok=True)
    os.chdir(ROOT/"dist/reel10/alternates/kokoro-int8-multi-lang-v1_1")
    kok=sh.OfflineTtsKokoroModelConfig(model="model.int8.onnx",voices="voices.bin",
         tokens="tokens.txt",lexicon="lexicon-zh.txt,lexicon-us-en.txt",data_dir="espeak-ng-data",lang="zh")
    tts=sh.OfflineTts(sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(kokoro=kok,num_threads=3)))
    for i,(a,line) in enumerate(CUES):
        name=target/f"{i:02d}.wav"
        if name.exists(): continue
        b=span(i)[1]
        def read(speed):
            result=tts.generate(line,sid=0,speed=speed)
            x=np.asarray(result.samples)
            nz=np.where(abs(x)>abs(x).max()*.008)[0]
            return x[max(0,nz[0]-1600):nz[-1]+2200],result.sample_rate
        x,r=read(1)
        ratio=len(x)/r/(b-a-.33)
        if ratio>1.15: x,r=read(min(1.32,ratio*.98))
        print(i,round(len(x)/r,3),b-a,line,flush=True)
        with wave.open(str(name),"wb") as f:
            f.setparams((1,2,r,0,"NONE","NONE"))
            f.writeframes(np.int16(x*.89/abs(x).max()*32767).tobytes())


def mix():
    narration=np.zeros(RATE*60)
    cues=[]
    markers=[]
    for i,(a,line) in enumerate(CUES):
        _,b=span(i)
        f=OUT/"voice"/f"{i:02d}.wav"
        raw=load_audio(f)
        room=b-a-(.55 if i==len(CUES)-1 else .29)
        tempo=max(.923,len(raw)/RATE/room)
        if tempo>1.21: raise RuntimeError((i,tempo))
        y=load_audio(f,1,f"highpass=f=78,atempo={tempo:.5f}")
        y=y[:int(room*RATE)]
        y[:480]*=np.linspace(0,1,480)
        y[-720:]*=np.linspace(1,0,720)
        y*=.111/np.sqrt(np.mean(y*y))
        t0=a+min(.28,(b-a-len(y)/RATE)*.46)
        start=round(t0*RATE)
        narration[start:start+len(y)]=y
        markers.append((i,round(t0,3),round(t0+len(y)/RATE,3),round(tempo,3)))
        cues.append(f"{i+1}\n{subtitle(a)} --> {subtitle(b)}\n{line}\n")
    (OUT/"DistillDesk-60s.zh.srt").write_text("\n".join(cues))
    (OUT/"timing.json").write_text(json.dumps(markers))
    print(markers)
    times=np.arange(len(narration))/RATE
    bed=load_audio(OUT/"music.wav",2).reshape(-1,2)
    assert len(bed)==len(narration)
    bed*=np.interp(times,[0,.23,2.85,3.78,4.17,11,15,22,28,36,43,49,50,54.8,55.82,56.22,59.40,59.7,60],
       [.41,.26,.26,.44,.28,.28,.24,.31,.27,.29,.24,.26,.32,.3,.45,.29,.29,.4,.0])[:,None]
    for mark in [8,22,36,50,56]:
        # A filtered paper movement leads into each section.
        rng=np.random.default_rng(mark)
        t=np.arange(round(.43*RATE))/RATE
        z=np.convolve(rng.normal(0,1,len(t)),np.ones(26)/26,"same")
        y=z*np.sin(t*np.pi/.43)**3*.057
        idx=int((mark-.31)*RATE)
        bed[idx:idx+len(t),:]+=y[:,None]*[.9,1.1]
    for click in [5.86,13.77,48.50]:
        t=np.arange(round(.11*RATE))/RATE
        idx=int(click*RATE)
        tap=np.sin(t*np.pi*2*(990-500*t))*.048*np.exp(-65*t)
        bed[idx:idx+len(t)]+=tap[:,None]
    write_wav(OUT/"mix.wav",.89*np.tanh(1.408*(narration[:,None]+bed)))


if __name__=="__main__":
    if "--synth" in sys.argv: speak()
    else: mix()
