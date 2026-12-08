"""Performance Max campaign and asset group management."""

import urllib.request
from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error
from utils import micros


def create_pmax_campaign(
    client: GoogleAdsClient,
    customer_id: str,
    name: str,
    daily_budget_usd: float,
    bidding_strategy: str = "MAXIMIZE_CONVERSION_VALUE",
    target_roas: float | None = None,
    target_cpa_usd: float | None = None,
    status: str = "PAUSED",
) -> dict:
    """Create a Performance Max campaign with a daily budget.

    bidding_strategy: MAXIMIZE_CONVERSION_VALUE (default) or MAXIMIZE_CONVERSIONS
    target_roas: optional tROAS for MAXIMIZE_CONVERSION_VALUE (e.g. 3.5 = 350%)
    target_cpa_usd: optional tCPA for MAXIMIZE_CONVERSIONS
    Defaults to PAUSED: enable manually after asset groups are set up.
    """
    import time
    campaign_budget_service = client.get_service("CampaignBudgetService")
    campaign_service = client.get_service("CampaignService")

    # Budget
    budget_op = client.get_type("CampaignBudgetOperation")
    budget = budget_op.create
    budget.name = f"{name} Budget {int(time.time())}"
    budget.amount_micros = micros(daily_budget_usd)
    budget.delivery_method = client.enums.BudgetDeliveryMethodEnum.STANDARD
    budget.explicitly_shared = False

    try:
        budget_response = campaign_budget_service.mutate_campaign_budgets(
            customer_id=customer_id, operations=[budget_op]
        )
        budget_resource = budget_response.results[0].resource_name
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}

    # Campaign
    campaign_op = client.get_type("CampaignOperation")
    campaign = campaign_op.create
    campaign.name = name
    campaign.status = client.enums.CampaignStatusEnum[status.upper()]
    campaign.advertising_channel_type = client.enums.AdvertisingChannelTypeEnum.PERFORMANCE_MAX
    campaign.campaign_budget = budget_resource
    campaign.contains_eu_political_advertising = (
        client.enums.EuPoliticalAdvertisingStatusEnum.DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING
    )

    bs = bidding_strategy.upper()
    if bs == "MAXIMIZE_CONVERSION_VALUE":
        if target_roas is not None:
            campaign.maximize_conversion_value.target_roas = target_roas
        else:
            campaign.maximize_conversion_value = {}
    elif bs == "MAXIMIZE_CONVERSIONS":
        if target_cpa_usd is not None:
            campaign.maximize_conversions.target_cpa_micros = micros(target_cpa_usd)
        else:
            campaign.maximize_conversions = {}
    else:
        return {"success": False, "error": f"PMax only supports MAXIMIZE_CONVERSION_VALUE or MAXIMIZE_CONVERSIONS. Got: {bidding_strategy}"}

    try:
        campaign_response = campaign_service.mutate_campaigns(
            customer_id=customer_id, operations=[campaign_op]
        )
        campaign_resource = campaign_response.results[0].resource_name
        campaign_id = campaign_resource.split("/")[-1]
        return {
            "success": True,
            "campaign_id": campaign_id,
            "campaign_resource_name": campaign_resource,
            "budget_resource_name": budget_resource,
            "bidding_strategy": bs,
            "status": status.upper(),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def create_asset_group(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    name: str,
    final_url: str,
    headlines: list[str],
    long_headlines: list[str],
    descriptions: list[str],
    business_name: str,
    path1: str = "",
    path2: str = "",
    image_asset_resource_names: list[str] | None = None,
    video_asset_resource_names: list[str] | None = None,
    status: str = "PAUSED",
) -> dict:
    """Create a PMax asset group with all required text assets.

    headlines: 3-5 strings, max 30 chars each
    long_headlines: 1-5 strings, max 90 chars each
    descriptions: 2-5 strings (first max 60 chars, rest max 90 chars)
    business_name: max 25 chars
    image_asset_resource_names: optional list of pre-uploaded image asset resource names
      (use google_ads_upload_image_asset first to get these)
    video_asset_resource_names: optional list of YouTube video asset resource names
      (use google_ads_upload_video_asset first to get these)

    Uses a single batched mutate call for atomic creation.
    """
    # Validate
    if not (3 <= len(headlines) <= 5):
        return {"success": False, "error": f"Need 3-5 headlines, got {len(headlines)}"}
    if not (1 <= len(long_headlines) <= 5):
        return {"success": False, "error": f"Need 1-5 long headlines, got {len(long_headlines)}"}
    if not (2 <= len(descriptions) <= 5):
        return {"success": False, "error": f"Need 2-5 descriptions, got {len(descriptions)}"}
    for h in headlines:
        if len(h) > 30:
            return {"success": False, "error": f"Headline '{h}' exceeds 30 chars ({len(h)})"}
    for lh in long_headlines:
        if len(lh) > 90:
            return {"success": False, "error": f"Long headline '{lh}' exceeds 90 chars ({len(lh)})"}
    if len(descriptions[0]) > 60:
        return {"success": False, "error": f"First description must be max 60 chars (got {len(descriptions[0])})"}
    for d in descriptions[1:]:
        if len(d) > 90:
            return {"success": False, "error": f"Description '{d}' exceeds 90 chars ({len(d)})"}
    if len(business_name) > 25:
        return {"success": False, "error": f"Business name exceeds 25 chars ({len(business_name)})"}

    ga_service = client.get_service("GoogleAdsService")
    campaign_service = client.get_service("CampaignService")
    campaign_resource = campaign_service.campaign_path(customer_id, campaign_id)

    # Temporary resource name IDs for the batch mutate
    ASSET_GROUP_TEMP_ID = -1
    asset_group_resource = f"customers/{customer_id}/assetGroups/{ASSET_GROUP_TEMP_ID}"

    operations = []
    temp_id = -2  # Start text asset temp IDs from -2

    # ── Asset group ──────────────────────────────────────────────────────────
    ag_op = client.get_type("MutateOperation")
    ag = ag_op.asset_group_operation.create
    ag.resource_name = asset_group_resource
    ag.name = name
    ag.campaign = campaign_resource
    ag.final_urls.append(final_url)
    ag.status = client.enums.AssetGroupStatusEnum[status.upper()]
    if path1:
        ag.path1 = path1
    if path2:
        ag.path2 = path2
    operations.append(ag_op)

    # ── Helper: create text asset + link ────────────────────────────────────
    def _text_asset_ops(text: str, field_type_enum):
        rn = f"customers/{customer_id}/assets/{temp_id}"
        asset_op = client.get_type("MutateOperation")
        asset = asset_op.asset_operation.create
        asset.resource_name = rn
        asset.text_asset.text = text

        link_op = client.get_type("MutateOperation")
        link = link_op.asset_group_asset_operation.create
        link.asset_group = asset_group_resource
        link.asset = rn
        link.field_type = field_type_enum
        return asset_op, link_op

    ft = client.enums.AssetFieldTypeEnum

    for text in headlines:
        a_op, l_op = _text_asset_ops(text, ft.HEADLINE)
        operations.extend([a_op, l_op])
        temp_id -= 1

    for text in long_headlines:
        a_op, l_op = _text_asset_ops(text, ft.LONG_HEADLINE)
        operations.extend([a_op, l_op])
        temp_id -= 1

    for text in descriptions:
        a_op, l_op = _text_asset_ops(text, ft.DESCRIPTION)
        operations.extend([a_op, l_op])
        temp_id -= 1

    # Business name
    a_op, l_op = _text_asset_ops(business_name, ft.BUSINESS_NAME)
    operations.extend([a_op, l_op])
    temp_id -= 1

    # ── Link pre-uploaded image assets ──────────────────────────────────────
    for asset_rn in (image_asset_resource_names or []):
        link_op = client.get_type("MutateOperation")
        link = link_op.asset_group_asset_operation.create
        link.asset_group = asset_group_resource
        link.asset = asset_rn
        # Default to MARKETING_IMAGE; caller can use more specific field types
        link.field_type = ft.MARKETING_IMAGE
        operations.append(link_op)

    # ── Link pre-uploaded video assets ──────────────────────────────────────
    for asset_rn in (video_asset_resource_names or []):
        link_op = client.get_type("MutateOperation")
        link = link_op.asset_group_asset_operation.create
        link.asset_group = asset_group_resource
        link.asset = asset_rn
        link.field_type = ft.YOUTUBE_VIDEO
        operations.append(link_op)

    try:
        response = ga_service.mutate(
            customer_id=customer_id, mutate_operations=operations
        )
        # Find the asset group result
        asset_group_rn = None
        for result in response.mutate_operation_responses:
            if result.HasField("asset_group_result"):
                asset_group_rn = result.asset_group_result.resource_name
                break

        asset_group_id = asset_group_rn.split("/")[-1] if asset_group_rn else None
        return {
            "success": True,
            "asset_group_id": asset_group_id,
            "asset_group_resource_name": asset_group_rn,
            "campaign_id": campaign_id,
            "assets_created": len([
                op for op in operations
                if op.HasField("asset_operation")
            ]),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def assign_audience_signals(
    client: GoogleAdsClient,
    customer_id: str,
    asset_group_id: str,
    search_themes: list[str] | None = None,
    audience_ids: list[str] | None = None,
) -> dict:
    """Assign audience signals to a PMax asset group.

    search_themes: list of search query strings that hint at who to target
      (e.g. ['emergency plumber near me', 'water heater replacement'])
    audience_ids: list of existing audience/remarketing list IDs to use as signals
      (these are signals, not hard targeting: Google uses them as hints)
    """
    if not search_themes and not audience_ids:
        return {"success": False, "error": "Provide at least one search_theme or audience_id"}

    asset_group_signal_service = client.get_service("AssetGroupSignalService")
    asset_group_service = client.get_service("AssetGroupService")
    asset_group_resource = asset_group_service.asset_group_path(customer_id, asset_group_id)

    operations = []

    for theme in (search_themes or []):
        op = client.get_type("AssetGroupSignalOperation")
        signal = op.create
        signal.asset_group = asset_group_resource
        signal.search_theme.text = theme
        operations.append(op)

    for audience_id in (audience_ids or []):
        op = client.get_type("AssetGroupSignalOperation")
        signal = op.create
        signal.asset_group = asset_group_resource
        signal.audience.audience = f"customers/{customer_id}/audiences/{audience_id}"
        operations.append(op)

    try:
        response = asset_group_signal_service.mutate_asset_group_signals(
            customer_id=customer_id, operations=operations
        )
        return {
            "success": True,
            "asset_group_id": asset_group_id,
            "signals_added": len(response.results),
            "search_themes": search_themes or [],
            "audience_ids": audience_ids or [],
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def list_asset_groups(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
) -> list[dict]:
    """List all asset groups for a PMax campaign."""
    ga_service = client.get_service("GoogleAdsService")

    query = f"""
        SELECT
            asset_group.id,
            asset_group.name,
            asset_group.status,
            asset_group.final_urls,
            asset_group.path1,
            asset_group.path2,
            asset_group.ad_strength
        FROM asset_group
        WHERE campaign.id = {campaign_id}
          AND asset_group.status != 'REMOVED'
        ORDER BY asset_group.name
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            ag = row.asset_group
            results.append({
                "asset_group_id": str(ag.id),
                "name": ag.name,
                "status": ag.status.name,
                "final_urls": list(ag.final_urls),
                "path1": ag.path1,
                "path2": ag.path2,
                "ad_strength": ag.ad_strength.name,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex
