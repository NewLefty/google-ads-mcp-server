"""Ad creation: Responsive Search Ads (RSA)."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error
from utils import validate_headlines, validate_descriptions


def create_responsive_search_ad(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    headlines: list[str],
    descriptions: list[str],
    final_url: str,
    path1: str = "",
    path2: str = "",
    status: str = "PAUSED",
) -> dict:
    """
    Create a Responsive Search Ad in the given ad group.
    headlines: 3-15 strings, max 30 chars each
    descriptions: 2-4 strings, max 90 chars each
    """
    headline_errors = validate_headlines(headlines)
    desc_errors = validate_descriptions(descriptions)
    all_errors = headline_errors + desc_errors
    if all_errors:
        return {"success": False, "error": "\n".join(all_errors)}

    ad_group_service = client.get_service("AdGroupService")
    ad_group_ad_service = client.get_service("AdGroupAdService")

    ad_group_ad_op = client.get_type("AdGroupAdOperation")
    ad_group_ad = ad_group_ad_op.create
    ad_group_ad.status = client.enums.AdGroupAdStatusEnum[status.upper()]
    ad_group_ad.ad_group = ad_group_service.ad_group_path(customer_id, ad_group_id)

    ad = ad_group_ad.ad
    ad.final_urls.append(final_url)

    rsa = ad.responsive_search_ad
    for text in headlines:
        asset = client.get_type("AdTextAsset")
        asset.text = text
        rsa.headlines.append(asset)

    for text in descriptions:
        asset = client.get_type("AdTextAsset")
        asset.text = text
        rsa.descriptions.append(asset)

    if path1:
        rsa.path1 = path1
    if path2:
        rsa.path2 = path2

    try:
        response = ad_group_ad_service.mutate_ad_group_ads(
            customer_id=customer_id,
            operations=[ad_group_ad_op],
        )
        resource_name = response.results[0].resource_name
        ad_id = resource_name.split("~")[-1]

        return {
            "success": True,
            "ad_id": ad_id,
            "ad_resource_name": resource_name,
            "headline_count": len(headlines),
            "description_count": len(descriptions),
            "status": status.upper(),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def update_ad(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    ad_id: str,
    headlines: list[str] | None = None,
    descriptions: list[str] | None = None,
    final_url: str | None = None,
    path1: str | None = None,
    path2: str | None = None,
    status: str | None = None,
) -> dict:
    """Update an existing RSA ad. Provide only the fields you want to change.

    headlines/descriptions replace the entire list when provided: supply all
    headlines/descriptions you want on the ad, not just the new ones.
    """
    # RSA text, URLs and paths live on the Ad and are edited through AdService.
    # Status lives on the AdGroupAd and is edited through AdGroupAdService.
    ad_op = client.get_type("AdOperation")
    ad = ad_op.update
    ad.resource_name = client.get_service("AdService").ad_path(customer_id, ad_id)
    ad_paths: list[str] = []
    changed: list[str] = []

    if headlines is not None:
        errors = validate_headlines(headlines)
        if errors:
            return {"success": False, "error": "\n".join(errors)}
        for text in headlines:
            asset = client.get_type("AdTextAsset")
            asset.text = text
            ad.responsive_search_ad.headlines.append(asset)
        ad_paths.append("responsive_search_ad.headlines")
        changed.append(f"headlines ({len(headlines)})")

    if descriptions is not None:
        errors = validate_descriptions(descriptions)
        if errors:
            return {"success": False, "error": "\n".join(errors)}
        for text in descriptions:
            asset = client.get_type("AdTextAsset")
            asset.text = text
            ad.responsive_search_ad.descriptions.append(asset)
        ad_paths.append("responsive_search_ad.descriptions")
        changed.append(f"descriptions ({len(descriptions)})")

    if final_url is not None:
        ad.final_urls.append(final_url)
        ad_paths.append("final_urls")
        changed.append(f"final_url={final_url!r}")

    if path1 is not None:
        ad.responsive_search_ad.path1 = path1
        ad_paths.append("responsive_search_ad.path1")
        changed.append(f"path1={path1!r}")

    if path2 is not None:
        ad.responsive_search_ad.path2 = path2
        ad_paths.append("responsive_search_ad.path2")
        changed.append(f"path2={path2!r}")

    if not ad_paths and status is None:
        return {"success": False, "error": "No fields provided to update."}

    try:
        if ad_paths:
            ad_op.update_mask.paths.extend(ad_paths)
            client.get_service("AdService").mutate_ads(customer_id=customer_id, operations=[ad_op])
        if status is not None:
            aga_op = client.get_type("AdGroupAdOperation")
            aga_op.update.resource_name = client.get_service("AdGroupAdService").ad_group_ad_path(
                customer_id, ad_group_id, ad_id)
            aga_op.update.status = client.enums.AdGroupAdStatusEnum[status.upper()]
            aga_op.update_mask.paths.append("status")
            client.get_service("AdGroupAdService").mutate_ad_group_ads(customer_id=customer_id, operations=[aga_op])
            changed.append(f"status={status.upper()}")
        return {
            "success": True,
            "ad_id": ad_id,
            "ad_group_id": ad_group_id,
            "updated_fields": changed,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def list_ads(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str | None = None,
) -> list[dict]:
    """List ads with creative details, optionally filtered by ad group."""
    ga_service = client.get_service("GoogleAdsService")

    query = """
        SELECT
            ad_group_ad.ad.id,
            ad_group_ad.ad.final_urls,
            ad_group_ad.ad.responsive_search_ad.headlines,
            ad_group_ad.ad.responsive_search_ad.descriptions,
            ad_group_ad.ad.responsive_search_ad.path1,
            ad_group_ad.ad.responsive_search_ad.path2,
            ad_group_ad.status,
            ad_group_ad.ad_group
        FROM ad_group_ad
        WHERE ad_group_ad.status != 'REMOVED'
    """
    if ad_group_id:
        query += f" AND ad_group.id = {ad_group_id}"

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        ads = []
        for row in response:
            rsa = row.ad_group_ad.ad.responsive_search_ad
            ads.append({
                "ad_id": str(row.ad_group_ad.ad.id),
                "status": row.ad_group_ad.status.name,
                "ad_group_resource_name": row.ad_group_ad.ad_group,
                "final_urls": list(row.ad_group_ad.ad.final_urls),
                "headlines": [a.text for a in rsa.headlines],
                "descriptions": [a.text for a in rsa.descriptions],
                "path1": rsa.path1,
                "path2": rsa.path2,
            })
        return ads
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex
