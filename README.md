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

Prueba rápida de cualquier proveedor (envía 1 mensaje a cada `TEST_PHONE`): `python scripts/send_test.py`.

- **Infobip WhatsApp — probado y funcionando** (prueba gratuita de 14 días):
  `NOTIFIER=infobip_wa`, `INFOBIP_BASE_URL=xxxxx.api.infobip.com`, `INFOBIP_API_KEY=...`,
  `INFOBIP_WA_FROM=447860088970` (remitente compartido de prueba que muestre tu portal).
  Antes de recibir, el número destino debe enviar por WhatsApp la **palabra clave** de tu cuenta
  (portal → Configuración de tráfico entrante → Palabras clave) al remitente. Si no, Infobip acepta
  el envío pero queda `UNDELIVERABLE`. La prueba solo entrega al número registrado en Infobip.
- **Infobip SMS**: `NOTIFIER=infobip_sms` (texto corto sin tildes), `INFOBIP_SMS_FROM` opcional.
- **Meta WhatsApp Cloud API**: `NOTIFIER=meta`, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`. Texto libre
  solo si el destino escribió al número de prueba en las últimas 24 h; token temporal de 24 h.
- **Twilio WhatsApp**: el remitente de prueba nuevo exige plantillas (`TWILIO_CONTENT_SID`, error 21654);
  no sirve para texto libre en cuenta trial. **Twilio SMS**: `NOTIFIER=twilio_sms` + `TWILIO_SMS_FROM`
  (requiere número Twilio, Geo permissions para Colombia y destinos verificados).
- **CallMeBot**: `NOTIFIER=callmebot`, `CALLMEBOT_APIKEY` (gratis, solo a tu número; a veces sin cupo).

## Desplegar en Render

1. Nuevo **Web Service** desde el repo, entorno **Docker**.
2. Variables: las de `.env.example` (`APP_USERNAME`, `APP_PASSWORD`, `SECRET_KEY`, `TEST_PHONE`, `NOTIFIER`...), más `COOKIE_SECURE=true`.
3. En **Secret Files** sube `students.json` y pon `STUDENTS_FILE=/etc/secrets/students.json`.
4. Salud: `/healthz`.

Aviso: el disco del plan free de Render es efímero; el historial de ingresos (SQLite) se reinicia en cada deploy o reinicio.
