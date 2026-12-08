"""Campaign CRUD operations."""

import time
from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error
from utils import micros, validate_status


def create_campaign(
    client: GoogleAdsClient,
    customer_id: str,
    name: str,
    daily_budget_usd: float,
    bidding_strategy: str = "MAXIMIZE_CLICKS",
    status: str = "PAUSED",
    search_network: bool = True,
    display_network: bool = False,
) -> dict:
    """
    Create a campaign with a campaign budget.
    Returns dict with campaign_id, campaign_resource_name, budget_resource_name.
    """
    ga_service = client.get_service("GoogleAdsService")
    campaign_service = client.get_service("CampaignService")
    campaign_budget_service = client.get_service("CampaignBudgetService")

    # Build budget operation
    budget_op = client.get_type("CampaignBudgetOperation")
    budget = budget_op.create
    budget.name = f"{name} Budget {int(time.time())}"
    budget.amount_micros = micros(daily_budget_usd)
    budget.delivery_method = client.enums.BudgetDeliveryMethodEnum.STANDARD
    budget.explicitly_shared = False

    # Build campaign operation
    campaign_op = client.get_type("CampaignOperation")
    campaign = campaign_op.create
    campaign.name = name
    campaign.status = client.enums.CampaignStatusEnum[status.upper()]
    campaign.advertising_channel_type = client.enums.AdvertisingChannelTypeEnum.SEARCH

    # Required in v20 API: must be explicit enum value, not bool
    campaign.contains_eu_political_advertising = client.enums.EuPoliticalAdvertisingStatusEnum.DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING

    # Network settings
    campaign.network_settings.target_google_search = search_network
    campaign.network_settings.target_search_network = search_network
    campaign.network_settings.target_content_network = display_network
    campaign.network_settings.target_partner_search_network = False

    # Bidding strategy: use empty dict (proto-plus accepts dict to initialize message fields)
    bs = bidding_strategy.upper()
    if bs == "MAXIMIZE_CONVERSIONS":
        campaign.maximize_conversions = {}
    elif bs == "MAXIMIZE_CONVERSION_VALUE":
        campaign.maximize_conversion_value = {}
    elif bs == "MANUAL_CPC":
        campaign.manual_cpc = {}
    elif bs == "TARGET_CPA":
        campaign.target_cpa = {}
    elif bs == "TARGET_ROAS":
        campaign.target_roas = {}
    else:
        # MAXIMIZE_CLICKS removed in v20: TargetSpend is the functional equivalent
        campaign.target_spend = {}

    try:
        # First create budget, then wire it to campaign
        budget_response = campaign_budget_service.mutate_campaign_budgets(
            customer_id=customer_id,
            operations=[budget_op],
        )
        budget_resource = budget_response.results[0].resource_name

        campaign.campaign_budget = budget_resource

        campaign_response = campaign_service.mutate_campaigns(
            customer_id=customer_id,
            operations=[campaign_op],
        )
        campaign_resource = campaign_response.results[0].resource_name
        campaign_id = campaign_resource.split("/")[-1]

        return {
            "success": True,
            "campaign_id": campaign_id,
            "campaign_resource_name": campaign_resource,
            "budget_resource_name": budget_resource,
            "status": status.upper(),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def list_campaigns(client: GoogleAdsClient, customer_id: str) -> list[dict]:
    """List all non-removed campaigns with status and basic info."""
    ga_service = client.get_service("GoogleAdsService")

    query = """
        SELECT
            campaign.id,
            campaign.name,
            campaign.status,
            campaign.advertising_channel_type,
            campaign_budget.amount_micros
        FROM campaign
        WHERE campaign.status != 'REMOVED'
        ORDER BY campaign.name
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        campaigns = []
        for row in response:
            campaigns.append({
                "campaign_id": str(row.campaign.id),
                "name": row.campaign.name,
                "status": row.campaign.status.name,
                "channel_type": row.campaign.advertising_channel_type.name,
                "daily_budget_usd": row.campaign_budget.amount_micros / 1_000_000,
            })
        return campaigns
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def update_campaign_bidding(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    bidding_strategy: str,
    target_cpa_usd: float | None = None,
    target_roas: float | None = None,
) -> dict:
    """Update the bidding strategy (and optional targets) on an existing campaign.

    bidding_strategy: TARGET_CPA | TARGET_ROAS | MAXIMIZE_CONVERSIONS |
                      MAXIMIZE_CONVERSION_VALUE | MAXIMIZE_CLICKS | MANUAL_CPC
    target_cpa_usd: required for TARGET_CPA; optional target for MAXIMIZE_CONVERSIONS
    target_roas: required for TARGET_ROAS; optional target for MAXIMIZE_CONVERSION_VALUE
                 (expressed as a ratio, e.g. 3.5 = 350% ROAS)
    """
    campaign_service = client.get_service("CampaignService")

    op = client.get_type("CampaignOperation")
    campaign = op.update
    campaign.resource_name = campaign_service.campaign_path(customer_id, campaign_id)

    bs = bidding_strategy.upper()
    paths: list[str] = []

    if bs == "TARGET_CPA":
        if target_cpa_usd is None:
            return {"success": False, "error": "target_cpa_usd required for TARGET_CPA"}
        campaign.target_cpa.target_cpa_micros = micros(target_cpa_usd)
        paths.append("target_cpa.target_cpa_micros")
    elif bs == "TARGET_ROAS":
        if target_roas is None:
            return {"success": False, "error": "target_roas required for TARGET_ROAS (e.g. 3.5 = 350%)"}
        campaign.target_roas.target_roas = target_roas
        paths.append("target_roas.target_roas")
    elif bs == "MAXIMIZE_CONVERSIONS":
        if target_cpa_usd is not None:
            campaign.maximize_conversions.target_cpa_micros = micros(target_cpa_usd)
        paths.append("maximize_conversions.target_cpa_micros")
    elif bs == "MAXIMIZE_CONVERSION_VALUE":
        if target_roas is not None:
            campaign.maximize_conversion_value.target_roas = target_roas
        paths.append("maximize_conversion_value.target_roas")
    elif bs in ("MAXIMIZE_CLICKS", "TARGET_SPEND"):
        # TargetSpend is the v20 functional equivalent of Maximize Clicks
        paths.append("target_spend")
    elif bs == "MANUAL_CPC":
        paths.append("manual_cpc")
    else:
        return {"success": False, "error": f"Unknown bidding strategy '{bidding_strategy}'."}

    op.update_mask.paths.extend(paths)

    try:
        response = campaign_service.mutate_campaigns(
            customer_id=customer_id,
            operations=[op],
        )
        return {
            "success": True,
            "campaign_resource_name": response.results[0].resource_name,
            "bidding_strategy": bs,
            "target_cpa_usd": target_cpa_usd,
            "target_roas": target_roas,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def update_campaign(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    name: str | None = None,
    daily_budget_usd: float | None = None,
    final_url_suffix: str | None = None,
    tracking_url_template: str | None = None,
    search_network: bool | None = None,
    search_partners: bool | None = None,
    display_network: bool | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    location_targeting: str | None = None,
) -> dict:
    """Update any combination of campaign settings on an existing campaign.

    Budget changes mutate the CampaignBudget resource separately.
    All other fields are mutated on the Campaign resource in one operation.
    Only fields explicitly provided are changed: omitted fields are untouched.
    """
    campaign_service = client.get_service("CampaignService")
    ga_service = client.get_service("GoogleAdsService")
    changed: list[str] = []

    # ── Budget update (separate resource) ────────────────────────────────────
    if daily_budget_usd is not None:
        budget_query = f"""
            SELECT campaign_budget.resource_name
            FROM campaign
            WHERE campaign.id = {campaign_id}
            LIMIT 1
        """
        try:
            rows = list(ga_service.search(customer_id=customer_id, query=budget_query))
            if not rows:
                return {"success": False, "error": f"Campaign {campaign_id} not found."}
            budget_resource = rows[0].campaign_budget.resource_name

            budget_service = client.get_service("CampaignBudgetService")
            budget_op = client.get_type("CampaignBudgetOperation")
            budget = budget_op.update
            budget.resource_name = budget_resource
            budget.amount_micros = micros(daily_budget_usd)
            budget_op.update_mask.paths.append("amount_micros")
            budget_service.mutate_campaign_budgets(
                customer_id=customer_id, operations=[budget_op]
            )
            changed.append(f"daily_budget_usd={daily_budget_usd}")
        except GoogleAdsException as ex:
            return {"success": False, "error": format_google_ads_error(ex)}

    # ── Campaign field updates ────────────────────────────────────────────────
    campaign_paths: list[str] = []
    op = client.get_type("CampaignOperation")
    campaign = op.update
    campaign.resource_name = campaign_service.campaign_path(customer_id, campaign_id)

    if name is not None:
        campaign.name = name
        campaign_paths.append("name")
        changed.append(f"name={name!r}")

    if final_url_suffix is not None:
        campaign.final_url_suffix = final_url_suffix
        campaign_paths.append("final_url_suffix")
        changed.append("final_url_suffix")

    if tracking_url_template is not None:
        campaign.tracking_url_template = tracking_url_template
        campaign_paths.append("tracking_url_template")
        changed.append("tracking_url_template")

    if search_network is not None:
        campaign.network_settings.target_google_search = search_network
        campaign.network_settings.target_search_network = search_network
        campaign_paths.extend([
            "network_settings.target_google_search",
            "network_settings.target_search_network",
        ])
        changed.append(f"search_network={search_network}")

    if search_partners is not None:
        campaign.network_settings.target_search_network = search_partners
        if "network_settings.target_search_network" not in campaign_paths:
            campaign_paths.append("network_settings.target_search_network")
        changed.append(f"search_partners={search_partners}")

    if display_network is not None:
        campaign.network_settings.target_content_network = display_network
        campaign_paths.append("network_settings.target_content_network")
        changed.append(f"display_network={display_network}")

    if start_date is not None:
        campaign.start_date = start_date
        campaign_paths.append("start_date")
        changed.append(f"start_date={start_date}")

    if end_date is not None:
        campaign.end_date = end_date
        campaign_paths.append("end_date")
        changed.append(f"end_date={end_date}")

    if location_targeting is not None:
        # PRESENCE = people in the location; PRESENCE_OR_INTEREST (Google's default) also
        # reaches people elsewhere who search about the location.
        campaign.geo_target_type_setting.positive_geo_target_type = (
            client.enums.PositiveGeoTargetTypeEnum[location_targeting.upper()]
        )
        campaign_paths.append("geo_target_type_setting.positive_geo_target_type")
        changed.append(f"location_targeting={location_targeting.upper()}")

    if campaign_paths:
        op.update_mask.paths.extend(campaign_paths)
        try:
            campaign_service.mutate_campaigns(customer_id=customer_id, operations=[op])
        except GoogleAdsException as ex:
            return {"success": False, "error": format_google_ads_error(ex)}

    if not changed:
        return {"success": False, "error": "No fields provided to update."}

    return {
        "success": True,
        "campaign_id": campaign_id,
        "updated_fields": changed,
    }


def update_campaign_status(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    status: str,
) -> dict:
    """Pause or enable a campaign."""
    validate_status(status)
    campaign_service = client.get_service("CampaignService")

    campaign_op = client.get_type("CampaignOperation")
    campaign = campaign_op.update
    campaign.resource_name = campaign_service.campaign_path(customer_id, campaign_id)
    campaign.status = client.enums.CampaignStatusEnum[status.upper()]
    campaign_op.update_mask.paths.append("status")

    try:
        response = campaign_service.mutate_campaigns(
            customer_id=customer_id,
            operations=[campaign_op],
        )
        return {
            "success": True,
            "campaign_resource_name": response.results[0].resource_name,
            "new_status": status.upper(),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}
