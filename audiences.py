"""Audience management: user lists, ad group audience targeting, and performance."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error


def _apply_targeting_setting(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    targeting_setting: str,
) -> None:
    """Update an ad group's audience targeting dimensions to OBSERVATION or TARGETING.

    OBSERVATION (bid_only=True):  show ads to everyone, collect bid-adjustment data.
    TARGETING   (bid_only=False): restrict delivery to the audience only.
    Applies to both USER_LIST and USER_INTEREST dimensions.
    """
    bid_only = targeting_setting.upper() == "OBSERVATION"
    ad_group_service = client.get_service("AdGroupService")

    op = client.get_type("AdGroupOperation")
    ad_group = op.update
    ad_group.resource_name = ad_group_service.ad_group_path(customer_id, ad_group_id)

    for dim_name in ("USER_LIST", "USER_INTEREST"):
        restriction = client.get_type("TargetRestriction")
        restriction.targeting_dimension = client.enums.TargetingDimensionEnum[dim_name]
        restriction.bid_only = bid_only
        ad_group.targeting_setting.target_restrictions.append(restriction)

    op.update_mask.paths.append("targeting_setting.target_restrictions")
    ad_group_service.mutate_ad_groups(customer_id=customer_id, operations=[op])


def list_user_lists(
    client: GoogleAdsClient,
    customer_id: str,
    status: str | None = None,
) -> list[dict]:
    """List all user lists (remarketing, customer match, similar segments, etc.).

    status: filter by OPEN, CLOSED, or None for all.
    Returns id, name, type, membership status, size for search/display, and eligibility.
    """
    ga_service = client.get_service("GoogleAdsService")

    status_filter = ""
    if status:
        status_filter = f"AND user_list.membership_status = '{status.upper()}'"

    query = f"""
        SELECT
            user_list.id,
            user_list.name,
            user_list.description,
            user_list.type,
            user_list.membership_status,
            user_list.size_for_search,
            user_list.size_for_display,
            user_list.membership_life_span,
            user_list.eligible_for_search,
            user_list.eligible_for_display,
            user_list.read_only
        FROM user_list
        WHERE user_list.type != 'UNKNOWN'
          {status_filter}
        ORDER BY user_list.size_for_search DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            ul = row.user_list
            results.append({
                "id": str(ul.id),
                "name": ul.name,
                "description": ul.description,
                "type": ul.type_.name,
                "membership_status": ul.membership_status.name,
                "size_for_search": ul.size_for_search,
                "size_for_display": ul.size_for_display,
                "membership_life_span_days": ul.membership_life_span,
                "eligible_for_search": ul.eligible_for_search,
                "eligible_for_display": ul.eligible_for_display,
                "read_only": ul.read_only,
            })
        return results
    except GoogleAdsException as ex:
        return [{"error": format_google_ads_error(ex)}]


def get_audience_performance(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    date_range: str = "LAST_30_DAYS",
) -> list[dict]:
    """Get performance metrics broken down by audience segment at the ad group level.

    date_range: LAST_7_DAYS, LAST_30_DAYS, LAST_90_DAYS, THIS_MONTH, LAST_MONTH, etc.
    campaign_id: optional filter to a single campaign.
    Returns impressions, clicks, conversions, cost, CTR, CVR per audience.
    """
    ga_service = client.get_service("GoogleAdsService")

    campaign_filter = f"AND campaign.id = {campaign_id}" if campaign_id else ""

    query = f"""
        SELECT
            campaign.id,
            campaign.name,
            ad_group.id,
            ad_group.name,
            ad_group_criterion.criterion_id,
            ad_group_criterion.user_list.user_list,
            ad_group_criterion.type,
            user_list.name,
            user_list.type,
            metrics.impressions,
            metrics.clicks,
            metrics.conversions,
            metrics.cost_micros,
            metrics.ctr,
            metrics.conversions_from_interactions_rate
        FROM ad_group_audience_view
        WHERE segments.date DURING {date_range}
          AND campaign.status = 'ENABLED'
          AND ad_group.status = 'ENABLED'
          {campaign_filter}
        ORDER BY metrics.cost_micros DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            m = row.metrics
            results.append({
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
                "ad_group_id": str(row.ad_group.id),
                "ad_group_name": row.ad_group.name,
                "criterion_id": str(row.ad_group_criterion.criterion_id),
                "audience_resource": row.ad_group_criterion.user_list.user_list,
                "audience_name": row.user_list.name,
                "audience_type": row.user_list.type_.name,
                "impressions": m.impressions,
                "clicks": m.clicks,
                "conversions": round(m.conversions, 2),
                "cost_usd": round(m.cost_micros / 1_000_000, 2),
                "ctr": round(m.ctr * 100, 2),
                "cvr": round(m.conversions_from_interactions_rate * 100, 2),
                "date_range": date_range,
            })
        return results
    except GoogleAdsException as ex:
        return [{"error": format_google_ads_error(ex)}]


def list_ad_group_audiences(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
) -> list[dict]:
    """List audience criteria attached to ad groups.

    Shows each audience, whether it is OBSERVATION or TARGETING mode,
    bid modifier (if any), and current status.
    campaign_id / ad_group_id: optional filters.
    """
    ga_service = client.get_service("GoogleAdsService")

    filters = []
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if ad_group_id:
        filters.append(f"ad_group.id = {ad_group_id}")

    where_extra = ("AND " + " AND ".join(filters)) if filters else ""

    query = f"""
        SELECT
            campaign.id,
            campaign.name,
            ad_group.id,
            ad_group.name,
            ad_group_criterion.criterion_id,
            ad_group_criterion.type,
            ad_group_criterion.status,
            ad_group_criterion.bid_modifier,
            ad_group_criterion.user_list.user_list,
            ad_group_criterion.negative,
            user_list.name,
            user_list.type,
            user_list.membership_status
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'USER_LIST'
          AND campaign.status != 'REMOVED'
          AND ad_group.status != 'REMOVED'
          {where_extra}
        ORDER BY campaign.id, ad_group.id
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            cc = row.ad_group_criterion
            results.append({
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
                "ad_group_id": str(row.ad_group.id),
                "ad_group_name": row.ad_group.name,
                "criterion_id": str(cc.criterion_id),
                "user_list_resource": cc.user_list.user_list,
                "audience_name": row.user_list.name,
                "audience_type": row.user_list.type_.name,
                "audience_status": row.user_list.membership_status.name,
                "targeting_mode": "TARGETING" if cc.type_.name == "USER_LIST" and not cc.negative else "OBSERVATION",
                "negative": cc.negative,
                "bid_modifier": cc.bid_modifier if cc.bid_modifier else None,
                "criterion_status": cc.status.name,
            })
        return results
    except GoogleAdsException as ex:
        return [{"error": format_google_ads_error(ex)}]


def manage_ad_group_audiences(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    action: str,
    user_list_ids: list[str],
    targeting_setting: str = "OBSERVATION",
    negative: bool = False,
) -> dict:
    """Add or remove audience criteria on an ad group.

    action: ADD or REMOVE
    user_list_ids: list of user list IDs (numeric strings)
    targeting_setting: OBSERVATION (bid adjustment, shows to everyone) or
                       TARGETING (restrict delivery to this audience only)
    negative: if True, excludes this audience (ADD only)
    """
    action = action.upper()
    if action not in ("ADD", "REMOVE"):
        return {"success": False, "error": "action must be ADD or REMOVE"}

    targeting_setting = targeting_setting.upper()
    if targeting_setting not in ("OBSERVATION", "TARGETING"):
        return {"success": False, "error": "targeting_setting must be OBSERVATION or TARGETING"}

    ad_group_service = client.get_service("AdGroupService")
    ad_group_criterion_service = client.get_service("AdGroupCriterionService")
    user_list_service = client.get_service("UserListService")
    ad_group_resource = ad_group_service.ad_group_path(customer_id, ad_group_id)

    operations = []

    if action == "ADD":
        for ul_id in user_list_ids:
            op = client.get_type("AdGroupCriterionOperation")
            criterion = op.create
            criterion.ad_group = ad_group_resource
            criterion.status = client.enums.AdGroupCriterionStatusEnum.ENABLED
            criterion.negative = negative
            criterion.user_list.user_list = user_list_service.user_list_path(customer_id, ul_id)
            operations.append(op)

    else:  # REMOVE: look up existing criterion resource names
        ga_service = client.get_service("GoogleAdsService")
        ul_id_set = set(str(i) for i in user_list_ids)
        query = f"""
            SELECT
                ad_group_criterion.criterion_id,
                ad_group_criterion.user_list.user_list
            FROM ad_group_criterion
            WHERE ad_group.id = {ad_group_id}
              AND ad_group_criterion.type = 'USER_LIST'
        """
        try:
            existing = ga_service.search(customer_id=customer_id, query=query)
        except GoogleAdsException as ex:
            return {"success": False, "error": format_google_ads_error(ex)}

        for row in existing:
            cc = row.ad_group_criterion
            existing_ul_id = cc.user_list.user_list.split("/")[-1]
            if existing_ul_id in ul_id_set:
                rn = ad_group_criterion_service.ad_group_criterion_path(
                    customer_id, ad_group_id, cc.criterion_id
                )
                op = client.get_type("AdGroupCriterionOperation")
                op.remove = rn
                operations.append(op)

        if not operations:
            return {"success": False, "error": "No matching audience criteria found on this ad group."}

    try:
        response = ad_group_criterion_service.mutate_ad_group_criteria(
            customer_id=customer_id, operations=operations
        )
        if action == "ADD":
            _apply_targeting_setting(client, customer_id, ad_group_id, targeting_setting)
        return {
            "success": True,
            "action": action,
            "ad_group_id": ad_group_id,
            "user_list_ids": user_list_ids,
            "targeting_setting": targeting_setting,
            "affected_count": len(response.results),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def create_user_list(
    client: GoogleAdsClient,
    customer_id: str,
    name: str,
    description: str = "",
    membership_life_span_days: int = 30,
) -> dict:
    """Create a new rule-based remarketing user list.

    membership_life_span_days: how long users stay on the list after qualifying (1-540, or 10000 for no expiry).
    Returns the new user list ID and resource name.
    """
    user_list_service = client.get_service("UserListService")

    op = client.get_type("UserListOperation")
    user_list = op.create
    user_list.name = name
    user_list.description = description
    user_list.membership_life_span = membership_life_span_days
    user_list.membership_status = client.enums.UserListMembershipStatusEnum.OPEN
    # Rule-based list with no initial rules: rules can be added via the UI or additional API calls
    user_list.rule_based_user_list.flexible_rule_user_list.inclusive_rule_operator = (
        client.enums.UserListFlexibleRuleOperatorEnum.AND
    )

    try:
        response = user_list_service.mutate_user_lists(
            customer_id=customer_id, operations=[op]
        )
        result = response.results[0]
        ul_id = result.resource_name.split("/")[-1]
        return {
            "success": True,
            "user_list_id": ul_id,
            "resource_name": result.resource_name,
            "name": name,
            "membership_life_span_days": membership_life_span_days,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def update_user_list(
    client: GoogleAdsClient,
    customer_id: str,
    user_list_id: str,
    name: str | None = None,
    description: str | None = None,
    membership_life_span_days: int | None = None,
    status: str | None = None,
) -> dict:
    """Update properties of an existing user list.

    Only provided fields are updated. status: OPEN or CLOSED.
    """
    user_list_service = client.get_service("UserListService")

    op = client.get_type("UserListOperation")
    user_list = op.update
    user_list.resource_name = user_list_service.user_list_path(customer_id, user_list_id)

    paths = []
    if name is not None:
        user_list.name = name
        paths.append("name")
    if description is not None:
        user_list.description = description
        paths.append("description")
    if membership_life_span_days is not None:
        user_list.membership_life_span = membership_life_span_days
        paths.append("membership_life_span")
    if status is not None:
        status = status.upper()
        if status not in ("OPEN", "CLOSED"):
            return {"success": False, "error": "status must be OPEN or CLOSED"}
        user_list.membership_status = client.enums.UserListMembershipStatusEnum[status]
        paths.append("membership_status")

    if not paths:
        return {"success": False, "error": "No fields provided to update."}

    for path in paths:
        op.update_mask.paths.append(path)

    try:
        response = user_list_service.mutate_user_lists(
            customer_id=customer_id, operations=[op]
        )
        return {
            "success": True,
            "user_list_id": user_list_id,
            "resource_name": response.results[0].resource_name,
            "updated_fields": paths,
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}


def list_user_interests(
    client: GoogleAdsClient,
    customer_id: str,
    taxonomy_type: str = "IN_MARKET",
    keyword: str | None = None,
) -> list[dict]:
    """List Google's predefined in-market or affinity audience categories.

    taxonomy_type: IN_MARKET (purchase-intent audiences) or AFFINITY (interest/lifestyle audiences).
    keyword: optional case-insensitive filter on audience name (e.g. "software", "travel").
    Returns user_interest_id, name, parent, and taxonomy_type for each match.
    Use user_interest_id with manage_ad_group_user_interests to attach to ad groups.
    """
    taxonomy_type = taxonomy_type.upper()
    if taxonomy_type not in ("IN_MARKET", "AFFINITY"):
        return [{"error": "taxonomy_type must be IN_MARKET or AFFINITY"}]

    ga_service = client.get_service("GoogleAdsService")

    query = f"""
        SELECT
            user_interest.user_interest_id,
            user_interest.name,
            user_interest.user_interest_parent,
            user_interest.taxonomy_type
        FROM user_interest
        WHERE user_interest.taxonomy_type = '{taxonomy_type}'
        ORDER BY user_interest.name
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            ui = row.user_interest
            name = ui.name
            if keyword and keyword.lower() not in name.lower():
                continue
            parent_id = ui.user_interest_parent.split("/")[-1] if ui.user_interest_parent else None
            results.append({
                "user_interest_id": str(ui.user_interest_id),
                "name": name,
                "parent_id": parent_id,
                "taxonomy_type": ui.taxonomy_type.name,
            })
        return results
    except GoogleAdsException as ex:
        return [{"error": format_google_ads_error(ex)}]


def manage_ad_group_user_interests(
    client: GoogleAdsClient,
    customer_id: str,
    ad_group_id: str,
    action: str,
    user_interest_ids: list[str],
    targeting_setting: str = "OBSERVATION",
    negative: bool = False,
) -> dict:
    """Add or remove in-market or affinity audience criteria on an ad group.

    action: ADD or REMOVE
    user_interest_ids: list of user interest IDs from list_user_interests.
    targeting_setting: OBSERVATION (bid adjustment, shows to everyone) or
                       TARGETING (restrict delivery to this audience only).
    negative: if True, excludes this audience (ADD only).
    Note: OBSERVATION is strongly recommended for new campaigns: it collects data
    without restricting reach. Switch to TARGETING only after 30+ days of data.
    """
    action = action.upper()
    if action not in ("ADD", "REMOVE"):
        return {"success": False, "error": "action must be ADD or REMOVE"}

    targeting_setting = targeting_setting.upper()
    if targeting_setting not in ("OBSERVATION", "TARGETING"):
        return {"success": False, "error": "targeting_setting must be OBSERVATION or TARGETING"}

    ad_group_service = client.get_service("AdGroupService")
    ad_group_criterion_service = client.get_service("AdGroupCriterionService")
    ad_group_resource = ad_group_service.ad_group_path(customer_id, ad_group_id)

    operations = []

    if action == "ADD":
        for ui_id in user_interest_ids:
            op = client.get_type("AdGroupCriterionOperation")
            criterion = op.create
            criterion.ad_group = ad_group_resource
            criterion.status = client.enums.AdGroupCriterionStatusEnum.ENABLED
            criterion.negative = negative
            criterion.user_interest.user_interest_category = (
                f"customers/{customer_id}/userInterests/{ui_id}"
            )
            operations.append(op)

    else:  # REMOVE: look up existing criteria by user_interest_id
        ga_service = client.get_service("GoogleAdsService")
        ui_id_set = set(str(i) for i in user_interest_ids)
        query = f"""
            SELECT
                ad_group_criterion.criterion_id,
                ad_group_criterion.user_interest.user_interest_category
            FROM ad_group_criterion
            WHERE ad_group.id = {ad_group_id}
              AND ad_group_criterion.type = 'USER_INTEREST'
        """
        try:
            existing = ga_service.search(customer_id=customer_id, query=query)
        except GoogleAdsException as ex:
            return {"success": False, "error": format_google_ads_error(ex)}

        for row in existing:
            cc = row.ad_group_criterion
            existing_ui_id = cc.user_interest.user_interest_category.split("/")[-1]
            if existing_ui_id in ui_id_set:
                rn = ad_group_criterion_service.ad_group_criterion_path(
                    customer_id, ad_group_id, cc.criterion_id
                )
                op = client.get_type("AdGroupCriterionOperation")
                op.remove = rn
                operations.append(op)

        if not operations:
            return {"success": False, "error": "No matching user interest criteria found on this ad group."}

    try:
        response = ad_group_criterion_service.mutate_ad_group_criteria(
            customer_id=customer_id, operations=operations
        )
        if action == "ADD":
            _apply_targeting_setting(client, customer_id, ad_group_id, targeting_setting)
        return {
            "success": True,
            "action": action,
            "ad_group_id": ad_group_id,
            "user_interest_ids": user_interest_ids,
            "targeting_setting": targeting_setting,
            "negative": negative,
            "affected_count": len(response.results),
        }
    except GoogleAdsException as ex:
        return {"success": False, "error": format_google_ads_error(ex)}
