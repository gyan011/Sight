"""Local visual grounding benchmark. No desktop capture or input dispatch."""
import argparse
from time import perf_counter
from PIL import Image, ImageDraw
from src.vision import Vision

SIZE = (448, 288)
CENTERS = [(86, 76), (362, 76), (86, 212), (362, 212)]
TARGETS = ["red heart icon", "blue search icon", "green play button", "yellow folder icon"]


def draw_board(shift=0):
    image = Image.new("RGB", SIZE, "#101a2e")
    pen = ImageDraw.Draw(image)
    for i in range(4):
        x, y = CENTERS[(i + shift) % 4]
        pen.rounded_rectangle((x-58, y-54, x+58, y+54), 18, "#f5f7fa")
        if i == 0:
            for offset in (-15, 15):
                pen.ellipse((x+offset-18, y-26, x+offset+18, y+10), "#e52347")
            pen.polygon([(x-29,y+3),(x,y+31),(x+29,y+3),(x,y-11)], "#e52347")
        elif i == 1:
            pen.ellipse((x-29,y-29,x+11,y+11), outline="#2161d6", width=7)
            pen.line((x+5,y+5,x+28,y+28), "#2161d6", 8)
        elif i == 2:
            pen.polygon([(x-20,y-30),(x+30,y),(x-20,y+30)], "#079451")
        else:
            pen.rounded_rectangle((x-33,y-24,x-3,y), 4, "#e7a000")
            pen.rounded_rectangle((x-33,y-16,x+33,y+24), 4, "#ffc320")
    return image


def run(model, shift=0):
    locate = Vision(model, SIZE)
    correct = fast = 0
    for i, target in enumerate(TARGETS + ["purple umbrella icon"]):
        image = draw_board(shift)
        start = perf_counter()
        try:
            point = locate(image.tobytes("raw", "BGRX"), target)
        except (ValueError, OSError, RuntimeError) as exc:
            print(target, "ERROR", exc, flush=True)
            continue
        elapsed = perf_counter() - start
        if i == len(TARGETS):
            print("Absent target:", point, "PASS" if point is None else "FAIL", flush=True)
            break
        x, y = CENTERS[(i+shift)%4]
        hit = point is not None and abs(point[0]-x) <= 58 and abs(point[1]-y) <= 54
        correct += hit
        fast += hit and elapsed < 1
        print(target, point, "PASS" if hit else "FAIL", f"{elapsed:.3f}s", flush=True)
    print(f"Visible hits {correct}/4, correct within 1s {fast}/4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3-vl:2b")
    parser.add_argument("--shift", type=int, default=0)
    args = parser.parse_args()
    run(args.model, args.shift)
