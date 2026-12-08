"""Load Google Ads credentials and create GoogleAdsClient."""

import os
from pathlib import Path

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

_client: GoogleAdsClient | None = None


def get_client() -> GoogleAdsClient:
    """Return a cached GoogleAdsClient, creating it on first call."""
    global _client
    if _client is None:
        yaml_path = os.environ.get("GOOGLE_ADS_YAML") or str(Path.home() / "google-ads.yaml")
        yaml_path = str(Path(yaml_path).expanduser())

        if not Path(yaml_path).exists():
            raise FileNotFoundError(
                f"Google Ads credentials not found at {yaml_path}. "
                "Create ~/google-ads.yaml with developer_token, client_id, "
                "client_secret, refresh_token, and login_customer_id."
            )

        _client = GoogleAdsClient.load_from_storage(yaml_path)
    return _client


def get_customer_id(customer_id: str | None = None) -> str:
    """
    Return customer ID to operate on.
    Uses provided value, or falls back to GOOGLE_ADS_CUSTOMER_ID env var.
    """
    cid = customer_id or os.environ.get("GOOGLE_ADS_CUSTOMER_ID")
    if not cid:
        raise ValueError(
            "customer_id is required. Pass it directly or set GOOGLE_ADS_CUSTOMER_ID env var."
        )
    return cid.replace("-", "")


def format_google_ads_error(ex: GoogleAdsException) -> str:
    """Format a GoogleAdsException into a readable string."""
    messages = []
    for error in ex.failure.errors:
        messages.append(f"[{error.error_code}] {error.message}")
        if error.location and error.location.field_path_elements:
            fields = " > ".join(e.field_name for e in error.location.field_path_elements)
            messages.append(f"  Field: {fields}")
    return "\n".join(messages) if messages else str(ex)
