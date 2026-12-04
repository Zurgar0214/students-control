# CLAUDE.md

Guía para Claude Code (y cualquier colaborador) en este repositorio.

## Qué es

Prototipo de **control de ingreso estudiantil** para la I.E. Sara Ospina Grisales (Salamina, Caldas).
Un docente se registra (con código de invitación), **sube el Excel de su propio grupo**, filtra,
pulsa **"Llegó"** sobre un estudiante y se envía un **WhatsApp** con la hora de ingreso.
En modo pruebas el mensaje llega al número de pruebas del docente, nunca al acudiente real.
Es una demo funcional, no producción.

**Alcance actual (demo 4-dic-2026):** un solo usuario (la docente de DÉCIMO), grupo precargado
desde `data/students.json` (generado con `scripts/extract_group.py`, nunca en Git ni en la imagen),
sin registro ni subida de Excel. Ver el recuadro al inicio de la arquitectura.

Arquitectura completa y decisiones: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## Stack

- Python 3.12 · FastAPI · SQLAlchemy 2 · Jinja2 + HTMX (sin build de frontend)
- SQLite en local, Postgres en despliegue (`DATABASE_URL`)
- WhatsApp detrás de la interfaz `Notifier`: `console` (dev), `callmebot` (gratis, a tu propio número),
  `twilio` (Sandbox)
- Docker → GitHub → Render

## Comandos (objetivo; se irán confirmando al crear el código)

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload                                    # http://localhost:8000
pytest
docker build -t students-control . ; docker run -p 8000:8000 --env-file .env students-control
```

## Reglas del proyecto

- **Datos personales de menores.** El Excel de `students-list/` NUNCA se commitea ni se copia
  a fixtures, tests, logs o issues. Tests solo con datos ficticios.
- El Excel subido se procesa **en memoria y no se guarda**. Solo se persisten nombre, grupo,
  acudiente, teléfonos y documento opcional. No importar EPS, notas ni motivos de retiro.
- **Aislamiento:** toda consulta filtra por `owner_id` del docente en sesión. Sin excepciones.
- **Modo pruebas** (`APP_MODE=test`): todo mensaje va al `test_phone` del docente; se guarda
  el destino real como `intended_e164`. Nunca quitar ni saltar esta protección.
- Registro solo con `INVITE_CODE`. Debe existir "Eliminar mis datos".
- Secretos solo por variables de entorno (`.env` local, ignorado). Mantener `.env.example` al día.
- Envío de WhatsApp siempre vía `Notifier`. En dev y tests usar `NOTIFIER=console`.
- Hora siempre en zona `America/Bogota`. Teléfonos guardados en E.164 (`+57XXXXXXXXXX`).
- Un ingreso por estudiante por día; marcar de nuevo no reenvía el mensaje.
- UI en español, pensada primero para celular (el docente marca desde la puerta).
- Mantener simple: un solo servicio, sin SPA, sin colas, hasta que haga falta.

## Flujo con agentes

La sesión principal orquesta: parte el trabajo en tareas pequeñas (archivos + criterios de aceptación)
y las delega al subagente `dev` (Sonnet); `tester` (Haiku) corre pruebas. Un subagente que termina con
`BLOQUEADO: ...` espera respuesta del orquestador, que lo reanuda con SendMessage. Detalle en
`docs/ARQUITECTURA.md` §9.

## Particularidades del Excel de matrícula

- Hoja única con **bloques por grado**: fila título (`OCTAVO AÑO 2026 DIRECTORA DE GRUPO <nombre>`)
  + fila encabezado que empieza con `#` + filas de estudiantes. El importador debe detectar bloques.
- Columnas por índice: 1 documento, 2 tipo doc, 3 nombre, 4 estado, 6 grupo, 10 acudiente,
  13 teléfono, 14 modalidad.
- `ESTADO` tiene variantes (`Retirado`, `Retirado(a)`, `Retirado@`, `Desertor(@)`…): importar solo `Matriculado(a)`.
- `GRUPO`: un grupo por grado (PREJARDIN…UNDECIMO) + `CLEI n NOC` / `CLEI n SAB`; hay errores
  como `CLEI 2SAB` → normalizar.
- `TELEFONO`: 10 dígitos, a veces dos separados por `-`; ~25 % de activos sin teléfono.
