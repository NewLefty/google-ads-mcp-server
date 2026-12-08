"""Shared validation helpers and resource name utilities."""

from google.ads.googleads.client import GoogleAdsClient

# Google Ads copy limits
HEADLINE_MAX_LEN = 30
DESCRIPTION_MAX_LEN = 90
HEADLINE_MIN_COUNT = 3
HEADLINE_MAX_COUNT = 15
DESCRIPTION_MIN_COUNT = 2
DESCRIPTION_MAX_COUNT = 4

VALID_MATCH_TYPES = {"EXACT", "PHRASE", "BROAD"}
VALID_STATUSES = {"ENABLED", "PAUSED", "REMOVED"}
VALID_BIDDING_STRATEGIES = {
    "TARGET_CPA",
    "TARGET_ROAS",
    "MAXIMIZE_CLICKS",
    "MAXIMIZE_CONVERSIONS",
    "MANUAL_CPC",
    "TARGET_IMPRESSION_SHARE",
}


def validate_headlines(headlines: list[str]) -> list[str]:
    """Validate RSA headlines. Returns list of error strings (empty = valid)."""
    errors = []
    if len(headlines) < HEADLINE_MIN_COUNT:
        errors.append(f"At least {HEADLINE_MIN_COUNT} headlines required, got {len(headlines)}")
    if len(headlines) > HEADLINE_MAX_COUNT:
        errors.append(f"Maximum {HEADLINE_MAX_COUNT} headlines allowed, got {len(headlines)}")
    for i, h in enumerate(headlines):
        if len(h) > HEADLINE_MAX_LEN:
            errors.append(f"Headline {i+1} too long ({len(h)} chars, max {HEADLINE_MAX_LEN}): '{h}'")
    return errors


def validate_descriptions(descriptions: list[str]) -> list[str]:
    """Validate RSA descriptions. Returns list of error strings (empty = valid)."""
    errors = []
    if len(descriptions) < DESCRIPTION_MIN_COUNT:
        errors.append(f"At least {DESCRIPTION_MIN_COUNT} descriptions required, got {len(descriptions)}")
    if len(descriptions) > DESCRIPTION_MAX_COUNT:
        errors.append(f"Maximum {DESCRIPTION_MAX_COUNT} descriptions allowed, got {len(descriptions)}")
    for i, d in enumerate(descriptions):
        if len(d) > DESCRIPTION_MAX_LEN:
            errors.append(f"Description {i+1} too long ({len(d)} chars, max {DESCRIPTION_MAX_LEN}): '{d}'")
    return errors


def validate_match_type(match_type: str) -> None:
    mt = match_type.upper()
    if mt not in VALID_MATCH_TYPES:
        raise ValueError(f"Invalid match type '{match_type}'. Must be one of: {VALID_MATCH_TYPES}")


def validate_status(status: str) -> None:
    s = status.upper()
    if s not in VALID_STATUSES:
        raise ValueError(f"Invalid status '{status}'. Must be one of: {VALID_STATUSES}")


def campaign_resource_name(client: GoogleAdsClient, customer_id: str, campaign_id: str) -> str:
    return client.get_service("CampaignService").campaign_path(customer_id, campaign_id)


def ad_group_resource_name(client: GoogleAdsClient, customer_id: str, ad_group_id: str) -> str:
    return client.get_service("AdGroupService").ad_group_path(customer_id, ad_group_id)


def micros(amount: float) -> int:
    """Convert a dollar amount to micros (millionths)."""
    return int(round(amount * 1_000_000))
