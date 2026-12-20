import asyncio
from statistics import median
from time import perf_counter as now
from PIL import Image, ImageDraw, ImageFont
from src.agent import Agent, resolve
from src.windows import OCR

SIZE = (960, 540)
LABELS = "music photos notes search mail launch".split()


def board(shift):
    image = Image.new("RGB", SIZE, "#112234")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("segoeuib.ttf", 38)
    for i in range(6):
        x, y = (i % 3)*320+160, (i//3)*270+135
        draw.rounded_rectangle((x-140,y-110,x+140,y+110), 22, "#eff6ff")
        draw.text((x,y), LABELS[(i+shift)%6].title(), "#102040", font, anchor="mm")
    return image


async def benchmark():
    images = [board(i) for i in range(6)]
    ocr = OCR(SIZE)
    shift = 0
    def capture():
        return images[shift].tobytes("raw", "BGRX")

    hits = []
    def click(point):
        x,y = point
        assert abs(x%320-160)<140 and abs(y%270-135)<110
        hits.append(LABELS[(shift+x//320+3*(y//270))%6])

    done = asyncio.Event()
    def report(message):
        if not message.startswith("None "):
            raise AssertionError(message)
        done.set()

    agent = Agent(capture, ocr, click, report)
    workers = [asyncio.create_task(job()) for job in (agent.infer,agent.execute)]
    print("Warm-up", await ocr(capture()))
    samples = {name: [] for name in ("sequential", "stable", "changed")}
    for trial in range(30):
        label = LABELS[trial%6]
        for mode in list(samples)[trial%3:] + list(samples)[:trial%3]:
            shift = (shift+1)%6
            if mode == "stable":
                agent.observe(capture())
                async with asyncio.timeout(3):
                    while agent.words is None:
                        await asyncio.sleep(.001)
            hits.clear()
            done.clear()
            start = now()
            if mode == "sequential":
                frame = await asyncio.to_thread(capture)
                point = resolve(await ocr(frame),label)
                assert frame == await asyncio.to_thread(capture)
                click(point)
            else:
                if mode == "changed":
                    agent.observe(await asyncio.to_thread(capture))
                agent.request(label)
                await asyncio.wait_for(done.wait(), 3)
            samples[mode].append((now()-start)*1000)
            assert hits == [label], (mode,label,hits)
            await asyncio.sleep(.13)
    for mode, values in samples.items():
        print(f"{mode:12} n={len(values)} median={median(values):.2f} p95={sorted(values)[28]:.2f} max={max(values):.2f} ms")
    for task in workers:
        task.cancel()


if __name__ == "__main__":
    asyncio.run(benchmark())
