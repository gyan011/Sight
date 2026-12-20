import sys

sys.coinit_flags = 0
import pythoncom
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
from winrt.windows.storage.streams import Buffer
import win32gui
from win32com.client import Dispatch, DispatchWithEvents
from src.commands import parse

class OCR:
    def __init__(self, size):
        self.size = size
        self.engine = OcrEngine.try_create_from_language(Language("en-US"))
        if not self.engine:
            raise RuntimeError("Install English OCR in Windows language settings")

    async def __call__(self, pixels):
        buf = Buffer(len(pixels))
        buf.length = len(pixels)
        memoryview(buf).cast("B")[:] = pixels
        image = SoftwareBitmap.create_copy_from_buffer(
            buf, BitmapPixelFormat.BGRA8, *self.size, BitmapAlphaMode.IGNORE)
        try:
            result = await self.engine.recognize_async(image)
            words = []
            for line in result.lines:
                row = list(line.words)
                for i, word in enumerate(row):
                    first = word.bounding_rect
                    for j in range(i, min(i+5, len(row))):
                        last = row[j].bounding_rect
                        name = " ".join(w.text.casefold() for w in row[i:j+1])
                        words.append((name, (int((first.x+last.x+last.width)/2),
                                             int(first.y+first.height/2))))
            return words
        finally:
            image.close()


def microphones():
    inputs = Dispatch("SAPI.SpInprocRecognizer").GetAudioInputs()
    return [inputs.Item(i).GetDescription() for i in range(inputs.Count)]


def speech(labels, callback, path=None, on_start=None, on_partial=None, mic=0, debug=False):
    def log(message):
        if debug:
            print("[speech]", message, flush=True)

    class Events:
        def OnSoundStart(self, *args):
            log("Sound detected")
            if on_start:
                on_start()
            callback(None)

        def OnHypothesis(self, stream, position, result):
            if on_partial:
                on_partial(parse(Dispatch(result).PhraseInfo.GetText()))
            else:
                callback(None)

        def OnFalseRecognition(self, *args):
            log("Speech rejected by recognizer")
            callback(None)

        def OnRecognition(self, stream, position, kind, result):
            info = Dispatch(result).PhraseInfo
            text = info.GetText()
            cmd = parse(text)
            if info.Rule.Confidence < 0:
                log("Low confidence, ignored")
                cmd = None
            elif cmd:
                log(f"Accepted {cmd.kind}" + (f" {cmd.value}" if cmd.kind != "type" else ""))
            else:
                log("Cancelled or unsupported phrase")
            callback(cmd)

    recognizer = Dispatch("SAPI.SpInprocRecognizer")
    if path:
        audio = Dispatch("SAPI.SpFileStream")
        audio.Open(str(path))
        recognizer.AudioInputStream = audio
    else:
        inputs = recognizer.GetAudioInputs()
        if not 0 <= mic < inputs.Count:
            raise ValueError("Invalid microphone index. Run python main.py --list-mics")
        device = inputs.Item(mic)
        recognizer.AudioInput = device
        print(f"Microphone {mic} - {device.GetDescription()}", flush=True)
    context = DispatchWithEvents(recognizer.CreateRecoContext(), Events)
    grammar = context.CreateGrammar(1)
    if not labels:
        grammar.DictationLoad()
        grammar.DictationSetState(1)
        return recognizer, context, grammar
    rule = grammar.Rules.Add("commands", 1 | 32, 1)
    fixed = ["cancel", "scroll down", "scroll up", "press tab", "press space", "press backspace"]
    for phrase in fixed + [verb + label for label in labels for verb in ("click ", "double click ")]:
        rule.InitialState.AddWordTransition(None, phrase)
    grammar.Rules.Commit()
    grammar.CmdSetRuleState("commands", 1)
    return recognizer, context, grammar

