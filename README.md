# Sight

[**Watch the live demo (38 s)**](https://raw.githubusercontent.com/gyan011/Sight/main/assets/Sight-demo.mp4) | [**Findings (PDF)**](docs/Sight-findings.pdf) | [**Core code**](src/agent.py) | [**Raw results**](benchmarks/results/)

Sight is a Windows voice-control prototype for the Scogo AI engineering challenge. It reads the screen while you speak, keeps only the latest pending frame and checks the target again before clicking.

## What worked

In the [recorded Notepad run](benchmarks/results/live_demo.csv), all five clicks reached the intended words. Four were dispatched within one second of the estimated end of speech. The median was **930.4 ms** from estimated speech end and **80 ms** from final recognition. These measurements end at input dispatch, before the app redraws.

| Submitted benchmark | Sequential | Concurrent |
| --- | ---: | ---: |
| OCR on an unchanged screen, median | 21.12 ms | 1.88 ms |
| OCR after a layout change, median | 21.12 ms | 20.72 ms |
| Qwen3-VL first request, median | 842.69 ms | 951.79 ms |

A [verification run](docs/guide.md#verification-run) measured 33.56 ms sequentially, 3.30 ms on a stable screen and 34.87 ms after a change.

The biggest gain came from reusing work on a stable screen. In a separate [48-trial vision experiment](benchmarks/results/vision_results.csv), giving the model a simulated 800 ms head start improved first-request success within one second from 5/8 to 7/8. [Methods and limitations](docs/guide.md)

## Try the demo

Use Windows, Python 3.13 x64 and Windows English OCR and speech features. From PowerShell in the repository root, install dependencies and run the speech check. The first check downloads the 36 MB Vosk Indian English model.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m tests.check_vosk
```

Open a disposable Notepad document with Music, Photos and Settings on separate lines. Run the command below and focus Notepad within four seconds. Say "click music" after Vosk is ready.

```powershell
python main.py music photos settings --mic 0 --vosk --fast-speech --skip-top 80
```

Preview is the default. Add `--execute` for real clicks. Press **Esc** to stop. The live demo runs locally without Ollama.

## Review the implementation

- [main.py](main.py) connects capture, speech and Windows input. [src/agent.py](src/agent.py) handles scheduling, cancellation and stale actions.
- [tests/](tests/) covers command parsing, screen changes and dispatch. Run `python -m unittest -v`.
- [benchmarks/](benchmarks/) contains reproducible experiments. Run `python -m benchmarks.benchmark` for OCR or `python -m benchmarks.benchmark_speech` for speech endpointing.
- [Guide](docs/guide.md) covers optional Ollama vision, live timing, commands and troubleshooting.
