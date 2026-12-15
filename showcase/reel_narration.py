"""Offline narration and subtitle timing for the sample-room walkthrough."""
from pathlib import Path
import json
import wave
import sys
import subprocess

import numpy as np

OUT = Path(__file__).resolve().parents[1]/"dist/reel10"
LINES = [
    (0, "上次那件样衣，没吊牌也借走了。"),
    (2.95, "今天，还能借吗？"),
    (5, "打开蒸馏器，进入「案例与模板」。"),
    (7.75, "搜「录音」，选师傅带教这张模板。"),
    (11.25, "展开访谈原文，再打开案例任务。"),
    (15, "这份示例有四张知识卡，先看第三张。"),
    (18.75, "点击「核对原文」，找回当时那句话。"),
    (22.5, "那次是主管到场特批。"),
    (24.75, "没吊牌，先放到待核架，交给主管查。"),
    (28.15, "谁来处理污损？原话没说，留着补问。"),
    (31.65, "借样时核对单件编号，双方签字再交衣。"),
    (35.5, "审核时写清适用范围，再批准这一版。"),
    (39, "导出操作清单和对应的技能文件。"),
    (42.5, "新人照着做，就知道在哪一步该停下来。"),
    (46.25, "换成自己的访谈，可以下载这套蒸馏技能。"),
    (50.25, "点「用我的资料套用」，带入问题，再选自己的原文。"),
    (55, "蒸馏器，让一个人的经验，变成团队用得上的方法。"),
]
RATE = 48000


def timing(n):
    start = LINES[n][0]
    end = LINES[n+1][0] if n+1<len(LINES) else 60
    return start,end


def synth():
    import sherpa_onnx as sh
    import os
    data=OUT/"alternates/kokoro-int8-multi-lang-v1_1"
    target=OUT/"alternates/best"
    target.mkdir(parents=True,exist_ok=True)
    os.chdir(data)
    model=sh.OfflineTtsKokoroModelConfig(model="model.int8.onnx",voices="voices.bin",
        tokens="tokens.txt",lexicon="lexicon-zh.txt,lexicon-us-en.txt",
        data_dir="espeak-ng-data",lang="zh")
    tts=sh.OfflineTts(sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(kokoro=model,num_threads=3)))
    for i,(_,phrase) in enumerate(LINES):
        dst=target/f"{i:02d}.wav"
        if dst.exists():
            continue
        text=phrase.replace("「","").replace("」","")
        a=tts.generate(text,sid=0,speed=1)
        def trim(clip):
            signal=np.array(clip.samples)
            nz=np.where(abs(signal)>abs(signal).max()*.01)[0]
            return signal[max(0,nz[0]-1600):nz[-1]+2250]
        x=trim(a)
        start,end=timing(i)
        speed=len(x)/a.sample_rate/(end-start-.3)
        if speed>1.26:
            a=tts.generate(text,sid=0,speed=min(1.32,speed))
            x=trim(a)
        print(i,phrase,round(len(x)/a.sample_rate,2), flush=True)
        with wave.open(str(dst),"wb") as w:
            w.setparams((1,2,a.sample_rate,0,"NONE","NONE"))
            w.writeframes((.88*x/abs(x).max()*32767).astype("<i2").tobytes())


def subtitle(t):
    ms=round(t*1000)
    return f"00:{ms//60000:02d}:{ms//1000%60:02d},{ms%1000:03d}"


def load_audio(path,channels=1,fx="anull"):
    return np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-i",str(path),
        "-af",fx,"-f","f32le","-ar",str(RATE),"-ac",str(channels),"-"]),dtype="<f4").astype(float)


def mix():
    voice=np.zeros(RATE*60)
    cues=[]
    timings=[]
    for i,(_,phrase) in enumerate(LINES):
        start,end=timing(i)
        raw=OUT/"alternates/best"/f"{i:02d}.wav"
        x=load_audio(raw)
        nz=np.where(abs(x)>abs(x).max()*.011)[0]
        head=max(0,nz[0]/RATE-.046)
        tail=min(len(x)/RATE,nz[-1]/RATE+.083)
        room=end-start-(.5 if i==len(LINES)-1 else .24)
        speed=max(.92,(tail-head)/room)
        speed=min(1.,speed) if tail-head<=room else speed
        if speed>1.3: raise ValueError(f"re-record line {i}, speed {speed}")
        x=load_audio(raw,1,f"atrim=start={head}:end={tail},asetpts=PTS-STARTPTS,highpass=f=85,atempo={speed:.5f}")
        x=x[:round(room*RATE)]
        x[:384]*=np.linspace(0,1,384)
        x[-960:]*=np.linspace(1,0,960)
        x*=.112/np.sqrt(np.mean(x*x))
        t0=start+min(.23,(end-start-len(x)/RATE)*.42)
        offset=round(t0*RATE)
        voice[offset:offset+len(x)]=x
        timings.append([i,round(t0,3),round(t0+len(x)/RATE,3),round(speed,3)])
        cues.append(f"{i+1}\n{subtitle(start)} --> {subtitle(end)}\n{phrase}\n")
    (OUT/"DistillDesk-60s.zh.srt").write_text("\n".join(cues))
    (OUT/"timing.json").write_text(json.dumps(timings))
    music=load_audio(OUT/"music.wav",2).reshape(-1,2)
    assert music.shape==(60*RATE,2)
    times=np.arange(len(voice))/RATE
    music*=np.interp(times,[0,.45,4.55,5.1,21,22.5,27.8,31,41,42.5,45,46,54,55,59.15,59.55,60],
           [.38,.26,.26,.29,.28,.17,.17,.28,.28,.32,.32,.29,.29,.28,.28,.47,.0])[:,None]
    def tick(t,frequency,length,gain):
        s=round(t*RATE)
        x=np.arange(round(length*RATE))/RATE
        env=np.sin(np.pi*np.minimum(x/.008,1)/2)**2*np.exp(-5*x/length)
        music[s:s+len(x)]+=(gain*env*np.sin(2*np.pi*frequency*x))[:,None]
    for t in (7.28,8.37,9.1,9.32,11.05,11.99,14.79,22.31,38.81,40.31,49.89,51.96):
        tick(t,920,.038,.042)
        tick(t+.019,540,.047,.038)
    for t in (5,22.57,42.58,55.12):
        tick(t,740,.48,.039)
        tick(t+.11,1108.73,.58,.026)
    stereo=music+voice[:,None]
    stereo=np.tanh(stereo*1.41)*.89
    with wave.open(str(OUT/"mix.wav"),"wb") as w:
        w.setparams((2,2,RATE,0,"NONE","NONE"))
        w.writeframes(np.rint(stereo*32767).astype("<i2").tobytes())
    print(timings)


if __name__=="__main__":
    if "--synth" in sys.argv: synth()
    else: mix()
