"""Callout extensions and structured snippets via the Asset API."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error


def _link_assets_to_campaign(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    asset_resource_names: list[str],
    field_type_enum,
) -> list[str]:
    """Wire a list of assets to a campaign via CampaignAssetService."""
    campaign_asset_service = client.get_service("CampaignAssetService")
    campaign_service = client.get_service("CampaignService")
    campaign_resource = campaign_service.campaign_path(customer_id, campaign_id)

    operations = []
    for asset_rn in asset_resource_names:
        op = client.get_type("CampaignAssetOperation")
        ca = op.create
        ca.asset = asset_rn
        ca.campaign = campaign_resource
        ca.field_type = field_type_enum
        operations.append(op)

    response = campaign_asset_service.mutate_campaign_assets(
        customer_id=customer_id, operations=operations
    )
    return [r.resource_name for r in response.results]


def create_callout_extensions(
    client: GoogleAdsClient,
    customer_id: str,
    callout_texts: list[str],
    campaign_id: str | None = None,
) -> dict:
    """
    Create callout extension assets and optionally link them to a campaign.
    callout_texts: list of strings, max 25 chars each, max 20 per campaign.
    campaign_id: if provided, links the callouts to that campaign.
    """
    asset_service = client.get_service("AssetService")

    # Create assets
    operations = []
    for text in callout_texts:
        if len(text) > 25:
            return {"success": False, "error": f"Callout '{text}' exceeds 25-char limit ({len(text)} chars)."}
        op = client.get_type("AssetOperation")
        asset = op.create
        asset.callout_asset.callout_text = text
        operations.append(op)

    try:
        response = asset_service.mutate_assets(customer_id=customer_id, operations=operations)
        asset_rns = [r.resource_name for r in response.results]
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}

    result = {"success": True, "created_count": len(asset_rns), "asset_resource_names": asset_rns}

    if campaign_id:
        try:
            field_type = client.enums.AssetFieldTypeEnum.CALLOUT
            linked = _link_assets_to_campaign(client, customer_id, campaign_id, asset_rns, field_type)
            result["linked_to_campaign"] = campaign_id
            result["campaign_asset_resource_names"] = linked
        except GoogleAdsException as ex:
            result["link_error"] = format_google_ads_error(ex)

    return result


def create_sitelinks(
    client: GoogleAdsClient,
    customer_id: str,
    sitelinks: list[dict],
    campaign_id: str | None = None,
) -> dict:
    """Create sitelink assets and optionally link them to a campaign.

    sitelinks: list of dicts with keys:
      link_text: str: anchor text shown in the ad (max 25 chars)
      final_url: str: destination URL
      description1: str: optional description line 1 (max 35 chars)
      description2: str: optional description line 2 (max 35 chars)
    campaign_id: if provided, links the sitelinks to that campaign.
    """
    asset_service = client.get_service("AssetService")

    for sl in sitelinks:
        if len(sl.get("link_text", "")) > 25:
            return {
                "success": False,
                "error": f"link_text '{sl['link_text']}' exceeds 25-char limit.",
            }
        for field in ("description1", "description2"):
            if len(sl.get(field, "")) > 35:
                return {
                    "success": False,
                    "error": f"{field} '{sl[field]}' exceeds 35-char limit.",
                }

    operations = []
    for sl in sitelinks:
        op = client.get_type("AssetOperation")
        asset = op.create
        asset.final_urls.append(sl["final_url"])
        sitelink = asset.sitelink_asset
        sitelink.link_text = sl["link_text"]
        if sl.get("description1"):
            sitelink.description1 = sl["description1"]
        if sl.get("description2"):
            sitelink.description2 = sl["description2"]
        operations.append(op)

    try:
        response = asset_service.mutate_assets(customer_id=customer_id, operations=operations)
        asset_rns = [r.resource_name for r in response.results]
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}

    result = {
        "success": True,
        "created_count": len(asset_rns),
        "asset_resource_names": asset_rns,
    }

    if campaign_id:
        try:
            field_type = client.enums.AssetFieldTypeEnum.SITELINK
            linked = _link_assets_to_campaign(client, customer_id, campaign_id, asset_rns, field_type)
            result["linked_to_campaign"] = campaign_id
            result["campaign_asset_resource_names"] = linked
        except GoogleAdsException as ex:
            result["link_error"] = format_google_ads_error(ex)

    return result


def upload_image_asset(
    client: GoogleAdsClient,
    customer_id: str,
    image_url: str,
    name: str,
    field_type: str = "MARKETING_IMAGE",
) -> dict:
    """Upload an image from a URL as a Google Ads image asset.

    image_url: publicly accessible URL to the image
    name: display name for the asset (used internally)
    field_type: MARKETING_IMAGE (1.91:1 landscape) | SQUARE_MARKETING_IMAGE (1:1) |
                PORTRAIT_MARKETING_IMAGE (4:5) | LOGO | LANDSCAPE_LOGO
    Returns the asset resource name to use when creating asset groups.
    """
    import urllib.request

    try:
        with urllib.request.urlopen(image_url, timeout=15) as resp:
            image_data = resp.read()
    except Exception as ex:
        return {"success": False, "error": f"Failed to fetch image from URL: {ex}"}

    asset_service = client.get_service("AssetService")
    op = client.get_type("AssetOperation")
    asset = op.create
    asset.name = name
    asset.image_asset.data = image_data

    try:
        response = asset_service.mutate_assets(customer_id=customer_id, operations=[op])
        asset_rn = response.results[0].resource_name
        return {
            "success": True,
            "asset_resource_name": asset_rn,
            "field_type": field_type,
            "name": name,
            "note": f"Use asset_resource_name when calling create_asset_group. field_type hint: {field_type}",
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def upload_video_asset(
    client: GoogleAdsClient,
    customer_id: str,
    youtube_video_id: str,
    name: str,
) -> dict:
    """Register a YouTube video as a Google Ads video asset.

    youtube_video_id: the video ID from the YouTube URL
      (e.g. for https://youtube.com/watch?v=dQw4w9WgXcQ the ID is 'dQw4w9WgXcQ')
    name: display name for the asset
    Returns the asset resource name to use when creating asset groups.
    """
    asset_service = client.get_service("AssetService")
    op = client.get_type("AssetOperation")
    asset = op.create
    asset.name = name
    asset.youtube_video_asset.youtube_video_id = youtube_video_id

    try:
        response = asset_service.mutate_assets(customer_id=customer_id, operations=[op])
        asset_rn = response.results[0].resource_name
        return {
            "success": True,
            "asset_resource_name": asset_rn,
            "youtube_video_id": youtube_video_id,
            "name": name,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def create_structured_snippet(
    client: GoogleAdsClient,
    customer_id: str,
    header: str,
    values: list[str],
    campaign_id: str | None = None,
) -> dict:
    """
    Create a structured snippet asset and optionally link it to a campaign.
    header: one of Google's predefined headers (e.g. 'Types', 'Services', 'Service catalog').
    values: list of snippet values, 3-10 items, max 25 chars each.
    campaign_id: if provided, links the snippet to that campaign.
    """
    if len(values) < 3:
        return {"success": False, "error": "Structured snippets require at least 3 values."}
    if len(values) > 10:
        return {"success": False, "error": "Structured snippets allow at most 10 values."}
    for v in values:
        if len(v) > 25:
            return {"success": False, "error": f"Snippet value '{v}' exceeds 25-char limit ({len(v)} chars)."}

    asset_service = client.get_service("AssetService")
    op = client.get_type("AssetOperation")
    asset = op.create
    asset.structured_snippet_asset.header = header
    asset.structured_snippet_asset.values.extend(values)

    try:
        response = asset_service.mutate_assets(customer_id=customer_id, operations=[op])
        asset_rn = response.results[0].resource_name
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}

    result = {"success": True, "asset_resource_name": asset_rn, "header": header, "values": values}

    if campaign_id:
        try:
            field_type = client.enums.AssetFieldTypeEnum.STRUCTURED_SNIPPET
            linked = _link_assets_to_campaign(client, customer_id, campaign_id, [asset_rn], field_type)
            result["linked_to_campaign"] = campaign_id
            result["campaign_asset_resource_names"] = linked
        except GoogleAdsException as ex:
            result["link_error"] = format_google_ads_error(ex)

    return result
