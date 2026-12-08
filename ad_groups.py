"""Ad Group CRUD operations."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error
from utils import micros, validate_status


def create_ad_group(
    client: GoogleAdsClient,
    customer_id: str,
    name: str,
    campaign_id: str,
    cpc_bid_usd: float = 1.0,
    status: str = "PAUSED",
) -> dict:
    """Create an ad group within a campaign."""
    campaign_service = client.get_service("CampaignService")
    ad_group_service = client.get_service("AdGroupService")

    ad_group_op = client.get_type("AdGroupOperation")
    ad_group = ad_group_op.create
    ad_group.name = name
    ad_group.status = client.enums.AdGroupStatusEnum[status.upper()]
    ad_group.campaign = campaign_service.campaign_path(customer_id, campaign_id)
    ad_group.type_ = client.enums.AdGroupTypeEnum.SEARCH_STANDARD
    ad_group.cpc_bid_micros = micros(cpc_bid_usd)

    try:
        response = ad_group_service.mutate_ad_groups(
            customer_id=customer_id,
            operations=[ad_group_op],
        )
        resource_name = response.results[0].resource_name
        ad_group_id = resource_name.split("/")[-1]

        return {
            "success": True,
            "ad_group_id": ad_group_id,
            "ad_group_resource_name": resource_name,
            "status": status.upper(),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def list_ad_groups(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
) -> list[dict]:
    """List ad groups, optionally filtered by campaign."""
    ga_service = client.get_service("GoogleAdsService")

    query = """
        SELECT
            ad_group.id,
            ad_group.name,
            ad_group.status,
            ad_group.campaign,
            ad_group.cpc_bid_micros
        FROM ad_group
        WHERE ad_group.status != 'REMOVED'
    """
    if campaign_id:
        query += f" AND campaign.id = {campaign_id}"
    query += " ORDER BY ad_group.name"

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        ad_groups = []
        for row in response:
            ad_groups.append({
                "ad_group_id": str(row.ad_group.id),
                "name": row.ad_group.name,
                "status": row.ad_group.status.name,
                "campaign_resource_name": row.ad_group.campaign,
                "cpc_bid_usd": row.ad_group.cpc_bid_micros / 1_000_000,
            })
        return ad_groups
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def update_ad_group(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    name: str | None = None,
    cpc_bid_usd: float | None = None,
    final_url_suffix: str | None = None,
    tracking_url_template: str | None = None,
) -> dict:
    """Update any combination of ad group settings. Only provided fields are changed."""
    ad_group_service = client.get_service("AdGroupService")

    paths: list[str] = []
    op = client.get_type("AdGroupOperation")
    ad_group = op.update
    ad_group.resource_name = ad_group_service.ad_group_path(customer_id, ad_group_id)
    changed: list[str] = []

    if name is not None:
        ad_group.name = name
        paths.append("name")
        changed.append(f"name={name!r}")

    if cpc_bid_usd is not None:
        ad_group.cpc_bid_micros = micros(cpc_bid_usd)
        paths.append("cpc_bid_micros")
        changed.append(f"cpc_bid_usd={cpc_bid_usd}")

    if final_url_suffix is not None:
        ad_group.final_url_suffix = final_url_suffix
        paths.append("final_url_suffix")
        changed.append("final_url_suffix")

    if tracking_url_template is not None:
        ad_group.tracking_url_template = tracking_url_template
        paths.append("tracking_url_template")
        changed.append("tracking_url_template")

    if not paths:
        return {"success": False, "error": "No fields provided to update."}

    op.update_mask.paths.extend(paths)

    try:
        response = ad_group_service.mutate_ad_groups(
            customer_id=customer_id, operations=[op]
        )
        return {
            "success": True,
            "ad_group_id": ad_group_id,
            "updated_fields": changed,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def update_ad_group_status(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    status: str,
) -> dict:
    """Pause or enable an ad group."""
    validate_status(status)
    ad_group_service = client.get_service("AdGroupService")

    ad_group_op = client.get_type("AdGroupOperation")
    ad_group = ad_group_op.update
    ad_group.resource_name = ad_group_service.ad_group_path(customer_id, ad_group_id)
    ad_group.status = client.enums.AdGroupStatusEnum[status.upper()]
    ad_group_op.update_mask.paths.append("status")

    try:
        response = ad_group_service.mutate_ad_groups(
            customer_id=customer_id,
            operations=[ad_group_op],
        )
        return {
            "success": True,
            "ad_group_resource_name": response.results[0].resource_name,
            "new_status": status.upper(),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}
