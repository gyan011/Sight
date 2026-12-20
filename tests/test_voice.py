"""Offline replay through the actual recognizer, OCR and action queue."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from src.agent import Agent
from benchmarks.benchmark import board, SIZE
from src.windows import OCR, Dispatch, speech, pythoncom


async def replay(path):
    stream = Dispatch("SAPI.SpFileStream")
    stream.Open(str(path),3)
    try:
        voice = Dispatch("SAPI.SpVoice")
        voice.AudioOutputStream = stream
        voice.Speak("Click music")
    finally:
        stream.Close()
    image = board(0)
    done = asyncio.Event()
    hit = []
    def click(point):
        x,y = point
        assert 20<x<300 and 25<y<245, point
        hit.append(point)
        done.set()
        return "Simulated"

    agent = Agent(lambda: image.tobytes("raw","BGRX"), OCR(SIZE), click)
    workers = [asyncio.create_task(job()) for job in (agent.watch,agent.infer,agent.execute)]
    loop = asyncio.get_running_loop()
    def heard(label):
        if label:
            print("Recognized",label)
        loop.call_soon_threadsafe(agent.request,label)
    async with asyncio.timeout(6):
        while agent.frame is None:
            await asyncio.sleep(.005)
        engine = speech([],heard,path)
        try:
            while not done.is_set():
                pythoncom.PumpWaitingMessages()
                await asyncio.sleep(.005)
        finally:
            engine[0].State = 0
            for task in workers:
                task.cancel()
    return image, agent.words, hit[0]


def test_speech():
    with TemporaryDirectory() as folder:
        return asyncio.run(replay(Path(folder)/"command.wav"))


if __name__ == "__main__":
    test_speech()
