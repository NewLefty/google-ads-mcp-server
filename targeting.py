"""Geo, device, ad schedule, and demographic targeting."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error


def suggest_geo_targets(
    client: GoogleAdsClient,
    location_names: list[str],
    locale: str = "en",
    country_code: str | None = None,
) -> list[dict]:
    """Suggest geo target constant IDs by location name.
    Use the returned IDs with manage_geo_targets."""
    geo_service = client.get_service("GeoTargetConstantService")

    request = client.get_type("SuggestGeoTargetConstantsRequest")
    request.locale = locale
    if country_code:
        request.country_code = country_code
    for name in location_names:
        request.location_names.names.append(name)

    try:
        response = geo_service.suggest_geo_target_constants(request=request)
        results = []
        for suggestion in response.geo_target_constant_suggestions:
            gtc = suggestion.geo_target_constant
            results.append({
                "id": gtc.id,
                "name": gtc.name,
                "country_code": gtc.country_code,
                "target_type": gtc.target_type,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def list_geo_targets(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
) -> list[dict]:
    """List geo target location criteria for campaigns.

    Returns all location targets (and exclusions) currently configured.
    campaign_id: optional filter to a single campaign.
    """
    ga_service = client.get_service("GoogleAdsService")

    extra = f"AND campaign.id = {campaign_id}" if campaign_id else ""

    query = f"""
        SELECT
            campaign_criterion.criterion_id,
            campaign_criterion.location.geo_target_constant,
            campaign_criterion.negative,
            campaign.id,
            campaign.name
        FROM campaign_criterion
        WHERE campaign_criterion.type = 'LOCATION'
          AND campaign.status != 'REMOVED'
          {extra}
        ORDER BY campaign.id
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            cc = row.campaign_criterion
            geo_id = cc.location.geo_target_constant.split("/")[-1] if cc.location.geo_target_constant else None
            results.append({
                "criterion_id": str(cc.criterion_id),
                "geo_target_constant": cc.location.geo_target_constant,
                "geo_id": geo_id,
                "negative": cc.negative,
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def manage_geo_targets(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    action: str,
    location_ids: list[int],
    negative: bool = False,
) -> dict:
    """Add or remove geo target location criteria for a campaign.

    action: ADD or REMOVE
    location_ids: numeric geo target constant IDs (use suggest_geo_targets to look up names -> IDs)
    negative: if True, adds as excluded locations (ADD only)
    """
    action = action.upper()
    if action not in ("ADD", "REMOVE"):
        return {"success": False, "error": "action must be ADD or REMOVE"}

    campaign_criterion_service = client.get_service("CampaignCriterionService")
    campaign_service = client.get_service("CampaignService")
    campaign_resource = campaign_service.campaign_path(customer_id, campaign_id)

    operations = []

    if action == "ADD":
        for loc_id in location_ids:
            op = client.get_type("CampaignCriterionOperation")
            criterion = op.create
            criterion.campaign = campaign_resource
            criterion.negative = negative
            criterion.location.geo_target_constant = f"geoTargetConstants/{loc_id}"
            operations.append(op)

    else:  # REMOVE: query existing criteria to get resource names
        ga_service = client.get_service("GoogleAdsService")
        query = f"""
            SELECT
                campaign_criterion.criterion_id,
                campaign_criterion.location.geo_target_constant
            FROM campaign_criterion
            WHERE campaign.id = {campaign_id}
              AND campaign_criterion.type = 'LOCATION'
        """
        try:
            response = ga_service.search(customer_id=customer_id, query=query)
        except GoogleAdsException as ex:
            return {"success": False, "error": format_google_ads_error(ex)}

        location_id_set = set(location_ids)
        for row in response:
            cc = row.campaign_criterion
            existing_loc_id = int(cc.location.geo_target_constant.split("/")[-1])
            if existing_loc_id in location_id_set:
                rn = campaign_criterion_service.campaign_criterion_path(
                    customer_id, campaign_id, cc.criterion_id
                )
                op = client.get_type("CampaignCriterionOperation")
                op.remove = rn
                operations.append(op)

        if not operations:
            return {"success": False, "error": "No matching geo targets found on this campaign."}

    try:
        response = campaign_criterion_service.mutate_campaign_criteria(
            customer_id=customer_id, operations=operations
        )
        return {
            "success": True,
            "action": action,
            "campaign_id": campaign_id,
            "location_ids": location_ids,
            "affected_count": len(response.results),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def get_device_bids(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
) -> dict:
    """Get current device bid adjustments for a campaign.

    Returns the bid_modifier for each configured device (MOBILE, DESKTOP, TABLET, CONNECTED_TV).
    Devices with no explicit adjustment are not returned (they inherit the default modifier of 1.0).
    """
    ga_service = client.get_service("GoogleAdsService")

    query = f"""
        SELECT
            campaign_criterion.criterion_id,
            campaign_criterion.device.type,
            campaign_criterion.bid_modifier
        FROM campaign_criterion
        WHERE campaign.id = {campaign_id}
          AND campaign_criterion.type = 'DEVICE'
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        adjustments = []
        for row in response:
            cc = row.campaign_criterion
            adjustments.append({
                "device": cc.device.type_.name,
                "bid_modifier": round(cc.bid_modifier, 4) if "bid_modifier" in cc else 1.0,
                "criterion_id": str(cc.criterion_id),
            })
        return {
            "campaign_id": campaign_id,
            "adjustments": adjustments,
            "note": "Devices not listed have no explicit adjustment (effective modifier: 1.0).",
        }
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def manage_device_bids(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    adjustments: list[dict],
) -> dict:
    """Set device bid adjustments for a campaign.

    adjustments: list of {"device": "MOBILE"|"DESKTOP"|"TABLET"|"CONNECTED_TV", "bid_modifier": float}
    bid_modifier: 0.1-10.0 scales the bid. 0.0 opts out (MOBILE only). 1.0 = no change.
    Example: {"device": "MOBILE", "bid_modifier": 1.2} increases mobile bids 20%.
    """
    valid_devices = {"MOBILE", "DESKTOP", "TABLET", "CONNECTED_TV"}

    for adj in adjustments:
        if adj.get("device", "").upper() not in valid_devices:
            return {
                "success": False,
                "error": f"Invalid device '{adj.get('device')}'. Must be one of: {sorted(valid_devices)}",
            }

    ga_service = client.get_service("GoogleAdsService")
    campaign_criterion_service = client.get_service("CampaignCriterionService")

    # Query existing device criteria so we UPDATE rather than duplicate
    query = f"""
        SELECT
            campaign_criterion.criterion_id,
            campaign_criterion.device.type,
            campaign_criterion.bid_modifier
        FROM campaign_criterion
        WHERE campaign.id = {campaign_id}
          AND campaign_criterion.type = 'DEVICE'
    """
    try:
        response = ga_service.search(customer_id=customer_id, query=query)
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}

    # device name -> existing criterion resource name
    existing: dict[str, str] = {}
    for row in response:
        cc = row.campaign_criterion
        device_name = cc.device.type_.name
        rn = campaign_criterion_service.campaign_criterion_path(
            customer_id, campaign_id, cc.criterion_id
        )
        existing[device_name] = rn

    campaign_service = client.get_service("CampaignService")
    campaign_resource = campaign_service.campaign_path(customer_id, campaign_id)

    operations = []
    for adj in adjustments:
        device = adj["device"].upper()
        modifier = float(adj["bid_modifier"])

        op = client.get_type("CampaignCriterionOperation")
        if device in existing:
            criterion = op.update
            criterion.resource_name = existing[device]
            criterion.bid_modifier = modifier
            op.update_mask.paths.append("bid_modifier")
        else:
            criterion = op.create
            criterion.campaign = campaign_resource
            criterion.device.type_ = client.enums.DeviceEnum[device]
            criterion.bid_modifier = modifier

        operations.append(op)

    try:
        response = campaign_criterion_service.mutate_campaign_criteria(
            customer_id=customer_id, operations=operations
        )
        return {
            "success": True,
            "campaign_id": campaign_id,
            "adjustments_applied": len(response.results),
            "adjustments": [
                {"device": a["device"].upper(), "bid_modifier": a["bid_modifier"]}
                for a in adjustments
            ],
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def manage_ad_schedule(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    action: str,
    schedules: list[dict] | None = None,
) -> dict:
    """Manage ad schedule time criteria for a campaign.

    action: ADD, REMOVE, or LIST
    schedules (for ADD/REMOVE): list of dicts with keys:
      day: MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY
      start_hour: 0-23
      end_hour: 1-24
      start_minute / end_minute: ZERO|FIFTEEN|THIRTY|FORTY_FIVE (default ZERO)
    REMOVE matches existing criteria by day + start_hour + end_hour.
    LIST returns all current schedules (schedules param ignored).
    """
    action = action.upper()
    if action not in ("ADD", "REMOVE", "LIST"):
        return {"success": False, "error": "action must be ADD, REMOVE, or LIST"}

    ga_service = client.get_service("GoogleAdsService")
    campaign_criterion_service = client.get_service("CampaignCriterionService")

    # Always fetch existing schedules (needed for LIST and REMOVE matching)
    query = f"""
        SELECT
            campaign_criterion.criterion_id,
            campaign_criterion.ad_schedule.day_of_week,
            campaign_criterion.ad_schedule.start_hour,
            campaign_criterion.ad_schedule.end_hour,
            campaign_criterion.ad_schedule.start_minute,
            campaign_criterion.ad_schedule.end_minute
        FROM campaign_criterion
        WHERE campaign.id = {campaign_id}
          AND campaign_criterion.type = 'AD_SCHEDULE'
    """
    try:
        existing_rows = ga_service.search(customer_id=customer_id, query=query)
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}

    existing = []
    for row in existing_rows:
        cc = row.campaign_criterion
        s = cc.ad_schedule
        existing.append({
            "criterion_id": str(cc.criterion_id),
            "day": s.day_of_week.name,
            "start_hour": s.start_hour,
            "end_hour": s.end_hour,
            "start_minute": s.start_minute.name,
            "end_minute": s.end_minute.name,
        })

    if action == "LIST":
        return {"success": True, "campaign_id": campaign_id, "schedules": existing}

    if not schedules:
        return {"success": False, "error": "schedules list required for ADD/REMOVE"}

    valid_days = {"MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"}
    valid_minutes = {"ZERO", "FIFTEEN", "THIRTY", "FORTY_FIVE"}
    campaign_service = client.get_service("CampaignService")
    campaign_resource = campaign_service.campaign_path(customer_id, campaign_id)
    operations = []

    if action == "ADD":
        for s in schedules:
            day = s.get("day", "").upper()
            if day not in valid_days:
                return {"success": False, "error": f"Invalid day '{day}'. Must be one of: {sorted(valid_days)}"}

            start_min = s.get("start_minute", "ZERO").upper()
            end_min = s.get("end_minute", "ZERO").upper()
            if start_min not in valid_minutes or end_min not in valid_minutes:
                return {"success": False, "error": f"minutes must be one of: {sorted(valid_minutes)}"}

            op = client.get_type("CampaignCriterionOperation")
            criterion = op.create
            criterion.campaign = campaign_resource
            sched = criterion.ad_schedule
            sched.day_of_week = client.enums.DayOfWeekEnum[day]
            sched.start_hour = int(s["start_hour"])
            sched.end_hour = int(s["end_hour"])
            sched.start_minute = client.enums.MinuteOfHourEnum[start_min]
            sched.end_minute = client.enums.MinuteOfHourEnum[end_min]
            operations.append(op)

    else:  # REMOVE: match by day + start_hour + end_hour
        existing_by_key = {
            (e["day"], e["start_hour"], e["end_hour"]): e["criterion_id"]
            for e in existing
        }
        for s in schedules:
            day = s.get("day", "").upper()
            key = (day, int(s.get("start_hour", 0)), int(s.get("end_hour", 0)))
            crit_id = existing_by_key.get(key)
            if not crit_id:
                return {
                    "success": False,
                    "error": (
                        f"No ad schedule found for {day} "
                        f"{s.get('start_hour')}:00-{s.get('end_hour')}:00. "
                        "Use action=LIST to see current schedules."
                    ),
                }
            rn = campaign_criterion_service.campaign_criterion_path(
                customer_id, campaign_id, crit_id
            )
            op = client.get_type("CampaignCriterionOperation")
            op.remove = rn
            operations.append(op)

    try:
        response = campaign_criterion_service.mutate_campaign_criteria(
            customer_id=customer_id, operations=operations
        )
        return {
            "success": True,
            "action": action,
            "campaign_id": campaign_id,
            "affected_count": len(response.results),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


_AGE_RANGE_VALUES = {
    "AGE_RANGE_18_24", "AGE_RANGE_25_34", "AGE_RANGE_35_44",
    "AGE_RANGE_45_54", "AGE_RANGE_55_64", "AGE_RANGE_65_UP",
    "AGE_RANGE_UNDETERMINED",
}
_GENDER_VALUES = {"MALE", "FEMALE", "UNDETERMINED"}
_PARENTAL_VALUES = {"PARENT", "NOT_A_PARENT", "UNDETERMINED"}
_DIMENSION_MAP = {
    "AGE_RANGE": _AGE_RANGE_VALUES,
    "GENDER": _GENDER_VALUES,
    "PARENTAL_STATUS": _PARENTAL_VALUES,
}


def get_demographic_bids(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
) -> dict:
    """Get current demographic bid adjustments for an ad group.

    Returns age range, gender, and parental status modifiers.
    Entries not listed have no explicit adjustment (effective modifier: 1.0).
    """
    ga_service = client.get_service("GoogleAdsService")

    query = f"""
        SELECT
            ad_group_criterion.criterion_id,
            ad_group_criterion.type,
            ad_group_criterion.age_range.type,
            ad_group_criterion.gender.type,
            ad_group_criterion.parental_status.type,
            ad_group_criterion.bid_modifier,
            ad_group_criterion.status,
            ad_group_criterion.negative
        FROM ad_group_criterion
        WHERE ad_group.id = {ad_group_id}
          AND ad_group_criterion.type IN ('AGE_RANGE', 'GENDER', 'PARENTAL_STATUS')
          AND ad_group_criterion.status != 'REMOVED'
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        age_ranges, genders, parental_statuses = [], [], []

        for row in response:
            cc = row.ad_group_criterion
            entry = {
                "criterion_id": str(cc.criterion_id),
                "bid_modifier": round(cc.bid_modifier, 4) if "bid_modifier" in cc else 1.0,
                "status": cc.status.name,
                "negative": cc.negative,
            }
            ctype = cc.type_.name
            if ctype == "AGE_RANGE":
                entry["age_range"] = cc.age_range.type_.name
                age_ranges.append(entry)
            elif ctype == "GENDER":
                entry["gender"] = cc.gender.type_.name
                genders.append(entry)
            elif ctype == "PARENTAL_STATUS":
                entry["parental_status"] = cc.parental_status.type_.name
                parental_statuses.append(entry)

        return {
            "ad_group_id": ad_group_id,
            "age_ranges": age_ranges,
            "genders": genders,
            "parental_statuses": parental_statuses,
            "note": "bid_modifier 1.0 means no adjustment. Entries not listed have no adjustment either.",
        }
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def manage_demographic_bids(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    dimension: str,
    adjustments: list[dict],
) -> dict:
    """Set demographic bid adjustments for an ad group.

    dimension: AGE_RANGE | GENDER | PARENTAL_STATUS
    adjustments: list of {"value": str, "bid_modifier": float}

    AGE_RANGE values:     AGE_RANGE_18_24, AGE_RANGE_25_34, AGE_RANGE_35_44,
                          AGE_RANGE_45_54, AGE_RANGE_55_64, AGE_RANGE_65_UP,
                          AGE_RANGE_UNDETERMINED
    GENDER values:        MALE, FEMALE, UNDETERMINED
    PARENTAL_STATUS:      PARENT, NOT_A_PARENT, UNDETERMINED

    bid_modifier: 0.1–10.0 scales the bid; 0.0 opts the demographic out entirely.
    Updates existing criteria in place; creates new criteria when none exist yet.
    """
    dimension = dimension.upper()
    valid_values = _DIMENSION_MAP.get(dimension)
    if valid_values is None:
        return {"success": False, "error": f"dimension must be AGE_RANGE, GENDER, or PARENTAL_STATUS"}

    for adj in adjustments:
        val = adj.get("value", "").upper()
        if val not in valid_values:
            return {"success": False, "error": f"Invalid value '{val}' for {dimension}. Valid: {sorted(valid_values)}"}

    ga_service = client.get_service("GoogleAdsService")
    ad_group_criterion_service = client.get_service("AdGroupCriterionService")
    ad_group_service = client.get_service("AdGroupService")
    ad_group_resource = ad_group_service.ad_group_path(customer_id, ad_group_id)

    # Fetch existing criteria for this dimension to upsert instead of duplicate
    query = f"""
        SELECT
            ad_group_criterion.criterion_id,
            ad_group_criterion.age_range.type,
            ad_group_criterion.gender.type,
            ad_group_criterion.parental_status.type
        FROM ad_group_criterion
        WHERE ad_group.id = {ad_group_id}
          AND ad_group_criterion.type = '{dimension}'
          AND ad_group_criterion.status != 'REMOVED'
    """
    try:
        existing_rows = ga_service.search(customer_id=customer_id, query=query)
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}

    # value name -> criterion resource name
    existing: dict[str, str] = {}
    for row in existing_rows:
        cc = row.ad_group_criterion
        if dimension == "AGE_RANGE":
            key = cc.age_range.type_.name
        elif dimension == "GENDER":
            key = cc.gender.type_.name
        else:
            key = cc.parental_status.type_.name
        rn = ad_group_criterion_service.ad_group_criterion_path(
            customer_id, ad_group_id, cc.criterion_id
        )
        existing[key] = rn

    operations = []
    for adj in adjustments:
        value = adj["value"].upper()
        modifier = float(adj["bid_modifier"])

        op = client.get_type("AdGroupCriterionOperation")
        if value in existing:
            criterion = op.update
            criterion.resource_name = existing[value]
            criterion.bid_modifier = modifier
            op.update_mask.paths.append("bid_modifier")
        else:
            criterion = op.create
            criterion.ad_group = ad_group_resource
            criterion.status = client.enums.AdGroupCriterionStatusEnum.ENABLED
            criterion.bid_modifier = modifier
            if dimension == "AGE_RANGE":
                criterion.age_range.type_ = client.enums.AgeRangeTypeEnum[value]
            elif dimension == "GENDER":
                criterion.gender.type_ = client.enums.GenderTypeEnum[value]
            else:
                criterion.parental_status.type_ = client.enums.ParentalStatusTypeEnum[value]

        operations.append(op)

    try:
        response = ad_group_criterion_service.mutate_ad_group_criteria(
            customer_id=customer_id, operations=operations
        )
        return {
            "success": True,
            "ad_group_id": ad_group_id,
            "dimension": dimension,
            "adjustments_applied": len(response.results),
            "adjustments": [{"value": a["value"].upper(), "bid_modifier": a["bid_modifier"]} for a in adjustments],
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}
