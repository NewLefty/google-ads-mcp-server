#!/usr/bin/env python3
"""Google Ads MCP Server: write + read operations for Google Ads API."""

import json
import sys
from pathlib import Path

import mcp.server.stdio
import mcp.types as types
from mcp.server import Server
from mcp.server.models import InitializationOptions
from mcp.server.lowlevel.server import NotificationOptions

# Add server directory to path so local modules resolve
sys.path.insert(0, str(Path(__file__).parent))

app = Server("google-ads")

# Lazy-loaded module references: populated on first tool call to keep startup fast
auth = None
campaigns_mod = None
ad_groups_mod = None
ads_mod = None
keywords_mod = None
reporting_mod = None
bulk_mod = None
assets_mod = None
targeting_mod = None
conversions_mod = None
recommendations_mod = None
pmax_mod = None
keyword_planner_mod = None
audiences_mod = None


def _load_modules():
    """Import heavy Google Ads modules on first use, not at server startup."""
    global auth, campaigns_mod, ad_groups_mod, ads_mod, keywords_mod, reporting_mod, bulk_mod, assets_mod
    global targeting_mod, conversions_mod, recommendations_mod, pmax_mod, keyword_planner_mod, audiences_mod
    if auth is None:
        import auth as _auth
        import campaigns as _campaigns
        import ad_groups as _ad_groups
        import ads as _ads
        import keywords as _keywords
        import reporting as _reporting
        import bulk as _bulk
        import assets as _assets
        import targeting as _targeting
        import conversions as _conversions
        import recommendations as _recommendations
        import pmax as _pmax
        import keyword_planner as _keyword_planner
        import audiences as _audiences
        auth = _auth
        campaigns_mod = _campaigns
        ad_groups_mod = _ad_groups
        ads_mod = _ads
        keywords_mod = _keywords
        reporting_mod = _reporting
        bulk_mod = _bulk
        assets_mod = _assets
        targeting_mod = _targeting
        conversions_mod = _conversions
        recommendations_mod = _recommendations
        pmax_mod = _pmax
        keyword_planner_mod = _keyword_planner
        audiences_mod = _audiences


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="google_ads_list_campaigns",
            description="List all active campaigns with status and daily budget.",
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "Google Ads customer account ID (no dashes). Required.",
                    }
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_create_campaign",
            description=(
                "Create a new Search campaign with a daily budget. "
                "Defaults to PAUSED status so nothing goes live accidentally."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer account ID."},
                    "name": {"type": "string", "description": "Campaign name."},
                    "daily_budget_usd": {"type": "number", "description": "Daily budget in USD."},
                    "bidding_strategy": {
                        "type": "string",
                        "description": "MAXIMIZE_CLICKS, MAXIMIZE_CONVERSIONS, MANUAL_CPC, TARGET_CPA, TARGET_ROAS",
                        "default": "MAXIMIZE_CLICKS",
                    },
                    "status": {
                        "type": "string",
                        "description": "PAUSED or ENABLED",
                        "default": "PAUSED",
                    },
                    "search_network": {"type": "boolean", "default": True},
                    "display_network": {"type": "boolean", "default": False},
                },
                "required": ["customer_id", "name", "daily_budget_usd"],
            },
        ),
        types.Tool(
            name="google_ads_create_ad_group",
            description="Create an ad group within an existing campaign.",
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Campaign ID to add the ad group to."},
                    "name": {"type": "string", "description": "Ad group name."},
                    "cpc_bid_usd": {"type": "number", "description": "Max CPC bid in USD.", "default": 1.0},
                    "status": {"type": "string", "description": "PAUSED or ENABLED", "default": "PAUSED"},
                },
                "required": ["customer_id", "campaign_id", "name"],
            },
        ),
        types.Tool(
            name="google_ads_list_ad_groups",
            description="List ad groups, optionally filtered by campaign.",
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Filter to a specific campaign (optional)."},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_create_responsive_ad",
            description=(
                "Create a Responsive Search Ad (RSA) in an ad group. "
                "Requires 3-15 headlines (max 30 chars each) and 2-4 descriptions (max 90 chars each)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string", "description": "Ad group ID to add the ad to."},
                    "headlines": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "3-15 headline strings, max 30 chars each.",
                    },
                    "descriptions": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "2-4 description strings, max 90 chars each.",
                    },
                    "final_url": {"type": "string", "description": "Landing page URL."},
                    "path1": {"type": "string", "description": "Display URL path 1 (optional, max 15 chars)."},
                    "path2": {"type": "string", "description": "Display URL path 2 (optional, max 15 chars)."},
                    "status": {"type": "string", "default": "PAUSED"},
                },
                "required": ["customer_id", "ad_group_id", "headlines", "descriptions", "final_url"],
            },
        ),
        types.Tool(
            name="google_ads_list_ads",
            description="List ads with creative details (headlines, descriptions, URLs).",
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string", "description": "Filter to a specific ad group (optional)."},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_create_keywords",
            description="Add keywords to an ad group.",
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string"},
                    "keywords": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "match_type": {
                                    "type": "string",
                                    "description": "EXACT, PHRASE, or BROAD",
                                },
                            },
                            "required": ["text", "match_type"],
                        },
                        "description": "List of keywords with text and match_type.",
                    },
                    "cpc_bid_usd": {
                        "type": "number",
                        "description": "Optional per-keyword CPC bid override in USD.",
                    },
                },
                "required": ["customer_id", "ad_group_id", "keywords"],
            },
        ),
        types.Tool(
            name="google_ads_update_status",
            description="Pause or enable a campaign or ad group.",
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "entity_type": {
                        "type": "string",
                        "description": "campaign or ad_group",
                    },
                    "entity_id": {"type": "string", "description": "ID of the campaign or ad group."},
                    "status": {"type": "string", "description": "PAUSED or ENABLED"},
                },
                "required": ["customer_id", "entity_type", "entity_id", "status"],
            },
        ),
        types.Tool(
            name="google_ads_get_performance",
            description=(
                "Get performance metrics (impressions, clicks, cost, conversions) "
                "for campaigns, ad groups, or keywords."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "entity_type": {
                        "type": "string",
                        "description": "campaign, ad_group, keyword, or ad",
                    },
                    "campaign_id": {"type": "string", "description": "Filter by campaign ID (optional)."},
                    "ad_group_id": {"type": "string", "description": "Filter by ad group ID (optional)."},
                    "date_range": {
                        "type": "string",
                        "description": "LAST_7_DAYS, LAST_30_DAYS, THIS_MONTH, LAST_MONTH, etc.",
                        "default": "LAST_30_DAYS",
                    },
                },
                "required": ["customer_id", "entity_type"],
            },
        ),
        types.Tool(
            name="google_ads_push_campaign_spec",
            description=(
                "Push a full campaign structure in one call: campaign + ad groups + RSAs + keywords. "
                "All entities created as PAUSED by default. "
                "Spec format: {campaign_name, daily_budget_usd, bidding_strategy, ad_groups: [{name, cpc_bid_usd, keywords: [{text, match_type}], ads: [{headlines, descriptions, final_url}]}]}"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "spec": {
                        "type": "object",
                        "description": "Campaign spec. See tool description for format.",
                    },
                    "status": {
                        "type": "string",
                        "description": "Status for all created entities. Default: PAUSED",
                        "default": "PAUSED",
                    },
                },
                "required": ["customer_id", "spec"],
            },
        ),
        types.Tool(
            name="google_ads_create_negative_keywords",
            description=(
                "Add negative keywords at campaign or ad group level. "
                "Provide campaign_id for campaign-level negatives, ad_group_id for ad group-level. "
                "match_type: EXACT, PHRASE, or BROAD."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "keywords": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "match_type": {"type": "string", "description": "EXACT, PHRASE, or BROAD"},
                            },
                            "required": ["text", "match_type"],
                        },
                        "description": "List of negative keywords with text and match_type.",
                    },
                    "campaign_id": {"type": "string", "description": "Add negatives at campaign level."},
                    "ad_group_id": {"type": "string", "description": "Add negatives at ad group level."},
                },
                "required": ["customer_id", "keywords"],
            },
        ),
        types.Tool(
            name="google_ads_list_negative_keywords",
            description=(
                "List all negative keywords at campaign and ad group level. "
                "Returns two separate lists: campaign_negatives and ad_group_negatives, "
                "each with keyword text, match type, and the campaign/ad group it belongs to. "
                "Filter by campaign_id to scope to a single campaign."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Filter to a specific campaign (optional)."},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_create_callout_extensions",
            description=(
                "Create callout extension assets and optionally link them to a campaign. "
                "Each callout max 25 chars. Up to 20 per campaign."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "callout_texts": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of callout strings, max 25 chars each.",
                    },
                    "campaign_id": {
                        "type": "string",
                        "description": "If provided, links callouts to this campaign.",
                    },
                },
                "required": ["customer_id", "callout_texts"],
            },
        ),
        types.Tool(
            name="google_ads_get_keyword_quality",
            description=(
                "Get Quality Score (1-10), component scores (creative quality, post-click quality, "
                "expected CTR), and bid estimates (first page, top of page, first position) for keywords. "
                "Point-in-time data: no date range. Filter by campaign or ad group for focused results."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer account ID (no dashes)."},
                    "campaign_id": {"type": "string", "description": "Filter to a specific campaign (optional)."},
                    "ad_group_id": {"type": "string", "description": "Filter to a specific ad group (optional)."},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_search_terms",
            description=(
                "Get search term report: the actual queries that triggered your keyword ads. "
                "Shows which keyword and match type triggered each query, plus full performance metrics. "
                "Use this to find new keyword opportunities or queries to add as negatives."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Filter to a specific campaign (optional)."},
                    "ad_group_id": {"type": "string", "description": "Filter to a specific ad group (optional)."},
                    "date_range": {
                        "type": "string",
                        "description": "LAST_7_DAYS, LAST_30_DAYS, THIS_MONTH, etc.",
                        "default": "LAST_30_DAYS",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_auction_insights",
            description=(
                "Get auction insights showing competitor domains, overlap rates, outranking share, "
                "and impression share breakdowns. Filter by campaign or ad group for more specific data."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Filter to a specific campaign (optional)."},
                    "ad_group_id": {"type": "string", "description": "Filter to a specific ad group (optional)."},
                    "date_range": {
                        "type": "string",
                        "description": "LAST_7_DAYS, LAST_30_DAYS, THIS_MONTH, etc.",
                        "default": "LAST_30_DAYS",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        # ── Keyword Planner ───────────────────────────────────────────────────
        types.Tool(
            name="google_ads_generate_keyword_ideas",
            description=(
                "Generate keyword ideas from seed keywords and/or a URL using Google's Keyword Planner. "
                "Returns avg monthly searches, competition level, and top-of-page CPC estimates. "
                "Use seed_keywords to expand from known terms. "
                "Use url to crawl a webpage (e.g. a prospect's site) and get keyword ideas from its content: "
                "ideal for prospect audits. Use both together for the broadest coverage. "
                "Results sorted by search volume descending."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "seed_keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Seed keywords to expand from (e.g. ['emergency plumber', 'water heater repair']).",
                    },
                    "url": {
                        "type": "string",
                        "description": "A webpage URL to crawl for keyword ideas. Great for prospect audits.",
                    },
                    "language_id": {
                        "type": "integer",
                        "description": "Google language constant ID. 1000 = English (default).",
                        "default": 1000,
                    },
                    "location_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Geo target constant IDs to scope volume to. Default = United States (2840).",
                    },
                    "page_size": {
                        "type": "integer",
                        "description": "Max keywords to return (default 100, max 1000).",
                        "default": 100,
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_keyword_metrics",
            description=(
                "Get historical search volume and CPC bid estimates for a specific list of keywords. "
                "Use this to validate volume and estimate costs for keywords you've already identified: "
                "no extra suggestions returned. "
                "Returns avg monthly searches, competition level, and low/high top-of-page CPC range."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Exact keyword strings to look up.",
                    },
                    "language_id": {
                        "type": "integer",
                        "description": "Google language constant ID. 1000 = English (default).",
                        "default": 1000,
                    },
                    "location_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Geo scope for volume. Default = United States (2840).",
                    },
                },
                "required": ["customer_id", "keywords"],
            },
        ),
        # ── Phase 2 additions: PMax ──────────────────────────────────────────
        types.Tool(
            name="google_ads_create_pmax_campaign",
            description=(
                "Create a Performance Max campaign with a daily budget. "
                "PMax runs across all Google channels automatically (Search, Display, YouTube, Gmail, Maps). "
                "bidding_strategy: MAXIMIZE_CONVERSION_VALUE (default) or MAXIMIZE_CONVERSIONS. "
                "Defaults to PAUSED: set up asset groups before enabling."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "name": {"type": "string", "description": "Campaign name."},
                    "daily_budget_usd": {"type": "number", "description": "Daily budget in USD."},
                    "bidding_strategy": {
                        "type": "string",
                        "description": "MAXIMIZE_CONVERSION_VALUE (default) or MAXIMIZE_CONVERSIONS",
                        "default": "MAXIMIZE_CONVERSION_VALUE",
                    },
                    "target_roas": {"type": "number", "description": "Target ROAS ratio for MAXIMIZE_CONVERSION_VALUE (e.g. 3.5 = 350%)."},
                    "target_cpa_usd": {"type": "number", "description": "Target CPA in USD for MAXIMIZE_CONVERSIONS."},
                    "status": {"type": "string", "default": "PAUSED", "description": "PAUSED or ENABLED"},
                },
                "required": ["customer_id", "name", "daily_budget_usd"],
            },
        ),
        types.Tool(
            name="google_ads_create_asset_group",
            description=(
                "Create a PMax asset group with all required text assets in one call. "
                "headlines: 3-5 strings (max 30 chars each). "
                "long_headlines: 1-5 strings (max 90 chars each). "
                "descriptions: 2-5 strings (first max 60 chars, rest max 90 chars). "
                "business_name: max 25 chars. "
                "Optionally link pre-uploaded image and video assets by resource name "
                "(use google_ads_upload_image_asset and google_ads_upload_video_asset first)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "PMax campaign ID."},
                    "name": {"type": "string", "description": "Asset group name."},
                    "final_url": {"type": "string", "description": "Landing page URL."},
                    "headlines": {"type": "array", "items": {"type": "string"}, "description": "3-5 headlines, max 30 chars each."},
                    "long_headlines": {"type": "array", "items": {"type": "string"}, "description": "1-5 long headlines, max 90 chars each."},
                    "descriptions": {"type": "array", "items": {"type": "string"}, "description": "2-5 descriptions (first max 60 chars, rest max 90)."},
                    "business_name": {"type": "string", "description": "Business name, max 25 chars."},
                    "path1": {"type": "string", "description": "Display URL path 1 (optional, max 15 chars)."},
                    "path2": {"type": "string", "description": "Display URL path 2 (optional, max 15 chars)."},
                    "image_asset_resource_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional list of pre-uploaded image asset resource names.",
                    },
                    "video_asset_resource_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional list of pre-uploaded video asset resource names.",
                    },
                    "status": {"type": "string", "default": "PAUSED"},
                },
                "required": ["customer_id", "campaign_id", "name", "final_url", "headlines", "long_headlines", "descriptions", "business_name"],
            },
        ),
        types.Tool(
            name="google_ads_upload_image_asset",
            description=(
                "Fetch an image from a public URL and upload it as a Google Ads image asset. "
                "Returns a resource name to use in google_ads_create_asset_group. "
                "field_type hints what slot it fills: "
                "MARKETING_IMAGE (1.91:1 landscape, required for PMax) | "
                "SQUARE_MARKETING_IMAGE (1:1, required for PMax) | "
                "PORTRAIT_MARKETING_IMAGE (4:5) | LOGO | LANDSCAPE_LOGO."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "image_url": {"type": "string", "description": "Publicly accessible image URL."},
                    "name": {"type": "string", "description": "Display name for the asset."},
                    "field_type": {
                        "type": "string",
                        "description": "MARKETING_IMAGE | SQUARE_MARKETING_IMAGE | PORTRAIT_MARKETING_IMAGE | LOGO | LANDSCAPE_LOGO",
                        "default": "MARKETING_IMAGE",
                    },
                },
                "required": ["customer_id", "image_url", "name"],
            },
        ),
        types.Tool(
            name="google_ads_upload_video_asset",
            description=(
                "Register a YouTube video as a Google Ads video asset for use in PMax asset groups. "
                "youtube_video_id: the ID from the YouTube URL "
                "(e.g. for youtube.com/watch?v=dQw4w9WgXcQ the ID is 'dQw4w9WgXcQ'). "
                "Returns a resource name to pass to google_ads_create_asset_group."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "youtube_video_id": {"type": "string", "description": "YouTube video ID (not the full URL)."},
                    "name": {"type": "string", "description": "Display name for the asset."},
                },
                "required": ["customer_id", "youtube_video_id", "name"],
            },
        ),
        types.Tool(
            name="google_ads_assign_audience_signals",
            description=(
                "Assign audience signals to a PMax asset group. "
                "Signals are hints: Google uses them to find similar audiences, not hard targeting. "
                "search_themes: search query strings describing your target customer "
                "(e.g. ['emergency plumber near me', 'water heater replacement']). "
                "audience_ids: existing remarketing list or audience IDs to use as signals."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "asset_group_id": {"type": "string", "description": "Asset group ID to assign signals to."},
                    "search_themes": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Search query strings as audience hints.",
                    },
                    "audience_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Existing audience or remarketing list IDs.",
                    },
                },
                "required": ["customer_id", "asset_group_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_asset_performance",
            description=(
                "Get asset performance ratings for a PMax campaign. "
                "Returns each asset (headline, description, image, video) with Google's "
                "performance label: BEST, GOOD, LOW, PENDING, or UNSPECIFIED. "
                "Use this to identify and replace underperforming assets."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "PMax campaign ID."},
                    "asset_group_id": {"type": "string", "description": "Filter to a specific asset group (optional)."},
                },
                "required": ["customer_id", "campaign_id"],
            },
        ),
        types.Tool(
            name="google_ads_list_asset_groups",
            description="List all asset groups for a PMax campaign with status and ad strength rating.",
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "PMax campaign ID."},
                },
                "required": ["customer_id", "campaign_id"],
            },
        ),
        # ── Phase 1 additions ─────────────────────────────────────────────────
        types.Tool(
            name="google_ads_update_campaign_bidding",
            description=(
                "Update the bidding strategy (and optional CPA/ROAS targets) on an existing campaign. "
                "bidding_strategy: TARGET_CPA | TARGET_ROAS | MAXIMIZE_CONVERSIONS | "
                "MAXIMIZE_CONVERSION_VALUE | MAXIMIZE_CLICKS | MANUAL_CPC. "
                "target_cpa_usd: required for TARGET_CPA, optional tCPA for MAXIMIZE_CONVERSIONS. "
                "target_roas: required for TARGET_ROAS, optional tROAS for MAXIMIZE_CONVERSION_VALUE "
                "(ratio, e.g. 3.5 = 350% ROAS)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Campaign to update."},
                    "bidding_strategy": {
                        "type": "string",
                        "description": "TARGET_CPA | TARGET_ROAS | MAXIMIZE_CONVERSIONS | MAXIMIZE_CONVERSION_VALUE | MAXIMIZE_CLICKS | MANUAL_CPC",
                    },
                    "target_cpa_usd": {"type": "number", "description": "Target CPA in USD."},
                    "target_roas": {"type": "number", "description": "Target ROAS as a ratio (e.g. 3.5)."},
                },
                "required": ["customer_id", "campaign_id", "bidding_strategy"],
            },
        ),
        types.Tool(
            name="google_ads_list_geo_targets",
            description=(
                "List geo target location criteria currently configured on campaigns. "
                "Returns each location with its geo target constant ID, whether it is an exclusion, "
                "and the campaign it belongs to. Filter by campaign_id for a single campaign."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Filter to a specific campaign (optional)."},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_device_bids",
            description=(
                "Get current device bid adjustments for a campaign. "
                "Returns the bid_modifier for each device type that has an explicit adjustment set. "
                "Devices not listed have no adjustment (effective modifier: 1.0)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Campaign ID to read device bids for."},
                },
                "required": ["customer_id", "campaign_id"],
            },
        ),
        types.Tool(
            name="google_ads_list_campaign_conversion_goals",
            description=(
                "List per-campaign conversion goal overrides. "
                "Shows which conversion categories each campaign is actually optimizing toward. "
                "When campaign-specific goals are set, they override the account-level primary_for_goal "
                "values returned by google_ads_list_conversion_actions. "
                "Use this before flagging conversion setup issues to confirm whether a campaign "
                "is using account defaults or its own goal configuration."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Filter to a specific campaign (optional)."},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_suggest_geo_targets",
            description=(
                "Look up geo target constant IDs by location name. "
                "Returns IDs needed for google_ads_manage_geo_targets. "
                "Example: 'Los Angeles' -> id 1014044, 'United States' -> id 2840."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Any valid customer ID (used for auth only)."},
                    "location_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Location names to look up (city, state, country, DMA, etc.).",
                    },
                    "locale": {"type": "string", "default": "en", "description": "Language for results."},
                    "country_code": {"type": "string", "description": "Optional country filter (e.g. 'US')."},
                },
                "required": ["customer_id", "location_names"],
            },
        ),
        types.Tool(
            name="google_ads_manage_geo_targets",
            description=(
                "Add or remove geo target location criteria for a campaign. "
                "Use google_ads_suggest_geo_targets to look up location IDs first. "
                "action: ADD or REMOVE. negative: set True to add as an excluded location."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "action": {"type": "string", "description": "ADD or REMOVE"},
                    "location_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Geo target constant IDs (from google_ads_suggest_geo_targets).",
                    },
                    "negative": {
                        "type": "boolean",
                        "default": False,
                        "description": "If True, adds as excluded location (ADD only).",
                    },
                },
                "required": ["customer_id", "campaign_id", "action", "location_ids"],
            },
        ),
        types.Tool(
            name="google_ads_manage_device_bids",
            description=(
                "Set device bid adjustments for a campaign. "
                "bid_modifier: 1.0 = no change, 1.2 = +20%, 0.8 = -20%, 0.0 = opt out (MOBILE only). "
                "Devices: MOBILE, DESKTOP, TABLET, CONNECTED_TV."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "adjustments": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "device": {"type": "string", "description": "MOBILE | DESKTOP | TABLET | CONNECTED_TV"},
                                "bid_modifier": {"type": "number", "description": "Multiplier (e.g. 1.2 = +20%)."},
                            },
                            "required": ["device", "bid_modifier"],
                        },
                        "description": "List of device adjustments to apply.",
                    },
                },
                "required": ["customer_id", "campaign_id", "adjustments"],
            },
        ),
        types.Tool(
            name="google_ads_manage_ad_schedule",
            description=(
                "Add, remove, or list ad schedule time criteria for a campaign. "
                "action: ADD | REMOVE | LIST. "
                "For ADD/REMOVE: provide schedules list with day, start_hour, end_hour. "
                "days: MONDAY–SUNDAY. hours: start_hour 0–23, end_hour 1–24. "
                "minutes: ZERO | FIFTEEN | THIRTY | FORTY_FIVE (default ZERO). "
                "REMOVE matches by day + start_hour + end_hour."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "action": {"type": "string", "description": "ADD | REMOVE | LIST"},
                    "schedules": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "day": {"type": "string"},
                                "start_hour": {"type": "integer"},
                                "end_hour": {"type": "integer"},
                                "start_minute": {"type": "string", "default": "ZERO"},
                                "end_minute": {"type": "string", "default": "ZERO"},
                            },
                            "required": ["day", "start_hour", "end_hour"],
                        },
                        "description": "Schedule entries (required for ADD/REMOVE, ignored for LIST).",
                    },
                },
                "required": ["customer_id", "campaign_id", "action"],
            },
        ),
        types.Tool(
            name="google_ads_get_demographic_bids",
            description=(
                "Get current demographic bid adjustments for an ad group. "
                "Returns age range, gender, and parental status modifiers. "
                "Entries not listed have no explicit adjustment (effective modifier: 1.0)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string"},
                },
                "required": ["customer_id", "ad_group_id"],
            },
        ),
        types.Tool(
            name="google_ads_manage_demographic_bids",
            description=(
                "Set demographic bid adjustments for an ad group. "
                "dimension: AGE_RANGE | GENDER | PARENTAL_STATUS. "
                "AGE_RANGE values: AGE_RANGE_18_24, AGE_RANGE_25_34, AGE_RANGE_35_44, "
                "AGE_RANGE_45_54, AGE_RANGE_55_64, AGE_RANGE_65_UP, AGE_RANGE_UNDETERMINED. "
                "GENDER values: MALE, FEMALE, UNDETERMINED. "
                "PARENTAL_STATUS values: PARENT, NOT_A_PARENT, UNDETERMINED. "
                "bid_modifier: 0.1–10.0 scales the bid; 0.0 opts out entirely. "
                "Updates existing criteria in place; creates new criteria if none exist."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string"},
                    "dimension": {
                        "type": "string",
                        "description": "AGE_RANGE | GENDER | PARENTAL_STATUS",
                    },
                    "adjustments": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "value": {"type": "string", "description": "Demographic value (e.g. AGE_RANGE_25_34, MALE, PARENT)."},
                                "bid_modifier": {"type": "number", "description": "0.0 = opt out, 1.0 = no change, 1.2 = +20%."},
                            },
                            "required": ["value", "bid_modifier"],
                        },
                        "description": "List of demographic values and their bid modifiers.",
                    },
                },
                "required": ["customer_id", "ad_group_id", "dimension", "adjustments"],
            },
        ),
        types.Tool(
            name="google_ads_create_sitelinks",
            description=(
                "Create sitelink assets and optionally link them to a campaign. "
                "Each sitelink needs link_text (max 25 chars) and final_url. "
                "description1 and description2 (max 35 chars each) are optional."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "sitelinks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "link_text": {"type": "string", "description": "Anchor text, max 25 chars."},
                                "final_url": {"type": "string", "description": "Destination URL."},
                                "description1": {"type": "string", "description": "Optional line 1, max 35 chars."},
                                "description2": {"type": "string", "description": "Optional line 2, max 35 chars."},
                            },
                            "required": ["link_text", "final_url"],
                        },
                        "description": "List of sitelinks to create.",
                    },
                    "campaign_id": {
                        "type": "string",
                        "description": "If provided, links sitelinks to this campaign.",
                    },
                },
                "required": ["customer_id", "sitelinks"],
            },
        ),
        types.Tool(
            name="google_ads_list_conversion_actions",
            description=(
                "List all conversion actions in the account with their settings: "
                "attribution model, counting type, lookback windows, and value settings. "
                "Use this to audit what's being tracked and how conversions are attributed."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_conversion_performance",
            description=(
                "Get conversions broken down by conversion action for a date range. "
                "Returns counts, value, and cost-per-conversion aggregated across the account. "
                "Use conversion_action_id to filter to a single action."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "date_range": {
                        "type": "string",
                        "description": "LAST_7_DAYS, LAST_30_DAYS, THIS_MONTH, etc.",
                        "default": "LAST_30_DAYS",
                    },
                    "conversion_action_id": {
                        "type": "string",
                        "description": "Filter to a single conversion action ID (optional).",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_change_history",
            description=(
                "Get account change history: what changed, when, by whom, and via which interface "
                "(API, Google Ads UI, bulk upload, etc.). "
                "Useful for diagnosing performance drops and auditing unauthorized changes. "
                "Returns up to 200 changes, newest first."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "days_ago": {
                        "type": "integer",
                        "description": "How many days back to look (max 30).",
                        "default": 7,
                    },
                    "campaign_id": {
                        "type": "string",
                        "description": "Filter to a specific campaign (optional).",
                    },
                    "resource_type": {
                        "type": "string",
                        "description": "Filter by entity type: CAMPAIGN | AD_GROUP | AD | KEYWORD | AD_GROUP_CRITERION (optional).",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_recommendations",
            description=(
                "List Google's automated recommendations for this account. "
                "Returns resource_name (needed to apply or dismiss), type, a human-readable label, "
                "and estimated impact. "
                "Filter by campaign_id or recommendation_types "
                "(e.g. ['KEYWORD', 'TARGET_CPA_OPT_IN'])."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {
                        "type": "string",
                        "description": "Filter to a specific campaign (optional).",
                    },
                    "recommendation_types": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional list of types to filter (e.g. ['KEYWORD', 'SITELINK_EXTENSION']).",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_apply_recommendation",
            description=(
                "Apply a single recommendation using Google's suggested defaults. "
                "Get the resource_name from google_ads_get_recommendations first. "
                "Note: some recommendations (bidding strategy changes) affect live campaigns immediately."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "resource_name": {
                        "type": "string",
                        "description": "Recommendation resource name (customers/{id}/recommendations/{rec_id}).",
                    },
                },
                "required": ["customer_id", "resource_name"],
            },
        ),
        types.Tool(
            name="google_ads_dismiss_recommendations",
            description=(
                "Dismiss one or more recommendations so they no longer appear. "
                "Dismissed recommendations can be restored in the Google Ads UI. "
                "Get resource_names from google_ads_get_recommendations."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "resource_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of recommendation resource names to dismiss.",
                    },
                },
                "required": ["customer_id", "resource_names"],
            },
        ),
        # ── Update tools ──────────────────────────────────────────────────────
        types.Tool(
            name="google_ads_update_campaign",
            description=(
                "Update any combination of settings on an existing campaign. "
                "Only fields you provide are changed: omitted fields are untouched. "
                "Editable: name, daily_budget_usd, final_url_suffix, tracking_url_template, "
                "search_network, search_partners, display_network, start_date, end_date, location_targeting. "
                "For bidding strategy changes use google_ads_update_campaign_bidding. "
                "For status changes use google_ads_update_status."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "campaign_id": {"type": "string", "description": "Campaign to update."},
                    "name": {"type": "string", "description": "New campaign name."},
                    "daily_budget_usd": {"type": "number", "description": "New daily budget in USD."},
                    "final_url_suffix": {
                        "type": "string",
                        "description": "Final URL suffix appended to all ad URLs (e.g. UTM params). Set to empty string to clear.",
                    },
                    "tracking_url_template": {
                        "type": "string",
                        "description": "Account-level tracking template. Set to empty string to clear.",
                    },
                    "search_network": {"type": "boolean", "description": "Target Google Search."},
                    "search_partners": {"type": "boolean", "description": "Target Search Partner sites."},
                    "display_network": {"type": "boolean", "description": "Target Display Network."},
                    "start_date": {"type": "string", "description": "Campaign start date (YYYY-MM-DD)."},
                    "end_date": {"type": "string", "description": "Campaign end date (YYYY-MM-DD). Set to '' to remove end date."},
                    "location_targeting": {
                        "type": "string",
                        "enum": ["PRESENCE", "PRESENCE_OR_INTEREST"],
                        "description": "PRESENCE: only people in the targeted locations. PRESENCE_OR_INTEREST (Google's default) also reaches people searching about them from elsewhere.",
                    },
                },
                "required": ["customer_id", "campaign_id"],
            },
        ),
        types.Tool(
            name="google_ads_update_ad_group",
            description=(
                "Update any combination of settings on an existing ad group. "
                "Only fields you provide are changed. "
                "Editable: name, cpc_bid_usd, final_url_suffix, tracking_url_template. "
                "For status changes use google_ads_update_status."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string", "description": "Ad group to update."},
                    "name": {"type": "string", "description": "New ad group name."},
                    "cpc_bid_usd": {"type": "number", "description": "New default CPC bid in USD."},
                    "final_url_suffix": {"type": "string", "description": "Ad group-level final URL suffix."},
                    "tracking_url_template": {"type": "string", "description": "Ad group-level tracking template."},
                },
                "required": ["customer_id", "ad_group_id"],
            },
        ),
        types.Tool(
            name="google_ads_update_ad",
            description=(
                "Update an existing RSA ad. Only fields you provide are changed. "
                "When updating headlines or descriptions, supply the full replacement list, "
                "not just new additions. Get ad_id and ad_group_id from google_ads_list_ads. "
                "Editable: headlines, descriptions, final_url, path1, path2, status."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string", "description": "Ad group the ad belongs to."},
                    "ad_id": {"type": "string", "description": "Ad ID to update (from google_ads_list_ads)."},
                    "headlines": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Full replacement headline list (3-15 items, max 30 chars each).",
                    },
                    "descriptions": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Full replacement description list (2-4 items, max 90 chars each).",
                    },
                    "final_url": {"type": "string", "description": "New landing page URL."},
                    "path1": {"type": "string", "description": "Display URL path 1 (max 15 chars)."},
                    "path2": {"type": "string", "description": "Display URL path 2 (max 15 chars)."},
                    "status": {"type": "string", "description": "ENABLED or PAUSED."},
                },
                "required": ["customer_id", "ad_group_id", "ad_id"],
            },
        ),
        types.Tool(
            name="google_ads_update_keyword",
            description=(
                "Update an existing keyword criterion. Only fields you provide are changed. "
                "Get criterion_id from google_ads_get_keyword_quality (it appears in the resource_name after '~'). "
                "Editable: status (ENABLED|PAUSED|REMOVED), cpc_bid_usd, final_url."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "ad_group_id": {"type": "string", "description": "Ad group the keyword belongs to."},
                    "criterion_id": {"type": "string", "description": "Keyword criterion ID (the number after '~' in the resource name)."},
                    "status": {"type": "string", "description": "ENABLED | PAUSED | REMOVED"},
                    "cpc_bid_usd": {"type": "number", "description": "Keyword-level CPC bid override in USD."},
                    "final_url": {"type": "string", "description": "Keyword-level final URL override."},
                },
                "required": ["customer_id", "ad_group_id", "criterion_id"],
            },
        ),
        types.Tool(
            name="google_ads_create_structured_snippet",
            description=(
                "Create a structured snippet asset and optionally link it to a campaign. "
                "header must be a Google-approved header (e.g. 'Types', 'Services', 'Service catalog'). "
                "values: 3-10 items, max 25 chars each."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "header": {"type": "string", "description": "Snippet header (e.g. 'Types', 'Services')."},
                    "values": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "3-10 snippet values, max 25 chars each.",
                    },
                    "campaign_id": {
                        "type": "string",
                        "description": "If provided, links the snippet to this campaign.",
                    },
                },
                "required": ["customer_id", "header", "values"],
            },
        ),
        types.Tool(
            name="google_ads_list_user_lists",
            description=(
                "List all user lists (remarketing lists, customer match, similar segments) in the account. "
                "Returns id, name, type, membership status, size for search/display, and eligibility. "
                "Use status filter to show only OPEN or CLOSED lists."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "status": {
                        "type": "string",
                        "enum": ["OPEN", "CLOSED"],
                        "description": "Filter by membership status. Omit for all lists.",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_get_audience_performance",
            description=(
                "Get performance metrics broken down by audience segment at the ad group level. "
                "Returns impressions, clicks, conversions, cost, CTR, and CVR per audience. "
                "Use this to identify high- or low-performing audiences and set bid adjustments."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "campaign_id": {"type": "string", "description": "Optional: filter to a single campaign."},
                    "date_range": {
                        "type": "string",
                        "description": "Date range token. Examples: LAST_7_DAYS, LAST_30_DAYS, LAST_90_DAYS, THIS_MONTH, LAST_MONTH.",
                        "default": "LAST_30_DAYS",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_list_ad_group_audiences",
            description=(
                "List audience criteria attached to ad groups. Shows each audience, targeting mode "
                "(OBSERVATION vs TARGETING), bid modifier, negative status, and criterion status. "
                "Useful for auditing audience coverage across campaigns."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "campaign_id": {"type": "string", "description": "Optional: filter to a single campaign."},
                    "ad_group_id": {"type": "string", "description": "Optional: filter to a single ad group."},
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_manage_ad_group_audiences",
            description=(
                "Add or remove audience criteria on an ad group. "
                "OBSERVATION mode adds bid adjustments while still showing to everyone. "
                "TARGETING mode restricts delivery to the audience only. "
                "Set negative=true to exclude an audience."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "ad_group_id": {"type": "string", "description": "Ad group ID to modify."},
                    "action": {"type": "string", "enum": ["ADD", "REMOVE"], "description": "ADD or REMOVE."},
                    "user_list_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "User list IDs to add or remove. Get IDs from google_ads_list_user_lists.",
                    },
                    "targeting_setting": {
                        "type": "string",
                        "enum": ["OBSERVATION", "TARGETING"],
                        "description": "OBSERVATION (default): bid adjustment, shows to everyone. TARGETING: restrict delivery to this audience.",
                        "default": "OBSERVATION",
                    },
                    "negative": {
                        "type": "boolean",
                        "description": "If true, excludes this audience (ADD only). Default false.",
                        "default": False,
                    },
                },
                "required": ["customer_id", "ad_group_id", "action", "user_list_ids"],
            },
        ),
        types.Tool(
            name="google_ads_create_user_list",
            description=(
                "Create a new rule-based remarketing user list. The list will be empty until "
                "rules are configured in the Google Ads UI or via additional API calls. "
                "Returns the new user list ID."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "name": {"type": "string", "description": "Display name for the user list."},
                    "description": {"type": "string", "description": "Optional description."},
                    "membership_life_span_days": {
                        "type": "integer",
                        "description": "Days users remain on the list after qualifying (1-540, or 10000 for no expiry). Default 30.",
                        "default": 30,
                    },
                },
                "required": ["customer_id", "name"],
            },
        ),
        types.Tool(
            name="google_ads_update_user_list",
            description=(
                "Update properties of an existing user list: name, description, membership lifespan, or status. "
                "Only provided fields are changed. Set status=CLOSED to stop adding new members."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "user_list_id": {"type": "string", "description": "ID of the user list to update."},
                    "name": {"type": "string", "description": "New display name."},
                    "description": {"type": "string", "description": "New description."},
                    "membership_life_span_days": {"type": "integer", "description": "New membership lifespan in days."},
                    "status": {"type": "string", "enum": ["OPEN", "CLOSED"], "description": "OPEN or CLOSED."},
                },
                "required": ["customer_id", "user_list_id"],
            },
        ),
        types.Tool(
            name="google_ads_list_user_interests",
            description=(
                "List Google's predefined in-market or affinity audience categories. "
                "IN_MARKET audiences target users actively researching or comparing products. "
                "AFFINITY audiences target users by long-term interests and lifestyle. "
                "Use keyword to filter by topic (e.g. 'software', 'shipping', 'travel'). "
                "Returns user_interest_id: use with google_ads_manage_ad_group_user_interests to attach to ad groups."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "taxonomy_type": {
                        "type": "string",
                        "enum": ["IN_MARKET", "AFFINITY"],
                        "description": "IN_MARKET for purchase-intent audiences; AFFINITY for interest/lifestyle audiences. Default IN_MARKET.",
                        "default": "IN_MARKET",
                    },
                    "keyword": {
                        "type": "string",
                        "description": "Optional: filter results to names containing this word (case-insensitive). E.g. 'shipping', 'software', 'real estate'.",
                    },
                },
                "required": ["customer_id"],
            },
        ),
        types.Tool(
            name="google_ads_manage_ad_group_user_interests",
            description=(
                "Add or remove in-market or affinity audience criteria on an ad group. "
                "Always use OBSERVATION mode for new campaigns: it collects bid adjustment data without restricting reach. "
                "Switch to TARGETING only after 30+ days of performance data. "
                "Use google_ads_list_user_interests to find user_interest_ids."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Google Ads customer ID (no dashes)."},
                    "ad_group_id": {"type": "string", "description": "Ad group ID to modify."},
                    "action": {"type": "string", "enum": ["ADD", "REMOVE"], "description": "ADD or REMOVE."},
                    "user_interest_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "User interest IDs to add or remove. Get IDs from google_ads_list_user_interests.",
                    },
                    "targeting_setting": {
                        "type": "string",
                        "enum": ["OBSERVATION", "TARGETING"],
                        "description": "OBSERVATION (default, recommended): bid adjustment without restricting reach. TARGETING: only show ads to this audience.",
                        "default": "OBSERVATION",
                    },
                    "negative": {
                        "type": "boolean",
                        "description": "If true, excludes this audience (ADD only). Default false.",
                        "default": False,
                    },
                },
                "required": ["customer_id", "ad_group_id", "action", "user_interest_ids"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    _load_modules()
    try:
        client = auth.get_client()
        customer_id = arguments.get("customer_id", "")

        if name == "google_ads_generate_keyword_ideas":
            result = keyword_planner_mod.generate_keyword_ideas(
                client,
                customer_id,
                seed_keywords=arguments.get("seed_keywords"),
                url=arguments.get("url"),
                language_id=arguments.get("language_id", 1000),
                location_ids=arguments.get("location_ids"),
                page_size=arguments.get("page_size", 100),
            )

        elif name == "google_ads_get_keyword_metrics":
            result = keyword_planner_mod.get_keyword_metrics(
                client,
                customer_id,
                keywords=arguments["keywords"],
                language_id=arguments.get("language_id", 1000),
                location_ids=arguments.get("location_ids"),
            )

        elif name == "google_ads_create_pmax_campaign":
            result = pmax_mod.create_pmax_campaign(
                client,
                customer_id,
                name=arguments["name"],
                daily_budget_usd=arguments["daily_budget_usd"],
                bidding_strategy=arguments.get("bidding_strategy", "MAXIMIZE_CONVERSION_VALUE"),
                target_roas=arguments.get("target_roas"),
                target_cpa_usd=arguments.get("target_cpa_usd"),
                status=arguments.get("status", "PAUSED"),
            )

        elif name == "google_ads_create_asset_group":
            result = pmax_mod.create_asset_group(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
                name=arguments["name"],
                final_url=arguments["final_url"],
                headlines=arguments["headlines"],
                long_headlines=arguments["long_headlines"],
                descriptions=arguments["descriptions"],
                business_name=arguments["business_name"],
                path1=arguments.get("path1", ""),
                path2=arguments.get("path2", ""),
                image_asset_resource_names=arguments.get("image_asset_resource_names"),
                video_asset_resource_names=arguments.get("video_asset_resource_names"),
                status=arguments.get("status", "PAUSED"),
            )

        elif name == "google_ads_upload_image_asset":
            result = assets_mod.upload_image_asset(
                client,
                customer_id,
                image_url=arguments["image_url"],
                name=arguments["name"],
                field_type=arguments.get("field_type", "MARKETING_IMAGE"),
            )

        elif name == "google_ads_upload_video_asset":
            result = assets_mod.upload_video_asset(
                client,
                customer_id,
                youtube_video_id=arguments["youtube_video_id"],
                name=arguments["name"],
            )

        elif name == "google_ads_assign_audience_signals":
            result = pmax_mod.assign_audience_signals(
                client,
                customer_id,
                asset_group_id=arguments["asset_group_id"],
                search_themes=arguments.get("search_themes"),
                audience_ids=arguments.get("audience_ids"),
            )

        elif name == "google_ads_get_asset_performance":
            result = reporting_mod.get_asset_performance(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
                asset_group_id=arguments.get("asset_group_id"),
            )

        elif name == "google_ads_list_asset_groups":
            result = pmax_mod.list_asset_groups(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
            )

        elif name == "google_ads_list_campaigns":
            result = campaigns_mod.list_campaigns(client, customer_id)

        elif name == "google_ads_create_campaign":
            result = campaigns_mod.create_campaign(
                client,
                customer_id,
                name=arguments["name"],
                daily_budget_usd=arguments["daily_budget_usd"],
                bidding_strategy=arguments.get("bidding_strategy", "MAXIMIZE_CLICKS"),
                status=arguments.get("status", "PAUSED"),
                search_network=arguments.get("search_network", True),
                display_network=arguments.get("display_network", False),
            )

        elif name == "google_ads_create_ad_group":
            result = ad_groups_mod.create_ad_group(
                client,
                customer_id,
                name=arguments["name"],
                campaign_id=arguments["campaign_id"],
                cpc_bid_usd=arguments.get("cpc_bid_usd", 1.0),
                status=arguments.get("status", "PAUSED"),
            )

        elif name == "google_ads_list_ad_groups":
            result = ad_groups_mod.list_ad_groups(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
            )

        elif name == "google_ads_create_responsive_ad":
            result = ads_mod.create_responsive_search_ad(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                headlines=arguments["headlines"],
                descriptions=arguments["descriptions"],
                final_url=arguments["final_url"],
                path1=arguments.get("path1", ""),
                path2=arguments.get("path2", ""),
                status=arguments.get("status", "PAUSED"),
            )

        elif name == "google_ads_list_ads":
            result = ads_mod.list_ads(
                client,
                customer_id,
                ad_group_id=arguments.get("ad_group_id"),
            )

        elif name == "google_ads_create_keywords":
            result = keywords_mod.create_keywords(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                keywords=arguments["keywords"],
                cpc_bid_usd=arguments.get("cpc_bid_usd"),
            )

        elif name == "google_ads_update_status":
            entity_type = arguments["entity_type"].lower()
            entity_id = arguments["entity_id"]
            new_status = arguments["status"]
            if entity_type == "campaign":
                result = campaigns_mod.update_campaign_status(client, customer_id, entity_id, new_status)
            elif entity_type == "ad_group":
                result = ad_groups_mod.update_ad_group_status(client, customer_id, entity_id, new_status)
            else:
                result = {"success": False, "error": f"Unknown entity_type '{entity_type}'. Use 'campaign' or 'ad_group'."}

        elif name == "google_ads_get_performance":
            entity_type = arguments["entity_type"].lower()
            date_range = arguments.get("date_range", "LAST_30_DAYS")
            campaign_id = arguments.get("campaign_id")
            ad_group_id = arguments.get("ad_group_id")

            if entity_type == "campaign":
                result = reporting_mod.get_campaign_performance(
                    client, customer_id, campaign_id=campaign_id, date_range=date_range
                )
            elif entity_type == "ad_group":
                result = reporting_mod.get_ad_group_performance(
                    client, customer_id, campaign_id=campaign_id, ad_group_id=ad_group_id, date_range=date_range
                )
            elif entity_type == "keyword":
                result = reporting_mod.get_keyword_performance(
                    client, customer_id, campaign_id=campaign_id, ad_group_id=ad_group_id, date_range=date_range
                )
            elif entity_type == "ad":
                result = reporting_mod.get_ad_performance(
                    client, customer_id, campaign_id=campaign_id, ad_group_id=ad_group_id, date_range=date_range
                )
            else:
                result = {"error": f"Unknown entity_type '{entity_type}'. Use campaign, ad_group, keyword, or ad."}

        elif name == "google_ads_push_campaign_spec":
            result = bulk_mod.push_campaign_spec(
                client,
                customer_id,
                spec=arguments["spec"],
                status=arguments.get("status", "PAUSED"),
            )

        elif name == "google_ads_list_negative_keywords":
            result = keywords_mod.list_negative_keywords(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
            )

        elif name == "google_ads_create_negative_keywords":
            result = keywords_mod.create_negative_keywords(
                client,
                customer_id,
                keywords=arguments["keywords"],
                campaign_id=arguments.get("campaign_id"),
                ad_group_id=arguments.get("ad_group_id"),
            )

        elif name == "google_ads_get_keyword_quality":
            result = reporting_mod.get_keyword_quality(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
                ad_group_id=arguments.get("ad_group_id"),
            )

        elif name == "google_ads_get_search_terms":
            result = reporting_mod.get_search_terms(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
                ad_group_id=arguments.get("ad_group_id"),
                date_range=arguments.get("date_range", "LAST_30_DAYS"),
            )

        elif name == "google_ads_get_auction_insights":
            result = reporting_mod.get_auction_insights(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
                ad_group_id=arguments.get("ad_group_id"),
                date_range=arguments.get("date_range", "LAST_30_DAYS"),
            )

        elif name == "google_ads_create_callout_extensions":
            result = assets_mod.create_callout_extensions(
                client,
                customer_id,
                callout_texts=arguments["callout_texts"],
                campaign_id=arguments.get("campaign_id"),
            )

        elif name == "google_ads_update_campaign_bidding":
            result = campaigns_mod.update_campaign_bidding(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
                bidding_strategy=arguments["bidding_strategy"],
                target_cpa_usd=arguments.get("target_cpa_usd"),
                target_roas=arguments.get("target_roas"),
            )

        elif name == "google_ads_list_geo_targets":
            result = targeting_mod.list_geo_targets(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
            )

        elif name == "google_ads_get_device_bids":
            result = targeting_mod.get_device_bids(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
            )

        elif name == "google_ads_list_campaign_conversion_goals":
            result = conversions_mod.list_campaign_conversion_goals(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
            )

        elif name == "google_ads_suggest_geo_targets":
            result = targeting_mod.suggest_geo_targets(
                client,
                location_names=arguments["location_names"],
                locale=arguments.get("locale", "en"),
                country_code=arguments.get("country_code"),
            )

        elif name == "google_ads_manage_geo_targets":
            result = targeting_mod.manage_geo_targets(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
                action=arguments["action"],
                location_ids=arguments["location_ids"],
                negative=arguments.get("negative", False),
            )

        elif name == "google_ads_manage_device_bids":
            result = targeting_mod.manage_device_bids(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
                adjustments=arguments["adjustments"],
            )

        elif name == "google_ads_manage_ad_schedule":
            result = targeting_mod.manage_ad_schedule(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
                action=arguments["action"],
                schedules=arguments.get("schedules"),
            )

        elif name == "google_ads_get_demographic_bids":
            result = targeting_mod.get_demographic_bids(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
            )

        elif name == "google_ads_manage_demographic_bids":
            result = targeting_mod.manage_demographic_bids(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                dimension=arguments["dimension"],
                adjustments=arguments["adjustments"],
            )

        elif name == "google_ads_create_sitelinks":
            result = assets_mod.create_sitelinks(
                client,
                customer_id,
                sitelinks=arguments["sitelinks"],
                campaign_id=arguments.get("campaign_id"),
            )

        elif name == "google_ads_list_conversion_actions":
            result = conversions_mod.list_conversion_actions(client, customer_id)

        elif name == "google_ads_get_conversion_performance":
            result = conversions_mod.get_conversion_performance(
                client,
                customer_id,
                date_range=arguments.get("date_range", "LAST_30_DAYS"),
                conversion_action_id=arguments.get("conversion_action_id"),
            )

        elif name == "google_ads_get_change_history":
            result = reporting_mod.get_change_history(
                client,
                customer_id,
                days_ago=arguments.get("days_ago", 7),
                campaign_id=arguments.get("campaign_id"),
                resource_type=arguments.get("resource_type"),
            )

        elif name == "google_ads_get_recommendations":
            result = recommendations_mod.get_recommendations(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
                recommendation_types=arguments.get("recommendation_types"),
            )

        elif name == "google_ads_apply_recommendation":
            result = recommendations_mod.apply_recommendation(
                client,
                customer_id,
                resource_name=arguments["resource_name"],
            )

        elif name == "google_ads_dismiss_recommendations":
            result = recommendations_mod.dismiss_recommendations(
                client,
                customer_id,
                resource_names=arguments["resource_names"],
            )

        elif name == "google_ads_update_campaign":
            result = campaigns_mod.update_campaign(
                client,
                customer_id,
                campaign_id=arguments["campaign_id"],
                name=arguments.get("name"),
                daily_budget_usd=arguments.get("daily_budget_usd"),
                final_url_suffix=arguments.get("final_url_suffix"),
                tracking_url_template=arguments.get("tracking_url_template"),
                search_network=arguments.get("search_network"),
                search_partners=arguments.get("search_partners"),
                display_network=arguments.get("display_network"),
                start_date=arguments.get("start_date"),
                end_date=arguments.get("end_date"),
                location_targeting=arguments.get("location_targeting"),
            )

        elif name == "google_ads_update_ad_group":
            result = ad_groups_mod.update_ad_group(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                name=arguments.get("name"),
                cpc_bid_usd=arguments.get("cpc_bid_usd"),
                final_url_suffix=arguments.get("final_url_suffix"),
                tracking_url_template=arguments.get("tracking_url_template"),
            )

        elif name == "google_ads_update_ad":
            result = ads_mod.update_ad(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                ad_id=arguments["ad_id"],
                headlines=arguments.get("headlines"),
                descriptions=arguments.get("descriptions"),
                final_url=arguments.get("final_url"),
                path1=arguments.get("path1"),
                path2=arguments.get("path2"),
                status=arguments.get("status"),
            )

        elif name == "google_ads_update_keyword":
            result = keywords_mod.update_keyword(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                criterion_id=arguments["criterion_id"],
                status=arguments.get("status"),
                cpc_bid_usd=arguments.get("cpc_bid_usd"),
                final_url=arguments.get("final_url"),
            )

        elif name == "google_ads_create_structured_snippet":
            result = assets_mod.create_structured_snippet(
                client,
                customer_id,
                header=arguments["header"],
                values=arguments["values"],
                campaign_id=arguments.get("campaign_id"),
            )

        elif name == "google_ads_list_user_lists":
            result = audiences_mod.list_user_lists(
                client,
                customer_id,
                status=arguments.get("status"),
            )

        elif name == "google_ads_get_audience_performance":
            result = audiences_mod.get_audience_performance(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
                date_range=arguments.get("date_range", "LAST_30_DAYS"),
            )

        elif name == "google_ads_list_ad_group_audiences":
            result = audiences_mod.list_ad_group_audiences(
                client,
                customer_id,
                campaign_id=arguments.get("campaign_id"),
                ad_group_id=arguments.get("ad_group_id"),
            )

        elif name == "google_ads_manage_ad_group_audiences":
            result = audiences_mod.manage_ad_group_audiences(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                action=arguments["action"],
                user_list_ids=arguments["user_list_ids"],
                targeting_setting=arguments.get("targeting_setting", "OBSERVATION"),
                negative=arguments.get("negative", False),
            )

        elif name == "google_ads_create_user_list":
            result = audiences_mod.create_user_list(
                client,
                customer_id,
                name=arguments["name"],
                description=arguments.get("description", ""),
                membership_life_span_days=arguments.get("membership_life_span_days", 30),
            )

        elif name == "google_ads_update_user_list":
            result = audiences_mod.update_user_list(
                client,
                customer_id,
                user_list_id=arguments["user_list_id"],
                name=arguments.get("name"),
                description=arguments.get("description"),
                membership_life_span_days=arguments.get("membership_life_span_days"),
                status=arguments.get("status"),
            )

        elif name == "google_ads_list_user_interests":
            result = audiences_mod.list_user_interests(
                client,
                customer_id,
                taxonomy_type=arguments.get("taxonomy_type", "IN_MARKET"),
                keyword=arguments.get("keyword"),
            )

        elif name == "google_ads_manage_ad_group_user_interests":
            result = audiences_mod.manage_ad_group_user_interests(
                client,
                customer_id,
                ad_group_id=arguments["ad_group_id"],
                action=arguments["action"],
                user_interest_ids=arguments["user_interest_ids"],
                targeting_setting=arguments.get("targeting_setting", "OBSERVATION"),
                negative=arguments.get("negative", False),
            )

        else:
            result = {"error": f"Unknown tool: {name}"}

        return [types.TextContent(type="text", text=json.dumps(result, indent=2))]

    except FileNotFoundError as ex:
        return [types.TextContent(type="text", text=json.dumps({"error": str(ex)}))]
    except Exception as ex:
        return [types.TextContent(type="text", text=json.dumps({"error": type(ex).__name__ + ": " + str(ex)}))]


async def main():
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="google-ads",
                server_version="1.0.0",
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
