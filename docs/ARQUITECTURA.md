# Arquitectura — Control de Ingreso Estudiantil (prototipo)

> **Alcance de la demo (4-dic-2026) — manda sobre el resto del documento:**
> - Un solo usuario: la docente Verany Ramírez Quintero (credenciales por env).
> - Un solo grupo precargado: **DÉCIMO** (19 estudiantes), solo `nombre, acudiente, celular`.
>   Generado con `scripts/extract_group.py` → `data/students.json` (ignorado en Git y en Docker).
>   En Render se sube como **Secret File** (`STUDENTS_FILE=/etc/secrets/students.json`).
> - Sin registro ni subida de Excel (quedan para después, secciones 3–4).
> - Historial en SQLite local al contenedor: se reinicia en cada deploy (aceptable para la demo).
> - Control de acceso: URL no publicada + login + `APP_MODE=test` (mensajes solo a `TEST_PHONE`).

> Estado: **v1 de la propuesta** (2026-12-03). Cambio respecto a v0: ya no se carga la
> matrícula completa del colegio; **cada docente sube su propio Excel** y solo ve sus datos.

## 1. Problema

En la I.E. Sara Ospina Grisales (Salamina) un docente registra la llegada de cada
estudiante y el acudiente recibe un WhatsApp: *"Su acudido X ingresó a la institución a las 6:52 a. m."*.
Es un prototipo para demostración en ambiente de pruebas.

## 2. Principios de protección de datos (Ley 1581 de 2012)

1. **Minimización:** el docente sube solo su grupo; se guardan solo nombre, grupo, acudiente,
   teléfono y (opcional) documento. Nada de EPS, notas ni retiros. El archivo Excel **no se guarda**:
   se lee en memoria y se descarta.
2. **Aislamiento por docente:** cada registro tiene `owner_id`; un docente nunca ve datos de otro.
3. **Modo pruebas:** con `APP_MODE=test` **ningún mensaje va al acudiente real**; va al
   *número de pruebas* que el docente configura en su perfil. La app no arranca en `test` sin
   esta regla activa, y la UI muestra un aviso visible "MODO PRUEBAS → mensajes a +57…".
4. **Acceso controlado:** registro solo con **código de invitación** (`INVITE_CODE`); sin él,
   nadie externo puede crear cuenta aunque conozca la URL.
5. **Borrado:** botón "Eliminar mis datos" (borra estudiantes, ingresos y mensajes del docente)
   y purga automática opcional tras N días (`DATA_RETENTION_DAYS`).
6. El Excel original y los `.env` nunca van a Git (ver `.gitignore`).

## 3. Formato del Excel de entrada

El importador acepta dos formatos:

**a) Matrícula oficial** (`MATRICULA CON TELEFONO ACTUALIZADO-…xlsx`, hoja con bloques por grado):
fila título (`OCTAVO AÑO 2026 DIRECTORA DE GRUPO …`) + fila encabezado que empieza con `#` +
estudiantes. Columnas por índice: 1 documento, 2 tipo doc, 3 nombre, 4 estado, 6 grupo,
10 acudiente, 13 teléfono, 14 modalidad. Solo `ESTADO = Matriculado(a)`.
Al subirlo, la app muestra los grupos detectados y **el docente elige cuál(es) importar**.

**b) Plantilla simple** (descargable desde la app): `nombre | grupo | acudiente | telefono`.

Normalización: grupos (`CLEI 2SAB` → `CLEI 2 SAB`), teléfonos a E.164 (`+57XXXXXXXXXX`),
celdas con dos números separados por `-` → dos teléfonos. Datos del archivo de referencia
(30-ene-2026): 270 matriculados, un grupo por grado, ~25 % sin teléfono (se marcan "sin teléfono").

## 4. Arquitectura (un solo servicio)

```
 Docente (celular / navegador)
        │ HTTPS
        ▼
┌──────────────────────────────────┐        ┌──────────────────────────────┐
│ FastAPI + Jinja2 + HTMX (Docker) │ ─────▶ │ Notifier (proveedor elegible)│──▶ WhatsApp
│ - registro (código invitación)   │        │  console | twilio | callmebot│
│ - login / perfil (nº de pruebas) │        └──────────────────────────────┘
│ - subir Excel → elegir grupo     │
│ - lista por grupo + botón Llegó  │        ┌──────────────────────────────┐
│ - reporte CSV por fecha          │ ─────▶ │ SQLite (local) / Postgres    │
│ - eliminar mis datos             │        │ (Render)                     │
└──────────────────────────────────┘        └──────────────────────────────┘
```

### Stack
Python 3.12 · FastAPI · SQLAlchemy 2 · Jinja2 + HTMX · openpyxl · passlib[bcrypt] · httpx.

### Modelo de datos
```
users        (id, email, password_hash, full_name, test_phone_e164, created_at)
groups       (id, owner_id, name, shift)
students     (id, owner_id, group_id, full_name, doc_number NULL, guardian_name, active)
phones       (id, student_id, phone_e164)
attendance   (id, owner_id, student_id, arrived_at)          -- único por (student_id, fecha)
notifications(id, attendance_id, to_e164, intended_e164, provider, provider_id, status, error)
```
`intended_e164` = teléfono real del acudiente; `to_e164` = a dónde se envió de verdad
(en modo pruebas, el número de pruebas del docente). Así se ve que la redirección funcionó.

### Flujo
1. Docente se registra con código de invitación → configura su número de pruebas.
2. Sube Excel → ve grupos detectados → importa uno → ve resumen (N estudiantes, M sin teléfono).
3. Filtra grupo → pulsa **Llegó** → se guarda la hora (`America/Bogota`) → se envía WhatsApp.
4. La fila muestra "✔ 6:52 a. m. · enviado a +57… (pruebas)". Marcar de nuevo no reenvía.
5. Reporte CSV por rango de fechas (nombre, grupo, hora; sin teléfonos ni documentos).

## 5. Envío de WhatsApp — proveedores para pruebas sin costo

Interfaz `Notifier.send(to_e164, text) -> result`, proveedor por `NOTIFIER=`:

| Proveedor | Costo | Para qué sirve | Limitaciones |
|-----------|-------|----------------|--------------|
| `console` | 0 | desarrollo y tests | no envía nada |
| `callmebot` | 0 | **demo a tu propio número** (ideal para "me llegue a mí") | solo envía al número que activó su apikey; uso personal; servicio de terceros sin SLA |
| `twilio` (WhatsApp Sandbox) | 0 con el crédito de la cuenta trial | demo "seria", la misma API que usarías en producción | cada destinatario debe enviar `join <código>`; mensajes libres solo dentro de 24 h desde el último mensaje del destinatario (fuera de eso, plantillas del sandbox); remitente es el número compartido de Twilio |

Producción real (fuera de alcance): número propio + plantilla aprobada por Meta (Twilio o
WhatsApp Cloud API directa), con costo por mensaje.

## 6. Despliegue en ambiente controlado

- Render Web Service (Docker) + Postgres. URL no publicada, registro con `INVITE_CODE`,
  `APP_MODE=test`, HTTPS por defecto.
- Opcional para más cierre: Basic Auth delante de toda la app (`BASIC_AUTH_USER/PASS`).
- Recomendación: cargar **un solo grupo**, con autorización del colegio, y usar "Eliminar mis datos" al terminar la demo.
- Alternativa aún más cerrada: correr el contenedor en tu PC y no desplegar.

## 7. Estructura de carpetas

```
app/
  main.py  config.py  db.py  models.py  auth.py
  importer.py        # parser matrícula oficial + plantilla simple
  notifier/          # base.py, console.py, twilio.py, callmebot.py
  routes/            # auth, students, attendance, reports, profile
  templates/  static/
tests/               # solo datos ficticios
Dockerfile  requirements.txt  .env.example
```

## 8. Decisiones

| Tema | Decisión |
|------|----------|
| Stack | Python + FastAPI + Jinja2 + HTMX |
| Datos | Cada docente sube su Excel; aislamiento por `owner_id`; archivo no se guarda |
| Usuarios | Autorregistro de docentes con código de invitación (sin rol admin en el MVP) |
| Mensajes | Modo pruebas: siempre al número de pruebas del docente |
| MVP | Registro/login, subir Excel + elegir grupo, botón Llegó + WhatsApp, CSV por fecha, borrar mis datos, Docker, Render |
| Fuera del MVP | Registro de salida, panel admin, plantillas aprobadas por Meta |

## 9. Forma de trabajo con agentes

- **Orquestador** (sesión principal, modelo más potente): diseña, divide en tareas con
  criterios de aceptación, revisa diffs y resuelve dudas. No escribe el grueso del código.
- **`dev`** (`.claude/agents/dev.md`, Sonnet): implementa *una* tarea acotada y corre tests.
  Si está bloqueado, **para y devuelve `BLOQUEADO: <pregunta>`**; el orquestador responde y lo reanuda.
- **`tester`** (`.claude/agents/tester.md`, Haiku): corre tests/lint y reporta fallos, sin editar.
- Ahorro de tokens: tareas pequeñas con archivos indicados, reportes cortos.
