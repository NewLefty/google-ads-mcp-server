"""Conversion action management: read-only audit and reporting."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error
from reporting import _date_clause


def list_conversion_actions(
    client: GoogleAdsClient,
    customer_id: str,
) -> list[dict]:
    """List all conversion actions with their settings and attribution models.
    Use this to audit what's being tracked and how."""
    ga_service = client.get_service("GoogleAdsService")

    query = """
        SELECT
            conversion_action.id,
            conversion_action.name,
            conversion_action.status,
            conversion_action.type,
            conversion_action.category,
            conversion_action.counting_type,
            conversion_action.value_settings.default_value,
            conversion_action.value_settings.always_use_default_value,
            conversion_action.attribution_model_settings.attribution_model,
            conversion_action.click_through_lookback_window_days,
            conversion_action.view_through_lookback_window_days,
            conversion_action.primary_for_goal
        FROM conversion_action
        WHERE conversion_action.status != 'REMOVED'
        ORDER BY conversion_action.name
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            ca = row.conversion_action
            vs = ca.value_settings
            am = ca.attribution_model_settings
            results.append({
                "conversion_action_id": str(ca.id),
                "name": ca.name,
                "status": ca.status.name,
                "type": ca.type_.name,
                "category": ca.category.name,
                "counting_type": ca.counting_type.name,
                "attribution_model": am.attribution_model.name,
                "click_through_lookback_days": ca.click_through_lookback_window_days,
                "view_through_lookback_days": ca.view_through_lookback_window_days,
                "default_value": vs.default_value,
                "always_use_default_value": vs.always_use_default_value,
                "primary_for_goal": ca.primary_for_goal,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def list_campaign_conversion_goals(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
) -> list[dict]:
    """List per-campaign conversion goal overrides.

    Shows which conversion categories each campaign is actually optimizing toward.
    If a campaign has campaign-specific goals set, those override the account-level
    primary_for_goal values returned by list_conversion_actions.

    campaign_id: optional filter to a single campaign.
    """
    ga_service = client.get_service("GoogleAdsService")

    extra = f"AND campaign.id = {campaign_id}" if campaign_id else ""

    query = f"""
        SELECT
            campaign_conversion_goal.campaign,
            campaign_conversion_goal.category,
            campaign_conversion_goal.origin,
            campaign_conversion_goal.biddable,
            campaign.id,
            campaign.name
        FROM campaign_conversion_goal
        WHERE campaign.status != 'REMOVED'
          {extra}
        ORDER BY campaign.id
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            ccg = row.campaign_conversion_goal
            results.append({
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
                "category": ccg.category.name,
                "origin": ccg.origin.name,
                "biddable": ccg.biddable,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_conversion_performance(
    client: GoogleAdsClient,
    customer_id: str,
    date_range: str = "LAST_30_DAYS",
    conversion_action_id: str | None = None,
) -> list[dict]:
    """Get conversions broken down by conversion action.

    Returns counts, value, and cost-per-conversion aggregated across the account.
    date_range: LAST_7_DAYS, LAST_30_DAYS, THIS_MONTH, LAST_MONTH, etc.
    conversion_action_id: optional filter to a single action.
    """
    ga_service = client.get_service("GoogleAdsService")

    ca_filter = ""
    if conversion_action_id:
        ca_filter = f"AND segments.conversion_action = 'customers/{customer_id}/conversionActions/{conversion_action_id}'"

    query = f"""
        SELECT
            segments.conversion_action,
            segments.conversion_action_name,
            segments.conversion_action_category,
            metrics.conversions,
            metrics.conversions_value,
            metrics.all_conversions,
            metrics.all_conversions_value
        FROM customer
        WHERE {_date_clause(date_range)}
          {ca_filter}
        ORDER BY metrics.conversions DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            seg = row.segments
            m = row.metrics
            conversions = m.conversions
            results.append({
                "conversion_action_resource": seg.conversion_action,
                "conversion_action_name": seg.conversion_action_name,
                "category": seg.conversion_action_category.name,
                "conversions": round(conversions, 2),
                "conversions_value": round(m.conversions_value, 2),
                "all_conversions": round(m.all_conversions, 2),
                "all_conversions_value": round(m.all_conversions_value, 2),
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex
