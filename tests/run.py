"""Runs every group of tests at the same time, each in its own process: python tests/run.py"""
import ast
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def groups():
    for file in sorted(HERE.glob("test_*.py")):
        for c in ast.parse(file.read_text(encoding="utf-8")).body:
            if isinstance(c, ast.ClassDef) and any(isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith("test_") for f in c.body):
                yield file.name, c.name


def one(group):
    file, name = group
    began = time.monotonic()
    done = subprocess.run([sys.executable, "-s", "-X", "utf8", "-m", "unittest", "discover", "-s", str(HERE), "-p", file, "-k", f"*.{name}.*"], cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    ran = int((re.search(r"^Ran (\d+) test", done.stderr, re.M) or [0, 0])[1])
    return group, ran, done.returncode or not ran, done.stderr, time.monotonic() - began


began = time.monotonic()
with ThreadPoolExecutor(8) as pool:
    results = list(pool.map(one, groups()))
for (file, name), ran, bad, said, took in results:
    print(f"{'FAILED' if bad else 'ok    '} {file} {name}: {ran} tests, {took:.1f} s")
    if bad:
        print(said)
print(f"{sum(r[1] for r in results)} tests, {sum(bool(r[2]) for r in results)} groups failed, {time.monotonic() - began:.0f} s")
sys.exit(any(r[2] for r in results))
