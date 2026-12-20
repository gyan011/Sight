# Sight

**[Watch the live demo (38 s)](https://raw.githubusercontent.com/gyan011/Sight/main/Sight-demo.mp4)** | [Findings (PDF)](Sight-findings.pdf) | [48 raw vision trials](vision_results.csv)

Scogo AI computer-use challenge submission by [gyan011](https://github.com/gyan011).

Voice control for one foreground Windows window. Python runs screen capture, speech recognition, OCR and action dispatch concurrently. Preview is the default. The standard path uses Windows speech and OCR locally.

## Five live voice commands

I ran Sight on Windows with a laptop microphone, Vosk Indian English, Windows OCR and real mouse input. The video shows each spoken request, the corresponding terminal log and the caret moving to the requested word in Notepad. I trimmed idle time at the ends, raised the audio level and masked the local file path. The five commands play at normal speed in one continuous take.

**All five clicks reached the intended word.** Four were dispatched within one second of Vosk's estimated last word end. The first Music click took 1,013 ms. The [recorded timings](live_demo.csv) end at Windows input dispatch. They do not measure the exact moment the app redrew the caret.

| Video time | Target | Estimated word end to dispatch | Final recognition to dispatch |
| --- | --- | ---: | ---: |
| 00:10 | Music | 1,013.0 ms | 80.0 ms |
| 00:16 | Photos | 839.4 ms | 71.8 ms |
| 00:19 | Settings | 962.2 ms | 75.4 ms |
| 00:23 | Music | 930.4 ms | 101.8 ms |
| 00:27 | Settings | 821.7 ms | 103.4 ms |
| **Median** | | **930.4 ms** | **80.0 ms** |

Sight captured 680 frames, ran OCR 21 times and replaced three pending frames. The median from the first partial transcript was 1,241.9 ms. This recording tests three specified labels. The separate vision benchmark uses Qwen3-VL 2B with generated icon layouts.

### Run the recorded configuration

After installing the core and voice dependencies below, run `python check_vosk.py` once. Put Music, Photos and Settings on separate lines in a disposable Notepad document. Focus it within four seconds of starting Sight. Omit `--execute` for preview. Press Escape to stop.

```powershell
python main.py music photos settings --mic 0 --vosk --fast-speech --skip-top 80 --execute
```

## Earlier live tests

### Shorter speech pauses

In an [earlier live run](notepad_fast.csv), Windows accepted all three clicks. **Two of three were dispatched within one second of the estimated end of the last spoken word.** Photos missed the target by 34.7 ms.

| Target | Estimated word end to dispatch | Final recognition to dispatch | First partial to dispatch |
| --- | ---: | ---: | ---: |
| Music | 939.6 ms | 119.3 ms | 1072.5 ms |
| Photos | 1034.7 ms | 134.7 ms | 1327.8 ms |
| Settings | 855.8 ms | 85.8 ms | 1291.7 ms |
| Median | 939.6 ms | 119.3 ms | 1291.7 ms |

The agent captured 483 frames, made 11 OCR calls and superseded one pending frame. Vosk estimates word boundaries. Timing ends when Windows accepts the input, before we can confirm a visible response. This small sample cannot establish consistent sub-second performance. In a prior run, two of six accepted commands were skipped when the screen changed.

To reproduce after setup, run `python main.py music photos settings --mic 0 --vosk --fast-speech --skip-top 80 --execute` with a disposable Notepad window. Omit `--execute` for preview.

### Earlier run with default speech pauses

I used the laptop microphone, Vosk Indian English and Windows OCR to click three labels in Notepad. In one completed session, Windows accepted four single-click events and I observed the pointer reach the intended labels. The last command was logged as a single click. The [four dispatch records](notepad_results.csv) show the timing breakdown.

| Command | Final recognition to dispatch | First partial to dispatch |
| --- | ---: | ---: |
| Music | 86.0 ms | 1294.0 ms |
| Photos | 94.9 ms | 1490.9 ms |
| Settings | 85.2 ms | 1526.1 ms |
| Music | 85.3 ms | 1528.8 ms |

The app reported a median of **85.7 ms after recognition** across four dispatches. It captured 803 frames, made 49 OCR calls and superseded four pending frames. Earlier sessions had recognition failures and screen-change cancellations. These numbers describe one successful session. They do not establish the time from the end of speech to a visible UI change or a reliable sub-second success rate.

### Reproduce the live test

After installing both requirements files and running `python check_vosk.py`, use a disposable Notepad document with Music, Photos and Settings on separate lines below the toolbar. Run `python main.py music photos settings --vosk --mic 0 --debug-speech --skip-top 80`, switch to Notepad within four seconds, and wait for Vosk. Add `--execute` only when ready for actual clicks. Escape stops the agent.

For short commands, `--fast-speech` tests shorter trailing pauses using a temporary model copy. In `python benchmark_speech.py`, a replay of three generated WAV files finalized 250, 250 and 200 ms earlier respectively, measured in 50 ms chunks of input audio. Faster endpointing may split a natural pause. The four live measurements above used the original settings.

## Run

Tested with 64-bit Python 3.13 on Windows. Install English (United States) speech and OCR language features and use the English desktop recognizer. From PowerShell in this folder, a fresh installation uses

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe test_voice.py
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe benchmark.py
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` to use the shorter `python` commands below. The replay synthesizes "click music" into a temporary WAV, recognizes it, runs OCR on a generated six-tile board and verifies the simulated hit. It uses neither the microphone nor the desktop.

## Optional offline replay

On Windows with English OCR, a SAPI voice and the environment above, run the following in the activated virtual environment. The first Vosk run downloads a speech model. Video export uses the FFmpeg binary packaged with imageio-ffmpeg.

```powershell
python -m pip install -r requirements-voice.txt imageio-ffmpeg==0.8.2
python check_vosk.py
python record_demo.py
```

The script exports a separate synthesized demo to `Sight-offline.mp4`. Its closing comparison summarizes the submitted CSV. The optional Ollama model is only needed to rerun the vision experiments.

## Live demo

Open a harmless window such as Notepad on the primary monitor. Use enlarged text with Music, Photos and Notes on separate lines. Grant desktop apps microphone access. Run

```powershell
python main.py
```

Within four seconds focus that window. Keep its position fixed and say "click music". The terminal logs the preview after recognition. Escape or changing focus ends the session. Use the virtual environment's python path if installed there. To enable real clicks explicitly, run

```powershell
python main.py --execute
```

### Supported English commands

| Say | Behavior |
| --- | --- |
| Click music / please click on the search bar | Resolve one unique OCR match, up to five adjacent words on one line |
| Double click photos | Dispatch two left clicks |
| Scroll down / scroll up | Three wheel detents at the current pointer inside the window |
| Type hello world | Send up to 120 printable characters to the focused control |
| Press tab / press space / press backspace | Send one key |
| Cancel | Invalidate pending work |

With no labels the recognizer uses open dictation with a restricted command parser. For a smaller grammar use `python main.py music photos notes`. That mode accepts click or double click plus one supplied label, scrolling, the listed keys and cancellation. Free typing requires dictation. Recognition can be inaccurate. Try preview first and use a disposable document. Never leave live input running unattended.

Say "cancel" to invalidate pending work. Audio uses the first SAPI input. Only finalized commands can click. New speech and hypotheses invalidate pending commands. A spoken correction cannot undo a click that already happened. Avoid sensitive windows. OCR can misread text, and a UI can change between the last check and OS input. A moving caret or animation can cause conservative skips. The region is the portion of the initial window rectangle visible on the primary monitor, including overlapping pixels. No frames are saved.

## Optional vision fallback

The tested model is [Qwen3-VL 2B](https://ollama.com/library/qwen3-vl:2b). Install Ollama and run `ollama pull qwen3-vl:2b` once on a new machine. The model lives outside this project. With the virtual environment active, run

```powershell
python benchmark_vision.py
python benchmark_vision.py --shift 1
python main.py --vision qwen3-vl:2b
```

The benchmarks use synthetic images and never dispatch input. For a voice preview, open icons.png, start the last command and focus the image within four seconds. Try "click red heart icon". Leave off --execute during testing. The viewer chrome and zoom can change predictions.

![Generated four-icon test board](icons.png)

An unresolved click sends the captured region to the local Ollama service after a model capability check. Duplicate text stays blocked. Sight parses the first complete coordinate object and checks nearby pixels for supported color words. A color mismatch vetoes the proposed point. This check cannot verify icon identity. Without a supported color word there is no color check. Avoid sensitive screens.

Predictions older than one second cannot trigger a click. Concurrent mode remembers the last valid candidate for one target on the unchanged screen. Repeating that target is a new command with a fresh screen check. Screen changes clear the candidate. Sequential mode disables this cache. Cancellation suppresses the result but an in-flight local model call may still finish in the background.

### Local visual benchmark

Two 448 x 288 layouts, four visible prompts and one absent purple umbrella per layout. A hit means the result landed within the expected button rectangle. Timings cover the local vision call, including image preparation. The model was already loaded. These are individual samples, not live voice measurements.

| Target | Original layout | Shifted layout |
| --- | ---: | ---: |
| Red heart | 2.169 s | 41.815 s |
| Blue search | 1.098 s | 1.513 s |
| Green play | Rejected, 1.079 s | 1.518 s |
| Yellow folder | 1.091 s | 1.362 s |
| Absent umbrella | Rejected | Rejected |

Seven of eight visible targets were located. None met the one-second deadline. Before adding color validation the model proposed coordinates for an absent umbrella. The two rejections above include the pixel check. Similar images can benefit from Ollama prompt caching. Expect much slower results on new screens. Use the OCR path for responsive text clicks.

## Comparing vision latency

```powershell
python compare_vision.py --lead-ms 800
python main.py --vision qwen3-vl:2b --prefetch
```

The first command runs the benchmark and replaces [vision_results.csv](vision_results.csv). The second starts live preview. For a fair live comparison, use the same scene and voice commands with `--sequential`, no extra flag, and `--prefetch` in separate sessions.

With prefetch enabled, a partial click phrase ending in "icon" or "button" can start local inference when the current OCR result has no matching text. Only the final command can authorize a click. An identical final target on the same frame can reuse work in progress. Changes to the screen or instruction invalidate pending results. Wrong hypotheses can consume model time and delay the final target. The terminal prints the observed gap for matching partial and final phrases.

### Same-model experiment

One run of Qwen3-VL 2B on two generated layouts, four targets per layout and three modes. Each first request was followed by a repeat. The first model call on each layout took 1.768 s and 2.071 s respectively and is excluded from the 48 warm trials. Order rotates by target and layout. The model server can reuse image context across calls. Concurrent modes start with OCR ready. Sequential mode captures pixels and runs OCR after each final request. All modes use the same simulated click checks.

| Mode | First median ms | Correct under 1 s | Repeat median ms | Correct under 1 s |
| --- | ---: | ---: | ---: | ---: |
| Sequential | 842.69 | 5/8 | 862.02 | 8/8 |
| Concurrent | 951.79 | 5/8 | 1.50 | 8/8 |
| Concurrent with early target | 99.16 | 7/8 | 2.30 | 8/8 |

Medians include rejected and expired requests and measure time from final command to decision. A success requires a correct simulated click within one second. Six requests expired and one green play target was missed. No incorrect click was dispatched. Repeats can still need a model call if the first prediction was rejected.

The early-target experiment supplies the correct partial command about 800 ms before the final one. Median time from that partial to first decision was 907.69 ms. This is an optimistic scenario. Natural speech may give a shorter lead or a wrong hypothesis. Ordinary concurrency showed no first-request advantage here. The largest measured benefit came from reusing valid results on unchanged screens. These trials exclude live microphone, desktop acquisition and physical clicks.

## Live comparison

Compare `python main.py` and `python main.py --sequential` with the same window and spoken commands. Use identical input mode for both. Sequential mode takes a new screenshot and runs OCR after recognition. Concurrent mode keeps the latest OCR available. Each successful preview or input dispatch reports final recognition latency and, when available, elapsed time since the SAPI sound-start callback. The latter includes speaking time. Neither measures physical microphone onset or application response. Check skipped and failed commands alongside the successful sample median.

## Design

- A capture worker targets 30 Hz. Actual rate depends on screen size and capture cost. A single latest frame replaces superseded work.
- SAPI callbacks update the asyncio loop while recognition and screen analysis run independently.
- One OCR request runs at a time with 100 ms cooldown after each read. Unchanged pixels reuse the existing word map. A late result for an older version is discarded.
- The executor checks intent revision, screen version, a fresh pixel comparison and a one-second expiry. It verifies foreground window, bounds and the window under the target before sending input. Expired work is skipped, so expiry alone is no evidence of meeting the latency target.

## Measurements

One local run, 30 trials per condition, identical warmed Windows OCR engine, rotating order, six generated 960 x 540 layouts. All 90 hit tests selected the expected tile. Times in milliseconds from available intent to simulated hit including a fresh pixel check. P95 uses nearest rank.

| Condition | Median | P95 | Max |
| --- | ---: | ---: | ---: |
| Sequential capture, OCR, verify, hit | 21.12 | 25.10 | 25.38 |
| Concurrent, stable screen | 1.88 | 2.24 | 2.45 |
| Concurrent, new layout at intent | 20.72 | 25.96 | 30.53 |

The stable median fell by 91%. Precomputing OCR moves work before the command. A new layout eliminates that advantage. The stable case waits for the cache before timing. Trials have 130 ms spacing and do not measure sustained overload. Capture here converts an in-memory image into pixels. Live desktop acquisition, microphone endpointing, speech decoding and OS click delivery are excluded. Reliable sub-second response across applications remains unverified. The replay also uses accelerated file input.

The overload test blocks inference, replaces 31 pending frames and checks that only the first and last reach OCR. Other tests exercise ambiguous labels, changed pixels, cancellation and superseding instructions.

## Troubleshooting speech

Run `python main.py --list-mics` to see the current input indices. Try `python main.py music photos settings --mic 0 --debug-speech` in preview, replacing 0 with the desired index. Keep Notepad focused, say "click music", pause two seconds and press Escape. Check for sound detection, command acceptance or rejection, and the preview result. Device order can change when USB devices reconnect.

If recognition succeeds but the action is skipped, check the reason in the terminal. A narrow caret-like change away from an OCR target permits one new OCR read and another capture. The label must still be unique at the same coordinates and the second capture must match. The original one-second deadline remains in effect. This exception applies only to OCR clicks.

### Optional Indian English click recognition

Install with `python -m pip install -r requirements-voice.txt` and run `python check_vosk.py` once to fetch the 36 MB Vosk Indian English model and test three synthesized commands. Subsequent recognition runs locally. Use `python main.py music photos settings --mic 0 --vosk --debug-speech`. Focus Notepad during the countdown, wait for "Vosk ready" and leave a pause before speaking. The app maps the Windows speech index to the audio driver by name. Only click, double click and cancel are supported here. Debug mode prints partial results. Test in preview before enabling input.

If Notepad repeats the first line in its title, try `python main.py music photos settings --mic 0 --vosk --debug-speech --skip-top 80`. This excludes the top 80 visible pixels. Keep the text below that strip. The OCR log shows exact match counts and coordinates relative to the cropped region. A count of zero means missing, and multiple matches block the click. Choose a crop that leaves one document match. Desktop input includes the crop offset automatically.

While waiting for OCR, Sight permits one isolated change up to six pixels wide and 8 to 120 pixels tall. The latest frame must contain a unique OCR target away from the change. A second change cancels the request. The original one-second deadline and final screen check still apply. Concurrent capture also reuses OCR when an earlier frame recurs byte for byte, as with a blinking caret. A cancellation may include the changed rectangle relative to the captured region.

Vosk timing includes an estimate from the last recognized word to dispatch. It uses Vosk word alignment and the audio stream clock. This includes endpoint detection, decoding and dispatch, and excludes the visible application response. The estimate is omitted after an audio overflow or if the alignment is outside the expected range. First partial timing can span corrections within one utterance.
