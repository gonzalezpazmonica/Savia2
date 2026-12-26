"""Short MCP client over stdio. One process per command, several calls inside it."""

import os
import select
import subprocess
import time

from .base import VERSION, Stop, encode, need, parse

PROTOCOL = "2025-11-25"
# A session start lowers it: a memory that does not answer must not hold the client.
PATIENCE = 30


class Session:
    def __init__(self, cmd, cwd, env, seconds=14):
        self.cmd, self.cwd, self.env = cmd, cwd, env
        self.seconds = min(seconds, PATIENCE) if seconds <= 30 else seconds
        self.buf, self.count = bytearray(), 0

    def __enter__(self):
        self.end = time.monotonic() + self.seconds
        self.proc = subprocess.Popen(
            self.cmd,
            cwd=self.cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=self.env,
            bufsize=0,
        )
        os.set_blocking(self.proc.stdin.fileno(), False)
        try:
            client = {"name": "savia2", "version": VERSION}
            hello = {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": client}
            self.ask("initialize", hello)
            self.send({"method": "notifications/initialized", "params": {}})
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()

    def send(self, message):
        """In pieces and with a deadline: a server that does not read must not block us."""
        data, fd = memoryview(encode({"jsonrpc": "2.0", **message})), self.proc.stdin.fileno()
        try:
            while data:
                left = max(0, self.end - time.monotonic())
                need(select.select([], [fd], [], left)[1], "The MCP server timed out.")
                data = data[os.write(fd, data[:65536]) :]
        except BrokenPipeError:
            raise Stop("The MCP server closed. Check its installation.") from None

    def frame(self):
        need(time.monotonic() < self.end, "The MCP server timed out.")
        while b"\n" not in self.buf:
            left = max(0, self.end - time.monotonic())
            need(select.select([self.proc.stdout], [], [], left)[0], "The MCP server timed out.")
            part = os.read(self.proc.stdout.fileno(), 65536)
            need(part, "The MCP server closed. Check its installation.")
            self.buf.extend(part)
            need(len(self.buf) < 4 * 1024 * 1024, "MCP result too large.")
        row, _, rest = bytes(self.buf).partition(b"\n")
        self.buf[:] = rest
        try:
            row = parse(row)
        except (ValueError, RecursionError):
            row = None
        need(type(row) is dict, "The MCP server gave an unexpected answer.")
        return row

    def ask(self, method, params):
        self.count += 1
        self.send({"id": self.count, "method": method, "params": params})
        while True:
            answer = self.frame()
            if answer.get("id") == self.count and "method" not in answer:
                need("result" in answer, "The MCP server refused the request.")
                need(type(answer["result"]) is dict, "The MCP server gave an unexpected answer.")
                return answer["result"]

    def tools(self):
        rows = self.ask("tools/list", {}).get("tools")
        need(
            type(rows) is list
            and all(type(t) is dict and type(t.get("name")) is str for t in rows),
            "The MCP server gave an unexpected answer.",
        )
        return rows

    def call(self, tool, arguments):
        """(ok, value). The value is structured when the server gives structure."""
        result = self.ask("tools/call", {"name": tool, "arguments": arguments})
        parts = result.get("content") or []
        need(type(parts) is list, "The MCP server gave an unexpected answer.")
        text = "\n".join(
            str(c.get("text", "")) for c in parts if type(c) is dict and c.get("type") == "text"
        )
        if result.get("isError"):
            return False, text
        if "structuredContent" in result:
            return True, result["structuredContent"]
        try:
            return True, parse(text)
        except (ValueError, RecursionError, Stop):
            return True, text
