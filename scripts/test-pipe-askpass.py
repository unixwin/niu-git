"""Offline test. Windows: run from a VS developer shell with dist/git.exe.
Use --inherit from MinTTY with native Python to check the actual parent session.
Linux runs only a harness control with system Git.
"""
import argparse
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile

MOCK = r"""
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    if (argc != 2 || !strstr(argv[1], "example.invalid")) return 2;
    if (!strncmp(argv[1], "Username", 8)) puts("demo-user");
    else if (!strncmp(argv[1], "Password", 8)) puts("demo-value");
    else return 3;
    return 0;
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("git", type=Path)
    parser.add_argument("--inherit", action="store_true")
    args = parser.parse_args()
    git = args.git.absolute()
    windows = os.name == "nt"
    if windows and (git.name.lower() != "git.exe" or
                    not (git.parent / "mingw64/bin/git.exe").is_file()):
        parser.error("expected the x64 package root git.exe")
    if args.inherit:
        if not windows:
            parser.error("--inherit requires native Windows Python")
        pids = (ctypes.c_ulong * 1)()
        if ctypes.windll.kernel32.GetConsoleProcessList(pids, 1):
            parser.error("parent has an attached console")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        work = root / "work"
        work.mkdir()
        mock = root / "mock.exe"
        (root / "mock.c").write_text(MOCK, encoding="ascii")
        build = (["cl.exe", "/nologo", "/Fe:mock.exe", "mock.c"] if windows
                 else ["cc", "mock.c", "-o", "mock.exe"])
        subprocess.run(build, cwd=root, check=True, timeout=30)
        env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "WINDIR")
               if key in os.environ}
        env.update(HOME=tmp, USERPROFILE=tmp, TEMP=tmp, TMP=tmp, LC_ALL="C",
                   GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_CEILING_DIRECTORIES=tmp, GIT_ASKPASS=mock.as_posix(),
                   GIT_TERMINAL_PROMPT="0")
        flags = subprocess.DETACHED_PROCESS if windows and not args.inherit else 0
        mode = ("inherited" if args.inherit else "detached") if windows else "Linux control"
        for supplied in (False, True):
            data = b"protocol=https\nhost=example.invalid\n"
            if supplied:
                data += b"username=demo-user\n"
            result = subprocess.run(
                [str(git), "-c", "credential.helper=", "credential", "fill"],
                input=data + b"\n", capture_output=True, env=env, cwd=work,
                creationflags=flags, start_new_session=not windows, timeout=15)
            fields = result.stdout.splitlines()
            if (result.returncode or b"username=demo-user" not in fields or
                    b"password=demo-value" not in fields or any(work.iterdir())):
                raise SystemExit(f"unexpected askpass result (exit {result.returncode})")
            print(f"PASS {mode}, username supplied={supplied}, exit=0, clean cwd")


if __name__ == "__main__":
    main()
