**Video Studio is now called FilmasticAI.** The app works as before.

**If you have Video Studio:** close it, then run the new setup program over it. Your folder, models, films, characters and scripts stay. The old shortcuts and `.bat` files are replaced by new ones, so pin the new one if you had the old one on the taskbar.

**To install:** download `FilmasticAI-Setup.exe` below and run it. It is not signed, so Windows may warn about an unknown publisher: choose **More info → Run anyway** if you trust this project. The setup then downloads the programs and the models (about 130 GB) and carries on where it stopped if you close it.

**What changed in 0.2.1:** FilmasticAI is also a Python package now, for people who like the terminal. The app itself is the same. [CHANGELOG.md](https://github.com/pranavsaigandikota/FilmasticAI/blob/main/CHANGELOG.md) lists every version.

**Know before you start**

- Built and measured on an NVIDIA card with 16 GB and 64 GB of memory. Smaller cards and AMD or Intel cards are not tested on real hardware yet.
- MiniMax H3 is optional. Its licence leaves out the US, the EU, the UK and South Korea, so the setup asks before downloading it.
- The check for a wrong person catches 38 of 96, and the check for the same person twice 1 of 5. The readme lists every check with its numbers.
