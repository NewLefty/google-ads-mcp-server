"""Read/reporting operations using GAQL."""

import datetime

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error

# Sentinel value the API returns when a metric has insufficient data
_SENTINEL = 9e22


def _pct(val: float) -> float | None:
    """Convert a rate/share float to a percentage, returning None for sentinel values."""
    return None if val > _SENTINEL else round(val * 100, 2)

# GAQL DURING operator only accepts this fixed set of literals.
# Everything else must use a BETWEEN / >= clause instead.
_DURING_LITERALS = {
    "TODAY", "YESTERDAY", "LAST_7_DAYS", "LAST_14_DAYS", "LAST_30_DAYS",
    "LAST_BUSINESS_WEEK", "LAST_90_DAYS", "LAST_3_MONTHS",
    "THIS_WEEK_SUN_TODAY", "THIS_WEEK_MON_TODAY",
    "LAST_WEEK_SUN_SAT", "LAST_WEEK_MON_SUN",
    "THIS_MONTH", "LAST_MONTH", "THIS_QUARTER", "LAST_QUARTER",
}


def _date_clause(date_range: str) -> str:
    """Return a GAQL WHERE fragment for segments.date."""
    if date_range in _DURING_LITERALS:
        return f"segments.date DURING {date_range}"
    today = datetime.date.today().isoformat()
    if date_range in ("ALL_TIME", "ALL"):
        return f"segments.date BETWEEN '2019-01-01' AND '{today}'"
    if date_range in ("THIS_YEAR",):
        year = datetime.date.today().year
        return f"segments.date BETWEEN '{year}-01-01' AND '{today}'"
    if date_range in ("LAST_YEAR",):
        year = datetime.date.today().year - 1
        return f"segments.date BETWEEN '{year}-01-01' AND '{year}-12-31'"
    # Custom range: "YYYY-MM-DD:YYYY-MM-DD"
    if len(date_range) == 21 and date_range[10] == ":":
        start, end = date_range.split(":", 1)
        return f"segments.date BETWEEN '{start}' AND '{end}'"
    # Fallback: pass through as-is and let the API reject it with a clear error
    return f"segments.date DURING {date_range}"


def get_campaign_performance(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    date_range: str = "LAST_30_DAYS",
) -> list[dict]:
    """
    Get performance metrics for campaigns.
    date_range: GAQL date range constant (LAST_30_DAYS, THIS_MONTH, etc.)
                or ALL_TIME / THIS_YEAR / LAST_YEAR.
    """
    ga_service = client.get_service("GoogleAdsService")

    campaign_filter = f"AND campaign.id = {campaign_id}" if campaign_id else ""

    query = f"""
        SELECT
            campaign.id,
            campaign.name,
            campaign.status,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions,
            metrics.ctr,
            metrics.average_cpc
        FROM campaign
        WHERE {_date_clause(date_range)}
          AND campaign.status != 'REMOVED'
          {campaign_filter}
        ORDER BY metrics.impressions DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            results.append({
                "campaign_id": str(row.campaign.id),
                "name": row.campaign.name,
                "status": row.campaign.status.name,
                "impressions": row.metrics.impressions,
                "clicks": row.metrics.clicks,
                "cost_usd": row.metrics.cost_micros / 1_000_000,
                "conversions": row.metrics.conversions,
                "ctr": round(row.metrics.ctr * 100, 2),
                "average_cpc_usd": row.metrics.average_cpc / 1_000_000,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_ad_group_performance(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
    date_range: str = "LAST_30_DAYS",
) -> list[dict]:
    """Get performance metrics for ad groups."""
    ga_service = client.get_service("GoogleAdsService")

    filters = []
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if ad_group_id:
        filters.append(f"ad_group.id = {ad_group_id}")

    extra = (" AND " + " AND ".join(filters)) if filters else ""

    query = f"""
        SELECT
            ad_group.id,
            ad_group.name,
            ad_group.status,
            campaign.id,
            campaign.name,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions,
            metrics.ctr
        FROM ad_group
        WHERE {_date_clause(date_range)}
          AND ad_group.status != 'REMOVED'
          {extra}
        ORDER BY metrics.impressions DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            results.append({
                "ad_group_id": str(row.ad_group.id),
                "ad_group_name": row.ad_group.name,
                "ad_group_status": row.ad_group.status.name,
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
                "impressions": row.metrics.impressions,
                "clicks": row.metrics.clicks,
                "cost_usd": row.metrics.cost_micros / 1_000_000,
                "conversions": row.metrics.conversions,
                "ctr": round(row.metrics.ctr * 100, 2),
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_keyword_performance(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
    date_range: str = "LAST_30_DAYS",
) -> list[dict]:
    """Get keyword-level performance metrics."""
    ga_service = client.get_service("GoogleAdsService")

    filters = []
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if ad_group_id:
        filters.append(f"ad_group.id = {ad_group_id}")

    extra = (" AND " + " AND ".join(filters)) if filters else ""

    query = f"""
        SELECT
            ad_group_criterion.criterion_id,
            ad_group_criterion.keyword.text,
            ad_group_criterion.keyword.match_type,
            ad_group_criterion.status,
            campaign.name,
            ad_group.name,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions,
            metrics.average_cpc,
            metrics.search_impression_share,
            metrics.search_rank_lost_impression_share
        FROM keyword_view
        WHERE {_date_clause(date_range)}
          AND ad_group_criterion.status != 'REMOVED'
          {extra}
        ORDER BY metrics.clicks DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            c = row.ad_group_criterion
            m = row.metrics
            results.append({
                "criterion_id": str(c.criterion_id),
                "keyword": c.keyword.text,
                "match_type": c.keyword.match_type.name,
                "status": c.status.name,
                "campaign_name": row.campaign.name,
                "ad_group_name": row.ad_group.name,
                "impressions": m.impressions,
                "clicks": m.clicks,
                "cost_usd": m.cost_micros / 1_000_000,
                "conversions": m.conversions,
                "average_cpc_usd": m.average_cpc / 1_000_000,
                "search_impression_share": _pct(m.search_impression_share),
                "rank_lost_is": _pct(m.search_rank_lost_impression_share),
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_keyword_quality(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
) -> list[dict]:
    """Get Quality Score, component scores, and bid estimates for keywords (point-in-time)."""
    ga_service = client.get_service("GoogleAdsService")

    filters = []
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if ad_group_id:
        filters.append(f"ad_group.id = {ad_group_id}")
    extra = (" AND " + " AND ".join(filters)) if filters else ""

    query = f"""
        SELECT
            ad_group_criterion.criterion_id,
            ad_group_criterion.keyword.text,
            ad_group_criterion.keyword.match_type,
            ad_group_criterion.status,
            ad_group_criterion.quality_info.quality_score,
            ad_group_criterion.quality_info.creative_quality_score,
            ad_group_criterion.quality_info.post_click_quality_score,
            ad_group_criterion.quality_info.search_predicted_ctr,
            ad_group_criterion.position_estimates.first_page_cpc_micros,
            ad_group_criterion.position_estimates.top_of_page_cpc_micros,
            ad_group_criterion.position_estimates.first_position_cpc_micros,
            campaign.name,
            ad_group.name
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD'
          AND ad_group_criterion.status != 'REMOVED'
          {extra}
        ORDER BY ad_group_criterion.quality_info.quality_score DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            c = row.ad_group_criterion
            qi = c.quality_info
            pe = c.position_estimates

            def _micros_to_usd(val: int) -> float | None:
                return None if val == 0 else val / 1_000_000

            results.append({
                "criterion_id": str(c.criterion_id),
                "keyword": c.keyword.text,
                "match_type": c.keyword.match_type.name,
                "status": c.status.name,
                "campaign_name": row.campaign.name,
                "ad_group_name": row.ad_group.name,
                "quality_score": qi.quality_score if qi.quality_score else None,
                "creative_quality": qi.creative_quality_score.name,
                "post_click_quality": qi.post_click_quality_score.name,
                "expected_ctr": qi.search_predicted_ctr.name,
                "first_page_cpc_usd": _micros_to_usd(pe.first_page_cpc_micros),
                "top_of_page_cpc_usd": _micros_to_usd(pe.top_of_page_cpc_micros),
                "first_position_cpc_usd": _micros_to_usd(pe.first_position_cpc_micros),
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_search_terms(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
    date_range: str = "LAST_30_DAYS",
) -> list[dict]:
    """Get search term report: actual queries that triggered keyword ads."""
    ga_service = client.get_service("GoogleAdsService")

    filters = []
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if ad_group_id:
        filters.append(f"ad_group.id = {ad_group_id}")
    extra = (" AND " + " AND ".join(filters)) if filters else ""

    query = f"""
        SELECT
            search_term_view.search_term,
            search_term_view.status,
            segments.keyword.info.text,
            segments.keyword.info.match_type,
            campaign.name,
            ad_group.name,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions,
            metrics.ctr,
            metrics.average_cpc
        FROM search_term_view
        WHERE {_date_clause(date_range)}
          {extra}
        ORDER BY metrics.clicks DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            m = row.metrics
            results.append({
                "search_term": row.search_term_view.search_term,
                "status": row.search_term_view.status.name,
                "triggered_by_keyword": row.segments.keyword.info.text,
                "match_type": row.segments.keyword.info.match_type.name,
                "campaign_name": row.campaign.name,
                "ad_group_name": row.ad_group.name,
                "impressions": m.impressions,
                "clicks": m.clicks,
                "cost_usd": m.cost_micros / 1_000_000,
                "conversions": m.conversions,
                "ctr": round(m.ctr * 100, 2),
                "average_cpc_usd": m.average_cpc / 1_000_000,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_auction_insights(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
    date_range: str = "LAST_30_DAYS",
) -> list[dict]:
    """Get auction insights showing competitor overlap and impression share breakdowns."""
    ga_service = client.get_service("GoogleAdsService")

    filters = []
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if ad_group_id:
        filters.append(f"ad_group.id = {ad_group_id}")
    extra = (" AND " + " AND ".join(filters)) if filters else ""

    query = f"""
        SELECT
            segments.auction_insight_info.domain,
            metrics.auction_insight_search_overlap_rate,
            metrics.auction_insight_search_outranking_share,
            metrics.auction_insight_search_position_above_rate,
            metrics.auction_insight_search_top_impression_percentage,
            metrics.auction_insight_search_absolute_top_impression_percentage,
            campaign.name
        FROM campaign
        WHERE {_date_clause(date_range)}
          AND campaign.status != 'REMOVED'
          {extra}
        ORDER BY metrics.auction_insight_search_overlap_rate DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            m = row.metrics
            domain = row.segments.auction_insight_info.domain
            if not domain:
                continue
            results.append({
                "competitor_domain": domain,
                "campaign_name": row.campaign.name,
                "overlap_rate": _pct(m.auction_insight_search_overlap_rate),
                "outranking_share": _pct(m.auction_insight_search_outranking_share),
                "position_above_rate": _pct(m.auction_insight_search_position_above_rate),
                "top_impression_pct": _pct(m.auction_insight_search_top_impression_percentage),
                "abs_top_impression_pct": _pct(m.auction_insight_search_absolute_top_impression_percentage),
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_asset_performance(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str,
    asset_group_id: str | None = None,
) -> list[dict]:
    """Get asset performance ratings (BEST, GOOD, LOW, PENDING, UNSPECIFIED) for a PMax campaign.

    Returns each asset with its text/type, field type, and Google's performance label.
    Use this to identify which headlines, descriptions, and images are underperforming.
    """
    ga_service = client.get_service("GoogleAdsService")

    filters = [f"campaign.id = {campaign_id}"]
    if asset_group_id:
        filters.append(f"asset_group.id = {asset_group_id}")

    where_clause = " AND ".join(filters)

    query = f"""
        SELECT
            asset_group.id,
            asset_group.name,
            asset_group_asset.field_type,
            asset_group_asset.performance_label,
            asset.id,
            asset.name,
            asset.type,
            asset.text_asset.text,
            asset.image_asset.full_size.url,
            asset.youtube_video_asset.youtube_video_id
        FROM asset_group_asset
        WHERE {where_clause}
          AND asset_group_asset.status != 'REMOVED'
        ORDER BY asset_group_asset.performance_label ASC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            aga = row.asset_group_asset
            asset = row.asset

            content = None
            if asset.text_asset.text:
                content = asset.text_asset.text
            elif asset.youtube_video_asset.youtube_video_id:
                content = f"youtube:{asset.youtube_video_asset.youtube_video_id}"
            elif asset.image_asset.full_size.url:
                content = asset.image_asset.full_size.url

            results.append({
                "asset_id": str(asset.id),
                "asset_name": asset.name,
                "asset_type": asset.type_.name,
                "content": content,
                "field_type": aga.field_type.name,
                "performance_label": aga.performance_label.name,
                "asset_group_id": str(row.asset_group.id),
                "asset_group_name": row.asset_group.name,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_change_history(
    client: GoogleAdsClient,
    customer_id: str,
    days_ago: int = 7,
    campaign_id: str | None = None,
    resource_type: str | None = None,
) -> list[dict]:
    """Get account change history: what changed, when, by whom, and via which interface.

    days_ago: how many days back to look (max 30; Google retains ~30 days)
    campaign_id: optional filter to a specific campaign
    resource_type: optional filter: CAMPAIGN, AD_GROUP, AD, KEYWORD, AD_GROUP_CRITERION, etc.
    Returns changes ordered newest first.
    """
    ga_service = client.get_service("GoogleAdsService")

    import datetime
    start_dt = (datetime.datetime.utcnow() - datetime.timedelta(days=min(days_ago, 30))).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    end_dt = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    filters = [
        f"change_event.change_date_time >= '{start_dt}'",
        f"change_event.change_date_time <= '{end_dt}'",
    ]
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")

    where_clause = " AND ".join(filters)

    query = f"""
        SELECT
            change_event.change_date_time,
            change_event.resource_change_operation,
            change_event.changed_fields,
            change_event.client_type,
            change_event.user_email,
            change_event.campaign,
            change_event.ad_group
        FROM change_event
        WHERE {where_clause}
        ORDER BY change_event.change_date_time DESC
        LIMIT 200
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            ev = row.change_event
            camp_id = ev.campaign.split("/")[-1] if ev.campaign else None
            ag_id = ev.ad_group.split("/")[-1] if ev.ad_group else None
            results.append({
                "changed_at": ev.change_date_time,
                "operation": ev.resource_change_operation.name,
                "changed_fields": list(ev.changed_fields.paths),
                "client_type": ev.client_type.name,
                "user_email": ev.user_email,
                "campaign_id": camp_id,
                "ad_group_id": ag_id,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_ad_performance(
    client: GoogleAdsClient,
    customer_id: str,
    campaign_id: str | None = None,
    ad_group_id: str | None = None,
    date_range: str = "LAST_30_DAYS",
) -> list[dict]:
    """Get performance metrics for individual ads (RSAs)."""
    ga_service = client.get_service("GoogleAdsService")

    filters = []
    if campaign_id:
        filters.append(f"campaign.id = {campaign_id}")
    if ad_group_id:
        filters.append(f"ad_group.id = {ad_group_id}")
    extra = (" AND " + " AND ".join(filters)) if filters else ""

    query = f"""
        SELECT
            ad_group_ad.ad.id,
            ad_group_ad.ad.responsive_search_ad.headlines,
            ad_group_ad.ad.responsive_search_ad.path1,
            ad_group_ad.ad.responsive_search_ad.path2,
            ad_group_ad.ad_strength,
            ad_group_ad.status,
            campaign.name,
            ad_group.name,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions,
            metrics.ctr,
            metrics.average_cpc
        FROM ad_group_ad
        WHERE {_date_clause(date_range)}
          AND ad_group_ad.status != 'REMOVED'
          {extra}
        ORDER BY metrics.impressions DESC
    """

    try:
        response = ga_service.search(customer_id=customer_id, query=query)
        results = []
        for row in response:
            rsa = row.ad_group_ad.ad.responsive_search_ad
            headlines = [h.text for h in rsa.headlines if h.text]
            path1 = rsa.path1
            path2 = rsa.path2
            # Build a human-readable label: "Headline 1 | Headline 2" or fall back to ID
            if headlines:
                label = headlines[0]
                if len(headlines) > 1:
                    label = f"{headlines[0]} | {headlines[1]}"
            else:
                label = str(row.ad_group_ad.ad.id)
            results.append({
                "ad_id": str(row.ad_group_ad.ad.id),
                "ad_label": label,
                "headline_1": headlines[0] if headlines else "",
                "headline_2": headlines[1] if len(headlines) > 1 else "",
                "path1": path1,
                "path2": path2,
                "ad_strength": row.ad_group_ad.ad_strength.name,
                "status": row.ad_group_ad.status.name,
                "campaign_name": row.campaign.name,
                "ad_group_name": row.ad_group.name,
                "impressions": row.metrics.impressions,
                "clicks": row.metrics.clicks,
                "cost_usd": row.metrics.cost_micros / 1_000_000,
                "conversions": row.metrics.conversions,
                "ctr": round(row.metrics.ctr * 100, 2),
                "average_cpc_usd": row.metrics.average_cpc / 1_000_000,
            })
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex
