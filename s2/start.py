"""Inicio sin llamadas al modelo y ensayo aislado de extremo a extremo."""

import os
import shutil
import subprocess
import sys
import tempfile

from . import catalog, jobs, memory
from . import transport as ct
from .base import ROOT, VERSION, Stop, home, need


def probe():
    try:
        p = subprocess.run(
            ct.node()
            + [
                "--input-type=module",
                "-e",
                "import {DatabaseSync} from 'node:sqlite'\n"
                "const [a,b]=process.versions.node.split('.').map(Number)\n"
                "if (a<22 || (a===22 && b<16)) process.exit(1)\n"
                'const d=new DatabaseSync(":memory:")\n'
                'd.exec("CREATE VIRTUAL TABLE test USING fts5(text)")\n'
                "d.close()\nconsole.log(process.version)",
            ],
            capture_output=True,
            timeout=5,
            env={"PATH": os.defpath},
        )
        if p.returncode == 0:
            return p.stdout.decode().strip()
    except (Stop, OSError, subprocess.TimeoutExpired):
        pass
    return None


def start():
    try:
        cfg = ct.configuration()
        brief = ct.status(cfg)
        brief.pop("capacidad", None)
        if brief["estado"] == "nuevo" and probe() is None:
            brief["dependencia"] = "Instala Node.js 22.16+ con SQLite FTS5."
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired, KeyError) as e:
        brief = {
            "estado": "bloqueado",
            "motivo": str(e) if isinstance(e, Stop) else "Revisa la conexión.",
        }
    db = catalog.registry()
    info = {
        "savia2": VERSION,
        "cortex": brief,
        "capacidades": len((set(catalog.index()) | set(db["local"])) - set(db["retiradas"])),
        "abiertas_sin_revalidar": jobs.pending(),
        "modelo_invocado": False,
    }
    if os.getenv("ANTHROPIC_API_KEY"):
        info["aviso"] = (
            "Hay ANTHROPIC_API_KEY en el entorno. Comprueba la facturación de tu cliente."
        )
    return info


def doctor():
    node = probe()
    status = start()
    db = catalog.registry()
    for ident in (set(catalog.index()) | set(db["local"])) - set(db["retiradas"]):
        catalog.live(ident, db)
    ct.signature(ct.ENGINE)
    return {
        **status,
        "python": sys.version.split()[0],
        "node_con_fts5": node,
        "claude_en_path": bool(shutil.which("claude")),
        "estado_privado": str(home()),
        "instrucciones_bytes": (ROOT / "CLAUDE.md").stat().st_size,
        "revisadas_huellas": True,
        "cortex_listo": bool(node and status["cortex"]["estado"] != "bloqueado"),
    }


def demo():
    """Un destino efímero. Nunca lee el perfil normal ni envía el contenido a un cliente."""
    previous = os.environ.get("SAVIA2_HOME")
    try:
        with tempfile.TemporaryDirectory(prefix="savia2-") as directory:
            os.environ["SAVIA2_HOME"] = directory
            res = catalog.compute((ROOT / "examples/vista.json").read_bytes())
            proof = res["resultado"]["facts"][0]["object"]
            need(proof == "base", "Prueba de fecha fallida.")
            report = {"vista": proof, "modelo_invocado": False, "estado_temporal": True}
            if not probe():
                return dict(report, cortex="omitido, se necesita Node.js 22.16+ y FTS5")
            first = [{"texto": "El taller será el martes.", "fuente": "ensayo:acta-a"}]
            note = memory.change(first)["observe"][0]["record_id"]
            need(memory.change(first)["ya_registrada"], "Fallo de idempotencia.")
            need(
                memory.search("taller")["referencias"][0]["record_id"] == note, "Fallo de consulta."
            )
            job = jobs.create(
                "acuerdos-reunion", "Preparar acta del taller", ["Indica fecha y origen."], [note]
            )["id"]
            jobs.delegate(job)
            dest = home() / "acta.md"
            dest.write_text("El taller será el martes. Fuente de ensayo A.\n", encoding="utf-8")
            digest = jobs.deliver(job, dest)["sha256"]
            jobs.review(job, digest, "s2-revisora", ["c1=La línea 1 recoge martes y acta A."])
            need(jobs.show(job)["vigente"], "El ensayo de revisión falló.")
            updated = memory.change(
                [{"texto": "El taller será el jueves.", "fuente": "ensayo:acta-b"}],
                note,
                1,
                "Nueva convocatoria",
            )
            new = updated["observe"][0]["record_id"]
            need(
                not jobs.show(job)["vigente"] and memory.view(note)["estado"] == "retirada",
                "Una conclusión siguió vigente después de perder la fuente.",
            )
            need("jueves" in memory.view(new)["texto_no_confiable"], "Falló la corrección.")
            memory.change([], new, 1, "Fin del ensayo")
            need(not memory.search("taller")["referencias"], "La retirada no llegó a la búsqueda.")
            return dict(
                report,
                cortex="alta, consulta, deduplicación, corrección y retirada verificadas",
                revision="simulada, invalidada al retirar la fuente",
                datos_reales_usados=False,
            )
    finally:
        if previous is None:
            os.environ.pop("SAVIA2_HOME", None)
        else:
            os.environ["SAVIA2_HOME"] = previous
