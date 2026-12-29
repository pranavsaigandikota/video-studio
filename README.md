# FilmasticAI

*Previously Video Studio.* [What changes if you have it already](https://github.com/pranavsaigandikota/FilmasticAI#coming-from-video-studio)

**Type a story idea, get a short film with voices, lip sync and sound. Everything runs on your own PC.** FilmasticAI writes the script, casts the people, records the voices, films every shot, checks its own work, redoes bad takes and joins the result.

[![Tests](https://github.com/pranavsaigandikota/FilmasticAI/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/pranavsaigandikota/FilmasticAI/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/pranavsaigandikota/FilmasticAI)](https://github.com/pranavsaigandikota/FilmasticAI/releases/latest)
[![MIT licence](https://img.shields.io/github/license/pranavsaigandikota/FilmasticAI)](https://github.com/pranavsaigandikota/FilmasticAI/blob/main/LICENSE)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4)
![Runs locally](https://img.shields.io/badge/runs-on%20your%20PC-2ea44f)

**[Download for Windows](https://github.com/pranavsaigandikota/FilmasticAI/releases/latest/download/FilmasticAI-Setup.exe)** · [Set it up](https://github.com/pranavsaigandikota/FilmasticAI#set-it-up) · [Your first film](https://github.com/pranavsaigandikota/FilmasticAI#your-first-film) · [How well the checks work](https://github.com/pranavsaigandikota/FilmasticAI#how-well-the-checks-work) · [Troubleshooting](https://github.com/pranavsaigandikota/FilmasticAI#troubleshooting)

[![A short film in a repair shop: a woman says that her toaster pops the bread at 3 AM, and the repairman answers that it is a toaster, not a ghost](https://raw.githubusercontent.com/pranavsaigandikota/FilmasticAI/main/docs/the-toaster.gif)](https://github.com/pranavsaigandikota/FilmasticAI/raw/main/docs/the-toaster.mp4)

*"The Toaster", made with AI from five short sentences. [Download it with sound](https://github.com/pranavsaigandikota/FilmasticAI/raw/main/docs/the-toaster.mp4) (2 MB). One of its four shots was filmed again after a bug was fixed ([the whole story](https://github.com/pranavsaigandikota/FilmasticAI#where-it-stands)).*

**It throws away its own bad takes.** Here a stranger and a light stand walked into a close-up of one woman. The app noticed:

![Left, rejected by the app: two people instead of one. Right, the take that was kept: the woman alone](https://raw.githubusercontent.com/pranavsaigandikota/FilmasticAI/main/docs/rejected-and-kept.jpg)

## Set it up

You need Windows 10 or 11, internet for the setup, and about 150 GB of free space (220 GB with every option). You also need a free Hugging Face account for one of the models, LTX-2.5.

1. **[Download FilmasticAI-Setup.exe](https://github.com/pranavsaigandikota/FilmasticAI/releases/latest/download/FilmasticAI-Setup.exe)** and run it. Choose a folder on a disk with enough space, best a fast SSD. The program is not signed, so Windows may warn about an unknown publisher: choose **More info → Run anyway** if you trust this project. Or [download the ZIP](https://github.com/pranavsaigandikota/FilmasticAI/archive/refs/heads/main.zip), unpack it, and double-click **Set up FilmasticAI.bat**.
2. Leave the last box ticked. A setup window finds your graphics card, asks a few questions, and gets everything else: ComfyUI, ffmpeg, the voices, the checks, the script writer and the models.
3. When it is done, open **FilmasticAI** from the Start menu, or double-click **Start FilmasticAI.bat** in the folder. Your browser opens the app.

**Or with Python 3.10 or newer:**
<!-- After the first upload to PyPI, delete the next line. -->
*This way works as soon as version 0.2.1 is on PyPI.*

```powershell
pip install filmasticai
filmasticai setup
filmasticai start
```

`uv tool install filmasticai` and `pipx install filmasticai` work too. The setup asks for a folder, says how much it downloads, and waits for your yes. If you have FilmasticAI already, it uses that folder. There are also `filmasticai stop` and `filmasticai check`. To update, run `pip install -U filmasticai` and then `filmasticai setup --files-only`: your models, films, characters and settings stay.

The download is about 130 GB, so it can take hours. You can close the window at any time: the next run carries on where it stopped. Every model file is compared with its known checksum.

**What it asks**

| Question | What to answer |
|---|---|
| Are you outside those places, and do you want H3 too? (43 GB) | MiniMax H3 films the most natural shots, but its [licence](https://github.com/pranavsaigandikota/FilmasticAI#licences) leaves out the US, the EU, the UK and South Korea. Say no if you are there. |
| Do you want to swap people in your own videos? (27 GB) | Only for the second tool. You can run the setup again later. |
| Your Hugging Face token | LTX-2.5 can only be downloaded after you accept its licence. The setup shows the address of that page and says where to make a read token. The token is used once and not saved. |

**Which graphics card?** The setup turns none away, but be ready for differences:

| Card | What to expect |
|---|---|
| NVIDIA with 16 GB | This is what it was built and measured on, together with 64 GB of memory. Best quality takes 4 to 12 minutes a shot, a draft about 2. |
| NVIDIA with 8 to 12 GB | Not tried on a real card. With half of the 16 GB card blocked, a draft shot took 1 min 45 s and a best-quality shot 10 min 30 s. The app starts on Draft, and the setup picks a smaller script writer. |
| NVIDIA with 6 GB or less | With only 4.7 GB of the card free, filming stopped with an error. [WanGP](https://github.com/deepbeepmeep/WanGP) supports small cards. |
| AMD or Intel Arc | Not tested. The setup gets ComfyUI's version for your card, but the voices need NVIDIA. |

[Which settings for which card](https://github.com/pranavsaigandikota/FilmasticAI#which-settings-for-which-card) has the measurements.

Every change to the setup is tried on a fresh Windows machine at GitHub: it installs FilmasticAI, downloads the programs, starts ComfyUI, lets the speech check listen to a recording, runs the tests, opens the app, and uninstalls it again. A second machine installs the last Video Studio release and updates it. Neither has a graphics card, so they skip the 130 GB of models and film nothing. All 44 download addresses are checked each time. If the setup stops on your PC, it says why. Please [open an issue](https://github.com/pranavsaigandikota/FilmasticAI/issues/new).

### Coming from Video Studio

FilmasticAI is the same app under a new name. Run the new setup program over the old one. It finds your folder by itself, and your models, films, characters and scripts stay where they are.

- The old shortcuts and the three old `.bat` files are replaced by new ones. If you pinned the old one to the taskbar, pin the new one.
- If you unpacked the ZIP, copy the new files over the old ones and delete `Set up Video Studio.bat`, `Start Video Studio.bat` and `Stop Video Studio.bat`.
- The folder keeps its name. Renaming it breaks the small Python environments inside.
- `VIDEO_STUDIO_FILM_WITH` still works. The new name is `FILMASTIC_FILM_WITH`.

## Your first film

1. Start the app and wait until the top of the page says **Ready**.
2. Open **Make a scene**. Under **Start with an idea**, paste this:

   > Two coworkers in a hardware shop argue about who keeps moving the ladder. Their quiet boss is standing right behind them. Dry humour.

3. Pick the shortest length, set **Quality** to **Draft**, and press **Write it and make the video**.
4. Come back later. A draft of a 20-second film takes about half an hour on a 16 GB card, the best quality an hour or more.
5. The film is under **Your videos** and in the `Finished videos` folder. If you don't like a shot, press **Redo shot** under it. The others stay.

[HOW TO USE.md](https://github.com/pranavsaigandikota/FilmasticAI/blob/main/HOW%20TO%20USE.md) explains your own characters, photos and voices, writing every shot yourself, camera angles, and swapping a person.

## What goes in, what comes out

**In:** anything from one sentence to a full screenplay. You can add people with a description, a photo and about 10 seconds of their voice. Lines in "quotes" are kept word for word, up to 14 words each. Everything you leave out is decided for you, or you can edit every shot before filming.

**Out:** a full HD video (720p for a draft), plus every clip and the script, in one folder per film.

Every shot starts from a still picture. These four are for another film, "The Train":

![Four opening pictures from one short film: two people at a café table, from different camera angles](https://raw.githubusercontent.com/pranavsaigandikota/FilmasticAI/main/docs/opening-pictures.jpg)

Only use photos and voices of yourself or people who agreed. The app asks you to confirm that.

## How it works

```mermaid
flowchart TD
    A[Idea, people, photos, voices] --> B[Script and camera angles<br/>Qwen 3.8 27B]
    B --> C[Portraits, rooms and one opening picture per shot<br/>FLUX.2 klein 4B]
    C --> D{Picture checks}
    D -- fails --> C
    D -- passes --> E[Voice lines<br/>DramaBox]
    E --> F{Right words?}
    F -- no --> E
    F -- yes --> G[Filming, lips follow the recording<br/>MiniMax H3 or LTX-2.5]
    G --> H{Shot checks}
    H -- up to two new takes --> G
    H -- best take --> I[Join, room sound, laughs, full HD finish<br/>ffmpeg]
```

Only one model uses the graphics card at a time. The video models are larger than 16 GB even when compressed, so ComfyUI keeps part of them in normal memory.

### The checks

| Check | How |
|---|---|
| Extra people, the same person twice, looking into the camera | Qwen3-VL looks at the picture |
| Someone has the wrong hair, skin tone or sleeves | Qwen3-VL describes them without being told who they should be, and the app compares |
| A third hand | SAM 3.1 finds every hand and gives it to the person it touches |
| Wrong or extra words | faster-whisper writes down what it hears, compared with the script |
| Lips that don't move with the voice | The mouth is compared in loud and silent moments |
| Sudden jumps inside a shot | Frame-to-frame differences |
| Someone talks in a silent shot | faster-whisper, plus how far the words stand out from the room sound |
| The graphics card gets hot | Pauses at 82°C, carries on at 62°C |

## What went wrong, and what fixed it

Most of the work was finding out why results looked fake. These are the problems that mattered most.

| Problem | Cause | Fix |
|---|---|---|
| Faces melted | A handheld camera made the model redraw them | Still camera, one simple action per shot |
| It felt like AI at a glance | Everyone faced the camera and posed | Television angles: wide, over the shoulder, close-up, with people looking at each other |
| The wrong person's mouth moved | The video model doesn't know names | People are described by how they look |
| A voice changed from shot to shot | Each shot invented its own voice | Every line is recorded first in one voice per person, and the lips follow the recording |
| Shots didn't match | Each opening picture was drawn separately | Later shots continue from the scene's first picture |
| Blurry backgrounds | The instructions asked for a soft background | The whole room is asked for in focus |
| A third hand | Pens, coins and fiddling | Plain poses, and the hand counter |
| Pictures on papers and photos changed | Turning or handing them over while filming | Objects stay still on the table |
| A shot cut to another view by itself | Long shots, and words that didn't match the opening picture | Shorter shots, long pauses trimmed, and a check for jumps |
| The voice read its directions aloud ("This is flatly. It smells like a fire.") | Directions that began with "says" | They begin with "speaks", and stray words are cut off |
| A story's photograph never appeared | The script forgot it, or the camera was too close | The script lists the objects that matter and keeps them in view |
| A stranger and a light stand walked into a close-up (LTX-2.5) | It films what it reads: "on a tripod", "eye contact", "at someone out of view" | Those words are left out. On the two seeds that had failed, the stranger was gone |
| The app kept a take with a stranger in it | Every mistake counted the same | An extra person now counts more than stiff lips |
| A character mumbled in a silent shot | The video model makes its own sound when there is no line | A stricter instruction, a check, and a retake that follows silence |
| The graphics driver logged errors | Programs were force-stopped at full load | `Stop FilmasticAI.bat` lets the current step finish first |

### How well the checks work

Each check was tried on real mistakes from earlier films and on mistakes made on purpose, such as a changed word or a hidden cut. "Caught" is how many bad ones it found. "False alarms" is how many good ones it rejected, which costs a retake.

| Mistake | Caught | False alarms |
|---|---|---|
| Sudden cut inside a shot | 28 of 28 | 0 of 39 |
| One wrong word in a line | 53 of 53 | 1 of 15 |
| Lips that stay shut while the voice speaks | 17 of 17 | 0 of 17 |
| Talking in a silent shot | 34 of 35 | 0 of 7 |
| Too many or too few people | 103 of 103 | 2 of 103 |
| Someone looking into the camera | 18 of 18 | 0 of 68 |
| A third hand | 5 of 6 | 0 of 102 |
| The wrong person in a role | **38 of 96** | 9 of 141 |
| The same person twice | **1 of 5** | 0 of 51 |

These numbers are flattering. All of the material came from this one PC, some limits were set using part of it, and small counts say little: 5 of 6 fits a true rate anywhere between 44% and 97%. The last two checks are weak. The wrong person is mostly missed when two people have similar hair, skin tone and sleeves, so look out for both yourself. [All ranges and misses](https://github.com/pranavsaigandikota/FilmasticAI/blob/main/docs/evaluation.json), measured with `studio/evaluate.py`.

### Choosing the video model

The same shots were filmed with both models, using the same recorded line. This was judged from still frames.

| | MiniMax H3 | LTX-2.5 |
|---|---|---|
| Where people look | At each other | They drift towards the camera |
| Skin and walls | Sharper | A bit softer |
| Size | 1344x768 | 1920x1080 |
| Time for a 5-second shot | About 13 minutes (8 with the [step prediction](https://github.com/pranavsaigandikota/FilmasticAI#speed-and-heat) added later) | About 6 minutes |

H3 looked more natural, so the app uses it when it is installed. LTX-2.5 is the fallback, and it also makes the laughs and room sounds.

### Speed and heat

Measured on an RTX 4070 Ti SUPER (16 GB) with 64 GB of memory, filming with MiniMax H3.

ComfyUI can predict some of the 20 steps instead of computing them (its `ForecastCache` node). One 5-second shot, filmed both ways with the same seed at 200 W:

| | Every step computed | Some steps predicted |
|---|---|---|
| Time | 14 min 40 s | **8 min 22 s** |
| Highest temperature | 67°C | 67°C |
| Sudden jumps | none | none |

That is 1.75 times as fast. The two results are nearly the same picture (structural similarity 0.97, where 1.0 is identical), and predicting is now the default. Two more shots took 8 and 12 minutes instead of about 14 and 21 in an earlier film, but those weren't timed side by side. To film every step, add `"every_step": true` to a script file in `studio/scripts` and choose it under **Start from**.

`Run cooler.bat` limits the card to 200 W. Filming then stays at 64–67°C instead of 73–74°C, and takes about 15% longer.

### Which settings for which card

Measured on 28 December 2026 on the same PC (RTX 4070 Ti SUPER with 16 GB, i9-14900KF, 64 GB of memory, 200 W), filming with LTX-2.5.

| | Best | Draft |
|---|---|---|
| Size | 1920x1080 | 1280x720 |
| How it films | The full model | The distilled model at half size, then doubled and refined |
| Retakes | Up to two a shot | None. What is wrong is listed under the shot |
| The same five sentences, from idea to file | 58 minutes for 17 seconds | 27 minutes for 18 seconds |

A draft's faces are rougher and its mouths open wider. Use it to see whether the story, the people and the camera angles work, then film it again in Best.

A draft is not ten times as fast, because filming is only part of the work. Of those 27 minutes, the four shots took 7, the script 3 (it varies from 1 to 5), the voices and room sounds 4, and the opening pictures with their checks 11. One of those pictures waited six and a half minutes for its model to load, and the cause hasn't been found. In two draft films, the app listed mistakes under 3 of the 8 shots.

**With less memory on the card.** No smaller card was at hand, so part of the 16 GB card was filled by another program and one 4-second shot was filmed alone:

| Free on the card | Draft shot | Best shot |
|---|---|---|
| 12.6 GB (nothing blocked) | 53 s to 2 min 26 s. The first shot after a start is the slowest | 6 min 57 s |
| 8.6 GB | 1 min 45 s | 10 min 30 s |
| 4.7 GB | Stopped with an error while loading the text model | Not tried |

This says how ComfyUI copes when the card is short of room on a PC with 64 GB of memory. A real 8 GB card in a PC with 16 or 32 GB may be slower or run out, so please [report what you see](https://github.com/pranavsaigandikota/FilmasticAI/issues/2).

**What to pick**

| Your card | Start with |
|---|---|
| 16 GB or more | Draft to try a story, Best for the film you keep |
| 8 to 12 GB | Draft. The app selects it for you |
| Less than 8 GB | Not expected to work yet |

**Recommended PC:** an NVIDIA card with 16 GB, 64 GB of memory, a fast SSD with 150 GB free, and Windows 11. The processor matters little.

## Where it stands

Five short films of 15 to 30 seconds are finished.

- **The newest one, "The Toaster",** was made from five short sentences with nobody helping. The 17-second film took 58 minutes at 200 W with LTX-2.5, including four retakes the app ordered itself. Three of the four shots passed every check. In the close-up a stranger walked into every take, and the app said so under the shot. The cause was then fixed, and that one shot was filmed again.
- **The four before it** needed help: the first was scripted by hand, two had opening pictures or a camera angle changed by hand, and two needed stray words cut out.

What still went wrong in "The Toaster": a calendar appears on the wall between two shots, the toaster moves from the floor to the table, and the script ignored the wish that the woman gets the last word.

**Works best:** two people talking in one room, all sitting or all standing.

**Not tested properly yet:** outdoor scenes, walking, scenes without any dialogue, crowds and fights. Person swap has only been tried on a 4-second clip.

**Known weak points**
- Rooms can change slightly between shots: a cabinet gets taller, a clock appears.
- Close-up backgrounds are softer than the rest.
- The same person appearing twice, and two similar people trading places, are usually missed.
- A single floating hand can slip past the hand check.
- No check can tell whether a voice or a movement *feels* natural. Watch the film, and press **Redo shot** where it doesn't.

## The code

| File | What it does |
|---|---|
| `studio/server.py`, `index.html` | The app: page, job queue, heat guard |
| `studio/writer.py`, `brain.py` | Turns an idea into a script and camera plan, and enforces the rules learned above |
| `studio/scene.py` | Portraits, opening pictures, filming, retakes, joining |
| `studio/actors.py` | Speaks the lines with DramaBox |
| `studio/checks.py`, `ears.py`, `eyes.py` | The checks |
| `studio/engine.py` | The connection to ComfyUI, and what every part shares |
| `studio/swap.py` | Person swap |
| `studio/bench.py`, `evaluate.py` | Measure filming speed, and how well the checks work |
| `studio/setup.py`, `files.json` | The setup, and every download with its version and checksum |
| `studio/check_setup.py` | Says what is still missing on a computer |
| `studio/stop_safely.py` | Closes everything without cutting off the graphics card mid-step |
| `filmasticai/` | The `filmasticai` command: copies the app into a folder, then sets it up, starts, stops and checks it |
| `studio/scripts/` | Example scripts. The `make_*.py` files write them |
| `tests/` | Automated tests. They need ffmpeg, but no graphics card or models |

### Tests

```powershell
app\ComfyUI_windows_portable\python_embeded\python.exe tests\run.py
```

126 tests run in under a minute. A small stand-in for ComfyUI speaks the same web API and can be told to misbehave: answer late, forget a render, or report an error. One test makes a whole film with real ffmpeg, plants a bad take in it, and expects the app to notice, film it again and keep the good one.

### When something goes wrong

A film takes an hour, so one small failure must not cost it. Each of these has a test.

| What happens | What the app does |
|---|---|
| ComfyUI answers late or breaks off an answer | Keeps asking for three minutes. The render goes on meanwhile |
| ComfyUI restarts in the middle of a shot | Notices that its render is gone and says so, instead of waiting forever |
| The app or the PC stops | Every finished picture, line and shot is on disk. **Continue** films only what is missing |
| One job crashes, or its state can't be saved | The next job in the queue still runs, and so does the heat guard |
| Windows locks a file while it is being replaced | Tries again. Files are written completely or not at all |
| The disk is almost full | Says so before the work starts |
| A check can't run | The film goes on, the shot is marked as not fully checked, and the reason is in `logs/studio.log` |
| The card is still hot when a film ends | The next film in the queue waits too |
| Another website tries to reach the app through the browser | Refused, and so are file paths inside scripts |

## Setting it up by hand

`Set up FilmasticAI.bat` does all of this. These are the parts, for anyone who wants to place them or use an existing copy.

<details>
<summary><b>The steps</b></summary>

1. Clone this repository.
2. Unpack [ComfyUI portable](https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.50.0) (0.50.0) into `app`, so that `app\ComfyUI_windows_portable\python_embeded` exists. No add-on nodes are needed.
3. Point ComfyUI at the `models` folder next to this readme. Save this as `extra_model_paths.yaml` in `app\ComfyUI_windows_portable\ComfyUI`, with your own path in the second line:

   ```yaml
   filmasticai:
       base_path: C:/path/to/FilmasticAI/models/
       is_default: true
       checkpoints: checkpoints/
       clip_vision: clip_vision/
       diffusion_models: diffusion_models/
       latent_upscale_models: latent_upscale_models/
       loras: loras/
       text_encoders: text_encoders/
       vae: vae/
   ```

4. Put `ffmpeg` and `ffprobe` on your PATH.
5. Download the models below into `models`, in the folder named in the table.
6. Install [Ollama](https://ollama.com), then get the script writer and the picture checker:

   ```powershell
   ollama pull qwen3.8:27b
   ollama pull qwen3-vl:8b-instruct
   ```

7. Install [DramaBox](https://github.com/resemble-ai/DramaBox) in `Tools\dramabox` in your user folder, or set the `DRAMABOX` environment variable to another place. The code goes in `db`, its Python environment in `env`, the [weights](https://huggingface.co/ResembleAI/Dramabox) in `w`, and [Gemma 3 12B](https://huggingface.co/unsloth/gemma-3-12b-it-bnb-4bit) in `w\gemma`.
8. Make the two small Python environments for the checks:

   ```powershell
   uv venv tools/ears --python 3.12
   uv pip install --python tools/ears/Scripts/python.exe faster-whisper librosa
   tools/ears/Scripts/python.exe -c "from faster_whisper import WhisperModel; WhisperModel('small.en')"
   uv venv tools/eyes --python 3.11
   uv pip install --python tools/eyes/Scripts/python.exe dlib-bin face-recognition-models opencv-python-headless numpy "setuptools<80"
   ```

   Save [YuNet](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx) as `tools\eyes\yunet.onnx`.
9. Double-click **Check setup.bat**. It lists what is there and what is missing, and changes nothing.
10. Double-click **Start FilmasticAI.bat**. The app opens at http://127.0.0.1:8191 and lists anything that is missing. It can only be reached from the same computer.

</details>

<details>
<summary><b>The models, and which folder they go in</b></summary>

| Used for | Files | Folder | Source |
|---|---|---|---|
| Pictures | `flux-2-klein-4b`<br>`qwen_3_4b_fp4_flux2`<br>`flux2-vae` | `diffusion_models`<br>`text_encoders`<br>`vae` | [Comfy-Org/Flux-2-Klein-4B](https://huggingface.co/Comfy-Org/Flux-2-Klein-4B) |
| Filming, preferred | `minimax_h3_fl2va_pruned_int8_convrot`<br>`qwen3vl_32b_minimax_h3_nvfp4_awq`<br>`minimax_h3_video_vae_fp16`, `minimax_h3_audio_vae_fp32` | `diffusion_models`<br>`text_encoders`<br>`vae` | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3) |
| Filming, fallback, and background sounds | `ltx-2.5-22b-distilled-transformer-comfy-int8-convrot`<br>`gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot`<br>`ltx-2.5-video-vae-bf16`, `ltx-2.5-audio-vae-bf16`<br>`ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0` | `diffusion_models`<br>`text_encoders`<br>`vae`<br>`latent_upscale_models` | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5) |
| Same, full version | `ltx-2.5-22b-dev-transformer-int8-convrot` | `diffusion_models` | [DmitryDB/LTX-2.5-ComfyUI-Quants](https://huggingface.co/DmitryDB/LTX-2.5-ComfyUI-Quants) |
| Hand check and person swap | `sam3.1_multiplex_fp16` | `checkpoints` | [Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1) |
| Person swap | `wan2.1_14B_SCAIL_2_int8_convrot`<br>`wan2.1_SCAIL_2_DPO_lora_bf16` | `diffusion_models`<br>`loras` | [Comfy-Org/SCAIL-2](https://huggingface.co/Comfy-Org/SCAIL-2) |
| Person swap | `umt5_xxl_fp8_e4m3fn_scaled`<br>`clip_vision_h`<br>`wan_2.1_vae` | `text_encoders`<br>`clip_vision`<br>`vae` | [Comfy-Org/Wan-2.1](https://huggingface.co/Comfy-Org/Wan-2.1) |
| Person swap, fast mode | `lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16` | `loras` | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy) |

All files end in `.safetensors`. [studio/files.json](https://github.com/pranavsaigandikota/FilmasticAI/blob/main/studio/files.json) has the exact versions, sizes and checksums.

</details>

## Troubleshooting

Click a problem to see the fix.

<details>
<summary><b>The setup stopped</b></summary>

It says why. Fix that, for example a lost connection or a full disk, and double-click **Set up FilmasticAI.bat** again. It carries on where it stopped. If it says a page must be accepted first, open that page, sign in to Hugging Face, accept the licence there and run the setup again.

</details>

<details>
<summary><b>Windows warns about the .bat file</b></summary>

Windows warns about most files from the internet that aren't signed. The files are plain text, so you can right-click one and choose **Edit** to read it. If you are happy with it, choose **More info**, then **Run anyway**.

</details>

<details>
<summary><b>I don't know what is missing</b></summary>

Double-click **Check setup.bat**. It lists every part, and what is missing. It changes nothing. **Set up FilmasticAI.bat** then gets the missing parts.

</details>

<details>
<summary><b>The page says "The app isn't running"</b></summary>

Double-click **Start FilmasticAI.bat** again. If it doesn't start, the reason is in the minimized "FilmasticAI - App" window and in `logs\studio.log`.

</details>

<details>
<summary><b>"ComfyUI is starting" for more than 2 minutes</b></summary>

Double-click **Stop FilmasticAI.bat**, then start again.

</details>

<details>
<summary><b>"The script writer isn't answering"</b></summary>

Open Ollama from the Start menu, then press **Continue**. `ollama list` should show `qwen3-vl:8b-instruct` and the script writer the setup chose for your card: `qwen3.8:27b` with 16 GB, `gemma4:12b` with 11 to 15 GB, and none below that.

</details>

<details>
<summary><b>"These model files aren't installed yet"</b></summary>

Run **Set up FilmasticAI.bat** again. It gets missing files and finishes half-finished ones.

</details>

<details>
<summary><b>The graphics card runs out of memory</b></summary>

Close games, browsers with video, and other AI programs. Only 16 GB cards have been tested.

</details>

<details>
<summary><b>A render failed, or the PC was restarted</b></summary>

Press **Continue**. Finished pictures, lines and shots are kept.

</details>

<details>
<summary><b>"Paused because the graphics card got hot"</b></summary>

Nothing to do. It carries on by itself below 62°C. **Run cooler.bat** limits the card to 200 W until the next restart.

</details>

<details>
<summary><b>A shot looks wrong</b></summary>

Press **Redo shot** under it. The other shots stay. If it keeps going wrong, simplify the action: one person speaking, still hands, no pens or keys.

</details>

<details>
<summary><b>Filming takes very long</b></summary>

That is normal: each shot takes minutes. [Speed and heat](https://github.com/pranavsaigandikota/FilmasticAI#speed-and-heat) has measured times.

</details>

<details>
<summary><b>Something else</b></summary>

Open an [issue](https://github.com/pranavsaigandikota/FilmasticAI/issues/new) with the output of **Check setup.bat** and the end of `logs\studio.log`. Remove anything private first.

</details>

## Help out

Found a bug or have an idea? [Open an issue](https://github.com/pranavsaigandikota/FilmasticAI/issues/new). [CONTRIBUTING.md](https://github.com/pranavsaigandikota/FilmasticAI/blob/main/CONTRIBUTING.md) says how to change the code. If FilmasticAI is useful to you, please star the repository. It helps other people find it.

## Licences

The code in this repository is under the [MIT licence](https://github.com/pranavsaigandikota/FilmasticAI/blob/main/LICENSE): use and change it freely, and keep the copyright notice.

That does not cover the AI models. No models, films, personal photos or voices are in this repository. Each model has its own licence, so read them before you use or share anything.

- **MiniMax H3** [does not allow](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) use in the US, the EU, the UK or South Korea, or showing what it makes there. That is why no H3 film is on this page. Without the H3 files, the app films with LTX-2.5, whose licence allows showing the result if you say that it was made with AI.
- **LTX-2.5** and **DramaBox** use Lightricks' community licences. DramaBox is no longer maintained by its makers.

If you share a film, say that it was made with AI.

## Similar projects

- [WanGP](https://github.com/deepbeepmeep/WanGP) is much bigger and has far more users. Its Showrunner also goes from an idea to a film, checks its takes and films failed ones again. It supports many more models, cards down to 4 GB, Linux and AMD.
- [LTX Desktop](https://github.com/Lightricks/LTX-Desktop) is the official app for the video model used here. It has no story pipeline.
- [FramePack-Studio](https://github.com/FP-Studio/framepack-studio) runs on 8 GB and has a queue and LoRAs. It has no script, voices or checks.
- [Filmworkbench](https://github.com/Mithoslol/Filmworkbench) and [ComfyUI Orchestrator](https://github.com/qhtvlq/comfyui_orchestrator) also go from an idea to a checked, joined film on your own computer.

If you want the most models, the smallest cards or Linux, use WanGP. What FilmasticAI adds is that its checks are measured: [the table](https://github.com/pranavsaigandikota/FilmasticAI#how-well-the-checks-work) says how often each one is right and how often it raises a false alarm, including the two that are weak. I haven't found those numbers for any of the others.
