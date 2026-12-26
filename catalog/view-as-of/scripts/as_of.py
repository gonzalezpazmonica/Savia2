"""Local query adapted from Savia SE-366. A dated query over an already authorised view."""
from datetime import date, datetime
import json
import sys


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def day(raw):
    require(type(raw) is str and date.fromisoformat(raw).isoformat() == raw, "non-canonical date")
    return raw


def select(view):
    require(type(view) is dict and set(view) == {"as_of", "facts"}, "invalid view")
    target, rows = day(view["as_of"]), view["facts"]
    require(type(rows) is list and len(rows) <= 5000, "invalid collection")
    by_id, following = {}, {}
    for row in rows:
        require(type(row) is dict, "invalid version")
        for key in ("fact_id", "subject", "predicate", "object", "asserted_at"):
            require(type(row.get(key)) is str and row[key].strip(), "a version field is missing")
        required = {"valid_from", "valid_to", "supersedes", "evidence"}
        allowed = required | {"fact_id","subject","predicate","object","asserted_at",
                              "source","origin","superseded_at"}
        require(required <= row.keys() <= allowed, "fields outside the read profile")
        require(isinstance(row["evidence"], list), "invalid evidence")
        fid = row["fact_id"]
        require(fid not in by_id, "duplicate version")
        by_id[fid] = row
        stamp = datetime.strptime(row["asserted_at"], "%Y-%m-%dT%H:%M:%SZ")
        require(stamp.isoformat()+"Z" == row["asserted_at"], "non-canonical UTC time")
        start = day(row["valid_from"])
        if row["valid_to"] is not None:
            require(start <= day(row["valid_to"]), "inverted interval")
    for fid, row in by_id.items():
        prev = row["supersedes"]
        if prev is None:
            continue
        require(isinstance(prev,str) and prev in by_id and prev not in following,
                "incomplete history or fork")
        old = by_id[prev]
        require(old["subject"] == row["subject"] and old["predicate"] == row["predicate"],
                "correction of another property")
        require(old["asserted_at"] <= row["asserted_at"] and
                old.get("superseded_at", row["asserted_at"]) == row["asserted_at"],
                "inconsistent succession")
        following[prev] = fid
    result, seen = [], set()
    for fid in by_id:
        if fid in following:
            continue
        require(by_id[fid].get("superseded_at") is None, "the final correction is missing")
        current, chosen = fid, None
        while current is not None:
            require(current not in seen, "cycle found")
            seen.add(current)
            row = by_id[current]
            if chosen is None and row["asserted_at"][:10] <= target:
                chosen = row
            current = row["supersedes"]
        if chosen and chosen["valid_from"] <= target and (
                chosen["valid_to"] is None or target <= chosen["valid_to"]):
            # Keep the view minimal. A later correction must not leak into the result.
            result.append({k:chosen[k] for k in ("fact_id","subject","predicate","object",
                                                 "valid_from","valid_to","asserted_at","evidence")})
    require(len(seen) == len(rows), "cyclic history")
    return {"as_of":target, "facts":result}


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "repeated JSON key")
    return dict(pairs)


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(1_000_001)
        require(len(raw) <= 1_000_000, "input too large")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        print(json.dumps(select(value), ensure_ascii=False, allow_nan=False))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        print('{"error":"invalid_view"}',file=sys.stderr)
        sys.exit(2)
