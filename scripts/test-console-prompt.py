"""Exercise credential fill offline, with synthetic input in a private console."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def prepare_console():
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    # Never queue keystrokes on a caller's existing console.
    if not kernel.AllocConsole():
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.CreateFileW.restype = wintypes.HANDLE
    # The worker's standard streams may still be pipes to CI.
    handle = wintypes.HANDLE(kernel.CreateFileW(
        "CONIN$", wintypes.DWORD(0xC0000000), 3, None, 3, 0, None))


    def mode():
        value = wintypes.DWORD()
        if not kernel.GetConsoleMode(handle, ctypes.byref(value)):
            raise ctypes.WinError(ctypes.get_last_error())
        return value.value

    original = mode()
    # INPUT_RECORD containing a KEY_EVENT_RECORD for each key down/up.
    records = b"".join(
        struct.pack("<H2xiHHHHI", 1, down, 1, ord(ch.upper()), 0, ord(ch), 0)
        for ch in "alice\rsample\r" for down in (1, 0)
    )
    written = wintypes.DWORD()
    n = len(records) // 20
    if not kernel.WriteConsoleInputW(handle, records, n, ctypes.byref(written)):
        raise ctypes.WinError(ctypes.get_last_error())
    assert written.value == n

    def restored():
        try:
            return mode() == original
        finally:
            kernel.CloseHandle(handle)

    return restored


def check(git):
    with tempfile.TemporaryDirectory() as cwd:
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("GIT_") and k != "SSH_ASKPASS"}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   GIT_CEILING_DIRECTORIES=str(Path(cwd).parent), LC_ALL="C")
        args = [git, "-c", "credential.helper=", "credential", "fill"]
        request = b"protocol=https\nhost=example.invalid\n\n"

        def fill(prompt):
            return subprocess.run(args, input=request, capture_output=True,
                                  cwd=cwd, timeout=10,
                                  env=dict(env, GIT_TERMINAL_PROMPT=prompt))

        result = fill("0")
        assert result.returncode == 128 and b"terminal prompts disabled" in result.stderr
        assert not result.stdout and not os.listdir(cwd)
        print("ok: terminal prompts disabled")
        if os.name == "nt":
            restored = prepare_console()
            result = fill("1")
            assert result.returncode == 0, result.stderr
            assert b"username=alice" in result.stdout.splitlines()
            assert b"password=sample" in result.stdout.splitlines()
            assert restored() and not os.listdir(cwd)
            print("ok: private console input and mode restoration")


if __name__ == "__main__":
    if os.name == "nt" and len(sys.argv) == 2:
        subprocess.run([sys.executable, __file__, sys.argv[1], "--worker"],
                       creationflags=subprocess.DETACHED_PROCESS,
                       check=True, timeout=30)
    else:
        check(str(Path(sys.argv[1]).resolve()))
