import json
import logging

import httpx

log = logging.getLogger("notifier")


class Notifier:
    name = "base"

    def send(self, to_e164: str, text: str, variables=None):
        """Devuelve (ok, provider_id | None, error | None)."""
        raise NotImplementedError


class ConsoleNotifier(Notifier):
    name = "console"

    def send(self, to_e164, text, variables=None):
        log.warning("[console] a %s: %s", to_e164, text)
        return True, "console", None


class CallMeBotNotifier(Notifier):
    name = "callmebot"

    def __init__(self, apikey: str):
        self.apikey = apikey

    def send(self, to_e164, text, variables=None):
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

    def __init__(self, sid: str, token: str, from_: str, api_key: str = "", api_secret: str = "",
                 content_sid: str = "", content_vars: str = "", sms: bool = False):
        self.sid, self.from_, self.sms = sid, from_, sms
        if sms:
            self.name = "twilio_sms"
        # Plantilla de Twilio (HX...): obligatoria en el remitente de prueba nuevo (error 21654)
        self.content_sid, self.content_vars = content_sid, content_vars
        # API Key (SK...) + secret si están; si no, Account SID + Auth Token
        use_key = api_key.startswith("SK") and api_secret
        self.auth = (api_key, api_secret) if use_key else (sid, token)

    def send(self, to_e164, text, variables=None):
        if self.sms:
            data = {"From": self.from_, "To": to_e164, "Body": text}
        else:
            data = {"From": self.from_, "To": "whatsapp:" + to_e164}
        if not self.sms and self.content_sid:
            data["ContentSid"] = self.content_sid
            if self.content_vars:
                tpl = json.loads(self.content_vars)
                data["ContentVariables"] = json.dumps(
                    {k: str(v).format(**(variables or {})) for k, v in tpl.items()}, ensure_ascii=False)
        elif not self.sms:
            data["Body"] = text
        try:
            r = httpx.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{self.sid}/Messages.json",
                data=data,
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


class MetaNotifier(Notifier):
    """WhatsApp Cloud API de Meta. Texto libre solo dentro de las 24 h desde el último
    mensaje del destinatario al número; fuera de esa ventana Meta responde error 131047."""
    name = "meta"

    def __init__(self, token: str, phone_number_id: str, version: str = "v23.0"):
        self.token, self.phone_id, self.version = token, phone_number_id, version

    def send(self, to_e164, text, variables=None):
        try:
            r = httpx.post(
                f"https://graph.facebook.com/{self.version}/{self.phone_id}/messages",
                headers={"Authorization": f"Bearer {self.token}"},
                json={"messaging_product": "whatsapp", "to": to_e164.lstrip("+"),
                      "type": "text", "text": {"body": text}},
                timeout=15,
            )
        except Exception as e:  # noqa: BLE001
            return False, None, f"{type(e).__name__}: {e}"[:300]
        if r.status_code == 200:
            try:
                return True, r.json()["messages"][0]["id"], None
            except (ValueError, KeyError, IndexError):
                return True, None, None
        return False, None, f"HTTP {r.status_code}: {r.text[:300]}"


class InfobipNotifier(Notifier):
    """Infobip: WhatsApp (remitente compartido de prueba) o SMS. Auth: 'App <API key>'."""

    def __init__(self, base_url: str, api_key: str, channel: str, sender: str):
        base = base_url.strip().rstrip("/")
        self.base = base if base.startswith("http") else "https://" + base
        self.api_key, self.channel, self.sender = api_key, channel, sender
        self.name = f"infobip_{channel}"

    def send(self, to_e164, text, variables=None):
        to = to_e164.lstrip("+")
        if self.channel == "wa":
            url = f"{self.base}/whatsapp/1/message/text"
            body = {"from": self.sender, "to": to, "content": {"text": text}}
        else:
            url = f"{self.base}/sms/2/text/advanced"
            body = {"messages": [{"from": self.sender, "destinations": [{"to": to}], "text": text}]}
        try:
            r = httpx.post(url, json=body, timeout=15, headers={
                "Authorization": f"App {self.api_key}", "Accept": "application/json"})
        except Exception as e:  # noqa: BLE001
            return False, None, f"{type(e).__name__}: {e}"[:300]
        if r.status_code != 200:
            return False, None, f"HTTP {r.status_code}: {r.text[:300]}"
        try:
            data = r.json()
            msg = data["messages"][0] if "messages" in data else data
            status = msg.get("status", {})
        except (ValueError, KeyError, IndexError):
            return True, None, None
        if status.get("groupName") in ("REJECTED", "UNDELIVERABLE"):
            return False, msg.get("messageId"), f"{status.get('name')}: {status.get('description')}"[:300]
        return True, msg.get("messageId"), None


def build_notifier(settings) -> Notifier:
    if settings.notifier in ("infobip_wa", "infobip_sms"):
        ch = settings.notifier.split("_")[1]
        sender = settings.infobip_wa_from if ch == "wa" else settings.infobip_sms_from
        return InfobipNotifier(settings.infobip_base_url, settings.infobip_api_key, ch, sender)
    if settings.notifier == "meta":
        return MetaNotifier(settings.meta_token, settings.meta_phone_id, settings.meta_version)
    if settings.notifier == "callmebot":
        return CallMeBotNotifier(settings.callmebot_apikey)
    if settings.notifier == "twilio_sms":
        return TwilioNotifier(settings.twilio_sid, settings.twilio_token, settings.twilio_sms_from,
                              settings.twilio_api_key, settings.twilio_api_secret, sms=True)
    if settings.notifier == "twilio":
        return TwilioNotifier(settings.twilio_sid, settings.twilio_token, settings.twilio_from,
                              settings.twilio_api_key, settings.twilio_api_secret,
                              settings.twilio_content_sid, settings.twilio_content_vars)
    return ConsoleNotifier()
