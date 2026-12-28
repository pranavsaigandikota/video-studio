# Contributing

Bug reports, ideas and code are welcome. We try to answer within a day or two.

## Report a problem

Open an [issue](https://github.com/pranavsaigandikota/video-studio/issues/new) with the output of **Check setup.bat** and the end of `logs\studio.log`. Remove anything private first. If you ran the setup or made a film on a card other than an NVIDIA with 16 GB, please tell us how it went. That helps even if everything worked.

## Change the code

You need no graphics card and no models for most changes.

```
git clone https://github.com/pranavsaigandikota/video-studio
cd video-studio
pip install aiohttp
python tests/run.py
```

The tests need ffmpeg on the PATH. We run them with Python 3.13. A small stand-in plays the part of ComfyUI.

- Add a test for what you fix or add. `tests/fakes.py` has the stand-ins.
- If you change a check in `studio/checks.py`, compare it before and after with `studio/evaluate.py`. It needs your own labelled films.
- If you change filming, compare speed and look with `studio/bench.py`.
- Never add models, films, photos or voices of real people to the repository.

## Good places to start

- Try the setup on a card with 8 or 12 GB, or on AMD or Intel, and write down what happens.
- Make the "same person twice" check (1 of 5 caught) or the "wrong person" check (38 of 96) better.
- Add an example script to `studio/scripts`.
