"""
Bulk campaign push: build a whole Search campaign in one call.

Takes a structured campaign spec (for example, one Claude writes from a campaign plan)
and creates the full structure in Google Ads:
  Campaign + Budget → Ad Groups → RSAs + Keywords

Uses temporary resource names to create everything in batched mutate calls.
All entities default to PAUSED for safety.
"""

import json
import time
from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error
from utils import micros, validate_headlines, validate_descriptions, validate_match_type


def push_campaign_spec(
    client: GoogleAdsClient,
    customer_id: str,
    spec: dict,
    status: str = "PAUSED",
) -> dict:
    """
    Push a full campaign structure from a spec dict.

    Expected spec format:
    {
        "campaign_name": "Brand Search - Core",
        "daily_budget_usd": 50.0,
        "bidding_strategy": "MAXIMIZE_CLICKS",  # optional
        "search_network": true,                   # optional
        "display_network": false,                 # optional
        "ad_groups": [
            {
                "name": "Brand Terms",
                "cpc_bid_usd": 2.50,              # optional
                "keywords": [
                    {"text": "brand name", "match_type": "EXACT"},
                    {"text": "brand name products", "match_type": "PHRASE"}
                ],
                "ads": [
                    {
                        "headlines": ["Headline 1", "Headline 2", "Headline 3"],
                        "descriptions": ["Description 1", "Description 2"],
                        "final_url": "https://example.com/page",
                        "path1": "path1",  # optional
                        "path2": "path2"   # optional
                    }
                ]
            }
        ]
    }

    Returns a summary of everything created.
    """
    # Validate spec
    errors = _validate_spec(spec)
    if errors:
        return {"success": False, "errors": errors}

    campaign_name = spec["campaign_name"]
    daily_budget_usd = spec["daily_budget_usd"]
    bidding_strategy = spec.get("bidding_strategy", "MAXIMIZE_CLICKS").upper()
    search_network = spec.get("search_network", True)
    display_network = spec.get("display_network", False)
    ad_groups = spec.get("ad_groups", [])

    # --- Step 1: Create campaign budget ---
    campaign_budget_service = client.get_service("CampaignBudgetService")
    budget_op = client.get_type("CampaignBudgetOperation")
    budget = budget_op.create
    budget.name = f"{campaign_name} Budget {int(time.time())}"
    budget.amount_micros = micros(daily_budget_usd)
    budget.delivery_method = client.enums.BudgetDeliveryMethodEnum.STANDARD
    budget.explicitly_shared = False

    try:
        budget_response = campaign_budget_service.mutate_campaign_budgets(
            customer_id=customer_id,
            operations=[budget_op],
        )
        budget_resource = budget_response.results[0].resource_name
    except GoogleAdsException as ex:
        return {"success": False, "error": f"Failed to create budget: {format_google_ads_error(ex)}"}

    # --- Step 2: Create campaign ---
    campaign_service = client.get_service("CampaignService")
    campaign_op = client.get_type("CampaignOperation")
    campaign = campaign_op.create
    campaign.name = campaign_name
    campaign.status = client.enums.CampaignStatusEnum[status.upper()]
    campaign.advertising_channel_type = client.enums.AdvertisingChannelTypeEnum.SEARCH
    campaign.contains_eu_political_advertising = client.enums.EuPoliticalAdvertisingStatusEnum.DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING
    campaign.campaign_budget = budget_resource
    campaign.network_settings.target_google_search = search_network
    campaign.network_settings.target_search_network = search_network
    campaign.network_settings.target_content_network = display_network
    campaign.network_settings.target_partner_search_network = False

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
        campaign.target_spend = {}

    try:
        campaign_response = campaign_service.mutate_campaigns(
            customer_id=customer_id,
            operations=[campaign_op],
        )
        campaign_resource = campaign_response.results[0].resource_name
        campaign_id = campaign_resource.split("/")[-1]
    except GoogleAdsException as ex:
        return {"success": False, "error": f"Failed to create campaign: {format_google_ads_error(ex)}"}

    # --- Step 3: Create ad groups, ads, keywords ---
    result_summary = {
        "success": True,
        "campaign_id": campaign_id,
        "campaign_name": campaign_name,
        "status": status.upper(),
        "budget_resource_name": budget_resource,
        "campaign_resource_name": campaign_resource,
        "ad_groups": [],
    }

    ad_group_service = client.get_service("AdGroupService")
    ad_group_ad_service = client.get_service("AdGroupAdService")
    ad_group_criterion_service = client.get_service("AdGroupCriterionService")

    for ag_spec in ad_groups:
        ag_name = ag_spec["name"]
        cpc_bid = ag_spec.get("cpc_bid_usd", 1.0)

        # Create ad group
        ag_op = client.get_type("AdGroupOperation")
        ag = ag_op.create
        ag.name = ag_name
        ag.status = client.enums.AdGroupStatusEnum[status.upper()]
        ag.campaign = campaign_resource
        ag.type_ = client.enums.AdGroupTypeEnum.SEARCH_STANDARD
        ag.cpc_bid_micros = micros(cpc_bid)

        try:
            ag_response = ad_group_service.mutate_ad_groups(
                customer_id=customer_id,
                operations=[ag_op],
            )
            ag_resource = ag_response.results[0].resource_name
            ag_id = ag_resource.split("/")[-1]
        except GoogleAdsException as ex:
            result_summary["ad_groups"].append({
                "name": ag_name,
                "success": False,
                "error": format_google_ads_error(ex),
            })
            continue

        ag_result = {
            "name": ag_name,
            "ad_group_id": ag_id,
            "ad_group_resource_name": ag_resource,
            "ads_created": 0,
            "keywords_created": 0,
            "errors": [],
        }

        # Create ads
        for ad_spec in ag_spec.get("ads", []):
            ag_ad_op = client.get_type("AdGroupAdOperation")
            ag_ad = ag_ad_op.create
            ag_ad.status = client.enums.AdGroupAdStatusEnum[status.upper()]
            ag_ad.ad_group = ag_resource

            ad = ag_ad.ad
            ad.final_urls.append(ad_spec["final_url"])

            rsa = ad.responsive_search_ad
            for text in ad_spec["headlines"]:
                asset = client.get_type("AdTextAsset")
                asset.text = text
                rsa.headlines.append(asset)
            for text in ad_spec["descriptions"]:
                asset = client.get_type("AdTextAsset")
                asset.text = text
                rsa.descriptions.append(asset)
            if ad_spec.get("path1"):
                rsa.path1 = ad_spec["path1"]
            if ad_spec.get("path2"):
                rsa.path2 = ad_spec["path2"]

            try:
                ad_group_ad_service.mutate_ad_group_ads(
                    customer_id=customer_id,
                    operations=[ag_ad_op],
                )
                ag_result["ads_created"] += 1
            except GoogleAdsException as ex:
                ag_result["errors"].append(f"Ad creation failed: {format_google_ads_error(ex)}")

        # Create keywords
        kw_operations = []
        for kw in ag_spec.get("keywords", []):
            kw_op = client.get_type("AdGroupCriterionOperation")
            criterion = kw_op.create
            criterion.ad_group = ag_resource
            criterion.status = client.enums.AdGroupCriterionStatusEnum.ENABLED
            criterion.keyword.text = kw["text"]
            criterion.keyword.match_type = client.enums.KeywordMatchTypeEnum[
                kw.get("match_type", "BROAD").upper()
            ]
            kw_operations.append(kw_op)

        if kw_operations:
            try:
                ad_group_criterion_service.mutate_ad_group_criteria(
                    customer_id=customer_id,
                    operations=kw_operations,
                )
                ag_result["keywords_created"] = len(kw_operations)
            except GoogleAdsException as ex:
                ag_result["errors"].append(f"Keyword creation failed: {format_google_ads_error(ex)}")

        result_summary["ad_groups"].append(ag_result)

    return result_summary


def _validate_spec(spec: dict) -> list[str]:
    """Validate a campaign spec. Returns list of error strings."""
    errors = []

    if not spec.get("campaign_name"):
        errors.append("campaign_name is required")
    if not spec.get("daily_budget_usd"):
        errors.append("daily_budget_usd is required")
    elif spec["daily_budget_usd"] < 1.0:
        errors.append("daily_budget_usd must be at least $1.00")

    for i, ag in enumerate(spec.get("ad_groups", [])):
        prefix = f"ad_group[{i}] '{ag.get('name', '')}'"

        if not ag.get("name"):
            errors.append(f"{prefix}: name is required")

        for j, ad in enumerate(ag.get("ads", [])):
            ad_prefix = f"{prefix} ad[{j}]"
            if not ad.get("final_url"):
                errors.append(f"{ad_prefix}: final_url is required")
            hl_errors = validate_headlines(ad.get("headlines", []))
            desc_errors = validate_descriptions(ad.get("descriptions", []))
            errors.extend([f"{ad_prefix}: {e}" for e in hl_errors + desc_errors])

        for j, kw in enumerate(ag.get("keywords", [])):
            kw_prefix = f"{prefix} keyword[{j}]"
            if not kw.get("text"):
                errors.append(f"{kw_prefix}: text is required")
            mt = kw.get("match_type", "BROAD").upper()
            if mt not in {"EXACT", "PHRASE", "BROAD"}:
                errors.append(f"{kw_prefix}: invalid match_type '{mt}'")

    return errors
