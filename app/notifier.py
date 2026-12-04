import logging

import httpx

log = logging.getLogger("notifier")


class Notifier:
    name = "base"

    def send(self, to_e164: str, text: str):
        """Devuelve (ok, provider_id | None, error | None)."""
        raise NotImplementedError


class ConsoleNotifier(Notifier):
    name = "console"

    def send(self, to_e164, text):
        log.warning("[console] a %s: %s", to_e164, text)
        return True, "console", None


class CallMeBotNotifier(Notifier):
    name = "callmebot"

    def __init__(self, apikey: str):
        self.apikey = apikey

    def send(self, to_e164, text):
        try:
            r = httpx.get(
                "https://api.callmebot.com/whatsapp.php",
                params={"phone": to_e164, "text": text, "apikey": self.apikey},
                timeout=15,
            )
        except Exception as e:  # noqa: BLE001
            return False, None, f"{type(e).__name__}: {e}"[:300]
        if r.status_code == 200 and "ERROR" not in r.text:
            return True, None, None
        return False, None, f"HTTP {r.status_code}: {r.text[:200]}"


class TwilioNotifier(Notifier):
    name = "twilio"

    def __init__(self, sid: str, token: str, from_: str, api_key: str = "", api_secret: str = ""):
        self.sid, self.from_ = sid, from_
        # API Key (SK...) + secret si están; si no, Account SID + Auth Token
        use_key = api_key.startswith("SK") and api_secret
        self.auth = (api_key, api_secret) if use_key else (sid, token)

    def send(self, to_e164, text):
        try:
            r = httpx.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{self.sid}/Messages.json",
                data={"From": self.from_, "To": "whatsapp:" + to_e164, "Body": text},
                auth=self.auth,
                timeout=15,
            )
        except Exception as e:  # noqa: BLE001
            return False, None, f"{type(e).__name__}: {e}"[:300]
        if r.status_code == 201:
            try:
                return True, r.json().get("sid"), None
            except ValueError:
                return True, None, None
        return False, None, f"HTTP {r.status_code}: {r.text[:200]}"


def build_notifier(settings) -> Notifier:
    if settings.notifier == "callmebot":
        return CallMeBotNotifier(settings.callmebot_apikey)
    if settings.notifier == "twilio":
        return TwilioNotifier(settings.twilio_sid, settings.twilio_token, settings.twilio_from,
                              settings.twilio_api_key, settings.twilio_api_secret)
    return ConsoleNotifier()
