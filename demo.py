"""Render the verified offline replay as a slowed-down walkthrough."""
from PIL import Image, ImageDraw, ImageFont
from test_voice import test_speech


def render():
    board, words, point = test_speech()
    title = ImageFont.truetype("segoeuib.ttf", 34)
    caption = ImageFont.truetype("segoeui.ttf", 23)
    frames = []
    for stage, text in enumerate([
        "01   /   Capture the test board",
        f"02   /   OCR located {len(words)} labels",
        '03   /   Windows recognized "click music"',
        f"04   /   Simulated click at {point}",
    ]):
        canvas = Image.new("RGB", (1000, 720), "#112234")
        canvas.paste(board, (20, 105))
        draw = ImageDraw.Draw(canvas)
        draw.text((42, 22), "Sight", "#67e8ca", title)
        draw.text((954, 46), "OFFLINE REPLAY   /   SLOWED FOR DISPLAY", "#c1d5ed", caption, anchor="rm")
        draw.line((40,90,960,90), "#45607a", 2)
        draw.text((42,655), text, "#ffffff", title)
        for _, (x,y) in words:
            x, y = x+20, y+105
            if stage == 1 or (stage >= 2 and (x-20,y-105) == point):
                draw.rounded_rectangle((x-98,y-42,x+98,y+42),12,outline="#00836f",width=4)
        if stage == 3:
            x,y = point[0]+20, point[1]+105
            draw.ellipse((x-12,y-12,x+12,y+12), fill="#ff603e",outline="white",width=3)
        frames.append(canvas)
    frames[0].save("replay.gif", save_all=True, append_images=frames[1:],
                   duration=[1300,1600,1700,2000], loop=0)


if __name__ == "__main__":
    render()
