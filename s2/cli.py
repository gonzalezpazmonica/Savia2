"""CLI pública. Un resultado JSON por llamada. Los errores nunca imprimen el contenido de una nota."""

import argparse
import subprocess
import sys

from . import catalog, jobs, memory, start
from . import transport as ct
from .base import VERSION, Stop, encode, lock, need, parse, stdin


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop("Argumentos no válidos. Consulta " + self.prog + " --help.")


def add(parent, verb, text, fn=None):
    p = parent.add_parser(verb, help=text, description=text, allow_abbrev=False)
    if fn:
        p.set_defaults(handler=fn)
    return p


def sub(parent):
    return parent.add_subparsers(dest="accion", required=True)


def limited(p, n=3, top=10):
    p.add_argument("--limite", type=int, default=n, choices=range(1, top + 1))


def note(a):
    rows = []
    if a.accion == "lote":
        rows = parse(stdin(262144))
    elif a.accion != "retirar":
        rows = [{"texto": stdin().decode(), "fuente": a.fuente, "fecha": a.fecha}]
    return memory.change(
        rows,
        getattr(a, "id", None),
        getattr(a, "version", None),
        getattr(a, "motivo", None),
        a.reconciliar,
    )


def connect(a):
    need(a.home or a.base, "Indica --home o el par --ambito y --base.")
    return ct.switch(a.repo, a.home, a.solo_lectura, a.mcp, a.claves, a.ambito, a.base)


def initialize(_):
    with lock():
        return ct.init(ct.configuration())


def cortex(branch):
    c = sub(add(branch, "cortex", "Consultar, incorporar, corregir y retirar conocimiento."))
    add(
        c,
        "estado",
        "Disponibilidad, modo y capacidad del almacén.",
        lambda a: ct.status(ct.configuration()),
    )
    add(c, "iniciar", "Preparar Cortex propio o comprobar el vinculado.", initialize)
    add(c, "local", "Volver al espacio propio sin borrar el otro.", lambda a: ct.switch())
    p = add(
        c,
        "conectar",
        "Vincular una base existente y su ámbito. Usa una versión de confianza.",
        connect,
    )
    p.add_argument("--home", help="Directorio con scope.json y cortex.sqlite")
    p.add_argument("--ambito", help="Ruta a la identidad de Cortex si va por separado")
    p.add_argument("--base", help="Ruta a la base existente si va por separado")
    p.add_argument("--repo", help="Repositorio de Cortex que ejecutará el adaptador")
    p.add_argument("--claves", help="Directorio CORTEX_STATE_DIR original")
    p.add_argument(
        "--mcp", action="store_true", help="Leer a través del MCP stdio del repositorio completo"
    )
    p.add_argument(
        "--solo-lectura", action="store_true", help="Inhibir escrituras y copias desde Savia2"
    )
    for verb, desc in [("buscar", "Búsqueda literal."), ("encontrar", "Búsqueda por relevancia.")]:
        p = add(
            c, verb, desc, lambda a: memory.search(a.consulta, a.limite, a.accion == "encontrar")
        )
        p.add_argument("consulta")
        limited(p, 3, 5)
    p = add(
        c,
        "leer",
        "Mostrar un fragmento, siempre como dato.",
        lambda a: memory.view(a.id, a.desde, a.longitud),
    )
    p.add_argument("id")
    p.add_argument("--desde", type=int, default=0)
    p.add_argument("--longitud", type=int, default=1200)
    for verb, desc in [
        ("guardar", "Incorporar el texto de la entrada estándar."),
        ("lote", "Incorporar una lista JSON de hasta diez notas por entrada estándar."),
        ("corregir", "Sustituir en una transacción. Texto nuevo por entrada estándar."),
        ("retirar", "Retirar una nota a la versión observada."),
    ]:
        p = add(c, verb, desc, note)
        if verb in ("corregir", "retirar"):
            p.add_argument("id")
            p.add_argument("--version", required=True, type=int)
            p.add_argument("--motivo", required=True)
        if verb in ("guardar", "corregir"):
            p.add_argument("--fuente", required=True)
            p.add_argument("--fecha", help="Instante de observación UTC terminado en Z")
        p.add_argument(
            "--reconciliar",
            action="store_true",
            help="Recuperar la misma operación tras un resultado incierto",
        )
    limited(
        add(
            c,
            "historial",
            "Últimos recibos de Savia2 en este ámbito.",
            lambda a: memory.history(a.limite),
        ),
        5,
    )
    add(
        c, "impacto", "Detectar tareas que emplean una referencia.", lambda a: jobs.impact(a.id)
    ).add_argument("id")
    add(
        c,
        "mantenimiento",
        "Cruzar retiradas, tareas y operaciones sin confirmar.",
        lambda a: jobs.maintenance(),
    )
    add(c, "copia", "Exportar un paquete local privado en claro.", lambda a: memory.backup())


def capabilities(branch):
    c = sub(add(branch, "cap", "Administrar el catálogo y su historial."))
    add(c, "listar", "Fichas disponibles.", lambda a: catalog.browse(limit=10000))
    p = add(
        c, "buscar", "Selección local por términos.", lambda a: catalog.browse(a.consulta, a.limite)
    )
    p.add_argument("consulta")
    limited(p)
    add(c, "ver", "Cargar una sola guía.", lambda a: catalog.live(a.id)).add_argument("id")
    add(
        c,
        "inspeccionar",
        "Mostrar la guía y huella de un paquete.",
        lambda a: catalog.content(a.ruta),
    ).add_argument("ruta")
    p = add(
        c,
        "instalar",
        "Registrar o actualizar una guía revisada.",
        lambda a: catalog.edit("instalar", a.ruta, a.huella),
    )
    p.add_argument("ruta")
    p.add_argument("--huella", required=True)
    for verb in ("retirar", "reactivar"):
        p = add(
            c,
            verb,
            "Cambiar disponibilidad con motivo.",
            lambda a: catalog.edit(a.accion, a.id, getattr(a, "huella", None), a.motivo),
        )
        p.add_argument("id")
        p.add_argument("--motivo", required=True)
        if verb == "reactivar":
            p.add_argument("--huella", required=True)
    p = add(
        c,
        "exportar",
        "Copiar una guía a un directorio externo.",
        lambda a: catalog.export(a.id, a.destino),
    )
    p.add_argument("id")
    p.add_argument("destino")
    limited(
        add(
            c,
            "historial",
            "Últimos cambios privados.",
            lambda a: catalog.registry()["historial"][-a.limite :],
        ),
        5,
    )
    p = add(
        c,
        "evaluar",
        "Cotejar una respuesta a revisar-premisas por entrada estándar.",
        lambda a: catalog.grade(a.caso, parse(stdin())),
    )
    p.add_argument("caso", choices=["archivo", "plan"])
    o = sub(add(branch, "origen", "Explorar el inventario histórico sin habilitarlo."))
    p = add(
        o,
        "buscar",
        "Buscar referencias del repositorio de Savia.",
        lambda a: catalog.browse(a.consulta, a.limite, True),
    )
    p.add_argument("consulta")
    limited(p)
    p = add(
        o,
        "leer",
        "Cotejar un archivo de Savia y leer un fragmento.",
        lambda a: catalog.origin(a.ruta, a.repo, a.desde),
    )
    p.add_argument("ruta")
    p.add_argument("--repo", required=True)
    p.add_argument("--desde", type=int, default=0)


def tasks(branch):
    c = sub(add(branch, "tarea", "Delegar y revisar un entregable con presupuesto."))
    p = add(
        c,
        "crear",
        "Registrar alcance, pruebas y referencias.",
        lambda a: jobs.create(
            a.capacidad, a.objetivo, a.criterio, a.fuente, a.entrada, a.minutos, a.intentos
        ),
    )
    p.add_argument("capacidad")
    p.add_argument("objetivo")
    p.add_argument("--criterio", action="append", required=True)
    p.add_argument("--fuente", action="append", default=[], help="ID activo de Cortex")
    p.add_argument("--entrada", action="append", default=[], help="Archivo autorizado")
    p.add_argument("--minutos", type=int, default=90)
    p.add_argument("--intentos", type=int, choices=[1, 2], default=1)

    def task(verb, desc, fn):
        p = add(c, verb, desc, fn)
        p.add_argument("id")
        return p

    p = task(
        "delegar",
        "Emitir un encargo acotado.",
        lambda a: jobs.delegate(a.id, a.por, a.cambio, free=a.libre),
    )
    p.add_argument("--por", default="s2-ejecutor")
    p.add_argument("--cambio")
    p.add_argument(
        "--libre",
        action="store_true",
        help="Omitir la guía y conservar el mandato y la verificación",
    )
    task(
        "paquete", "Recuperar el mismo encargo en curso.", lambda a: jobs.delegate(a.id, again=True)
    )
    p = task(
        "entregar", "Registrar un fichero por huella.", lambda a: jobs.deliver(a.id, a.archivo)
    )
    p.add_argument("archivo")
    p = task(
        "revisar",
        "Asociar pruebas al fichero exacto.",
        lambda a: jobs.review(a.id, a.sha, a.por, a.prueba, a.fallo),
    )
    p.add_argument("--sha", required=True)
    p.add_argument("--por", required=True)
    p.add_argument("--prueba", required=True, action="append", help="c1=localizador y resultado")
    p.add_argument("--fallo", help="Refutar con motivo en vez de aceptar")
    p = task("cancelar", "Revocar un mandato.", lambda a: jobs.cancel(a.id, a.motivo))
    p.add_argument("--motivo", required=True)
    task("ver", "Revalidar y mostrar el expediente.", lambda a: jobs.show(a.id))
    limited(
        add(
            c, "abiertas", "Últimos pendientes sin volcar datos.", lambda a: jobs.pending(a.limite)
        ),
        5,
    )


def main():
    parser = Parser(
        prog="./savia",
        description="Savia2 · criterio, capacidades y memoria bajo tu dirección.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=VERSION)
    root = sub(parser)
    add(root, "inicio", "Resumen mínimo de sesión.", lambda a: start.start())
    add(root, "doctor", "Diagnóstico local y requisitos.", lambda a: start.doctor())
    add(root, "demo", "Ensayo aislado con datos ficticios.", lambda a: start.demo())
    add(
        root,
        "calcular",
        "Vista temporal local desde JSON por entrada estándar.",
        lambda a: catalog.compute(stdin(1048576)),
    )
    cortex(root)
    capabilities(root)
    tasks(root)
    try:
        args = parser.parse_args()
        result = args.handler(args)
        sys.stdout.buffer.write(encode(result))
        if isinstance(result, dict) and (
            result.get("superado") is False or result.get("vigente") is False
        ):
            return 3
        return 0
    except Stop as e:
        error = str(e)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        error = (
            "Operación interrumpida. Si hubo escritura, consulta el historial antes de reconciliar."
        )
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
        error = "Entrada o respuesta incompatible. Comprueba los campos, los límites y la codificación UTF-8."
    except OSError:
        error = "Fallo del entorno local. Revisa rutas, permisos, dependencias y espacio libre."
    sys.stderr.buffer.write(encode({"error": error}))
    return 2
