"""Prueba optativa del repositorio completo de Cortex, contra una base sintética temporal."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from s2 import memory as m
from s2 import transport as ct
from s2.base import Stop, home, need


def test(repo):
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="s2-prueba-mcp-") as root:
        os.environ["SAVIA2_HOME"] = root
        ct.init(ct.configuration())
        d = home() / "cortex"
        ct.switch(
            repo=repo,
            database=d / "cortex.sqlite",
            scope_file=d / "scope.json",
            keys=d / "estado",
            mcp=True,
        )
        a = m.change([{"texto": "El taller será el lunes", "fuente": "ensayo:a"}])
        ident = a["observe"][0]["record_id"]
        for rank in [True, False]:
            need(
                m.search("taller", rank=rank)["referencias"][0]["record_id"] == ident,
                "Fallo de búsqueda.",
            )
        b = m.change(
            [{"texto": "El taller será el martes", "fuente": "ensayo:b"}], ident, 1, "Nueva acta"
        )
        need(m.view(ident)["estado"] == "retirada", "Se sigue sirviendo el dato anterior.")
        new = b["observe"][0]["record_id"]
        need("martes" in m.view(new)["texto_no_confiable"], "Fallo de lectura por MCP.")
        need(m.change([], new, 1, "Fin del ensayo")["verificada"], "Retirada pendiente.")
        need(not m.search("taller")["referencias"], "La búsqueda mantiene el dato.")
        need(m.backup()["watermark"].startswith("2:"), "Marca de retirada incorrecta.")
        print("Correcto. Lectura MCP, alta, cambio, retirada y copia con datos sintéticos.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo", required=True, help="Copia local de confianza de Savia Cortex con MCP instalado"
    )
    try:
        test(parser.parse_args().repo)
    except Stop as e:
        sys.exit(str(e))
