import asyncio
import unittest
import json
from src.agent import Agent
from src.commands import parse, Command
from src.desktop import keys, pointer
from src.vision import coordinates


class Commands(unittest.TestCase):
    def test_click(self):
        self.assertEqual(parse("Please double click on the Search Bar."), Command("double click","search bar"))
        self.assertEqual(parse("click music, actually click photos"), Command("click","photos"))
        for text in ("cancel", "click music then click mail", "open terminal", "press enter", "click music cancel"):
            self.assertIsNone(parse(text))

    def test_input(self):
        self.assertEqual(len(keys(parse("type Hello"))), 10)
        self.assertIsNone(parse("type " + "a"*121))
        self.assertEqual(keys(parse("press tab"))[0].data.keyboard.vk,9)
        self.assertEqual(len(pointer(parse("double click music"))),4)
        self.assertEqual(pointer(parse("scroll down"))[0].data.mouse.flags,0x800)

    def test_stream(self):
        def stream(*parts):
            return (json.dumps({"response": part}) for part in parts)
        self.assertEqual(coordinates(stream('{"x":', '500, "y":250}', 'extra'),(200,400)),(100,100))
        for obj in ('{}','{"x":true,"y":0}','{"x":1000,"y":0}','{"x":0,"y":0,"type":"go"}'):
            self.assertIsNone(coordinates(stream(obj),(200,400)))
        with self.assertRaises(ValueError):
            coordinates(stream('{"x":'),(200,400))


class Actions(unittest.IsolatedAsyncioTestCase):
    async def test_dispatch(self):
        hits = []
        finished = asyncio.Event()
        a = Agent(lambda: b"x", None, None, lambda _: finished.set(),
                  perform=lambda c,p: hits.append((c.kind,p)),vision=lambda f,v: (5,6))
        a.observe(b"x")
        jobs = [asyncio.create_task(a.execute()), asyncio.create_task(a.locate())]
        for text in ["scroll down","type some words","press tab","double click search bar","click settings icon","click duplicate"]:
            if "click" in text:
                a.words = [("search bar",(1,2)),("duplicate",(2,3)),("duplicate",(3,4))]
            finished.clear()
            a.request(parse(text))
            await asyncio.wait_for(finished.wait(),1)
        self.assertEqual(hits,[("scroll",None),("type",None),("press",None),
                               ("double click",(1,2)),("click",(5,6))])
        for job in jobs:
            job.cancel()

    async def test_visual_expiry_repeat_and_change(self):
        from time import perf_counter
        seen, hits = [], []
        done = asyncio.Event()
        def locate(frame, target):
            seen.append(frame)
            return (8,9)
        a = Agent(lambda: b"a", None, hits.append, lambda _: done.set(), vision=locate)
        a.observe(b"a")
        a.words = []
        jobs = [asyncio.create_task(a.execute()), asyncio.create_task(a.locate())]
        try:
            a.request("heart", perf_counter()-2)
            await asyncio.wait_for(done.wait(), 1)
            self.assertEqual(hits, [])
            done.clear()
            a.request("heart")
            await asyncio.wait_for(done.wait(), 1)
            self.assertEqual(seen, [b"a"])
            self.assertEqual(hits, [(8,9)])
            a.observe(b"b")
            self.assertIsNone(a.visual_match)
        finally:
            for job in jobs:
                job.cancel()

    async def test_visual_correction(self):
        import threading
        gate = threading.Event()
        entered = asyncio.Event()
        loop = asyncio.get_running_loop()
        def locate(frame, target):
            loop.call_soon_threadsafe(entered.set)
            gate.wait(1)
            return (10,20)
        a = Agent(lambda: b"a", None, self.fail, vision=locate)
        a.observe(b"a")
        a.words = []
        job = asyncio.create_task(a.locate())
        try:
            a.request("heart")
            await asyncio.wait_for(entered.wait(), 1)
            a.request(None)
            gate.set()
            await asyncio.sleep(.05)
            self.assertIsNone(a.visual_match)
            self.assertFalse(a.ready.is_set())
        finally:
            gate.set()
            job.cancel()

class Colors(unittest.TestCase):
    def test_guard(self):
        from benchmarks.benchmark_vision import draw_board
        from src.vision import color_matches
        board = draw_board()
        self.assertTrue(color_matches(board, (81,72), "red heart icon"))
        self.assertFalse(color_matches(board, (44,28), "purple umbrella"))
        self.assertFalse(color_matches(board, (89,144), "green play button"))
        self.assertTrue(color_matches(board, (89,144), "play button"))

class Prefetch(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import threading
        self.gate = threading.Event()
        self.entered = asyncio.Event()
        self.finished = asyncio.Event()
        self.calls, self.hits = [], []
        loop = asyncio.get_running_loop()

        def locate(frame, label):
            self.calls.append(label)
            loop.call_soon_threadsafe(self.entered.set)
            self.gate.wait(2)
            return (1, 2) if label == "heart icon" else (3, 4)

        a = self.agent = Agent(lambda: b"screen", None, self.hits.append,
                               lambda _: self.finished.set(), vision=locate)
        a.observe(b"screen")
        a.words = []
        self.jobs = [asyncio.create_task(a.locate()), asyncio.create_task(a.execute())]
        a.speculate(parse("click heart icon"))
        await asyncio.wait_for(self.entered.wait(), 1)

    async def asyncTearDown(self):
        self.gate.set()
        for job in self.jobs:
            job.cancel()
        await asyncio.gather(*self.jobs, return_exceptions=True)

    async def settle(self):
        self.gate.set()
        async with asyncio.timeout(1):
            while self.agent.inflight:
                await asyncio.sleep(.001)

    async def test_partial_alone_never_clicks(self):
        await self.settle()
        self.assertEqual(self.hits, [])
        self.assertFalse(self.agent.ready.is_set())
        self.agent.request("heart icon")
        await asyncio.wait_for(self.finished.wait(), 1)
        self.assertEqual(self.calls, ["heart icon"])
        self.assertEqual(self.hits, [(1, 2)])

    async def test_same_final_reuses_work(self):
        self.agent.speculate(parse("click heart icon"))
        self.agent.request("heart icon")
        self.gate.set()
        await asyncio.wait_for(self.finished.wait(), 1)
        self.assertEqual(self.calls, ["heart icon"])
        self.assertEqual(self.hits, [(1, 2)])
        self.finished.clear()
        self.agent.request("next icon")
        await asyncio.wait_for(self.finished.wait(), 1)
        self.assertEqual(self.hits[-1], (3, 4))

    async def test_corrected_final(self):
        self.agent.request("folder icon")
        self.gate.set()
        await asyncio.wait_for(self.finished.wait(), 1)
        self.assertEqual(self.hits, [(3, 4)])
        self.assertEqual(self.calls, ["heart icon", "folder icon"])

    async def test_changed_screen_drops_partial(self):
        self.agent.observe(b"changed")
        await self.settle()
        self.assertIsNone(self.agent.visual_match)
        self.assertFalse(self.agent.ready.is_set())
