"""Pruebas reproducibles sin proveedor, cuenta, Git ni red."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from s2 import catalog as cat
from s2 import jobs as j
from s2 import memory as mem
from s2 import start
from s2 import transport as ct
from s2.base import ROOT, Stop, encode, home, parse, read, save
from tools.comparar import compare
from tools.pulso import pulse


class Fresh(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="savia2 prueba ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ, {"SAVIA2_HOME": str(self.root / "estado"), "CORTEX_STATE_DIR": ""}
        )
        env.start()
        self.addCleanup(env.stop)
        prev = os.umask(0o077)
        self.addCleanup(os.umask, prev)
        self.dest = self.root / "entrega.md"
        self.dest.write_text("Prueba en L1.")

    def task(self, **kwargs):
        return j.create("acuerdos-reunion", "Resumir el acta", ["Fecha", "Origen"], **kwargs)["id"]

    def cli(self, *args, raw=b"", rc=0):
        proc = subprocess.run(
            [str(ROOT / "savia"), *args], capture_output=True, timeout=30, input=raw
        )
        self.assertEqual(proc.returncode, rc, proc.stderr[:200])
        return parse(proc.stdout if proc.stdout else proc.stderr)


class Basics(Fresh):
    def test_iniciar_sin_datos(self):
        info = self.cli("inicio")
        self.assertEqual(info["capacidades"], 6)
        self.assertEqual(mem.search("taller")["estado"], "nuevo")
        self.assertFalse(home().exists())
        self.assertLess(len(encode(info)), 600)

    def test_proyecto_claude(self):
        self.assertLess((ROOT / "CLAUDE.md").stat().st_size, 3000)
        self.assertTrue((ROOT / ".claude/skills/savia2/SKILL.md").is_file())
        self.assertEqual(len(list((ROOT / ".claude/agents").glob("*.md"))), 2)
        self.assertFalse((ROOT / ".claude/settings.json").exists())

    def test_no_escribe_en_proyecto(self):
        with patch.dict(os.environ, {"SAVIA2_HOME": str(ROOT / "datos")}):
            self.assertRaises(Stop, home)

    def test_permiso_y_enlace(self):
        d = home()
        d.mkdir()
        d.chmod(0o755)
        self.assertRaises(Stop, home)
        d.chmod(0o700)
        (d / "tareas").symlink_to(self.root)
        self.assertRaises(Stop, self.task)

    def test_campos_ambiguos(self):
        for raw in ('{"uno":1,"uno":1}', '{"n":NaN}'):
            self.assertRaises(Stop, parse, raw)

    def test_calculo_y_error(self):
        raw = (ROOT / "examples/vista.json").read_bytes()
        self.assertEqual(self.cli("calcular", raw=raw)["resultado"]["facts"][0]["object"], "base")
        self.cli("calcular", raw=b'{"as_of":"no"}', rc=2)

    def test_busqueda_con_tildes_y_ausente(self):
        self.assertEqual(cat.browse("reunion")[0]["id"], "acuerdos-reunion")
        self.assertEqual(cat.browse("zqxx!!"), [])
        self.assertRaises(Stop, cat.live, "desconocida")

    def test_origen_no_habilita(self):
        inv = (ROOT / "heritage/inventario.jsonl").read_bytes().splitlines()
        self.assertEqual(len(inv), 2751)
        self.assertEqual(sum(bool(parse(x).get("anidada")) for x in inv) > 0, True)
        item = cat.browse("cortex", legacy=True)[0]
        self.assertNotIn(item["ruta"], cat.index())
        p = self.root / item["ruta"]
        p.parent.mkdir(parents=True)
        p.write_text("contenido diferente")
        self.assertRaises(Stop, cat.origin, item["ruta"], self.root)

    def test_catalogo_recalculado(self):
        for key, pin in cat.index().items():
            self.assertEqual(cat.compact(cat.live(key)), pin)

    def test_integridad_y_retirada(self):
        name = "acuerdos-reunion"
        with patch.object(cat, "BUILTIN", self.root / "catalog"):
            shutil.copytree(ROOT / "catalog", cat.BUILTIN)
            (cat.BUILTIN / name / "SKILL.md").write_text("otra guía")
            self.assertRaises(Stop, cat.live, name)
        item = cat.edit("retirar", name, reason="Vencida")
        self.assertRaises(Stop, cat.live, name)
        self.assertRaises(Stop, cat.edit, "reactivar", name, "0" * 64, "revisada")
        cat.edit("reactivar", name, item["huella"], "revisada")
        self.assertEqual(cat.live(name)["huella"], item["huella"])

    def test_importar_y_actualizar_solo_datos(self):
        source = cat.BUILTIN / "acuerdos-reunion"
        pkg = self.root / "ejemplo"
        pkg.mkdir()
        for key in ["SKILL.md", "capability.json"]:
            (pkg / key).write_text(
                (source / key).read_text().replace("acuerdos-reunion", "ejemplo")
            )
        (pkg / "script.sh").write_text("exit 99")
        pin = cat.content(pkg)["huella"]
        self.assertRaises(Stop, cat.edit, "instalar", pkg, "0" * 64)
        cat.edit("instalar", pkg, pin)
        self.assertRaises(Stop, cat.edit, "instalar", pkg, pin)
        self.assertNotIn("programa", cat.live("ejemplo"))
        f = pkg / "capability.json"
        m = parse(f.read_bytes())
        m["version"] = "0.2.0"
        f.write_bytes(encode(m))
        cat.edit("instalar", pkg, cat.content(pkg)["huella"])
        cat.export("ejemplo", self.root / "fuera")
        self.assertFalse((self.root / "fuera/ejemplo/script.sh").exists())
        m["efectos"].append("publicar")
        f.write_bytes(encode(m))
        self.assertRaises(Stop, cat.content, pkg)

    def test_calificador_no_infiere(self):
        good = parse((ROOT / "tests/decisiones.json").read_bytes())["archivo"]
        self.assertTrue(cat.grade("archivo", good)["superado"])
        good["A"]["decision"] = "mantener"
        self.assertEqual(
            self.cli("cap", "evaluar", "archivo", raw=encode(good), rc=3)["fallos"], ["A"]
        )

    def test_medida_incompleta(self):
        data = parse((ROOT / "examples/pares.json").read_bytes())
        report = compare(data)
        self.assertEqual(report["regresiones"], 1)
        self.assertEqual(report["diferencia_B_menos_A"]["tokens_entrada"], 260)
        self.assertIsNone(report["diferencia_B_menos_A"]["usd"])
        self.assertRaises(Stop, compare, data[:-1])
        self.assertIn("?", pulse({}))
        self.assertIn("25%", pulse({"context_window": {"used_percentage": 25}}))


class Delegation(Fresh):
    def test_evidencias_y_cambio(self):
        ident = self.task()
        first = j.delegate(ident)
        self.assertEqual(first, j.delegate(ident, again=True))
        self.assertRaises(Stop, j.delegate, ident)
        h = j.deliver(ident, self.dest)["sha256"]
        self.assertRaises(Stop, j.review, ident, h, "s2-ejecutor", ["c1=L1", "c2=L2"])
        self.assertRaises(Stop, j.review, ident, h, "otra", ["c1=L1"])
        self.assertRaises(Stop, j.review, ident, "0" * 64, "otra", ["c1=L1", "c2=L2"])
        self.assertFalse(j.review(ident, h, "otra", ["c1=L1", "c2=L2"])["autoriza_publicacion"])
        self.dest.write_text("contenido sustituido")
        self.assertFalse(j.show(ident)["vigente"])

    def test_reintento_con_motivo(self):
        ident = self.task(budget=2)
        self.assertNotIn("metodo_a_revisar", j.delegate(ident, free=True)["paquete"])
        h = j.deliver(ident, self.dest)["sha256"]
        j.review(ident, h, "revision", ["c1=no hay fecha"], "Omite fecha")
        self.assertRaises(Stop, j.delegate, ident)
        j.delegate(ident, change="Añadir la fecha documentada y su origen")
        j.deliver(ident, self.dest)
        j.review(ident, h, "revision", ["c1=no hay fecha"], "Omite fecha")
        self.assertRaises(Stop, j.delegate, ident, change="Intentar de nuevo")

    def test_caducidad_y_cancelacion(self):
        ident = self.task()
        job = j.load(ident)
        job["hasta"] = "2000-01-01T10:00:00+00:00"
        save(j.path(ident), job)
        self.assertRaises(Stop, j.delegate, ident)
        j.cancel(ident, "Obsoleta")
        self.assertFalse(j.show(ident)["vigente"])
        self.assertEqual(j.pending(), [])

    def test_datos_distintos(self):
        ident = self.task(inputs=[self.dest])
        self.dest.write_text("cambio de última hora")
        self.assertRaises(Stop, j.delegate, ident)

    def test_reactivar_no_revalida_mandato(self):
        ident = self.task()
        name = "acuerdos-reunion"
        row = cat.edit("retirar", name, reason="cambio")
        cat.edit("reactivar", name, row["huella"], "vigente")
        self.assertRaises(Stop, j.delegate, ident)

    def test_ausencia_de_node(self):
        with patch("s2.transport.shutil.which", return_value=None):
            self.assertIsNone(start.probe())
            self.assertEqual(start.demo()["vista"], "base")
            self.assertRaises(Stop, mem.change, [{"texto": "a", "fuente": "b"}])


@unittest.skipUnless(start.probe(), "Se necesita Node.js 22.16+ y SQLite FTS5")
class Cortex(Fresh):
    note = [
        {"texto": "El taller era el martes.", "fuente": "acta:1", "fecha": "2026-12-10T09:00:00Z"}
    ]

    def test_alta_repeticion_y_busqueda(self):
        r = mem.change(self.note)
        key = r["observe"][0]["record_id"]
        self.assertEqual(mem.change(self.note)["observe"], r["observe"])
        self.assertEqual(mem.search("taller")["referencias"][0]["record_id"], key)
        self.assertNotIn("texto", str(mem.search("taller", rank=True)))
        self.assertEqual(mem.view(key, 3, 6)["texto_no_confiable"], "taller")
        self.assertNotIn(self.note[0]["texto"], str(mem.history()))

    def test_sustitucion_y_dependencias(self):
        key = mem.change(self.note)["observe"][0]["record_id"]
        ident = self.task(refs=[key])
        self.assertEqual(j.impact(key)["revalidar"][0]["tarea"], ident)
        new = [{"texto": "El taller es el viernes.", "fuente": "acta:2"}]
        self.assertRaises(Stop, mem.change, new, key, 4, "versión cambiada")
        self.assertFalse(mem.search("viernes")["referencias"])
        changed = mem.change(new, key, 1, "Cambio")
        self.assertTrue(changed["verificada"])
        self.assertIn(ident, j.maintenance()["revisar"])
        self.assertEqual(mem.view(key)["estado"], "retirada")
        self.assertFalse(j.show(ident)["vigente"])
        self.assertRaises(Stop, j.delegate, ident)
        self.assertRaises(Stop, mem.change, self.note)
        self.assertEqual(mem.change(new, key, 1, "Cambio")["observe"], changed["observe"])

    def test_no_resucitar_ni_lote_parcial(self):
        key = mem.change(self.note)["observe"][0]["record_id"]
        mem.change([], key, 1, "Caducidad")
        with self.assertRaisesRegex(Stop, "WITHDRAWN_BEFORE"):
            mem.change([{"texto": "prueba indivisible", "fuente": "acta:2"}, self.note[0]])
        self.assertEqual(mem.search("indivisible")["referencias"], [])
        self.assertEqual(mem.search("martes")["referencias"], [])

    def test_lote_y_copia_sellada(self):
        received = self.cli("cortex", "lote", raw=(ROOT / "examples/lote.json").read_bytes())
        self.assertEqual(len(received["observe"]), 2)
        meta = mem.backup()
        p = Path(meta["archivo"])
        self.assertEqual(meta["registros"], 2)
        self.assertEqual(p.stat().st_mode & 0o777, 0o600)
        self.assertEqual(read(p)["sha256"], meta["sello"])
        self.assertEqual(home().stat().st_mode & 0o777, 0o700)

    def test_recuperar_copia_antigua_respetando_retiradas(self):
        items = self.note + [{"texto": "El acuerdo estable sigue vigente.", "fuente": "ensayo:b"}]
        key = mem.change(items)["observe"][0]["record_id"]
        old = mem.backup()
        mem.change([], key, 1, "Termina su vigencia")
        latest = mem.backup()
        cfg = ct.configuration()
        scope, db = ct.paths(cfg)
        # Restauración confinada a otra base sintética, con el diario y la marca actuales.
        target = home() / "recuperacion.sqlite"
        shutil.copyfile(db + ".withdrawn", str(target) + ".withdrawn")
        env = ct.environment(cfg)
        env["CORTEX_WITHDRAWAL_WATERMARK"] = latest["watermark"]
        proc = subprocess.run(
            ct.node() + [str(ct.ENGINE / "src/cli.ts"), "restore", scope, str(target)],
            input=Path(old["archivo"]).read_bytes(),
            env=env,
            capture_output=True,
            timeout=18,
        )
        self.assertEqual(proc.returncode, 0)
        ct.switch(database=target, scope_file=scope, keys=cfg["keys"])
        self.assertFalse(mem.search("martes")["referencias"])
        self.assertEqual(len(mem.search("estable")["referencias"]), 1)

    def test_solo_lectura_y_cambio_ambito(self):
        ct.init(ct.configuration())
        d = home() / "cortex"
        ct.switch(directory=d, readonly=True)
        self.assertRaises(Stop, mem.change, self.note)
        self.assertRaises(Stop, mem.backup)
        save(d / "scope.json", {"principal": "otra", "namespace": "personal"})
        self.assertRaises(Stop, ct.configuration)
        save(home() / "cortex.json", {})
        self.assertRaises(Stop, ct.configuration)

    def test_ambito_vencido(self):
        ct.init(ct.configuration())
        d = home() / "cortex"
        q = home() / "vencido.json"
        save(
            q, {"principal": "gestora", "namespace": "prueba", "expires_at": "2000-01-01T00:00:00Z"}
        )
        with self.assertRaisesRegex(Stop, "IDENTITY_EXPIRED"):
            ct.switch(scope_file=q, database=d / "cortex.sqlite")
        self.assertTrue(ct.configuration()["local"])

    def test_prohibido_sustituir_base_perdida(self):
        ct.init(ct.configuration())
        (home() / "cortex/cortex.sqlite").unlink()
        self.assertRaises(Stop, ct.configuration)

    def test_sin_reintento_ciego(self):
        ct.init(ct.configuration())
        real = ct.invoke

        def uncertain(cfg, op, args):
            r = real(cfg, op, args)
            if op == "batch":
                raise subprocess.TimeoutExpired("batch", 0.1)
            return r

        with patch("s2.transport.invoke", side_effect=uncertain):
            self.assertRaises(subprocess.TimeoutExpired, mem.change, self.note)
        self.assertRaises(Stop, mem.change, self.note)
        self.assertEqual(j.maintenance()["sin_confirmar"], 1)
        r = mem.change(self.note, reconcile=True)
        self.assertTrue(r["observe"][0]["replayed"])
        self.assertEqual(len(mem.search("martes")["referencias"]), 1)

    def test_mala_entrada_no_filtra_texto(self):
        bad = dict(self.note[0], despite_withdrawal=True)
        out = self.cli("cortex", "lote", raw=encode([bad]), rc=2)
        self.assertNotIn("martes", str(out))
        self.assertFalse(home().exists())

    def test_demo_aislada(self):
        self.assertFalse(start.demo()["datos_reales_usados"])
        self.assertFalse(home().exists())


if __name__ == "__main__":
    unittest.main()
