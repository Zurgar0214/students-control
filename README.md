# Control de ingreso estudiantil (demo)

Una docente, un grupo precargado desde un JSON, botón "Llegó" que envía un WhatsApp con la hora.

## Correr local

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # edita usuario, clave, SECRET_KEY y TEST_PHONE
uvicorn app.main:app --reload   # http://localhost:8000
pytest -q
```

`data/students.json` (no se commitea): `[{"name": "...", "group": "DECIMO", "guardian": "...", "phones": ["+573001234567"]}]`

En `APP_MODE=test` todos los mensajes llegan a `TEST_PHONE`, nunca al acudiente. `TEST_PHONE` admite varios números E.164 separados por coma (`+573001111111,+573002222222`): cada ingreso envía un mensaje a cada uno. Con `NOTIFIER=console` solo se escriben en el log.

## Enviar WhatsApp de verdad

- **CallMeBot** (gratis, solo a tu propio número): activa el bot según su web, luego `NOTIFIER=callmebot` y `CALLMEBOT_APIKEY=...`.
- **Twilio Sandbox**: `NOTIFIER=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` (y `TWILIO_WHATSAPP_FROM`, por defecto el número del sandbox). El destino debe haberse unido al sandbox.

## Desplegar en Render

1. Nuevo **Web Service** desde el repo, entorno **Docker**.
2. Variables: las de `.env.example` (`APP_USERNAME`, `APP_PASSWORD`, `SECRET_KEY`, `TEST_PHONE`, `NOTIFIER`...), más `COOKIE_SECURE=true`.
3. En **Secret Files** sube `students.json` y pon `STUDENTS_FILE=/etc/secrets/students.json`.
4. Salud: `/healthz`.

Aviso: el disco del plan free de Render es efímero; el historial de ingresos (SQLite) se reinicia en cada deploy o reinicio.
