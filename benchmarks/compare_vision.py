"""Compare identical Ollama calls with/without a simulated early speech hypothesis."""
import argparse
import asyncio
import csv
from pathlib import Path
from statistics import median
from time import perf_counter as now

from src.agent import Agent
from benchmarks.benchmark_vision import draw_board, SIZE, TARGETS, CENTERS
from src.commands import Command
from src.vision import Vision
from src.windows import OCR


async def compare(args):
    model = Vision(args.model, SIZE)
    read = OCR(SIZE)
    rows = []
    image = draw_board()
    outputs = []

    def capture():
        return image.tobytes("raw", "BGRX")

    def locate(frame, label):
        result = model(frame, label)
        outputs.append(result)
        return result

    def make_agent(concurrent):
        done = asyncio.Event()
        hits = []
        agent = Agent(capture, read, hits.append, lambda msg: done.set(),
                      vision=locate, cache_vision=concurrent)
        return agent, done, hits

    agents = {name: make_agent(name != "sequential")
              for name in ("sequential", "concurrent", "prefetch")}
    workers = [asyncio.create_task(job()) for a, _, _ in agents.values()
               for job in (a.locate, a.execute)]
    for shift in (0, 1):
        image = draw_board(shift)
        # Separate the first model call on each layout from matched warm trials.
        start = now()
        await asyncio.to_thread(model, capture(), TARGETS[1])
        print(f"Layout {shift} first vision call {now()-start:.3f}s (excluded)", flush=True)
        for index in range(args.targets):
            target = TARGETS[index]
            cmd = Command("click", target)
            modes = list(agents)
            offset = (index + shift) % 3
            for mode in modes[offset:] + modes[:offset]:
                a, done, hits = agents[mode]
                if mode != "sequential":
                    a.observe(capture())
                    if a.words is None:
                        a.words = await read(a.frame)
                for phase in ("first", "repeat"):
                    done.clear()
                    hits.clear()
                    outputs.clear()
                    begin = now()
                    if mode == "prefetch":
                        a.speculate(cmd)
                        await asyncio.sleep(args.lead_ms / 1000)
                    final = now()
                    if mode == "sequential":
                        a.observe(await asyncio.to_thread(capture))
                        a.words = await read(a.frame)
                    a.request(cmd, final)
                    signal = asyncio.create_task(done.wait())
                    finished, _ = await asyncio.wait([signal, *workers], timeout=180,
                                                     return_when=asyncio.FIRST_COMPLETED)
                    for task in finished:
                        task.result()
                    if not finished:
                        raise TimeoutError("Vision benchmark timed out")
                    end = now()
                    x, y = CENTERS[(index+shift)%4]
                    def correct(p):
                        return p is not None and abs(p[0]-x)<=58 and abs(p[1]-y)<=54
                    point = outputs[-1] if outputs else (hits or [None])[0]
                    row = dict(layout=shift, target=target, mode=mode, phase=phase,
                               lead_ms=round((final-begin)*1000,2), calls=len(outputs),
                               final_ms=round((end-final)*1000,2), total_ms=round((end-begin)*1000,2),
                               located=correct(point), dispatched=bool(hits),
                               on_time=bool(hits) and correct(hits[0]) and end-final < 1)
                    rows.append(row)
                    print(shift, target, mode, phase, row["final_ms"], "ms", row["on_time"], flush=True)
    for job in workers:
        job.cancel()
    await asyncio.gather(*workers, return_exceptions=True)
    output = Path(__file__).parent / "results" / "latest.csv"
    print("Writing", output)
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for phase in ("first","repeat"):
        for mode in agents:
            group = [r for r in rows if r["phase"]==phase and r["mode"]==mode]
            print(phase, mode, "median ms", round(median(r["final_ms"] for r in group),2),
                  "on time", sum(r["on_time"] for r in group), "/", len(group))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3-vl:2b")
    parser.add_argument("--targets", type=int, choices=range(1,5), default=4)
    parser.add_argument("--lead-ms", type=int, default=800)
    asyncio.run(compare(parser.parse_args()))
