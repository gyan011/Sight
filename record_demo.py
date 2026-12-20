"""Offline demo. Render real Win32 buttons offscreen, never read the desktop."""
import asyncio
import json
from pathlib import Path
import subprocess
import tempfile
import wave
from PIL import Image, ImageDraw, ImageFont
from windows import Dispatch, OCR, win32gui as gui
import win32con as wc
import win32ui
from local_speech import decision, make_decoder
from agent import Agent

LABELS = ["music", "photos", "settings"]
SIZE = (900, 160)


class Fixture:
    def __init__(self):
        self.host = gui.CreateWindow("STATIC","",wc.WS_POPUP,0,0,*SIZE,0,0,0,None)
        self.buttons = []
        self.font = win32ui.CreateFont({"name":"Segoe UI","height":-36,"weight":600})
        for i, label in enumerate(LABELS):
            button = gui.CreateWindow("BUTTON",label.title(),wc.WS_CHILD|wc.WS_VISIBLE|
                         wc.BS_AUTOCHECKBOX|wc.BS_PUSHLIKE, i*300,0,300,160,self.host,i+1,0,None)
            gui.SendMessage(button,wc.WM_SETFONT,self.font.GetSafeHandle(),0)
            self.buttons.append(button)

    def image(self):
        image = Image.new("RGB",SIZE)
        dc = gui.CreateCompatibleDC(0)
        bitmap = win32ui.CreateBitmap()
        screen = gui.GetDC(0)
        bitmap.CreateCompatibleBitmap(win32ui.CreateDCFromHandle(screen),300,160)
        gui.ReleaseDC(0,screen)
        old = gui.SelectObject(dc,bitmap.GetHandle())
        try:
            for i, button in enumerate(self.buttons):
                gui.SendMessage(button,0x0318,dc,0x0c)  # WM_PRINTCLIENT
                tile = Image.frombytes("RGB",(300,160),bitmap.GetBitmapBits(True),"raw","BGRX")
                image.paste(tile,(i*300,0))
        finally:
            gui.SelectObject(dc,old)
            gui.DeleteDC(dc)
            gui.DeleteObject(bitmap.GetHandle())
        return image

    def activate(self, point):
        handle = gui.ChildWindowFromPoint(self.host,point)
        assert handle in self.buttons
        gui.SendMessage(handle,wc.BM_CLICK,0,0)
        assert gui.SendMessage(handle,wc.BM_GETCHECK,0,0) == 1
        return "Activated"

    def states(self):
        return [gui.SendMessage(b,wc.BM_GETCHECK,0,0) for b in self.buttons]


def audio_for(target, path):
    stream = Dispatch("SAPI.SpFileStream")
    fmt = Dispatch("SAPI.SpAudioFormat")
    fmt.Type = 18
    stream.Format = fmt
    stream.Open(str(path),3)
    try:
        voice = Dispatch("SAPI.SpVoice")
        voice.AudioOutputStream = stream
        voice.Speak("Click " + target)
    finally:
        stream.Close()
    with wave.open(str(path)) as wav:
        return bytes(12800) + wav.readframes(wav.getnframes()) + bytes(32000)


async def run():
    fixture = Fixture()
    decoder = make_decoder(LABELS)
    history = []
    with tempfile.TemporaryDirectory() as temp:
        try:
            for index, label in enumerate(LABELS):
                audio = audio_for(label,Path(temp)/(label+".wav"))
                decoder.Reset()
                before = fixture.image()
                done = asyncio.Event()
                reports = []
                def report(text):
                    reports.append(text)
                    done.set()
                loop = asyncio.get_running_loop()
                async def snapshot():
                    return fixture.image().tobytes("raw","BGRX")
                def capture():
                    return asyncio.run_coroutine_threadsafe(snapshot(),loop).result(3)
                agent = Agent(capture, OCR(SIZE), fixture.activate, report)
                agent.observe(before.tobytes("raw","BGRX"))
                tasks = [asyncio.create_task(agent.infer()),asyncio.create_task(agent.execute())]
                for i in range(0,len(audio),1600):
                    if await asyncio.to_thread(decoder.AcceptWaveform,audio[i:i+1600]):
                        result = json.loads(decoder.Result())
                        break
                else:
                    result = json.loads(decoder.FinalResult())
                cmd, message = decision(result,LABELS)
                assert cmd and cmd.value == label, message
                agent.request(cmd)
                await asyncio.wait_for(done.wait(),5)
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
                print(label,agent.words,reports,fixture.states(),flush=True)
                assert fixture.states() == [int(j<=index) for j in range(3)]
                history.append((audio,before,fixture.image(),dict(agent.words)[label]))
        finally:
            gui.DestroyWindow(fixture.host)
    return history


def export(history):
    import imageio_ffmpeg
    import math
    accent, dim, ink = "#6fe7c2", "#a2b8cb", "#f2f7fe"
    fps = 12
    frames = []
    sound = bytearray()

    def card(tag, title, note):
        im = Image.new("RGB",(1280,720),"#0c1828")
        d = ImageDraw.Draw(im)
        def text(x,y,value,size,color=ink,bold=False):
            font = ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf",size)
            d.text((x,y),value,font=font,fill=color,anchor="lt")
        text(76,54,"SIGHT",30,accent,True)
        text(815,60,"WINDOWS     /     OFFLINE REPLAY",21,dim,True)
        d.line((76,112,1204,112),fill="#30485f",width=2)
        text(76,158,tag,23,accent,True)
        text(76,215,title,52,ink,True)
        text(76,610,note,25,dim)
        return im,d,text

    def hold(im,seconds,audio=b""):
        frames.append((im,max(round(seconds*fps),math.ceil(len(audio)*fps/32000))))
        sound.extend(audio)
        sound.extend(bytes(2*round(sum(n for _,n in frames)*16000/fps)-len(sound)))

    im,d,text = card("VOICE CONTROL   /   WINDOWS OCR","From speech to a button click",
                     "Synthesized speech   /   Offscreen Win32 controls   /   Slowed playback")
    text(76,342,"Three spoken commands. Three buttons to locate.",32)
    text(76,420,"Vosk recognizes the command while Windows OCR reads the controls.",26,dim)
    text(76,470,"Sight checks the screen again before activating each button.",26,dim)
    hold(im,4)
    for i,(audio,before,after,point) in enumerate(history):
        for active in [False,True]:
            desc = "Button checked" if active else "Listening"
            im,d,text = card(f"0{i+1}   /   {desc.upper()}", "Click " + LABELS[i].title(),
                         "The highlighted button returned a checked state." if active else
                         "Audio from the same WAV file sent to the speech recognizer.")
            im.paste(after if active else before,(190,335))
            if active:
                x,y = point
                d.rounded_rectangle((187+300*i,332,492+300*i,498),10,outline=accent,width=6)
                text(190,530,f"OCR center   ({x}, {y})         /         Verified   {i+1} of 3",26,accent,True)
            hold(im,2 if active else 3,b"" if active else audio)
    im,d,text = card("SEPARATE BENCHMARK   /   QWEN3-VL 2B","When does an early start help?",
                     "Generated layouts. Simulated 800 ms lead. Live sub-second response remains unverified.")
    for i,(name,value,rate) in enumerate([("Sequential","843 ms","5/8"),("Concurrent","952 ms","5/8"),("Early target","99 ms","7/8")]):
        y=380+i*62
        text(76,y,name,28)
        text(540,y,value,28,accent,True)
        text(890,y,rate,28)
    text(540,325,"Median after final intent",22,dim)
    text(890,325,"Correct under 1 second",22,dim)
    hold(im,7)
    with tempfile.TemporaryDirectory() as folder:
        raw=Path(folder)/"voice.pcm"
        raw.write_bytes(sound)
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-y","-f","rawvideo",
               "-pix_fmt","rgb24","-s","1280x720","-r",str(fps),"-i","pipe:0",
               "-f","s16le","-ar","16000","-ac","1","-i",str(raw),"-c:v","libx264",
               "-threads","2","-pix_fmt","yuv420p","-crf","19","-c:a","aac","-movflags","+faststart","Sight-offline.mp4"]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as movie:
            for im,count in frames:
                data = im.tobytes()
                for _ in range(count):
                    movie.stdin.write(data)
            movie.stdin.close()
            if movie.wait():
                raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    export(asyncio.run(run()))
