"""Extrae de la matrícula oficial SOLO nombre, acudiente y celular(es) de los grupos de un director.

Uso:
    python scripts/extract_group.py <matricula.xlsx> "VERANY RAMIREZ" data/students.json

El JSON resultante contiene datos personales: está en .gitignore y NO se commitea.
No imprime datos de estudiantes, solo conteos.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

import openpyxl

COL_NAME, COL_STATUS, COL_GROUP, COL_GUARDIAN, COL_PHONE = 3, 4, 6, 10, 13


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().upper()


def phones(raw) -> list[str]:
    if raw in (None, ""):
        return []
    out = []
    for part in re.split(r"[-/;,]", str(raw)):
        digits = re.sub(r"\D", "", part)
        if len(digits) == 12 and digits.startswith("57"):
            digits = digits[2:]
        if len(digits) == 10 and digits.startswith("3"):
            out.append("+57" + digits)
    return out


def main(xlsx: str, director: str, out_path: str) -> None:
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    target = norm(director)
    in_block = False
    students = []
    for row in ws.iter_rows(values_only=True):
        row = row[:16]
        title = row[2]
        if isinstance(title, str) and "DIRECTOR" in title.upper():
            in_block = target in norm(title)
            continue
        if not in_block or not isinstance(row[0], (int, float)):
            continue
        if str(row[COL_STATUS] or "").strip() != "Matriculado(a)":
            continue
        students.append({
            "name": re.sub(r"\s+", " ", str(row[COL_NAME])).strip().title(),
            "group": norm(row[COL_GROUP] or ""),
            "guardian": re.sub(r"\s+", " ", str(row[COL_GUARDIAN] or "")).strip().title(),
            "phones": phones(row[COL_PHONE]),
        })
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(students, ensure_ascii=False, indent=1), encoding="utf-8")
    groups = sorted({s["group"] for s in students})
    no_phone = sum(1 for s in students if not s["phones"])
    print(f"{len(students)} estudiantes, grupos={groups}, sin celular={no_phone} -> {out_path}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
