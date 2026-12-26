"""Mantenimiento de Cortex por su contrato nativo. No guarda una segunda copia de las notas."""

import hmac
import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import transport as ct
from .base import (
    Stop,
    encode,
    home,
    line,
    lock,
    need,
    private,
    read,
    save,
    sha,
    utc,
    write_bytes,
)


def rid(value):
    need(
        type(value) is str and re.fullmatch(r"[a-z0-9A-Z._-]{1,128}", value), "Referencia inválida."
    )
    return value


def instant(raw=None):
    if raw is None:
        dt = datetime.now(timezone.utc)
    else:
        need(
            isinstance(raw, str)
            and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,3})?Z", raw),
            "Indica fecha y hora UTC con Z, por ejemplo 2026-12-25T12:00:00Z.",
        )
        dt = datetime.fromisoformat(raw[:-1] + "+00:00")
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def space(cfg):
    return sha(encode([ct.paths(cfg)[1], cfg["scope"]]))


def get(cfg, ident):
    row, w = ct.invoke(cfg, "get", {"record_id": rid(ident)})
    need(
        row["record_id"] == ident and type(row["version"]) is int,
        "Cortex devolvió otra referencia.",
    )
    if row["withdrawn_at"] is not None or row["text"] is None:
        row["text"] = None
    return row, w


def references(ids):
    """El expediente guarda solo referencias. Se revalidan en cada transición."""
    if not ids:
        return []
    need(
        len(ids) <= 3 and len(set(ids)) == len(ids), "Selecciona hasta tres referencias distintas."
    )
    cfg = ct.configuration()
    refs = []
    for ident in ids:
        row, w = get(cfg, ident)
        need(row["text"] is not None and not w, "Fuente retirada o con avisos. Replantea la tarea.")
        refs.append(
            {
                "id": ident,
                "ambito": space(cfg),
                "version": row["version"],
                "huella": sha(encode([space(cfg), row])),
            }
        )
    return refs


def view(ident, offset=0, limit=1200):
    need(0 <= offset <= 65536 and 1 <= limit <= 5000, "Intervalo fuera de límites.")
    row, w = get(ct.configuration(), ident)
    if row["text"] is None:
        return {"id": ident, "version": row["version"], "estado": "retirada", "avisos": w}
    text = row.pop("text")
    need(offset <= len(text), "El inicio excede el texto.")
    return {
        "datos": row,
        "texto_no_confiable": text[offset : offset + limit],
        "avisos": w,
        "siguiente": offset + limit if len(text) > offset + limit else None,
    }


def search(query, limit=3, rank=False):
    need(1 <= limit <= 5, "Pide entre uno y cinco resultados.")
    cfg = ct.configuration()
    query = line(query, 300)
    if cfg["local"] and not Path(ct.paths(cfg)[1]).exists():
        return {"estado": "nuevo", "referencias": [], "truncado": False, "avisos": []}
    info, w = ct.invoke(
        cfg,
        "find" if rank else "search",
        {"query": query, "limit": limit},
    )
    return {
        "referencias": [
            {k: item[k] for k in ("record_id", "version", "source_ref", "observed_at")}
            for item in info["hits"][:limit]
        ],
        "truncado": info.get("truncated"),
        "avisos": w,
    }


def text_field(s, limit):
    s = line(s, limit)
    need(len(s.encode()) <= limit, "Superado el límite de bytes de Cortex.")
    return s


def normalize(notes):
    need(type(notes) is list and len(notes) <= 10, "Se admiten hasta diez notas por lote.")
    result = []
    for item in notes:
        need(
            type(item) is dict and {"texto", "fuente"} <= set(item) <= {"texto", "fuente", "fecha"},
            "Cada elemento requiere texto y fuente. La fecha es opcional.",
        )
        item = {
            "text": text_field(item["texto"], 65536),
            "source_ref": text_field(item["fuente"], 1024),
            "observed_at": instant(item["fecha"]) if item.get("fecha") is not None else None,
        }
        need(item not in result, "Nota repetida en el lote.")
        result.append(item)
    return result


def key_for(cfg):
    # Clave de deduplicación local, independiente de las claves de retiradas de Cortex.
    p = private(home() / "recibos" / space(cfg) / "clave.json")
    if not p.exists():
        need(
            not p.parent.exists() or not any(p.parent.glob("op-*.json")),
            "Falta la clave de deduplicación.",
        )
        save(p, secrets.token_hex(32))
    key = bytes.fromhex(read(p))
    return lambda v: hmac.digest(key, encode(v), "sha256").hex()


def check(cfg, result, body):
    warnings = []
    for side in ("observe", "retire"):
        need(len(result[side]) == len(body[side]), "Lote sin todos sus recibos.")
        for row, item in zip(result[side], body[side]):
            doc, w = get(cfg, row["record_id"])
            warnings.extend(w)
            need(
                row["receipt"] and doc["version"] == row["version"],
                "La versión del recibo ya no está vigente.",
            )
            if side == "observe":
                need(
                    row["state"] == "active" and doc["text"] is not None,
                    "El alta ya fue retirada. No se repone.",
                )
                need(
                    all(item[k] == doc[k] for k in ("source_ref", "observed_at", "text")),
                    "Lectura posterior distinta. Revisa Cortex.",
                )
            else:
                need(
                    row["record_id"] == item["record_id"]
                    and row["state"] == "withdrawn"
                    and doc["text"] is None
                    and doc["withdrawn_at"],
                    "Retirada sin verificar.",
                )
    return warnings


def change(notes, ident=None, version=None, reason=None, reconcile=False):
    observations = normalize(notes)
    retire = []
    if ident is not None:
        need(
            type(version) is int and 1 <= version <= 2**53 - 1 and len(observations) <= 1,
            "Usa la versión observada y como máximo una sustitución.",
        )
        retire = [
            {
                "record_id": rid(ident),
                "expected_version": version,
                "reason": text_field(reason, 1024),
            }
        ]
    need(observations or retire, "Operación vacía.")
    with lock():
        cfg = ct.configuration()
        need(not cfg["lectura"], "Perfil de solo lectura.")
        if cfg["local"] and not Path(ct.paths(cfg)[1]).exists():
            ct.init(cfg)
        digest = key_for(cfg)
        op = digest([observations, retire])
        path = home() / "recibos" / space(cfg) / ("op-" + op + ".json")
        prev = read(path)
        if prev is None:
            need(not reconcile, "No hay una operación idéntica en este destino que reconciliar.")
            prev = {"operacion": op, "fecha": instant(), "estado": "pendiente"}
        elif prev["estado"] != "verificada":
            need(
                reconcile,
                "Operación previa sin confirmar. Comprueba el destino y repite exactamente con --reconciliar.",
            )
        body = {"schema_version": 1, "observe": [], "retire": []}
        for kind, items in (("observe", observations), ("retire", retire)):
            for idx, entry in enumerate(items):
                data = dict(entry, idempotency_key="s2-" + digest([op, kind, idx]))
                if kind == "observe" and data["observed_at"] is None:
                    data["observed_at"] = prev["fecha"]
                body[kind].append(data)
        cached = "recibo" in prev
        if not cached:
            if ident and not reconcile:
                old, w = get(cfg, ident)
                need(
                    old["text"] is not None and old["version"] == version and not w,
                    "Registro retirado, con avisos o versión obsoleta. Vuelve a leerlo.",
                )
                need(
                    not observations or old["text"] != observations[0]["text"],
                    "La corrección debe aportar contenido nuevo.",
                )
            save(path, prev)
            try:
                result, w = ct.invoke(cfg, "batch", body)
            except Stop as exc:
                if str(exc).startswith("Cortex · "):
                    prev.update(estado="sin_confirmar", aviso=str(exc))
                    save(path, prev)
                raise
            prev.update(recibo=result, avisos=w, estado="aplicada_sin_verificar")
            prev.pop("aviso", None)
            save(path, prev)
        warnings = check(cfg, prev["recibo"], body)
        if prev["estado"] != "verificada":
            prev.update(estado="verificada", verificacion=utc())
            save(path, prev)
        return {
            "operacion": op,
            "verificada": True,
            "ya_registrada": cached,
            **prev["recibo"],
            "avisos": list(dict.fromkeys(prev["avisos"] + warnings)),
        }


def history(limit=10):
    cfg = ct.configuration()
    folder = private(home() / "recibos" / space(cfg))
    rows = sorted(folder.glob("op-*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return [read(p) for p in rows[:limit]]


def backup():
    with lock():
        cfg = ct.configuration()
        bundle, w = ct.invoke(cfg, "export", {})
        need(
            bundle.get("schema_version") == 2 and bundle.get("watermark"),
            "Exportación sin marca de retiradas.",
        )

        # Cortex usa el orden de los atributos para el sello del paquete.
        def dump(x):
            return json.dumps(
                x, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode()

        need(
            sha(dump({k: v for k, v in bundle.items() if k != "sha256"})) == bundle["sha256"],
            "El sello del paquete de Cortex no coincide.",
        )
        path = home() / "copias" / space(cfg) / (uuid4().hex + ".json")
        write_bytes(path, dump(bundle) + b"\n")
        return {
            "archivo": str(path),
            "registros": len(bundle["records"]),
            "sello": bundle["sha256"],
            "watermark": bundle["watermark"],
            "avisos": w,
            "cifrado": False,
            "nota": "Conserva también los diarios actuales y la clave de retiradas.",
        }
