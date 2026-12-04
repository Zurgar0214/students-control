import os
import re
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

E164 = re.compile(r"^\+\d{8,15}$")


class ConfigError(Exception):
    pass


@dataclass
class Settings:
    username: str
    password: str
    display_name: str
    secret_key: str
    school_name: str
    students_file: str
    database_path: str
    app_mode: str
    test_phone: str
    notifier: str
    callmebot_apikey: str
    twilio_sid: str
    twilio_token: str
    twilio_from: str
    cookie_secure: bool
    twilio_api_key: str = ""     # SK... (alternativa al Auth Token)
    twilio_api_secret: str = ""

    @property
    def test_phones(self) -> list:
        return [p.strip() for p in self.test_phone.split(",") if p.strip()]

    @property
    def is_test(self) -> bool:
        return self.app_mode == "test"

    @classmethod
    def from_env(cls) -> "Settings":
        g = lambda k, d="": (os.environ.get(k) or d).strip()  # noqa: E731
        s = cls(
            username=g("APP_USERNAME"),
            password=g("APP_PASSWORD"),
            display_name=g("APP_DISPLAY_NAME", "Docente"),
            secret_key=g("SECRET_KEY"),
            school_name=g("SCHOOL_NAME", "I.E. Sara Ospina Grisales"),
            students_file=g("STUDENTS_FILE", "data/students.json"),
            database_path=g("DATABASE_PATH", "attendance.db"),
            app_mode=g("APP_MODE", "test").lower(),
            test_phone=g("TEST_PHONE"),
            notifier=g("NOTIFIER", "console").lower(),
            callmebot_apikey=g("CALLMEBOT_APIKEY"),
            twilio_sid=g("TWILIO_ACCOUNT_SID"),
            twilio_token=g("TWILIO_AUTH_TOKEN"),
            twilio_from=g("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886"),
            cookie_secure=g("COOKIE_SECURE", "false").lower() in ("1", "true", "yes"),
            twilio_api_key=g("TWILIO_API_KEY_SID"),
            twilio_api_secret=g("TWILIO_API_KEY_SECRET"),
        )
        s.validate()
        return s

    def validate(self) -> None:
        for name, val in (("APP_USERNAME", self.username), ("APP_PASSWORD", self.password),
                          ("SECRET_KEY", self.secret_key)):
            if not val:
                raise ConfigError(f"Falta {name}")
        if self.app_mode not in ("test", "live"):
            raise ConfigError("APP_MODE debe ser test o live")
        if self.is_test and (not self.test_phones
                             or not all(E164.match(p) for p in self.test_phones)):
            raise ConfigError("APP_MODE=test requiere TEST_PHONE: uno o varios números E.164 "
                              "separados por coma (+573001234567)")
        if self.notifier not in ("console", "callmebot", "twilio"):
            raise ConfigError("NOTIFIER debe ser console, callmebot o twilio")
        if self.notifier == "callmebot" and not self.callmebot_apikey:
            raise ConfigError("NOTIFIER=callmebot requiere CALLMEBOT_APIKEY")
        if self.notifier == "twilio":
            if not self.twilio_sid.startswith("AC"):
                raise ConfigError("TWILIO_ACCOUNT_SID debe ser el Account SID (empieza por AC). "
                                  "Si tienes una API Key (SK...), ponla en TWILIO_API_KEY_SID")
            if self.twilio_api_key and not self.twilio_api_key.startswith("SK") and not self.twilio_token:
                raise ConfigError("TWILIO_API_KEY_SID debe empezar por SK (es la API Key, no el Account SID)")
            if not (self.twilio_token or (self.twilio_api_key.startswith("SK") and self.twilio_api_secret)):
                raise ConfigError("NOTIFIER=twilio requiere TWILIO_AUTH_TOKEN, o bien "
                                  "TWILIO_API_KEY_SID + TWILIO_API_KEY_SECRET")
            if not self.twilio_from.startswith("whatsapp:+"):
                raise ConfigError("TWILIO_WHATSAPP_FROM debe tener la forma whatsapp:+17372212163")
