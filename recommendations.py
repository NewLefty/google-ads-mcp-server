"""Google Ads Recommendations API: retrieve, apply, and dismiss recommendations."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error

# Human-readable labels for the most common recommendation types
_TYPE_LABELS = {
    "KEYWORD": "Add keywords",
    "TEXT_AD": "Add new ads",
    "TARGET_CPA_OPT_IN": "Switch to Target CPA",
    "TARGET_ROAS_OPT_IN": "Switch to Target ROAS",
    "MAXIMIZE_CONVERSIONS_OPT_IN": "Switch to Maximize Conversions",
    "MAXIMIZE_CONVERSION_VALUE_OPT_IN": "Switch to Maximize Conversion Value",
    "ENHANCED_CPC_OPT_IN": "Enable Enhanced CPC",
    "SEARCH_PARTNERS_OPT_IN": "Opt into Search Partners",
    "SITELINK_EXTENSION": "Add sitelinks",
    "CALL_EXTENSION": "Add call extension",
    "CALLOUT_EXTENSION": "Add callout extensions",
    "KEYWORD_MATCH_TYPE": "Update keyword match types",
    "MOVE_UNUSED_BUDGET": "Move unused budget",
    "FORECASTING_CAMPAIGN_BUDGET": "Increase budget (forecast)",
    "MARGINAL_ROI_CAMPAIGN_BUDGET": "Increase budget (marginal ROI)",
    "RESPONSIVE_SEARCH_AD": "Add responsive search ad",
    "RESPONSIVE_SEARCH_AD_IMPROVE_AD_STRENGTH": "Improve RSA ad strength",
    "RAISE_TARGET_CPA_BID_TOO_LOW": "Raise Target CPA (currently too low)",
    "LOWER_TARGET_ROAS": "Lower Target ROAS (currently too high)",
}


def get_recommendations(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    recommendation_types: list[str] | None = None,
) -> list[dict]:
    """List Google's automated recommendations for this account.

    campaign_id: optional filter to a single campaign.
    recommendation_types: optional list of type strings to filter
      (e.g. ['KEYWORD', 'TARGET_CPA_OPT_IN']). Omit to return all.
    Returns resource_name (needed for apply/dismiss), type, description, and impact estimates.
    """
    ga_service = client.get_service("GoogleAdsService")

    filters = ["recommendation.dismissed = FALSE"]
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if recommendation_types:
        quoted = ", ".join(f"'{t.upper()}'" for t in recommendation_types)
        filters.append(f"recommendation.type IN ({quoted})")

    where_clause = " AND ".join(filters)

    query = f"""
        SELECT
            recommendation.resource_name,
            recommendation.type,
            recommendation.campaign,
            recommendation.ad_group,
            recommendation.dismissed
        FROM recommendation
        WHERE {where_clause}
        ORDER BY recommendation.type
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            rec = row.recommendation
            rec_type = rec.type_.name

            campaign_resource = rec.campaign
            camp_id = campaign_resource.split("/")[-1] if campaign_resource else None

            results.append({
                "resource_name": rec.resource_name,
                "type": rec_type,
                "label": _TYPE_LABELS.get(rec_type, rec_type),
                "campaign_id": camp_id,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def apply_recommendation(
    client: GoogleAdsClient,
    customer_id: str,
    resource_name: str,
) -> dict:
    """Apply a single recommendation.

    resource_name: the recommendation resource name from get_recommendations
      (format: customers/{id}/recommendations/{rec_id})
    Note: some recommendation types (e.g. TARGET_CPA_OPT_IN) accept optional
    parameters. This applies with Google's suggested defaults.
    """
    recommendation_service = client.get_service("RecommendationService")

    op = client.get_type("ApplyRecommendationOperation")
    op.resource_name = resource_name

    try:
        response = recommendation_service.apply_recommendation(
            customer_id=customer_id,
            operations=[op],
        )
        applied = [r.resource_name for r in response.results]
        return {
            "success": True,
            "applied_resource_name": applied[0] if applied else resource_name,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def dismiss_recommendations(
    client: GoogleAdsClient,
    customer_id: str,
    resource_names: list[str],
) -> dict:
    """Dismiss one or more recommendations so they no longer appear.

    resource_names: list of recommendation resource names from get_recommendations.
    """
    recommendation_service = client.get_service("RecommendationService")

    request = client.get_type("DismissRecommendationRequest")
    request.customer_id = customer_id
    for rn in resource_names:
        op = request.operations.add()
        op.resource_name = rn

    try:
        response = recommendation_service.dismiss_recommendation(request=request)
        dismissed = [r.resource_name for r in response.results]
        return {
            "success": True,
            "dismissed_count": len(dismissed),
            "dismissed_resource_names": dismissed,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}
