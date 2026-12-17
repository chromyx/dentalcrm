"""WhatsApp through Meta's WhatsApp Cloud API (about $0.02 a message to Albania; the owner's choice, 2026-12-10).
N1: the automatic messages themselves are planned and sent by apps/clinic/messaging.py; this only sends one approved
template. The templates (Utility) are created by the owner in WhatsApp Manager, under the same name in each language
used (sq, it, en). Tests never reach Meta (only the test provider is used without MESSAGES_LIVE)."""

from apps.marketing import meta


def send_template(config, phone, template, params, language="sq"):
    """Send one approved template message; returns Meta's message ID or raises meta.MetaError."""
    payload = {
        "messaging_product": "whatsapp", "to": "".join(ch for ch in phone if ch.isdigit()), "type": "template",
        "template": {"name": template, "language": {"code": language},
                     "components": [{"type": "body", "parameters": [{"type": "text", "text": str(p)} for p in params]}]},
    }
    answer = meta.post(f"{config.phone_number_id}/messages", config.token, payload)
    messages = answer.get("messages") if isinstance(answer, dict) else None
    provider_id = messages[0].get("id") if isinstance(messages, list) and messages and isinstance(messages[0], dict) else None
    if not isinstance(provider_id, str) or not provider_id.strip() or len(provider_id) > 120 or "\x00" in provider_id:
        raise meta.MetaError("Meta answered without a usable message ID.", status="unknown")
    return provider_id
