import csv
import io
import logging
import os
import secrets
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import db
from .config import Settings
from .notifier import build_notifier
from .students import load_students, mask_phone

BASE = Path(__file__).parent
log = logging.getLogger("app")


def create_app(settings: Settings = None, notifier=None) -> FastAPI:
    settings = settings or Settings.from_env()
    notifier = notifier or build_notifier(settings)
    students = load_students(settings.students_file)
    groups = sorted({s.group for s in students.values()})
    db.init_db(settings.database_path)

    app = FastAPI(title="Control de ingreso")
    app.add_middleware(SessionMiddleware, secret_key=settings.secret_key,
                       https_only=settings.cookie_secure, same_site="lax",
                       max_age=60 * 60 * 12)
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
    templates = Jinja2Templates(directory=BASE / "templates")

    # ---------- helpers ----------
    def ctx(request, **extra):
        banner = None
        if settings.is_test:
            banner = ("MODO PRUEBAS: los mensajes llegan a "
                      + ", ".join(mask_phone(p) for p in settings.test_phones))
        return dict(request=request, school=settings.school_name,
                    teacher=settings.display_name, banner=banner, **extra)

    def render(request, name, status_code=200, **extra):
        return templates.TemplateResponse(request, name, ctx(request, **extra),
                                          status_code=status_code)

    def logged(request) -> bool:
        return bool(request.session.get("user"))

    def need_login(request):
        if request.headers.get("HX-Request"):
            return Response(status_code=401, headers={"HX-Redirect": "/login"})
        return RedirectResponse("/login", status_code=303)

    def attendance_state(conn, att):
        """None si no hay ingreso; si no, dict con hora y estado de mensaje."""
        if att is None:
            return None
        rows = conn.execute("SELECT to_phone, status FROM notifications "
                            "WHERE attendance_id=? ORDER BY id", (att["id"],)).fetchall()
        last = {r["to_phone"]: r["status"] for r in rows}
        if not last:
            msg = "none"
        elif "failed" in last.values():
            msg = "failed"
        else:
            msg = "sent"
        arrived = datetime.fromisoformat(att["arrived_at"])
        return {"time": db.fmt_time(arrived), "msg": msg, "last": last}

    def row_ctx(conn, student, day):
        att = conn.execute("SELECT * FROM attendance WHERE student_key=? AND day=?",
                           (student.key, day)).fetchone()
        st = attendance_state(conn, att)
        return {"s": student, "state": st,
                "phone": mask_phone(student.phones[0]) if student.phones else "sin celular"}

    def targets(student):
        if settings.is_test:
            first = student.phones[0] if student.phones else None
            return [(p, first) for p in settings.test_phones]
        return [(p, p) for p in student.phones]

    def sms_text(student, moment):
        # SMS: corto y sin tildes (GSM-7) para caber en un solo segmento y gastar 1 SMS
        import unicodedata
        hora = db.fmt_time(moment).replace(" a. m.", "am").replace(" p. m.", "pm")
        t = (f"{settings.school_name}: su hijo(a) {student.name} llego a clase a las "
             f"{hora}. Prof. {settings.display_name}")
        # La cuenta de prueba de Twilio ya antepone "Sent from your Twilio trial account"
        return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()

    def message(student, moment):
        if settings.notifier in ("twilio_sms", "infobip_sms"):
            return sms_text(student, moment)
        saludo = f"Estimado(a) {student.guardian}:" if student.guardian else "Estimado(a) acudiente:"
        text = (f"{saludo} La {settings.school_name} le informa que su hijo(a) {student.name} "
                f"llegó a clase hoy {db.fmt_date(moment)} a las {db.fmt_time(moment)}, "
                f"con la docente {settings.display_name}.")
        return ("[PRUEBA] " + text) if settings.is_test else text

    # ---------- rutas ----------
    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request):
        if logged(request):
            return RedirectResponse("/", status_code=303)
        return render(request, "login.html", error=None)

    @app.post("/login")
    def login(request: Request, username: str = Form(""), password: str = Form("")):
        ok_u = secrets.compare_digest(username.encode(), settings.username.encode())
        ok_p = secrets.compare_digest(password.encode(), settings.password.encode())
        if ok_u and ok_p:
            request.session["user"] = settings.username
            return RedirectResponse("/", status_code=303)
        return render(request, "login.html", status_code=401,
                      error="Usuario o contraseña incorrectos")

    @app.post("/logout")
    def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        if not logged(request):
            return need_login(request)
        day = db.now().date().isoformat()
        conn = db.connect(settings.database_path)
        try:
            rows = [row_ctx(conn, s, day)
                    for s in sorted(students.values(), key=lambda x: (x.group, x.name))]
        finally:
            conn.close()
        now = db.now()
        dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                 "septiembre", "octubre", "noviembre", "diciembre"]
        today_long = f"{dias[now.weekday()]} {now.day} de {meses[now.month - 1]}"
        return render(request, "index.html", rows=rows, groups=groups,
                      today=db.fmt_date(now), today_long=today_long,
                      arrived=sum(1 for r in rows if r["state"]))

    @app.post("/arrive/{key}", response_class=HTMLResponse)
    def arrive(request: Request, key: str):
        if not logged(request):
            return need_login(request)
        student = students.get(key)
        if student is None:
            raise HTTPException(404, "Estudiante no encontrado")
        moment = db.now()
        day = moment.date().isoformat()
        conn = db.connect(settings.database_path)
        try:
            conn.execute("INSERT OR IGNORE INTO attendance(student_key, student_name, "
                         "group_name, day, arrived_at) VALUES (?,?,?,?,?)",
                         (key, student.name, student.group, day, moment.isoformat()))
            conn.commit()
            att = conn.execute("SELECT * FROM attendance WHERE student_key=? AND day=?",
                               (key, day)).fetchone()
            state = attendance_state(conn, att)
            arrived = datetime.fromisoformat(att["arrived_at"])
            last = state["last"]
            for to, intended in targets(student):
                if last.get(to) == "sent":
                    continue
                try:
                    ok, pid, err = notifier.send(to, message(student, arrived), variables={
                        "student": student.name, "guardian": student.guardian or "acudiente",
                        "date": db.fmt_date(arrived), "time": db.fmt_time(arrived),
                        "school": settings.school_name, "teacher": settings.display_name})
                except Exception as e:  # noqa: BLE001
                    ok, pid, err = False, None, f"{type(e).__name__}: {e}"[:300]
                conn.execute(
                    "INSERT INTO notifications(attendance_id, to_phone, intended_phone, "
                    "provider, provider_id, status, error, created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (att["id"], to, intended, notifier.name, pid,
                     "sent" if ok else "failed", err, moment.isoformat()))
                conn.commit()
            ctxd = row_ctx(conn, student, day)
        finally:
            conn.close()
        return render(request, "_row.html", **ctxd)

    def fetch_report(start: str, end: str):
        try:
            d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
        except ValueError:
            raise HTTPException(400, "Fechas inválidas, use AAAA-MM-DD")
        conn = db.connect(settings.database_path)
        try:
            atts = conn.execute(
                "SELECT * FROM attendance WHERE day BETWEEN ? AND ? "
                "ORDER BY day, arrived_at", (d1.isoformat(), d2.isoformat())).fetchall()
            out = []
            for a in atts:
                st = attendance_state(conn, a)
                label = {"sent": "enviado", "failed": "error", "none": "sin mensaje"}[st["msg"]]
                dt = datetime.fromisoformat(a["arrived_at"])
                out.append([dt.strftime("%d/%m/%Y"), db.fmt_time(dt), a["student_name"],
                            a["group_name"], label])
            return out
        finally:
            conn.close()

    @app.get("/report", response_class=HTMLResponse)
    def report(request: Request):
        if not logged(request):
            return need_login(request)
        today = db.now().date().isoformat()
        return render(request, "report.html", today=today)

    @app.get("/report.csv")
    def report_csv(request: Request, start: str = "", end: str = ""):
        if not logged(request):
            return need_login(request)
        rows = fetch_report(start, end)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["fecha", "hora", "estudiante", "grupo", "estado_mensaje"])
        w.writerows(rows)
        return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition":
                                 f'attachment; filename="ingresos_{start}_{end}.csv"'})

    return app


# uvicorn app.main:app necesita `app` a nivel de módulo (los tests lo omiten con esta variable)
app = None if os.environ.get("APP_SKIP_AUTOCREATE") == "1" else create_app()
