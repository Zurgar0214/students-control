import hashlib
import json
from dataclasses import dataclass, field


@dataclass
class Student:
    key: str
    name: str
    group: str
    guardian: str
    phones: list = field(default_factory=list)


def student_key(group: str, name: str) -> str:
    return hashlib.sha1(f"{group}|{name}".encode("utf-8")).hexdigest()[:10]


def load_students(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    out = {}
    for d in data:
        name = str(d.get("name", "")).strip()
        group = str(d.get("group", "")).strip()
        if not name:
            continue
        s = Student(student_key(group, name), name, group,
                    str(d.get("guardian") or "").strip(), list(d.get("phones") or []))
        out[s.key] = s
    return out


def mask_phone(phone: str) -> str:
    if not phone:
        return "sin celular"
    if phone.startswith("+57") and len(phone) == 13:
        n = phone[3:]
        return f"+57 {n[0]}** *** {n[-4:]}"
    return f"{phone[:3]}*** {phone[-4:]}"
