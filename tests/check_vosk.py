"""Synthetic 16 kHz WAV test. No microphone or desktop access."""
from tempfile import TemporaryDirectory
from pathlib import Path
import json
import wave
from src.windows import Dispatch
from src.local_speech import decision, make_decoder


def run():
    labels = ["music", "photos", "settings"]
    decoder = make_decoder(labels)
    with TemporaryDirectory() as folder:
        for name in labels:
            path = Path(folder)/(name+".wav")
            stream = Dispatch("SAPI.SpFileStream")
            fmt = Dispatch("SAPI.SpAudioFormat")
            fmt.Type = 18
            stream.Format = fmt
            stream.Open(str(path),3)
            try:
                voice = Dispatch("SAPI.SpVoice")
                voice.AudioOutputStream = stream
                voice.Speak("Click " + name)
            finally:
                stream.Close()
            with wave.open(str(path)) as audio:
                assert (audio.getframerate(),audio.getnchannels(),audio.getsampwidth()) == (16000,1,2)
                data = bytes(12800) + audio.readframes(audio.getnframes()) + bytes(32000)
            decoder.Reset()
            for i in range(0,len(data),1600):
                if decoder.AcceptWaveform(data[i:i+1600]):
                    result = json.loads(decoder.Result())
                    break
            else:
                result = json.loads(decoder.FinalResult())
            cmd, msg = decision(result,labels)
            print(name, msg, result.get("text"))
            assert cmd and cmd.value == name, result


if __name__ == "__main__":
    run()
