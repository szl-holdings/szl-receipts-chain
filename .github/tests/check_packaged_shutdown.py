"""Exercise graceful shutdown of the Space image with the default entrypoint."""

import argparse
from contextlib import contextmanager
import http.client
from pathlib import Path
import select
import socket
import subprocess
import time


def command(*argv, timeout=30):
    return subprocess.check_output([args.engine, *argv], text=True, timeout=timeout).strip()


def health(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        conn.request("GET", "/healthz")
        response = conn.getresponse()
        response.read()
        assert response.status == 200, response.status
    finally:
        conn.close()


def await_listener(port, *, open_for_requests, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            health(port)
        except (OSError, http.client.RemoteDisconnected):
            if not open_for_requests:
                return
        else:
            if open_for_requests:
                return
        time.sleep(0.05)
    raise AssertionError(f"listener did not reach open={open_for_requests}")


@contextmanager
def running_image(user):
    options = ["--user", user] if user else []
    container = command("run", "--detach", *options, "--publish", "127.0.0.1::7860", args.image)
    try:
        port = int(command("port", container, "7860/tcp").rsplit(":", 1)[1])
        await_listener(port, open_for_requests=True, timeout=30)
        uid = command("exec", container, "id", "-u")
        if user:
            assert uid == "1000", uid
        yield container, port, uid
    finally:
        command("rm", "--force", container)


def expect_clean_exit(container, deadline):
    remaining = deadline - time.monotonic()
    assert remaining > 0, "shutdown exceeded its deadline"
    status = command("wait", container, timeout=remaining)
    assert status == "0", f"unexpected container exit {status}"


def check_idle(user):
    with running_image(user) as (container, _, uid):
        start = time.monotonic()
        command("kill", "--signal", "TERM", container)
        expect_clean_exit(container, start + 8)
        print(f"idle PID 1 (uid={uid}) exited 0 in {time.monotonic()-start:.2f}s", flush=True)


def check_active(user):
    with running_image(user) as (container, port, uid):
        address = ("127.0.0.1", port)
        with socket.create_connection(address, timeout=4) as finishing, socket.create_connection(address, timeout=4) as stalled:
            # The later health request proves both earlier connections reached the listener.
            partial = b"GET /index.html HTTP/1.0\r\nX-Client: "
            finishing.sendall(partial)
            stalled.sendall(partial)
            health(port)
            start = time.monotonic()
            command("kill", "--signal", "TERM", container)
            await_listener(port, open_for_requests=False, timeout=3)
            finishing.sendall(b"ok\r\n\r\n")
            with http.client.HTTPResponse(finishing) as response:
                response.begin()
                assert response.status == 200
                assert response.read() == (args.source / "index.html").read_bytes()

            # A client making periodic progress must still obey the absolute deadline.
            deadline = start + 8
            while time.monotonic() < deadline:
                try:
                    if select.select([stalled], [], [], 0.1)[0]:
                        assert stalled.recv(1) == b"", "unfinished request received a response"
                        break
                    stalled.sendall(b"x")
                except (ConnectionResetError, BrokenPipeError):
                    break
            expect_clean_exit(container, deadline)
            logs = subprocess.check_output(
                [args.engine, "logs", container], stderr=subprocess.STDOUT, text=True, timeout=10
            )
            assert "Traceback (most recent call last)" not in logs, logs
            print(f"active PID 1 (uid={uid}) served the accepted request, closed the stalled request and exited 0 in {time.monotonic()-start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--engine", default="docker", choices=("docker", "podman"))
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    for user in (None, "1000:1000"):
        check_idle(user)
        check_active(user)
