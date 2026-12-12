#!/usr/bin/env python3
"""tdkit: utilidades chicas para trabajar con SQL de Teradata (solo libreria estandar)."""
import argparse
import csv
import re
import sys
from datetime import datetime


# ---------- infer: CSV -> CREATE MULTISET TABLE ----------
def _type_of(values):
    vals = [v for v in values if v != ""]
    if not vals:
        return "VARCHAR(255)"

    def all_ok(fn):
        try:
            for v in vals:
                fn(v)
            return True
        except ValueError:
            return False

    if all_ok(int):
        m = max(abs(int(v)) for v in vals)
        return "BYTEINT" if m < 128 else "SMALLINT" if m < 32768 else "INTEGER" if m < 2**31 else "BIGINT"
    if all_ok(lambda v: datetime.strptime(v, "%Y-%m-%d")):
        return "DATE"
    if all_ok(lambda v: datetime.strptime(v, "%Y-%m-%d %H:%M:%S")):
        return "TIMESTAMP(0)"
    if all_ok(float):
        dec = max((len(v.split(".")[1]) if "." in v else 0) for v in vals)
        digits = max(len(v.replace("-", "").split(".")[0]) for v in vals)
        return f"DECIMAL({min(digits + dec, 38)},{dec})"
    n = max(len(v) for v in vals)
    return f"VARCHAR({max(10, ((n * 2 + 9) // 10) * 10)}) CHARACTER SET UNICODE"


def infer(path, table, delimiter=","):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f, delimiter=delimiter))
    header, data = rows[0], rows[1:]
    cols = list(zip(*data)) if data else [() for _ in header]
    defs, types = [], []
    for name, values in zip(header, cols):
        t = _type_of(values)
        types.append(t)
        nn = " NOT NULL" if values and all(v != "" for v in values) else ""
        defs.append(f"    {name.strip().lower().replace(' ', '_')} {t}{nn}")
    # PRIMARY INDEX: primera columna entera con valores unicos; si no, NO PRIMARY INDEX
    pi = None
    for name, t, values in zip(header, types, cols):
        if t in ("BYTEINT", "SMALLINT", "INTEGER", "BIGINT") and len(set(values)) == len(values) and "" not in values:
            pi = name.strip().lower().replace(" ", "_")
            break
    idx = f"UNIQUE PRIMARY INDEX ({pi})" if pi else "NO PRIMARY INDEX"
    return f"CREATE MULTISET TABLE {table},\n  NO FALLBACK (\n" + ",\n".join(defs) + f"\n)\n{idx};"


# ---------- load: script BTEQ para importar el CSV ----------
def load_script(path, table, delimiter=","):
    with open(path, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f, delimiter=delimiter))
    cols = [h.strip().lower().replace(" ", "_") for h in header]
    marks = ", ".join(f":{c}" for c in cols)
    vartext = f"VARTEXT '{delimiter}'"
    return (
        ".LOGON host/usuario,clave;\n"
        f".IMPORT {vartext} FILE = {path}, SKIP = 1;\n"
        ".QUIET ON;\n"
        ".REPEAT *;\n"
        f"USING ({', '.join(c + ' VARCHAR(100)' for c in cols)})\n"
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({marks});\n"
        ".LOGOFF;\n.QUIT;"
    )


# ---------- lint: avisos de SQL que no es de Teradata ----------
RULES = [
    (r"\blimit\s+\d+", "LIMIT no existe en Teradata: usa SELECT TOP n o QUALIFY ROW_NUMBER() / SAMPLE n."),
    (r"\bserial\b|\bauto_increment\b|\bautoincrement\b", "SERIAL/AUTO_INCREMENT: usa GENERATED ALWAYS AS IDENTITY."),
    (r"\bjsonb\b", "JSONB: en Teradata el tipo es JSON."),
    (r"\btext\b", "TEXT: usa VARCHAR(n) (CLOB para textos enormes)."),
    (r"\bboolean\b", "BOOLEAN no existe en Teradata: usa BYTEINT (0/1)."),
    (r"\bon\s+conflict\b", "ON CONFLICT no existe: usa MERGE INTO ... o UPDATE ... ELSE INSERT."),
    (r"\bilike\b", "ILIKE no existe: usa LIKE (con NOT CASESPECIFIC) o UPPER()."),
    (r"::\w+", "Cast con '::' no existe: usa CAST(x AS tipo)."),
    (r"\bselect\s+\*", "SELECT *: lista las columnas (mas barato y estable en tablas anchas)."),
]


def lint(sql):
    out = []
    for n, line in enumerate(sql.splitlines(), 1):
        for pat, msg in RULES:
            if re.search(pat, line, re.I):
                out.append((n, msg))
        if re.match(r"\s*create\s+table\b", line, re.I):
            out.append((n, "CREATE TABLE es SET por defecto (descarta filas duplicadas): suele convenir MULTISET y definir PRIMARY INDEX."))
        if re.match(r"\s*create\s+(multiset\s+)?table\b", line, re.I) and "primary index" not in sql.lower():
            out.append((n, "Falta PRIMARY INDEX: Teradata elegira la primera columna, con riesgo de skew."))
    return out


# ---------- ansi: Teradata -> SQL estandar (aproximado) ----------
def to_ansi(sql):
    s = re.sub(r"\bSEL\b", "SELECT", sql, flags=re.I)
    s = re.sub(r"\bMINUS\b", "EXCEPT", s, flags=re.I)
    s = re.sub(r"\bMULTISET\s+|\bSET\s+(?=TABLE\b)|,\s*NO\s+FALLBACK|\bNO\s+FALLBACK,?", "", s, flags=re.I)
    s = re.sub(r"\s*(UNIQUE\s+)?PRIMARY\s+INDEX\s*\([^)]*\)|\s*NO\s+PRIMARY\s+INDEX", "", s, flags=re.I)
    s = re.sub(r"\s+CHARACTER\s+SET\s+\w+", "", s, flags=re.I)
    s = re.sub(r"\bBYTEINT\b", "SMALLINT", s, flags=re.I)
    s = re.sub(r"\bTIMESTAMP\(\d\)", "TIMESTAMP", s, flags=re.I)
    # SELECT TOP n ... [ORDER BY ...]; -> ... LIMIT n (por sentencia)
    parts = []
    for stmt in s.split(";"):
        m = re.search(r"\bSELECT\s+TOP\s+(\d+)\s+", stmt, re.I)
        if m:
            stmt = stmt[:m.start()] + "SELECT " + stmt[m.end():].rstrip() + f" LIMIT {m.group(1)}"
        parts.append(stmt)
    s = ";".join(parts)
    if re.search(r"\bQUALIFY\b", s, re.I):
        s = "-- AVISO: QUALIFY sin traducir (usa una subconsulta con la ventana y filtra afuera)\n" + s
    return s


def main(argv=None):
    p = argparse.ArgumentParser(prog="tdkit", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("infer", "load"):
        sp = sub.add_parser(name)
        sp.add_argument("csv")
        sp.add_argument("--table", required=True)
        sp.add_argument("--delimiter", default=",")
    for name in ("lint", "ansi"):
        sp = sub.add_parser(name)
        sp.add_argument("sql")
    a = p.parse_args(argv)
    if a.cmd == "infer":
        print(infer(a.csv, a.table, a.delimiter))
    elif a.cmd == "load":
        print(load_script(a.csv, a.table, a.delimiter))
    else:
        text = open(a.sql, encoding="utf-8").read()
        if a.cmd == "ansi":
            print(to_ansi(text))
        else:
            res = lint(text)
            for n, m in res:
                print(f"{a.sql}:{n}: {m}")
            print(f"{len(res)} aviso(s)")
            return 1 if res else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
