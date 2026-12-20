"""Check a repeated label in a generated title and document with Windows OCR."""
import asyncio
import unittest
from PIL import Image, ImageDraw, ImageFont
from src.agent import resolve
from src.windows import OCR


class Document(unittest.IsolatedAsyncioTestCase):
    async def test_exclude_title(self):
        image = Image.new("RGB", (700, 400), "white")
        pen = ImageDraw.Draw(image)
        font = ImageFont.truetype("segoeui.ttf", 32)
        for y, text in [(12, "Music - Notepad"), (140, "Music"), (230, "Photos"), (310, "Settings")]:
            pen.text((48, y), text, fill="black", font=font)
        async def read(top):
            region = image.crop((0,top,700,400))
            return await OCR(region.size)(region.tobytes("raw","BGRX"))
        full = await read(0)
        self.assertEqual(sum(name=="music" for name, _ in full),2)
        self.assertIsNone(resolve(full, "music"))
        body = await read(80)
        for name, y in [("music",140), ("photos",230), ("settings",310)]:
            point = resolve(body,name)
            self.assertIsNotNone(point)
            self.assertTrue(y <= point[1]+80 <= y+45)
