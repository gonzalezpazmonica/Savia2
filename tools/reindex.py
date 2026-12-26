"""Solo para mantenimiento tras revisar manualmente el diff del catálogo de fábrica."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from s2.catalog import BUILTIN, compact, content

if __name__ == "__main__":
    if sys.argv[1:] != ["--revisado"]:
        sys.exit("Revisa las capacidades y sus pruebas antes de usar --revisado.")
    idx = {}
    for p in sorted(BUILTIN.iterdir()):
        if p.is_dir():
            row = compact(content(p, True))
            if row["id"] != p.name:
                sys.exit("Directorio inesperado")
            idx[p.name] = row
    (BUILTIN / "index.json").write_text(
        json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(len(idx), "fichas integradas. Revisa el diff de index.json.")
