"""Google Ads Keyword Planner: idea generation and historical metrics."""

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

from auth import format_google_ads_error


def _competition_label(index: int | None) -> str:
    if index is None:
        return "UNKNOWN"
    if index < 34:
        return "LOW"
    if index < 67:
        return "MEDIUM"
    return "HIGH"


def _idea_to_dict(idea) -> dict:
    m = idea.keyword_idea_metrics
    low_bid = m.low_top_of_page_bid_micros / 1_000_000 if m.low_top_of_page_bid_micros else None
    high_bid = m.high_top_of_page_bid_micros / 1_000_000 if m.high_top_of_page_bid_micros else None
    avg_searches = m.avg_monthly_searches if m.avg_monthly_searches else 0
    return {
        "keyword": idea.text,
        "avg_monthly_searches": avg_searches,
        "competition": m.competition.name,
        "competition_index": m.competition_index,
        "low_top_cpc_usd": round(low_bid, 2) if low_bid else None,
        "high_top_cpc_usd": round(high_bid, 2) if high_bid else None,
    }


def generate_keyword_ideas(
    client: GoogleAdsClient,
    customer_id: str,
    seed_keywords: list[str] | None = None,
    url: str | None = None,
    language_id: int = 1000,
    location_ids: list[int] | None = None,
    include_adult_keywords: bool = False,
    page_size: int = 100,
) -> list[dict]:
    """Generate keyword ideas from seed keywords and/or a URL.

    seed_keywords: list of keywords to expand from (e.g. ['emergency plumber', 'water heater repair'])
    url: a webpage URL: Google crawls it and generates keyword ideas from its content.
         Useful for prospect audits: pass the client's homepage to see what they should bid on.
    language_id: Google language constant ID. 1000 = English (default).
    location_ids: list of geo target constant IDs to scope search volume to.
                  Default (None) = United States. Use google_ads_suggest_geo_targets to look up IDs.
    page_size: max keywords to return (default 100, max 1000).

    At least one of seed_keywords or url is required.
    Returns keywords sorted by avg monthly searches descending.
    """
    if not seed_keywords and not url:
        return [{"error": "Provide at least one of seed_keywords or url."}]

    keyword_plan_idea_service = client.get_service("KeywordPlanIdeaService")

    request = client.get_type("GenerateKeywordIdeasRequest")
    request.customer_id = customer_id
    request.language = client.get_service("GoogleAdsService").google_ads_field_path(
        "language_constants", str(language_id)
    ) if False else f"languageConstants/{language_id}"
    request.include_adult_keywords = include_adult_keywords
    request.page_size = min(page_size, 1000)

    # Geo targets: default to US (2840) if not specified
    geo_ids = location_ids or [2840]
    for geo_id in geo_ids:
        request.geo_target_constants.append(f"geoTargetConstants/{geo_id}")

    request.keyword_plan_network = (
        client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH
    )

    if seed_keywords and url:
        request.keyword_and_url_seed.url = url
        request.keyword_and_url_seed.keywords.extend(seed_keywords)
    elif seed_keywords:
        request.keyword_seed.keywords.extend(seed_keywords)
    else:
        request.url_seed.url = url

    try:
        response = keyword_plan_idea_service.generate_keyword_ideas(request=request)
        ideas = [_idea_to_dict(idea) for idea in response]
        ideas.sort(key=lambda x: x["avg_monthly_searches"], reverse=True)
        return ideas
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex


def get_keyword_metrics(
    client: GoogleAdsClient,
    customer_id: str,
    keywords: list[str],
    language_id: int = 1000,
    location_ids: list[int] | None = None,
) -> list[dict]:
    """Get historical search volume and CPC estimates for a specific list of keywords.

    Use this when you already have a keyword list and want to validate volume + estimate bids.
    Unlike generate_keyword_ideas, this returns data only for the exact keywords you provide
    with no additional suggestions.

    keywords: list of exact keyword strings to look up
    language_id: Google language constant ID. 1000 = English.
    location_ids: geo scope for search volume. Default = United States (2840).
    """
    keyword_plan_idea_service = client.get_service("KeywordPlanIdeaService")

    request = client.get_type("GenerateKeywordIdeasRequest")
    request.customer_id = customer_id
    request.language = f"languageConstants/{language_id}"
    request.include_adult_keywords = False
    request.page_size = len(keywords) + 10

    geo_ids = location_ids or [2840]
    for geo_id in geo_ids:
        request.geo_target_constants.append(f"geoTargetConstants/{geo_id}")

    request.keyword_plan_network = client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH
    request.keyword_seed.keywords.extend(keywords)

    try:
        response = keyword_plan_idea_service.generate_keyword_ideas(request=request)

        # Filter to only the exact keywords requested
        keyword_set = {k.lower() for k in keywords}
        results = []
        for idea in response:
            if idea.text.lower() in keyword_set:
                results.append(_idea_to_dict(idea))

        results.sort(key=lambda x: x["avg_monthly_searches"], reverse=True)
        return results
    except GoogleAdsException as ex:
        raise RuntimeError(format_google_ads_error(ex)) from ex
