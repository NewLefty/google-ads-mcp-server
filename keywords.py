"""Keyword management."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error
from utils import validate_match_type, micros


def create_keywords(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    keywords: list[dict],
    cpc_bid_usd: float | None = None,
) -> dict:
    """
    Add keywords to an ad group.
    keywords: list of {"text": "keyword text", "match_type": "EXACT|PHRASE|BROAD"}
    cpc_bid_usd: optional per-keyword bid override; if None, ad group bid is used
    """
    ad_group_service = client.get_service("AdGroupService")
    ad_group_criterion_service = client.get_service("AdGroupCriterionService")

    operations = []
    for kw in keywords:
        validate_match_type(kw.get("match_type", "BROAD"))

        op = client.get_type("AdGroupCriterionOperation")
        criterion = op.create
        criterion.ad_group = ad_group_service.ad_group_path(customer_id, ad_group_id)
        criterion.status = client.enums.AdGroupCriterionStatusEnum.ENABLED
        criterion.keyword.text = kw["text"]
        criterion.keyword.match_type = client.enums.KeywordMatchTypeEnum[
            kw.get("match_type", "BROAD").upper()
        ]
        if cpc_bid_usd is not None:
            criterion.cpc_bid_micros = micros(cpc_bid_usd)
        operations.append(op)

    try:
        response = ad_group_criterion_service.mutate_ad_group_criteria(
            customer_id=customer_id,
            operations=operations,
        )
        created = []
        for result in response.results:
            criterion_id = result.resource_name.split("~")[-1]
            created.append({
                "criterion_id": criterion_id,
                "resource_name": result.resource_name,
            })
        return {"success": True, "created_count": len(created), "keywords": created}
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def update_keyword(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    criterion_id: str,
    status: str | None = None,
    cpc_bid_usd: float | None = None,
    final_url: str | None = None,
) -> dict:
    """Update an existing keyword criterion. Only provided fields are changed.

    status: ENABLED | PAUSED | REMOVED
    cpc_bid_usd: keyword-level CPC bid override (set to 0 to remove the override)
    final_url: keyword-level final URL override
    """
    ad_group_criterion_service = client.get_service("AdGroupCriterionService")
    ad_group_service = client.get_service("AdGroupService")

    paths: list[str] = []
    op = client.get_type("AdGroupCriterionOperation")
    criterion = op.update
    criterion.resource_name = (
        f"customers/{customer_id}/adGroupCriteria/{ad_group_id}~{criterion_id}"
    )
    changed: list[str] = []

    if status is not None:
        criterion.status = client.enums.AdGroupCriterionStatusEnum[status.upper()]
        paths.append("status")
        changed.append(f"status={status.upper()}")

    if cpc_bid_usd is not None:
        criterion.cpc_bid_micros = micros(cpc_bid_usd)
        paths.append("cpc_bid_micros")
        changed.append(f"cpc_bid_usd={cpc_bid_usd}")

    if final_url is not None:
        del criterion.final_urls[:]
        criterion.final_urls.append(final_url)
        paths.append("final_urls")
        changed.append(f"final_url={final_url!r}")

    if not paths:
        return {"success": False, "error": "No fields provided to update."}

    op.update_mask.paths.extend(paths)

    try:
        ad_group_criterion_service.mutate_ad_group_criteria(
            customer_id=customer_id, operations=[op]
        )
        return {
            "success": True,
            "criterion_id": criterion_id,
            "ad_group_id": ad_group_id,
            "updated_fields": changed,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def create_negative_keywords(
    client: GoogleAdsClient,
    customer_id: str,
    keywords: list[dict],
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
) -> dict:
    """
    Add negative keywords at the campaign or ad group level.
    Exactly one of campaign_id or ad_group_id must be provided.
    keywords: list of {"text": "...", "match_type": "EXACT|PHRASE|BROAD"}
    """
    if not campaign_id and not ad_group_id:
        return {"success": False, "error": "Provide either campaign_id or ad_group_id."}
    if campaign_id and ad_group_id:
        return {"success": False, "error": "Provide campaign_id OR ad_group_id, not both."}

    if campaign_id:
        campaign_criterion_service = client.get_service("CampaignCriterionService")
        campaign_service = client.get_service("CampaignService")
        operations = []
        for kw in keywords:
            validate_match_type(kw.get("match_type", "BROAD"))
            op = client.get_type("CampaignCriterionOperation")
            criterion = op.create
            criterion.campaign = campaign_service.campaign_path(customer_id, campaign_id)
            criterion.negative = True
            criterion.keyword.text = kw["text"]
            criterion.keyword.match_type = client.enums.KeywordMatchTypeEnum[
                kw.get("match_type", "BROAD").upper()
            ]
            operations.append(op)
        try:
            response = campaign_criterion_service.mutate_campaign_criteria(
                customer_id=customer_id, operations=operations
            )
            created = [{"resource_name": r.resource_name} for r in response.results]
            return {"success": True, "level": "campaign", "created_count": len(created), "keywords": created}
        except GoogleAdsException as ex:
            return {"success": False, "error": format_google_ads_error(ex)}

    else:
        ad_group_criterion_service = client.get_service("AdGroupCriterionService")
        ad_group_service = client.get_service("AdGroupService")
        operations = []
        for kw in keywords:
            validate_match_type(kw.get("match_type", "BROAD"))
            op = client.get_type("AdGroupCriterionOperation")
            criterion = op.create
            criterion.ad_group = ad_group_service.ad_group_path(customer_id, ad_group_id)
            criterion.negative = True
            criterion.keyword.text = kw["text"]
            criterion.keyword.match_type = client.enums.KeywordMatchTypeEnum[
                kw.get("match_type", "BROAD").upper()
            ]
            operations.append(op)
        try:
            response = ad_group_criterion_service.mutate_ad_group_criteria(
                customer_id=customer_id, operations=operations
            )
            created = [{"resource_name": r.resource_name} for r in response.results]
            return {"success": True, "level": "ad_group", "created_count": len(created), "keywords": created}
        except GoogleAdsException as ex:
            return {"success": False, "error": format_google_ads_error(ex)}


def list_negative_keywords(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
) -> dict:
    """List negative keywords at campaign and ad group level.

    Returns two lists: campaign_negatives and ad_group_negatives.
    Filter by campaign_id to scope results to a single campaign.
    """
    ga_service = client.get_service("GoogleAdsService")

    # Campaign-level negatives
    campaign_query = """
        SELECT
            campaign_criterion.criterion_id,
            campaign_criterion.keyword.text,
            campaign_criterion.keyword.match_type,
            campaign_criterion.campaign,
            campaign.name,
            campaign.id
        FROM campaign_criterion
        WHERE campaign_criterion.type = 'KEYWORD'
          AND campaign_criterion.negative = TRUE
          AND campaign_criterion.status != 'REMOVED'
    """
    if campaign_id:
        campaign_query += f" AND campaign.id = {campaign_id}"

    # Ad group-level negatives
    ag_query = """
        SELECT
            ad_group_criterion.criterion_id,
            ad_group_criterion.keyword.text,
            ad_group_criterion.keyword.match_type,
            ad_group_criterion.ad_group,
            ad_group.name,
            campaign.name,
            campaign.id
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD'
          AND ad_group_criterion.negative = TRUE
          AND ad_group_criterion.status != 'REMOVED'
    """
    if campaign_id:
        ag_query += f" AND campaign.id = {campaign_id}"

    try:
        campaign_negatives = []
        for row in ga_service.search(customer_id=customer_id, query=campaign_query):
            c = row.campaign_criterion
            campaign_negatives.append({
                "criterion_id": str(c.criterion_id),
                "text": c.keyword.text,
                "match_type": c.keyword.match_type.name,
                "level": "campaign",
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
            })

        ad_group_negatives = []
        for row in ga_service.search(customer_id=customer_id, query=ag_query):
            c = row.ad_group_criterion
            ad_group_negatives.append({
                "criterion_id": str(c.criterion_id),
                "text": c.keyword.text,
                "match_type": c.keyword.match_type.name,
                "level": "ad_group",
                "ad_group_resource_name": c.ad_group,
                "ad_group_name": row.ad_group.name,
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
            })

        return {
            "campaign_negatives": campaign_negatives,
            "ad_group_negatives": ad_group_negatives,
            "total": len(campaign_negatives) + len(ad_group_negatives),
        }
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def list_keywords(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str | None = None,
    campaign_id: str | None = None,
) -> list[dict]:
    """List keywords, optionally filtered by ad group or campaign."""
    ga_service = client.get_service("GoogleAdsService")

    query = """
        SELECT
            ad_group_criterion.criterion_id,
            ad_group_criterion.keyword.text,
            ad_group_criterion.keyword.match_type,
            ad_group_criterion.status,
            ad_group_criterion.cpc_bid_micros,
            ad_group_criterion.ad_group
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD'
          AND ad_group_criterion.status != 'REMOVED'
    """
    if ad_group_id:
        query += f" AND ad_group.id = {ad_group_id}"
    if campaign_id:
        query += f" AND campaign.id = {campaign_id}"

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        keywords = []
        for row in response:
            c = row.ad_group_criterion
            keywords.append({
                "criterion_id": str(c.criterion_id),
                "text": c.keyword.text,
                "match_type": c.keyword.match_type.name,
                "status": c.status.name,
                "cpc_bid_usd": c.cpc_bid_micros / 1_000_000 if c.cpc_bid_micros else None,
                "ad_group_resource_name": c.ad_group,
            })
        return keywords
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex
