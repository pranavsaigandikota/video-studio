The first release with a setup program.

**0.1.1** fixes the page: a script made with **Only write the script** now keeps its Draft choice, the side of each close-up and its seed when you press **Make the scene**.

**To install:** download `Video-Studio-Setup.exe` below and run it. It is not signed, so Windows may warn about an unknown publisher: choose **More info → Run anyway** if you trust this project. The setup then downloads the programs and the models (about 130 GB) and carries on where it stopped if you close it.

**New since the first upload**

- A **Draft** quality: 720p, about 2 minutes a shot on a 16 GB card instead of 4 to 12, and no retakes. An 18-second draft film took 27 minutes from idea to file; the best quality took 58. Cards with less than 16 GB start on Draft.
- One setup program instead of putting ComfyUI, ffmpeg and the models together by hand.
- Every change is installed, started and uninstalled on a fresh Windows machine before a release is built.

**Know before you start**

- Built and measured on an NVIDIA card with 16 GB and 64 GB of memory. Smaller cards and AMD or Intel cards are not tested on real hardware yet.
- MiniMax H3 is optional. Its licence leaves out the US, the EU, the UK and South Korea, so the setup asks before downloading it.
- The check for a wrong person catches 38 of 96, and the check for the same person twice 1 of 5. The readme lists every check with its numbers.
