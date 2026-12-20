import asyncio
from src.commands import Command
from time import perf_counter as now
from PIL import Image, ImageChops


def change_box(before, after, size):
    def rgb(data):
        return Image.frombytes("RGB", size, data, "raw", "BGRX")
    return ImageChops.difference(rgb(before), rgb(after)).getbbox()


def narrow(box):
    return box and box[2]-box[0] <= 6 and 8 <= box[3]-box[1] <= 120


def away_from_target(box, point):
    left, top, right, bottom = box
    x, y = point
    return not (left-48 <= x <= right+48 and top-32 <= y <= bottom+32)


def resolve(words, label):
    matches = [point for text, point in words if text == label]
    return matches[0] if len(matches) == 1 else None


class Agent:
    """Only the event loop mutates state. Each stage has one pending slot."""
    def __init__(self, capture, read, click, report=print, interval=.1, *, perform=None, vision=None,
                 cache_vision=True, screen_size=None):
        self.screen_size = screen_size
        self.previous_ocr = None
        self.previous_frame = None
        self.pending_change = None
        self.read_lock = asyncio.Lock()
        self.perform, self.vision = perform, vision
        self.cache_vision = cache_vision
        self.visual_match = None
        self.visual = asyncio.Event()
        self.pending_visual = None
        self.inflight = self.wanted = self.waiter = None
        self.capture, self.read, self.click = capture, read, click
        self.report, self.interval = report, interval
        self.frame = self.words = self.command = self.action = None
        self.version = self.revision = self.frames = self.reads = self.dropped = 0
        self.dirty, self.ready = asyncio.Event(), asyncio.Event()

    def observe(self, pixels):
        self.frames += 1
        if pixels == self.frame:
            return
        if self.frame is not None and self.words is None:
            self.dropped += 1
        self.version += 1
        self.visual_match = None
        self.wanted = self.waiter = None
        # Notepad often alternates between two pixel-identical caret states.
        cached = None
        if self.screen_size and self.cache_vision and pixels is not None:
            if self.previous_ocr and self.previous_ocr[0] == pixels:
                cached = self.previous_ocr[1]
            if self.words is not None:
                self.previous_ocr = self.frame, self.words
        previous = self.frame
        self.previous_frame = previous
        self.frame, self.words = pixels, cached
        if self.command:
            cmd, rev, _, start = self.command
            box = None
            if self.screen_size and pixels is not None and not self.pending_change and now()-start < 1:
                box = change_box(previous, pixels, self.screen_size)
            if narrow(box):
                self.pending_change = box
                self.command = cmd, rev, self.version, start
                self.plan()
            else:
                self.request(None)
                self.report(f"Cancelled on screen change (changed region={box})")
        if cached is None:
            self.dirty.set()
        else:
            self.dirty.clear()

    def request(self, label, started=None):
        self.pending_change = None
        self.wanted = self.waiter = None
        self.revision += 1
        self.command = None
        if label:
            if self.frame is None:
                self.report("No active screen")
                return
            cmd = label if isinstance(label, Command) else Command("click", label)
            self.command = (cmd, self.revision, self.version, started or now())
            self.plan()

    def plan(self):
        if not self.command:
            return
        cmd = self.command[0]
        point = None
        if cmd.kind in ("click", "double click"):
            if self.words is None:
                return
            point = resolve(self.words, cmd.value)
            if self.pending_change:
                box, self.pending_change = self.pending_change, None
                if point is None or not away_from_target(box, point):
                    self.request(None)
                    self.report("Cancelled: target missing, ambiguous or near changed pixels")
                    return
            if point is None and self.vision and not any(w == cmd.value for w, _ in self.words):
                if self.visual_match and self.visual_match[0] == cmd.value:
                    point = self.visual_match[1]
                else:
                    self.queue_vision(cmd.value, self.command)
                    self.command = None
                    return
        self.action = self.command, point, self.frame if point is not None else None
        self.command = None
        self.ready.set()

    def speculate(self, cmd):
        """A partial transcript may request perception, never an action."""
        self.request(None)
        if (not cmd or cmd.kind not in ("click", "double click") or
                not self.vision or not self.cache_vision or self.words is None):
            return
        if any(w == cmd.value for w, _ in self.words):
            return
        if self.visual_match and self.visual_match[0] == cmd.value:
            return
        self.queue_vision(cmd.value, None)

    def queue_vision(self, label, command):
        key = (self.version, label)
        self.wanted, self.waiter = key, command
        if key != self.inflight:
            self.pending_visual = key, self.frame
            self.visual.set()

    async def locate(self):
        while True:
            await self.visual.wait()
            self.visual.clear()
            key, frame = self.pending_visual
            self.pending_visual = None
            if key != self.wanted:
                continue
            self.inflight = key
            try:
                point = await asyncio.to_thread(self.vision, frame, key[1])
            except (ValueError, OSError, RuntimeError) as exc:
                if key == self.wanted:
                    self.report(f"Vision unavailable: {exc}")
                continue
            finally:
                self.inflight = None
            if key != self.wanted:
                continue
            if point is not None and self.cache_vision:
                self.visual_match = key[1], point
            command = self.waiter
            if command is None:
                continue
            cmd, rev, version, start = command
            if rev != self.revision or version != self.version:
                continue
            if point is not None and self.cache_vision and now() - start >= 1:
                self.report(f"Expired after {now()-start:.2f}s. Candidate {point} for {cmd.value}. "
                            "No action taken. Repeat only if correct and screen unchanged.")
                continue
            self.action = command, point, None
            self.ready.set()

    async def watch(self):
        while True:
            start = now()
            self.observe(await asyncio.to_thread(self.capture))
            await asyncio.sleep(max(0, 1/30 - (now()-start)))

    async def infer(self):
        while True:
            await self.dirty.wait()
            self.dirty.clear()
            if self.frame is None:
                continue
            version = self.version
            self.reads += 1
            async with self.read_lock:
                words = await self.read(self.frame)
            if version == self.version:
                self.words = words
                self.plan()
            await asyncio.sleep(self.interval)

    async def execute(self):
        while True:
            await self.ready.wait()
            self.ready.clear()
            (cmd, revision, version, start), point, source = self.action
            if revision != self.revision:
                continue
            if point is None and cmd.kind in ("click", "double click"):
                self.report("Missing or ambiguous label: " + cmd.value)
                continue
            fresh = await asyncio.to_thread(self.capture)
            if revision != self.revision:
                continue
            if fresh is None:
                self.report("Skipped stale action: target window inactive")
                continue
            if version != self.version or fresh != self.frame:
                # The observer and the executor can sample opposite phases of a
                # blink. Check the actual changed area before doing a second read.
                box = None
                if (source is not None and self.screen_size and now()-start < 1
                        and self.version in (version, version+1)):
                    other = fresh if fresh != source else self.frame
                    box = await asyncio.to_thread(change_box, source, other, self.screen_size)
                if revision != self.revision:
                    continue
                if not narrow(box) or not away_from_target(box, point):
                    self.report(f"Skipped stale action: frame {version} -> {self.version}, "
                                f"changed region={box}, target={point}")
                    continue
                async with self.read_lock:
                    if revision != self.revision:
                        continue
                    self.reads += 1
                    words = await self.read(fresh)
                verified = await asyncio.to_thread(self.capture)
                if revision != self.revision:
                    continue
                if (verified != fresh or resolve(words, cmd.value) != point
                        or self.version not in (version, version+1, version+2)
                        or self.frame not in (source, other)
                        or (self.version == version+2 and self.previous_frame not in (source, other))):
                    self.report(f"Skipped stale action: OCR recheck failed, changed region={box}")
                    continue
            if now()-start >= 1:
                self.report(f"Skipped stale action: deadline exceeded ({(now()-start)*1000:.0f} ms)")
                continue
            if self.perform:
                result = self.perform(cmd, point)
            elif cmd.kind == "click":
                result = self.click(point)
            else:
                self.report("Unsupported action")
                continue
            label = cmd.kind if cmd.kind == "type" else f"{cmd.kind} {cmd.value}"
            self.report(f"{result} {label} {point}  {(now()-start)*1000:.1f} ms from intent")
