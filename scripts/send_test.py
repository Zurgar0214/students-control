"""Envía un WhatsApp de prueba a cada número de TEST_PHONE usando el proveedor de NOTIFIER.

Uso (desde la raíz del proyecto, con .env configurado):
    python scripts/send_test.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.notifier import build_notifier  # noqa: E402


def main() -> int:
    settings = Settings.from_env()
    notifier = build_notifier(settings)
    print(f"Proveedor: {notifier.name} | modo: {'test' if settings.is_test else 'live'}")
    failures = 0
    for phone in settings.test_phones:
        ok, pid, err = notifier.send(phone, "[PRUEBA] Control de ingreso: conexión con WhatsApp OK.")
        print(f"  {phone[:6]}****{phone[-2:]}: {'ENVIADO ' + (pid or '') if ok else 'ERROR ' + str(err)}")
        failures += not ok
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
