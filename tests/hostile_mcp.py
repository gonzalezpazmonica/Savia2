"""An MCP server that misbehaves in the way its argument says. Only for the tests."""

import json
import sys
import time


def out(value):
    sys.stdout.write((value if isinstance(value, str) else json.dumps(value)) + "\n")
    sys.stdout.flush()


mode = sys.argv[1]
if mode == "silent":
    time.sleep(60)
while mode == "endless":
    out({"jsonrpc": "2.0", "method": "notifications/x"})
if mode == "deaf":
    out({"jsonrpc": "2.0", "id": 1, "result": {}})
    time.sleep(60)
paths = json.dumps([{"path": "../../etc/passwd"}, {"path": 5}, {}, 7])
for row in sys.stdin:
    ident = json.loads(row).get("id")
    if ident is None:
        continue
    answer = {
        "array": [1, 2],
        "null": {"id": ident, "result": None},
        "list": {"id": ident, "result": []},
        "paths": {"id": ident, "result": {"content": [{"type": "text", "text": paths}]}},
        "odd": {"id": ident, "result": {"content": [None, 3], "tools": [4]}},
        "deep": f'{{"id": {ident}, "result": {"[" * 100000}{"]" * 100000}}}',
    }[mode]
    out({"id": ident, "result": {}} if ident == 1 and mode != "list" else answer)
