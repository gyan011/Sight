"""Compare finalization positions on the same synthetic 16 kHz speech."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from record_demo import audio_for, LABELS
from local_speech import decision, make_decoder


def run():
    decoders = [make_decoder(LABELS, fast) for fast in (False, True)]
    with TemporaryDirectory() as tmp:
        for label in LABELS:
            data = audio_for(label, Path(tmp)/(label+".wav"))
            samples = []
            for decoder in decoders:
                decoder.Reset()
                for i in range(0,len(data),1600):
                    if decoder.AcceptWaveform(data[i:i+1600]):
                        cmd, msg = decision(json.loads(decoder.Result()), LABELS)
                        assert cmd and cmd.value == label, msg
                        samples.append((i+1600)//32)
                        break
                else:
                    raise RuntimeError("No final result")
            print(label, "audio ms to endpoint", *samples, "saved",samples[0]-samples[1])


if __name__ == "__main__":
    run()
