"""Comparación opcional del primer envío del cliente. Servidor de prueba en 127.0.0.1, claves ficticias."""

import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("system", "messages", "tools")


def pack(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


class Sink(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.path.split("?")[0] != "/v1/messages":
            self.send_error(404)
            return
        length = int(self.headers.get("content-length", 0))
        if not 0 < length < 4_000_000:
            self.send_error(400)
            return
        body = json.loads(self.rfile.read(length))
        sizes = {k: len(pack(body[k])) for k in FIELDS}
        part = pack([body[k] for k in FIELDS])
        self.server.samples.append(
            dict(
                sizes,
                definiciones=len(body["tools"]),
                proyecto=b"Eres Savia2" in part,
                guia=b"T2 es acuerdo, T1 sigue como propuesta" in part,
                inventario=b"36340195fbbff811b3e70b842a1b0b39e2770585" in part,
            )
        )
        header = {
            "id": "msg_demolocal",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 0},
        }
        self.send_response(200)
        if not body.get("stream"):
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                pack(dict(header, content=[{"type": "text", "text": "ok"}], stop_reason="end_turn"))
            )
            return
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def emit(event, **fields):
            self.wfile.write(
                b"event: "
                + event.encode()
                + b"\ndata: "
                + pack(dict(type=event, **fields))
                + b"\n\n"
            )

        emit("message_start", message=header)
        emit("content_block_start", index=0, content_block={"type": "text", "text": ""})
        emit("content_block_delta", index=0, delta={"type": "text_delta", "text": "ok"})
        emit("content_block_stop", index=0)
        emit(
            "message_delta",
            delta={"stop_reason": "end_turn", "stop_sequence": None},
            usage={"output_tokens": 1},
        )
        emit("message_stop")


def run():
    cli = shutil.which("claude")
    if not cli:
        raise SystemExit("Falta Claude Code en PATH.")
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Sink) as server,
        tempfile.TemporaryDirectory() as tmp,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        results = {}
        work = Path(tmp) / "savia2"
        work.mkdir()
        for variant in ["A", "B"]:
            if variant == "B":
                for pattern in (
                    "CLAUDE.md",
                    "AGENTS.md",
                    ".claude/agents/s2-*.md",
                    ".claude/skills/savia2/SKILL.md",
                    ".claude/skills/cortex/SKILL.md",
                    "catalog/acuerdos-reunion/SKILL.md",
                    "heritage/inventario.jsonl",
                ):
                    for path in ROOT.glob(pattern):
                        target = work / path.relative_to(ROOT)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(path, target)
            with tempfile.TemporaryDirectory() as user:
                env = {
                    "HOME": user,
                    "PATH": os.environ["PATH"],
                    "LANG": "C.UTF-8",
                    "ANTHROPIC_API_KEY": "simulacion-local",
                    "ANTHROPIC_BASE_URL": "http://127.0.0.1:" + str(server.server_port),
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                    "DISABLE_AUTOUPDATER": "1",
                    "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY": "1",
                }
                server.samples = []
                args = [
                    cli,
                    "--no-session-persistence",
                    "--strict-mcp-config",
                    "--setting-sources",
                    "project",
                    "--output-format",
                    "json",
                    "-p",
                    "Sintético. Responde ok.",
                ]
                r = subprocess.run(args, cwd=work, capture_output=True, env=env, timeout=30)
                if r.returncode or len(server.samples) != 1:
                    raise SystemExit(
                        "No se observó exactamente una petición de prueba. Verifica la versión del cliente."
                    )
                results[variant] = server.samples[0]
        server.shutdown()
        results["diferencia_bytes"] = sum(results["B"][k] - results["A"][k] for k in FIELDS)
        if results["A"]["proyecto"] or not results["B"]["proyecto"]:
            raise SystemExit("Comparación sin control válido.")
        return results


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
