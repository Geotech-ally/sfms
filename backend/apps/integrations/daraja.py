import base64
from datetime import datetime
from decimal import Decimal
import os

import requests


class DarajaError(Exception):
    """Raised when Safaricom Daraja API communication or configuration fails."""


class DarajaClient:
    """Server-side Safaricom Daraja API client using environment-configured credentials."""

    def __init__(self):
        self.env = os.environ.get("DARAJA_ENV", "sandbox").lower()
        self.base_url = (
            "https://api.safaricom.co.ke"
            if self.env == "production"
            else "https://sandbox.safaricom.co.ke"
        )
        self.consumer_key = os.environ.get("DARAJA_CONSUMER_KEY", "")
        self.consumer_secret = os.environ.get("DARAJA_CONSUMER_SECRET", "")
        self.shortcode = os.environ.get("DARAJA_SHORTCODE", "")
        self.passkey = os.environ.get("DARAJA_PASSKEY", "")

    def _require_credentials(self) -> None:
        if not all([self.consumer_key, self.consumer_secret, self.shortcode, self.passkey]):
            raise DarajaError(
                "Daraja credentials are not configured in environment variables."
            )

    def get_access_token(self) -> str:
        self._require_credentials()
        resp = requests.get(
            f"{self.base_url}/oauth/v1/generate?grant_type=client_credentials",
            auth=(self.consumer_key, self.consumer_secret),
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()["access_token"]

    def initiate_stk_push(
        self,
        *,
        phone_number: str,
        amount: Decimal,
        account_reference: str,
        callback_url: str,
        description: str = "School Fees Payment",
    ) -> dict:
        token = self.get_access_token()
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        password_raw = f"{self.shortcode}{self.passkey}{timestamp}".encode("utf-8")
        password = base64.b64encode(password_raw).decode("utf-8")

        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": int(amount),
            "PartyA": phone_number,
            "PartyB": self.shortcode,
            "PhoneNumber": phone_number,
            "CallBackURL": callback_url,
            "AccountReference": account_reference[:12],
            "TransactionDesc": description[:13],
        }
        resp = requests.post(
            f"{self.base_url}/mpesa/stkpush/v1/processrequest",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json()
