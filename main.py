"""Run with python main.py. Focus a target window within 4s."""
import argparse
from time import perf_counter
from statistics import median
from src.desktop import keys, pointer, send
from src.vision import Vision
import asyncio
import ctypes
from PIL import ImageGrab
from src.agent import Agent
from src.windows import OCR, speech, pythoncom, win32gui
import win32api
import win32con


async def live(args):
    print("Focus the target window on your primary monitor within 4 seconds.")
    await asyncio.sleep(4)
    hwnd = win32gui.GetForegroundWindow()
    bounds = win32gui.GetWindowRect(hwnd)
    left, top, right, bottom = bounds
    box = max(left,0), max(top,0)+args.skip_top, min(right,win32api.GetSystemMetrics(0)), min(bottom,win32api.GetSystemMetrics(1))
    x, y, right, bottom = box
    size = right-x, bottom-y
    if min(size)<50 or max(size)>4096:
        raise ValueError("Resize the target on the primary monitor to 50-4096 pixels per side")

    def active():
        return (win32gui.GetForegroundWindow()==hwnd and
                win32gui.GetWindowRect(hwnd)==bounds and
                not win32api.GetAsyncKeyState(win32con.VK_ESCAPE) & 0x8000)

    def capture():
        if active():
            return ImageGrab.grab(bbox=box).tobytes("raw","BGRX")

    samples = []
    speech_start = None
    word_end = None
    def perform(cmd, point):
        if not active():
            return "Blocked"
        if cmd.kind in ("type", "press"):
            events = keys(cmd)
        else:
            dest = (x+point[0], y+point[1]) if point else win32api.GetCursorPos()
            def valid():
                child = win32gui.WindowFromPoint(dest)
                return (active() and x <= dest[0] < right and y <= dest[1] < bottom
                        and (child == hwnd or win32gui.IsChild(hwnd, child)))
            if not valid():
                return "Blocked"
            if args.execute and point:
                win32api.SetCursorPos(dest)
            if args.execute and (not valid() or win32api.GetCursorPos() != dest):
                return "Blocked"
            events = pointer(cmd)
        if not args.execute:
            return "Preview"
        if any(win32api.GetAsyncKeyState(k) & 0x8000 for k in (16,17,18,91,92)):
            return "Blocked modifier"
        return send(events) if active() else "Blocked"

    def report(message):
        if message.startswith(("Preview ", "Dispatched ")):
            elapsed = (perf_counter() - final_at) * 1000
            samples.append(elapsed)
            if speech_start is not None:
                source = "first partial" if args.vosk else "sound-start event"
                message += f" / {(perf_counter()-speech_start)*1000:.1f} ms from {source}"
            if word_end is not None:
                message += f" / {(perf_counter()-word_end)*1000:.1f} ms from estimated word end"
        print(message, flush=True)

    ocr = OCR(size)
    last_matches = None

    async def read(frame):
        nonlocal last_matches
        words = await ocr(frame)
        if args.debug_speech and args.labels:
            matches = {label: [p for text, p in words if text == label] for label in args.labels}
            if matches != last_matches:
                print("[OCR] " + " | ".join(f"{name}: {len(points)} {points}" for name, points in matches.items()),
                      flush=True)
                last_matches = matches
        return words

    agent = Agent(capture, read, None, report, perform=perform,
                  screen_size=size,
                  cache_vision=not args.sequential,
                  vision=Vision(args.vision, size) if args.vision else None)
    loop = asyncio.get_running_loop()
    final_at = 0
    hypothesis = None
    pending = asyncio.Event()
    latest = None

    def heard(cmd, stamp, estimated_end=None):
        nonlocal latest, final_at, hypothesis, word_end
        word_end = estimated_end
        if hypothesis and cmd == hypothesis[0] and agent.version == hypothesis[2]:
            print(f"Matching partial transcript {(stamp-hypothesis[1])*1000:.1f} ms before final")
        hypothesis = None
        agent.request(None)
        latest = cmd
        if cmd:
            final_at = stamp
            if args.sequential:
                pending.set()
            else:
                agent.request(cmd, stamp)

    async def sequential():
        while True:
            await pending.wait()
            pending.clear()
            cmd, rev, stamp = latest, agent.revision, final_at
            if not cmd:
                continue
            frame = await asyncio.to_thread(capture)
            if frame is None or rev != agent.revision:
                continue
            agent.observe(frame)
            agent.reads += 1
            async with agent.read_lock:
                words = await agent.read(frame)
            if rev == agent.revision:
                agent.words = words
                agent.request(cmd, stamp)

    def sound_start(stamp):
        nonlocal speech_start
        speech_start = stamp

    def handle_partial(cmd, stamp):
        nonlocal hypothesis
        if not cmd:
            hypothesis = None
        elif not hypothesis or hypothesis[0] != cmd or hypothesis[2] != agent.version:
            hypothesis = (cmd, stamp, agent.version)
        agent.speculate(cmd)

    def partial(cmd):
        # Avoid competing with the final target for short unfinished phrases.
        if cmd and not cmd.value.endswith((" icon", " button")):
            cmd = None
        loop.call_soon_threadsafe(handle_partial, cmd, perf_counter())

    engine = None if args.vosk else speech(args.labels, lambda cmd: loop.call_soon_threadsafe(heard, cmd, perf_counter()),
                    mic=args.mic, debug=args.debug_speech,
                    on_partial=partial if args.prefetch else None,
                    on_start=lambda: loop.call_soon_threadsafe(sound_start, perf_counter()))
    print("Listening in",win32gui.GetWindowText(hwnd),"/", "LIVE" if args.execute else "PREVIEW",
          "/","sequential" if args.sequential else "concurrent")
    print("Labels:",args.labels or "open dictation", " / Escape or focus change stops.")
    async def listen():
        while active():
            pythoncom.PumpWaitingMessages()
            await asyncio.sleep(.01)
        agent.request(None)

    jobs = [listen, agent.execute, agent.locate]
    jobs.extend([sequential] if args.sequential else [agent.watch, agent.infer])
    tasks = [asyncio.create_task(job()) for job in jobs]
    if args.vosk:
        from src.local_speech import listen_vosk
        tasks.append(asyncio.create_task(listen_vosk(args, heard, sound_start)))
    try:
        done,_ = await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if engine is not None:
            engine[0].State = 0
        if samples:
            print(f"Final recognition to dispatch/preview, n={len(samples)}, median={median(samples):.1f} ms")
        print(agent.frames,"frames,",agent.reads,"OCR calls,",agent.dropped,"superseded")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", nargs="*", type=str.casefold)
    parser.add_argument("--mic", type=int, default=0, help="Windows speech input index")
    parser.add_argument("--skip-top", type=int, default=0,
                        help="Exclude the top N visible window pixels from capture and targeting")
    parser.add_argument("--list-mics", action="store_true", help="List inputs without recording")
    parser.add_argument("--debug-speech", action="store_true", help="Log sound and command decisions")
    parser.add_argument("--execute", action="store_true", help="Enable actual mouse clicks")
    parser.add_argument("--sequential", action="store_true", help="Capture and run OCR after each final command")
    parser.add_argument("--vision", metavar="MODEL", help="Use a local Ollama vision model for unresolved click targets")
    parser.add_argument("--prefetch", action="store_true",
                        help="Start local vision on partial icon/button speech (requires --vision)")
    parser.add_argument("--vosk", action="store_true", help="Use offline Indian English click grammar with labels")
    parser.add_argument("--fast-speech", action="store_true", help="Shorter Vosk pause thresholds for short commands")
    args = parser.parse_args()
    if args.fast_speech and not args.vosk:
        parser.error("--fast-speech requires --vosk")
    if args.skip_top < 0:
        parser.error("--skip-top must be non-negative")
    if args.vosk and (not args.labels or args.prefetch):
        parser.error("--vosk requires labels and does not support --prefetch")
    if args.list_mics:
        from src.windows import microphones
        for index, name in enumerate(microphones()):
            print(index, name)
        raise SystemExit
    if args.prefetch and (args.sequential or not args.vision):
        parser.error("--prefetch requires --vision in concurrent mode")
    if not all(s.isascii() and s.isalpha() for s in args.labels):
        parser.error("Use single English words")
    asyncio.run(live(args))
