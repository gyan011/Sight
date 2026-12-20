"""Optional offline recognizer for a small vocabulary of click commands."""
import asyncio
import json
from time import perf_counter

from commands import parse

MODEL = "vosk-model-small-en-in-0.4"
RATE = 16000


def make_decoder(labels):
    import vosk
    vosk.SetLogLevel(-1)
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
    from windows import microphones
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
    decoder = await asyncio.to_thread(make_decoder, args.labels)
    index = device_index(args.mic)
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=20)

    def enqueue(data, overflow):
        if queue.full() or overflow:
            while not queue.empty():
                queue.get_nowait()
            heard(None, perf_counter())
            queue.put_nowait(None)
        queue.put_nowait(data)

    def callback(data, frames, timing, status):
        loop.call_soon_threadsafe(enqueue, bytes(data), bool(status))

    with sd.RawInputStream(device=index, samplerate=RATE, blocksize=800,
                           channels=1, dtype="int16", callback=callback):
        print("Vosk ready. Say click followed by a label.", flush=True)
        last = ""
        while True:
            data = await queue.get()
            if data is None:
                decoder.Reset()
                last = ""
                continue
            if await asyncio.to_thread(decoder.AcceptWaveform, data):
                result = json.loads(decoder.Result())
                cmd, message = decision(result, args.labels)
                if args.debug_speech and (last or result["text"]):
                    print("[speech]", message, flush=True)
                last = ""
                heard(cmd, perf_counter())
            else:
                partial = json.loads(decoder.PartialResult())["partial"]
                if partial and partial != last:
                    if not last:
                        sound_start(perf_counter())
                    heard(None, perf_counter())
                    last = partial
                    if args.debug_speech:
                        print("[speech] Partial:", partial, flush=True)
