"""Exercise nvim-jump in disposable terminals. Set JUMP_BIN to include a local takeover."""

import fcntl
import json
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import tempfile
import termios
import time
from contextlib import contextmanager

helper = Path(__file__).resolve().with_name("nvim-jump")
jump = os.environ.get("JUMP_BIN")


def run(*args, reject=False, fmt="nvim-v1"):
    env = dict(os.environ, JUMP_FORMAT=fmt) if args[0] == "restore" else None
    p = subprocess.run([helper, *args], stdin=subprocess.DEVNULL, capture_output=True,
                       env=env, timeout=8)
    assert p.returncode == int(reject), (args, p.returncode, p.stderr)
    expected = b'{"format":"nvim-v1"}\n' if args[0] == "capture" and not reject else b""
    assert p.stdout == expected, p.stdout
    return p.stderr


def capture(source, name):
    output = Path(name)
    output.mkdir()
    run("capture", source, output)
    assert list(output.iterdir()) == [output / "scratch.json"]
    return (output / "scratch.json").read_bytes()


def jump_smoke(source, expected):
    def via(*args):
        return subprocess.check_output([jump, *args, "--via", helper], timeout=10)

    via("keep", "draft", "--source", source)
    via("recover", "draft", "--into", "copy", "--take-over")
    assert capture("copy/app", "roundtrip") == expected
    assert b"unchanged" in via("keep", "draft", "--source", "copy/app")
    print("PASS Jump captured a live draft, transferred ownership and saved unchanged")


@contextmanager
def terminal(source):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 16, 96, 0, 0))
    p = subprocess.Popen([helper, "open", source], start_new_session=True,
                         stdin=slave, stdout=slave, stderr=slave)
    os.close(slave)

    def type_keys(keys, until=None):
        if keys:
            os.write(master, keys.encode())
        output = b""
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if not select.select([master], [], [], .1)[0]:
                if p.poll() is not None:
                    break
                continue
            try:
                data = os.read(master, 8192)
            except OSError:  # Linux closes the terminal with EIO.
                break
            if not data:
                break
            output += data
            # Answer terminal status and device attributes queries on start and exit.
            for query, answer in [(b"\x1b[5n", b"\x1b[0n"), (b"\x1b[c", b"\x1b[?1;2c")]:
                if query in data:
                    os.write(master, answer)
            if until and until in output:
                return
        assert until is None and p.wait(timeout=2) == 0, output[-512:]

    try:
        type_keys("", b":w save locally")
        yield type_keys
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=3)
        os.close(master)


def check():
    marker = Path("other/live/discarded")
    marker.parent.mkdir(parents=True)
    marker.write_text("existing data")
    run("open", "other", reject=True)
    assert marker.read_text() == "existing data"

    src = Path("first draft")
    text = "π → original"
    with terminal(src) as keys:
        keys("i" + text, b"original")
        live = capture(src, "export")
        assert json.loads(live) == ["nvim-v1", [text], [1, len(text.encode())]]
        assert not (src / "scratch.json").exists()
        if jump:
            jump_smoke(src, live)
        run("open", src, reject=True)
        keys("\x1b:w\r", b":w")
        keys("A changed", b"changed")
        assert capture(src, "changed") != live
        keys("\x1b:q!\r")
    assert json.loads((src / "scratch.json").read_bytes())[1] == [text]
    Path("empty").mkdir()
    run("capture", src, "empty", reject=True)
    with terminal(src) as keys:
        keys(":q\r")
    assert capture(src, "closed") == (src / "scratch.json").read_bytes()

    dst = Path("recovered")
    dst.mkdir()
    run("restore", "export", dst)
    assert capture(dst, "again") == live
    with terminal(dst) as keys:
        assert capture(dst, "reopened") == live
        for leave, back in [("help", "close"), ("enew", "buffer #")]:
            keys(f":{leave}\r", b"Return to draft")
            error = run("capture", dst, "empty", reject=True)
            assert error == b"nvim-jump: switch back to the draft before saving\n", error
            keys(f":{back}\r", b":w save locally")
            assert capture(dst, leave) == live
        keys("i!\r\rtrailing  \x1b:wq\r")
    edited = capture(dst, "edited")
    assert json.loads(edited) == ["nvim-v1", [text + "!", "", "trailing  "], [3, 9]]
    print("PASS terminal typing, insert cursor, local write, discard, restore and continued editing")

    p = subprocess.Popen([helper, "open", dst], stdin=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 5
        address = dst / "live/server"
        while not (address.is_file() and address.stat().st_size):
            assert p.poll() is None and time.monotonic() < deadline
            time.sleep(.02)
        p.send_signal(signal.SIGSTOP)
        try:
            run("capture", dst, "empty", reject=True)
        finally:
            p.send_signal(signal.SIGCONT)
        assert capture(dst, "attached") == edited
    finally:
        p.kill()
        p.wait(timeout=5)
    run("capture", dst, "empty", reject=True)
    run("open", dst, reject=True)
    address.write_bytes(b"")
    error = run("capture", dst, "empty", reject=True)
    assert error == b"nvim-jump: draft editor unavailable\n", error
    print("PASS suspended and crashed editors cannot publish the older local copy")

    run("restore", "export", "empty", fmt="different-v1", reject=True)
    run("restore", "export", "closed", reject=True)
    for bad in (b'["future-v2",["hello"],[1,0]]', b'["nvim-v1",["hello"],[1,100]]', b"broken"):
        Path("export/scratch.json").write_bytes(bad)
        run("restore", "export", "empty", reject=True)
    assert not list(Path("empty").iterdir())
    print("PASS mismatched format, nonempty destination, invalid version, cursor and JSON")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/tmp") as root:
        os.chdir(root)
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(PATH=path, TERM="xterm-256color", HOME=root, TMPDIR=root)
        check()
