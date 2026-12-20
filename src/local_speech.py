"""Optional offline recognizer for a small vocabulary of click commands."""
import asyncio
import json
from time import perf_counter

from src.commands import parse

MODEL = "vosk-model-small-en-in-0.4"
RATE = 16000


def make_decoder(labels, fast=False):
    import vosk
    vosk.SetLogLevel(-1)
    if fast:
        from pathlib import Path
        import shutil
        from tempfile import TemporaryDirectory
        source = next((Path(d)/MODEL for d in vosk.MODEL_DIRS
                       if d and (Path(d)/MODEL/"conf/model.conf").is_file()), None)
        if source is None:
            raise RuntimeError("Run python -m tests.check_vosk to install the speech model first")
        # Kaldi reads the model directory at startup. Leave the original intact.
        with TemporaryDirectory() as tmp:
            local = shutil.copytree(source, Path(tmp)/MODEL)
            config = local/"conf/model.conf"
            settings = config.read_text()
            for rule, old, new in [(2,"0.5","0.3"), (3,"1.0","0.5"), (4,"2.0","1.0")]:
                key = f"--endpoint.rule{rule}.min-trailing-silence="
                settings = settings.replace(key+old, key+new)
            config.write_text(settings)
            model = vosk.Model(str(local))
    else:
        model = vosk.Model(model_name=MODEL)
    phrases = [verb + label for label in labels
               for verb in ("click ", "click on ", "double click ")]
    decoder = vosk.KaldiRecognizer(model, RATE, json.dumps(phrases + ["cancel", "[unk]"]))
    decoder.SetWords(True)
    return decoder


def decision(result, labels):
    text = result.get("text", "")
    if text == "cancel":
        return None, "Cancelled"
    words = result.get("result", [])
    cmd = parse(text)
    if (not cmd or cmd.kind not in ("click", "double click") or
            cmd.value not in labels or "[unk]" in text or
            text not in {f"{cmd.kind} {cmd.value}", f"{cmd.kind} on {cmd.value}"}):
        return None, "No matching command"
    if not words or min(w.get("conf", 0) for w in words) < .75:
        return None, "Low confidence"
    return cmd, "Accepted " + text


def device_index(mic):
    import sounddevice as sd
    from src.windows import microphones
    names = microphones()
    if not 0 <= mic < len(names):
        raise ValueError("Invalid --mic. Run python main.py --list-mics")
    matches = [i for i, d in enumerate(sd.query_devices()) if d["max_input_channels"]
               and sd.query_hostapis(d["hostapi"])["name"] == "MME"
               and names[mic].casefold().startswith(d["name"].strip().casefold())]
    if len(matches) != 1:
        raise ValueError("No unique audio input for " + names[mic])
    print(f"Microphone {mic} - {names[mic]} (Vosk device {matches[0]})")
    return matches[0]


async def listen_vosk(args, heard, sound_start):
    import sounddevice as sd
    decoder = await asyncio.to_thread(make_decoder, args.labels, args.fast_speech)
    index = device_index(args.mic)
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=20)

    def enqueue(data, overflow, chunk_end):
        if queue.full() or overflow:
            while not queue.empty():
                queue.get_nowait()
            heard(None, perf_counter())
            queue.put_nowait(None)
        queue.put_nowait((data, chunk_end))

    def callback(data, frames, timing, status):
        lag = max(0, timing.currentTime - timing.inputBufferAdcTime - frames/RATE)
        loop.call_soon_threadsafe(enqueue, bytes(data), bool(status), perf_counter()-lag)

    with sd.RawInputStream(device=index, samplerate=RATE, blocksize=800,
                           channels=1, dtype="int16", callback=callback):
        print("Vosk ready. Say click followed by a label.", flush=True)
        last = ""
        samples = 0
        timing_valid = True
        while True:
            item = await queue.get()
            if item is None:
                decoder.Reset()
                timing_valid = False
                last = ""
                continue
            data, chunk_end = item
            samples += len(data)//2
            if await asyncio.to_thread(decoder.AcceptWaveform, data):
                result = json.loads(decoder.Result())
                cmd, message = decision(result, args.labels)
                if args.debug_speech and (last or result["text"]):
                    print("[speech]", message, flush=True)
                last = ""
                word_end = None
                if cmd and timing_valid:
                    tail = samples/RATE - result["result"][-1]["end"]
                    if 0 <= tail <= 3:
                        word_end = chunk_end - tail
                heard(cmd, perf_counter(), word_end)
            else:
                partial = json.loads(decoder.PartialResult())["partial"]
                if partial and partial != last:
                    if not last:
                        sound_start(perf_counter())
                    heard(None, perf_counter())
                    last = partial
                    if args.debug_speech:
                        print("[speech] Partial:", partial, flush=True)
