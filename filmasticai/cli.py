"""The filmasticai command: puts the app into a folder, runs the setup there, and starts, stops and checks it.

The app itself lives in that folder, not in this package: it needs its own Pythons, 130 GB of models, and room for the films."""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__

FILES = Path(__file__).resolve().parent / "files"  # the app's own files. pyproject.toml lists them, and only a built package has them
APP_ID = "{B5B4B0E9-7C1D-4C7E-9D0B-56E1F2A7C0D4}_is1"  # how Windows knows an install by the setup program
PYTHON = Path("app", "ComfyUI_windows_portable", "python_embeded", "python.exe")


class Stop(Exception):
    """Something the user has to do or decide first."""


# ---------- which folder ----------

def is_app(folder):
    return (folder / "studio" / "server.py").is_file()


def full(folder):
    return Path(os.path.abspath(os.path.expanduser(folder)))


def same(a, b):
    return os.path.normcase(a) == os.path.normcase(b)


def note():
    """The file that remembers the folder."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "FilmasticAI" / "location.json"


def remembered():
    try:
        return Path(json.loads(note().read_text(encoding="utf-8"))["folder"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def remember(folder):
    file = note()
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_name(file.name + ".part")
    part.write_text(json.dumps({"folder": str(folder)}, ensure_ascii=False), encoding="utf-8")
    part.replace(file)


def installed():
    """Where the setup program put the app, also when it was still called Video Studio."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}") as key:
            return Path(winreg.QueryValueEx(key, "InstallLocation")[0])
    except (ImportError, OSError):
        return None


def find():
    """The folder the app is in, or None. The one chosen last comes first."""
    for look in (remembered, installed, lambda: Path.home() / "FilmasticAI", lambda: Path.home() / "VideoStudio"):
        if (folder := look()) and is_app(folder):
            return folder
    return None


def first_folder():
    """What to suggest when there is no app yet, as the setup program does: an old folder may still hold 130 GB of models."""
    new, old = Path.home() / "FilmasticAI", Path.home() / "VideoStudio"
    return old if not new.exists() and (old / "models").is_dir() else new


def the_app(folder):
    """The folder for start, stop and check."""
    if folder:
        folder = full(folder)
        if not is_app(folder):
            raise Stop(f"FilmasticAI isn't in {folder}.")
        return folder
    if found := find():
        return found
    before = remembered()
    raise Stop((f"FilmasticAI was in {before}, but it isn't there now. If you moved it, add --folder and the new place." if before
                else "FilmasticAI isn't set up yet. Run: filmasticai setup") + "\nIf it is somewhere else, add --folder and its place.")


# ---------- the app's own files ----------

def version_in(folder):
    """The newest version in the changelog, the only place in the folder that says it."""
    try:
        return re.search(r"^## (\d+(?:\.\d+)+)", (folder / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)[1]
    except (OSError, ValueError, TypeError):
        return None


def number(version):
    return tuple(int(n) for n in version.split("."))


def own_files():
    """Paths inside the folder. The changelog comes last, so an update that was cut off still counts as the old version."""
    found = [p.relative_to(FILES) for p in FILES.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    if Path("studio", "server.py") not in found:
        raise Stop("This copy of the filmasticai command came without the app. Install it again: pip install --force-reinstall filmasticai")
    return sorted(found, key=lambda p: (p.name == "CHANGELOG.md", p))


def differs(file, folder):
    """Whether this file isn't there yet or has other words in it. Line ends don't count: they depend on where a copy was made."""
    try:
        return (folder / file).read_bytes().replace(b"\r\n", b"\n") != (FILES / file).read_bytes().replace(b"\r\n", b"\n")
    except FileNotFoundError:
        return True


def copy(files, folder):
    """Each file is written completely or not at all. Nothing else in the folder is touched, and nothing is deleted."""
    for file in files:
        to = folder / file
        part = to.with_name(to.name + ".part")
        try:
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FILES / file, part)
            part.replace(to)
        except OSError as e:
            part.unlink(missing_ok=True)
            raise Stop(f"{to} could not be written: {e.strerror or e}. Close FilmasticAI if it is open, or choose another folder, and run this again.") from e


# ---------- running things ----------

def run(*command, folder, **options):
    """Runs one of the app's programs in this window and gives back its result. Ctrl+C is left to that program."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}  # ours must not leak into its Pythons
    # In Git Bash, "timeout" and others would be different programs from the ones the .bat files mean
    env["PATH"] = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32") + os.pathsep + os.environ.get("PATH", "")
    sys.stdout.flush()
    with subprocess.Popen([str(c) for c in command], cwd=folder, env=env, **options) as p:
        while True:
            try:
                return p.wait()
            except KeyboardInterrupt:
                pass


def starter(folder, verb):
    """One of the .bat files. An install that wasn't updated yet has them under the old name."""
    for name in ("FilmasticAI", "Video Studio"):
        if (file := folder / f"{verb} {name}.bat").is_file():
            return file
    raise Stop(f'"{verb} FilmasticAI.bat" is missing in {folder}. Run: filmasticai setup')


def python(folder):
    if not (folder / PYTHON).is_file():
        raise Stop(f"FilmasticAI is in {folder}, but the programs it needs aren't there yet. Run: filmasticai setup")
    return folder / PYTHON


def keyboard():
    """Whether somebody can type here. isatty isn't enough: Windows also says yes for the empty input that schedulers and scripts give."""
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    import ctypes
    import msvcrt
    return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno())), ctypes.byref(ctypes.c_ulong())))


def ask(question):
    if not keyboard():
        raise Stop("Nobody is here to answer. To go ahead without questions, add --yes.")
    return input(f"{question} [y/N] ").strip().lower().startswith("y")


# ---------- the commands ----------

def choose(a):
    """(the folder for the setup, whether the user named it)"""
    if a.where and a.folder and not same(full(a.where), full(a.folder)):
        raise Stop("Name one folder, not two.")
    found, before = find(), remembered()
    if named := a.where or a.folder:
        folder = full(named)
        if found and not same(folder, found):
            print(f"There is already a FilmasticAI in {found}. Another folder gets its own models, so they are downloaded again.\n")
        return folder, True
    if found:
        return found, before is not None and same(found, before)
    if before:
        print(f"FilmasticAI was in {before}, but it isn't there now. If you moved it, stop here and run: filmasticai setup <its new place>\n")
    folder = first_folder()
    if not a.yes and keyboard():
        folder = full(input(f"Which folder should FilmasticAI, its models and your films go into?\n[{folder}] ").strip().strip('"') or folder)
    return folder, True


def may_go_into(folder):
    if str(folder).startswith("\\\\"):
        raise Stop("FilmasticAI can't run from a network folder. Choose one on a disk of this PC.")
    if folder.exists() and not folder.is_dir():
        raise Stop(f"{folder} is a file. Choose a folder.")
    if not folder.is_dir() or is_app(folder) or (folder / "models").is_dir() or (folder / "Finished videos").is_dir():
        return  # new, or the app is or was there
    if any(folder.iterdir()):
        raise Stop(f"{folder} has other things in it. Choose an empty or new folder, for example {folder / 'FilmasticAI'}")


def setup(a):
    options = [name for name, on in (("--yes", a.yes), ("--programs-only", a.programs_only), ("--check-links", a.check_links)) if on]
    if a.check_links:  # only looks, so nothing is copied first
        folder = the_app(a.where or a.folder)
        return run(starter(folder, "Set up"), *options, folder=folder)

    folder, named = choose(a)
    may_go_into(folder)
    there, files = is_app(folder), own_files()
    have = version_in(folder) if there else None
    changed = [f for f in files if differs(f, folder)]
    if (folder / ".git").exists():
        print(f"{folder} is a git clone, so its files are left as they are. Update it with git.")
        changed = []
    elif have and number(have) > number(__version__):
        print(f"{folder} already has the newer version {have}, so its files are left as they are. This command is {__version__}.")
        changed = []
    elif not there:
        print(f"FilmasticAI {__version__} goes into {folder}")
    elif changed:
        replaced = sum((folder / f).exists() for f in changed)
        print(f"Found FilmasticAI {have or '(an older version)'} in {folder}\n"
              f"It gets the app's own files of version {__version__}: {replaced} to replace, {len(changed) - replaced} to add. "
              "If you changed one of those yourself, that change is lost.\n"
              "Your models, films, characters, settings and own scripts stay. Close FilmasticAI first.")
    else:
        print(f"FilmasticAI {have or __version__} in {folder} is up to date.")
    if not a.files_only:
        near = next(p for p in (folder, *folder.parents) if p.exists() or p == p.parent)
        room = f" Free on this disk: {shutil.disk_usage(near).free / 1e9:.0f} GB." if near.exists() else ""
        print("\nThen the setup gets what is still missing from its makers: "
              + ("ComfyUI, the voices and the other programs, up to about 35 GB." if a.programs_only else
                 "ComfyUI, the voices and the models. For a new install that is about 130 GB to download, and 150 GB of space (220 GB with every option).")
              + f"{room}\nYou can stop it at any time. The next run carries on.")
    if a.yes and there and changed and not named:
        raise Stop(f"To replace those files without a question, name the folder: filmasticai setup \"{folder}\" --yes")
    if (changed or not a.files_only) and not a.yes and not ask("\nGo on?"):
        print("Nothing was changed.")
        return 1
    copy(changed, folder)
    remember(folder)
    if a.files_only:
        print(f"The files are in {folder}")
        return 0
    return run(starter(folder, "Set up"), *options, folder=folder)


def start(a):
    folder = the_app(a.folder)
    python(folder)
    if (have := version_in(folder)) and number(have) < number(__version__):
        print(f"This is version {have}. To update it to {__version__}, close it and run: filmasticai setup --files-only")
    # The .bat waits with a program that needs a real keyboard, so without one it gets a window of its own
    return run(starter(folder, "Start"), folder=folder, creationflags=0 if keyboard() else subprocess.CREATE_NEW_CONSOLE)


def stop(a):
    folder = the_app(a.folder)
    return run(python(folder), "-s", "stop_safely.py", folder=folder / "studio")


def check(a):
    folder = the_app(a.folder)
    print(f"FilmasticAI {version_in(folder) or ''} in {folder}")
    return run(python(folder), "-s", "-X", "utf8", Path("studio", "check_setup.py"), folder=folder)


def options():
    p = argparse.ArgumentParser(prog="filmasticai", description="FilmasticAI turns a story idea into a short film with voices and lip sync, on your own PC. "
                                "It needs Windows 10 or 11. An NVIDIA card with 16 GB is what it was built on.",
                                epilog="First: filmasticai setup. Then: filmasticai start. More: https://github.com/pranavsaigandikota/FilmasticAI")
    p.add_argument("--version", action="version", version=f"filmasticai {__version__}")
    commands = p.add_subparsers(title="commands", metavar="")

    def command(do, what):
        c = commands.add_parser(do.__name__, help=what, description=what)
        c.add_argument("--folder", help="where the app is, if it isn't the folder chosen before")
        c.set_defaults(do=do)
        return c

    c = command(setup, "Put the app into a folder and get everything it needs, about 130 GB. Run it again to update or repair the app")
    c.add_argument("where", nargs="?", metavar="folder", help="where to put it (default: the folder it is in, or FilmasticAI in your user folder)")
    c.add_argument("--yes", action="store_true", help="don't ask, take everything that needs no licence decision")
    only = c.add_mutually_exclusive_group()
    only.add_argument("--programs-only", action="store_true", help="everything except the models")
    only.add_argument("--files-only", action="store_true", help="only copy or update the app's own files (under 1 MB), download nothing")
    only.add_argument("--check-links", action="store_true", help="only see whether every download still exists")
    command(start, "Start the app and open it in the browser")
    command(stop, "Close the app safely: the graphics card finishes its step first")
    command(check, "Say what is still missing. It changes nothing")
    return p


def main(arguments=None):
    p = options()
    a = p.parse_args(arguments)
    if not hasattr(a, "do"):
        p.print_help()
        return 2
    try:
        if platform.system() != "Windows":
            raise Stop(f"FilmasticAI only runs on Windows 10 or 11, not on {platform.system() or 'this system'}. "
                       "For Linux, have a look at https://github.com/deepbeepmeep/WanGP")
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(errors="replace")  # a folder name the window can't show must not end in a crash
        return a.do(a)
    except Stop as e:
        print(e, file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.", file=sys.stderr)
    return 1
