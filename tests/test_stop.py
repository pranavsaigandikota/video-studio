"""Stop has to find the programs whatever the folder is called, and may never touch anybody else's Python."""
import ast
import subprocess
import sys
import unittest
from pathlib import Path

import fakes  # noqa: F401

SOURCE = Path(__file__).resolve().parent.parent / "studio" / "stop_safely.py"


@unittest.skipUnless(sys.platform == "win32", "needs Windows")
class Stop(unittest.TestCase):
    def test_only_the_programs_of_this_folder_are_picked(self):
        found = {}
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))  # running the file would stop a real Video Studio
        exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "closing"], []), "stop", "exec"), found)
        here = r"C:\dev\it's mine\video-studio"
        lines = {1: rf'"{here}\app\python.exe" -s -u server.py', 2: rf'"{here.upper()}\app\python.exe" -s ComfyUI\main.py --port 8192',
                 3: rf'"{here}-2\app\python.exe" -s -u server.py', 4: rf'"{here}\app\python.exe" tests\run.py', 5: "python my_server.py"}
        rows = ",".join("[pscustomobject]@{ProcessId=%d;CommandLine='%s'}" % (n, line.replace("'", "''")) for n, line in lines.items())
        command = found["closing"](here)
        command = f"function Get-CimInstance {{ {rows} }}; function Stop-Process {{ }}; {command}"
        out = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True)
        self.assertEqual(out.stdout.split(), ["Closed", "1", "Closed", "2"], out.stderr)


if __name__ == "__main__":
    unittest.main()
