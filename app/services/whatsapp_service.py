"""
WhatsApp notification service.

Uses Meta's official WhatsApp Business Platform Cloud API to send
notification messages to the vendor team when a ticket is created,
updated, or a developer is assigned.

SETUP REQUIRED BEFORE THIS WILL SEND REAL MESSAGES:
1. Create a Meta Business account and a WhatsApp Business App
   (developers.facebook.com -> My Apps -> Add Product -> WhatsApp).
2. Get a permanent access token and a Phone Number ID from that app.
3. Set these as environment variables (see .env.example):
      WHATSAPP_ACCESS_TOKEN
      WHATSAPP_PHONE_NUMBER_ID
4. Pre-approve a message template in Meta Business Manager if you want
   to message users outside the 24-hour session window (WhatsApp
   requires an approved template for the first message in a new
   conversation window). This service sends free-form text, which
   only works within an open 24h session — swap send_text_message()
   for send_template_message() for outbound-initiated notifications.

This module fails gracefully: if credentials are missing or the API
call fails, it logs the failure to the notification_log table instead
of crashing the request that triggered it.
"""

import os
import logging
import requests
from sqlalchemy.orm import Session

from app.models.models import NotificationLog

logger = logging.getLogger("whatsapp_service")

WHATSAPP_API_VERSION = "v20.0"
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")


class WhatsAppService:
    """Swappable notification channel. Extend/replace to add email or SMS fallback."""

    def __init__(self, db: Session):
        self.db = db
        self.base_url = (
            f"https://graph.facebook.com/{WHATSAPP_API_VERSION}/"
            f"{WHATSAPP_PHONE_NUMBER_ID}/messages"
        )

    def _configured(self) -> bool:
        return bool(WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID)

    def send_text_message(self, to_phone: str, message: str, ticket_id: int, event_type: str):
        """Send a free-form text message (only valid within a 24h open session)."""
        log_entry = NotificationLog(
            ticket_id=ticket_id,
            event_type=event_type,
            recipient_phone=to_phone,
            message_body=message,
            delivery_status="PENDING",
        )
        self.db.add(log_entry)
        self.db.flush()

        if not self._configured():
            log_entry.delivery_status = "FAILED"
            log_entry.error_message = "WhatsApp API credentials not configured (see .env.example)."
            self.db.commit()
            logger.warning("WhatsApp not configured — skipped message to %s", to_phone)
            return log_entry

        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone.replace("+", "").replace(" ", ""),
            "type": "text",
            "text": {"body": message},
        }
        headers = {
            "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
            "Content-Type": "application/json",
        }

        try:
            resp = requests.post(self.base_url, json=payload, headers=headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            messages = data.get("messages") or []
            log_entry.whatsapp_message_id = messages[0].get("id") if messages else None
            log_entry.delivery_status = "SENT"
        except requests.RequestException as exc:
            # Network error / non-2xx response from the WhatsApp API.
            log_entry.delivery_status = "FAILED"
            log_entry.error_message = str(exc)
            logger.error("WhatsApp send failed for %s: %s", to_phone, exc)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            # 2xx response but an unexpected/malformed body (bad JSON, missing
            # keys). Without this the log row would be left stuck on PENDING and
            # the exception would bubble up and crash the request that triggered
            # the notification — which this service explicitly must not do.
            log_entry.delivery_status = "FAILED"
            log_entry.error_message = f"Unexpected WhatsApp API response: {exc}"
            logger.error(
                "WhatsApp send to %s returned an unexpected response: %s", to_phone, exc
            )

        self.db.commit()
        return log_entry

    def notify_ticket_created(self, ticket, recipients: list[str]):
        message = (
            f"*New {ticket.category} Added*\n"
            f"ID: {ticket.ticket_code}\n"
            f"Title: {ticket.title}\n"
            f"Priority: {ticket.priority}\n"
            f"Added by: {ticket.added_by.full_name if ticket.added_by else '-'}\n"
            f"Date: {ticket.added_at.strftime('%d-%b-%Y %I:%M %p')}\n"
            f"Please check the tracker for full details."
        )
        for phone in recipients:
            self.send_text_message(phone, message, ticket.id, "CREATED")

    def notify_status_changed(self, ticket, recipients: list[str]):
        message = (
            f"*Status Updated*\n"
            f"ID: {ticket.ticket_code}\n"
            f"Title: {ticket.title}\n"
            f"New status: {ticket.status}\n"
        )
        for phone in recipients:
            self.send_text_message(phone, message, ticket.id, "STATUS_CHANGED")

    def notify_developer_assigned(self, ticket, recipients: list[str]):
        message = (
            f"*Developer Assigned*\n"
            f"ID: {ticket.ticket_code}\n"
            f"Title: {ticket.title}\n"
            f"Developer: {ticket.assigned_developer.full_name if ticket.assigned_developer else '-'}\n"
            f"Estimated resolution: {ticket.estimated_days} day(s)\n"
            f"Expected delivery: {ticket.expected_delivery_date}\n"
        )
        for phone in recipients:
            self.send_text_message(phone, message, ticket.id, "DEVELOPER_ASSIGNED")

    def notify_overdue(self, ticket, recipients: list[str]):
        message = (
            f"*Overdue Alert*\n"
            f"ID: {ticket.ticket_code} — {ticket.title}\n"
            f"Expected delivery date ({ticket.expected_delivery_date}) has passed "
            f"and status is still '{ticket.status}'. Please provide an update."
        )
        for phone in recipients:
            self.send_text_message(phone, message, ticket.id, "OVERDUE_ALERT")
