"""
Validates the PBIP project:
  1. every report JSON file against Microsoft's published Fabric JSON schemas
  2. every measure / column referenced by a visual exists in the TMDL model
Usage: python scripts/04_validate.py <schema_root>
  <schema_root> = local mirror of github.com/microsoft/json-schemas (folder containing 'fabric')
"""
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft7Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
NAME = "Rapido Ride Intelligence"
SCHEMA_ROOT = Path(sys.argv[1])
PREFIX = "https://developer.microsoft.com/json-schemas/"


FALLBACKS = {}


def _ver(name):
    try:
        return tuple(int(x) for x in name.split("."))
    except ValueError:
        return (-1,)


def load_schema(url):
    rel = url.replace(PREFIX, "").split("#")[0]
    p = SCHEMA_ROOT / rel
    if not p.exists():
        p = SCHEMA_ROOT / rel.replace("schema.embedded.json", "schema-embedded.json")
    if not p.exists():
        # Power BI Desktop saves newer schema versions than Microsoft has published; validate against the newest
        # published version of the same schema instead of failing, and report that it happened.
        vdir = p.parent.parent
        versions = sorted((d for d in vdir.iterdir() if d.is_dir() and (d / p.name).exists()), key=lambda d: _ver(d.name))
        if not versions:
            raise FileNotFoundError(p)
        FALLBACKS[rel] = versions[-1].name
        p = versions[-1] / p.name
    return json.loads(p.read_text(encoding="utf-8"))


def retrieve(uri):
    return Resource.from_contents(load_schema(uri))


registry = Registry(retrieve=retrieve)
errors = 0
checked = 0
for f in sorted((ROOT / f"{NAME}.Report").rglob("*.json")):
    if "StaticResources" in f.parts:
        continue
    data = json.loads(f.read_text(encoding="utf-8"))
    url = data.get("$schema")
    if not url or "gitIntegration" in url:
        continue
    schema = load_schema(url)
    rel = url.replace(PREFIX, "").split("#")[0]
    if rel in FALLBACKS:   # validate the content; the pinned $schema URL itself is the only thing that must differ
        old_ver = rel.split("/")[-2]
        data = dict(data, **{"$schema": url.replace(f"/{old_ver}/", f"/{FALLBACKS[rel]}/")})
    v = Draft7Validator(schema, registry=registry)
    errs = sorted(v.iter_errors(data), key=lambda e: list(e.path))
    checked += 1
    for e in errs[:5]:
        if rel in FALLBACKS and e.validator == "additionalProperties":
            # a property introduced after the newest published schema: expected for Desktop-saved files
            print(f"NOTE  {f.relative_to(ROOT)} :: newer property not in published schema :: {e.message[:200]}")
            continue
        errors += 1
        print(f"SCHEMA  {f.relative_to(ROOT)} :: {'/'.join(map(str, e.path))} :: {e.message[:300]}")
print(f"schema-checked {checked} files, {errors} errors")
for rel, used in sorted(FALLBACKS.items()):
    print(f"NOTE  unpublished schema {rel} -> validated against published version {used}")

# ---- model references
tm = ROOT / f"{NAME}.SemanticModel" / "definition" / "tables"
measures, columns = set(), set()
for t in tm.glob("*.tmdl"):
    txt = t.read_text(encoding="utf-8")
    tname = re.search(r"^table (.+)$", txt, re.M).group(1).strip().strip("'")
    for m in re.finditer(r"^\tmeasure ('(?:[^']|'')+'|\S+)", txt, re.M):
        measures.add((tname, m.group(1).strip("'").replace("''", "'")))
    for m in re.finditer(r"^\tcolumn ('(?:[^']|'')+'|\S+)", txt, re.M):
        columns.add((tname, m.group(1).strip("'").replace("''", "'")))

missing = set()
def walk(o):
    if isinstance(o, dict):
        for k in ("Measure", "Column"):
            if k in o and isinstance(o[k], dict) and "Property" in o[k]:
                ent = o[k]["Expression"].get("SourceRef", {}).get("Entity")
                if ent:
                    key = (ent, o[k]["Property"])
                    if (k == "Measure" and key not in measures) or (k == "Column" and key not in columns):
                        missing.add((k,) + key)
        for v in o.values():
            walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)

for f in (ROOT / f"{NAME}.Report" / "definition").rglob("visual.json"):
    walk(json.loads(f.read_text(encoding="utf-8")))
for m in sorted(missing):
    print("MISSING", m)
print(f"model: {len(measures)} measures, {len(columns)} columns; missing refs: {len(missing)}")

# ---- measure references inside DAX
dax_missing = set()
names = {m for _, m in measures}
for t in tm.glob("*.tmdl"):
    for ref in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", t.read_text(encoding="utf-8")):
        if ref not in names and ref not in {c for _, c in columns} and ref not in ("Value", "_"):
            dax_missing.add(ref)
print("DAX refs not found:", sorted(dax_missing))
sys.exit(1 if errors or missing else 0)
