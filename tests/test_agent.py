import asyncio
import unittest
from src.agent import Agent, resolve


class Cases(unittest.IsolatedAsyncioTestCase):
    def test_duplicate(self):
        self.assertIsNone(resolve([("a",(1,2)),("a",(2,3))],"a"))

    async def test_overload(self):
        seen = []
        release = asyncio.Event()
        async def slow(frame):
            seen.append(frame)
            await release.wait()
            return [("go",(1,2))]
        a = Agent(lambda: b"final",slow,self.fail,lambda msg: None,0)
        worker = asyncio.create_task(a.infer())
        a.observe(b"first")
        a.request("go")
        await asyncio.sleep(0)
        for i in range(30):
            a.observe(bytes([i]))
        a.observe(b"final")
        release.set()
        async with asyncio.timeout(1):
            while a.words is None:
                await asyncio.sleep(.001)
        self.assertEqual(seen,[b"first",b"final"])
        self.assertFalse(a.ready.is_set())
        for _ in range(30):
            a.observe(b"final")
        self.assertFalse(a.dirty.is_set())
        worker.cancel()

    async def test_revalidate(self):
        hits = []
        reports = []
        screen = b"changed"
        a = Agent(lambda: screen,None,hits.append,reports.append)
        a.observe(b"original")
        a.words = [("go",(1,2)),("back",(3,4))]
        worker = asyncio.create_task(a.execute())
        async def wait_report(n):
            async with asyncio.timeout(1):
                while len(reports)<n:
                    await asyncio.sleep(.001)
        a.request("go")
        await wait_report(1)
        self.assertEqual(hits,[])
        screen = b"original"
        a.request("go")
        a.request(None)
        await asyncio.sleep(.02)
        self.assertEqual(hits,[])
        a.request("go")
        a.request("back")
        await wait_report(2)
        self.assertEqual(hits,[(3,4)])
        worker.cancel()

    async def test_caret_recheck(self):
        from PIL import Image, ImageDraw
        from time import perf_counter
        image = Image.new("RGB", (240,120), "white")
        original = image.tobytes("raw","BGRX")
        draw = ImageDraw.Draw(image)
        draw.rectangle((5,5,6,30),fill="black")
        blink = image.tobytes("raw","BGRX")
        draw.rectangle((148,40,160,60),fill="black")
        moved = image.tobytes("raw","BGRX")
        point = (150,50)
        for frame, confirm, matches, expired, expected in [
            (blink, blink, [("photos",point)], False, [point]),
            (blink, blink, [("photos",(152,50))], False, []),
            (blink, blink, [("photos",point),("photos",(30,50))], False, []),
            (blink, moved, [("photos",point)], False, []),
            (moved, moved, [("photos",point)], False, []),
            (original, original, [("photos",point)], True, []),
        ]:
            captures = iter([frame,confirm])
            async def read(_):
                return matches
            done = asyncio.Event()
            hits = []
            agent = Agent(lambda: next(captures), read, hits.append, lambda _: done.set(),
                          screen_size=image.size)
            agent.observe(original)
            agent.words = [("photos",point)]
            agent.request("photos",perf_counter() - (2 if expired else 0))
            worker = asyncio.create_task(agent.execute())
            try:
                await asyncio.wait_for(done.wait(), 2)
                self.assertEqual(hits,expected)
            finally:
                worker.cancel()
                await asyncio.gather(worker,return_exceptions=True)

    async def test_pending_ocr_blink(self):
        from PIL import Image, ImageDraw
        base = Image.new("RGB", (300,150), "white")
        original = base.tobytes("raw","BGRX")
        for rect, expected in [((8,5,9,35),[(150,60)]), ((150,50,151,80),[]),
                               ((6,5,100,35),[])]:
            changed = base.copy()
            ImageDraw.Draw(changed).rectangle(rect,fill="black")
            pixels = changed.tobytes("raw","BGRX")
            hits = []
            done = asyncio.Event()
            async def read(data):
                return [("music",(150,60))]
            a = Agent(lambda: pixels, read, hits.append, lambda _: done.set(),
                      interval=0, screen_size=base.size)
            a.observe(original)
            a.request("music")
            a.observe(pixels)
            jobs = [asyncio.create_task(a.infer()), asyncio.create_task(a.execute())]
            try:
                await asyncio.wait_for(done.wait(),1)
                self.assertEqual(hits,expected)
            finally:
                for job in jobs:
                    job.cancel()
                await asyncio.gather(*jobs,return_exceptions=True)

    def test_exact_ocr_cache(self):
        a = Agent(None,None,None,screen_size=(100,100))
        for frame, label in [(b"a","music"), (b"b","photos")]:
            a.observe(frame)
            a.words = [(label,(20,20))]
        a.observe(b"a")
        self.assertEqual(a.words,[("music",(20,20))])
        a.observe(b"b")
        self.assertEqual(a.words,[("photos",(20,20))])
        a.observe(b"c")
        self.assertIsNone(a.words)

    async def test_observer_blinks_before_executor_returns_original(self):
        from PIL import Image, ImageDraw
        image = Image.new("RGB", (300,150), "white")
        original = image.tobytes("raw","BGRX")
        ImageDraw.Draw(image).rectangle((3,10,7,40),fill="black")
        blink = image.tobytes("raw","BGRX")
        for alternate, expected in [(blink, [(150,60)]), (bytes(len(original)), [])]:
            done = asyncio.Event()
            hits = []
            async def read(frame):
                return [("music",(150,60))]
            a = Agent(lambda: original,read,hits.append,lambda _:done.set(),screen_size=image.size)
            a.observe(original)
            a.words = await read(original)
            a.request("music")
            a.observe(alternate)
            task = asyncio.create_task(a.execute())
            try:
                await asyncio.wait_for(done.wait(),1)
                self.assertEqual(hits, expected)
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
