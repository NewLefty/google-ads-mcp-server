# Google Ads MCP server

**Portfolio project, not production.** An MCP server that lets Claude read and manage a Google Ads account through the official Google Ads API. You ask in plain language ("show last month's search terms", "build a paused Search campaign from this plan", "add these negatives") and Claude calls the right tool. It signs in with OAuth and works on any account your login can reach.

It runs on your own machine over stdio. It is not a hosted service.

```mermaid
flowchart LR
    U["You ask in<br/>plain language"] --> C["Claude picks<br/>a tool"] --> M["This server<br/>55 tools, input checks"] -- OAuth --> G["Google Ads API"]
    G --> M --> C
```

## Status (2026-12-08)

- **Built:** 55 tools, with OAuth sign-in. 25 only read data, 30 change the account (full list below).
- **Checked for this public copy:** every file compiles and the server lists all 55 tools when started offline.
- **Read-only check on 2026-12-08:** sign-in worked and 11 read-only tools ran without errors on two of my own accounts (one a demo account), on Google Ads API v23. Tools that change an account were not run. That check found device and demographic bid adjustments showing 0.0 when none was set (0.0 means "opted out" to Google); fixed the same day.
- **No automated tests.** There is no test suite and no CI.
- **Does not upload offline conversions.** It can list conversion actions and report on conversions, but it can't send conversions to Google.
- The working copy I use lives elsewhere. This is a cleaned, single-commit copy with credentials and account IDs removed.

## What it can do

- **Report:** campaign, ad group and keyword performance, search terms, auction insights, Quality Score, Performance Max asset ratings, conversions by action, audience performance, and account change history.
- **Research keywords:** Keyword Planner ideas from seed keywords or a web page, plus volume and bid ranges for a list you already have.
- **Build:** Search campaigns, ad groups, responsive search ads and keywords, one at a time or a whole campaign in one call from a spec. Performance Max campaigns, asset groups, image and YouTube assets, and audience signals.
- **Edit:** budgets, bidding strategies, network settings, bids, ad text, keyword status, negatives, sitelinks, callouts, structured snippets, locations, ad schedule, device and demographic bid adjustments, remarketing lists and audiences.
- **Recommendations:** list Google's recommendations, apply one, or dismiss them.

## What it can't do

- Upload offline or enhanced conversions, or create conversion actions.
- Delete campaigns or ad groups. The closest it gets is setting a keyword or ad to REMOVED.
- Undo a change. Changes go straight to the account; use the Google Ads change history to reverse them.
- Preview a change before sending it. There is no dry-run mode.
- Work with Display, Video, Shopping or Demand Gen campaigns, apart from reading their performance.

## Safeguards that actually exist

- **New campaigns, ad groups, ads and asset groups are created PAUSED by default,** including everything made by the one-call campaign builder. Nothing new spends money until someone turns it on. The caller can override this by passing a status, so it is a default, not a lock.
- **Ad copy is checked before anything is sent:** 3 to 15 headlines of 30 characters or fewer, 2 to 4 descriptions of 90 or fewer. Sitelinks, callouts and structured snippets are length-checked too.
- **The one-call campaign builder checks the whole spec first** (name, budget of at least $1 a day, headlines, descriptions, final URLs, match types) and creates nothing if any part fails. If the spec passes but Google rejects something partway through, whatever was already created stays in the account, paused.
- **Only allowed values pass** for match types, statuses and bidding strategies.
- **Credentials stay out of the code.** They are read from a local `google-ads.yaml` that is never committed, and the token script never prints the token.

What it does **not** have: a spending cap, a confirmation step, or any limit on which account it touches beyond what your Google login can reach. Edits to live campaigns (budgets, bids, targeting, status, applying a recommendation) take effect immediately. Keywords added to an ad group that is already running start serving right away. The person using it has to read each change Claude proposes before letting it run.

## The 55 tools

### Read-only (25)

| Tool | What it returns |
|---|---|
| `google_ads_list_campaigns` | Campaigns with status and daily budget |
| `google_ads_list_ad_groups` | Ad groups, optionally for one campaign |
| `google_ads_list_ads` | Ads with headlines, descriptions and URLs |
| `google_ads_get_performance` | Impressions, clicks, cost and conversions by campaign, ad group or keyword |
| `google_ads_list_negative_keywords` | Campaign and ad group negatives |
| `google_ads_get_keyword_quality` | Quality Score, its three parts, and first-page bid estimates |
| `google_ads_get_search_terms` | The actual searches that triggered ads |
| `google_ads_get_auction_insights` | Competitor domains, overlap and outranking share |
| `google_ads_generate_keyword_ideas` | Keyword Planner ideas from seeds or a web page |
| `google_ads_get_keyword_metrics` | Volume and bid ranges for a given keyword list |
| `google_ads_get_asset_performance` | Performance Max asset ratings (Best, Good, Low) |
| `google_ads_list_asset_groups` | Performance Max asset groups and ad strength |
| `google_ads_list_geo_targets` | Locations targeted or excluded per campaign |
| `google_ads_suggest_geo_targets` | Location IDs looked up by name |
| `google_ads_get_device_bids` | Device bid adjustments for a campaign |
| `google_ads_get_demographic_bids` | Age, gender and parental status adjustments for an ad group |
| `google_ads_list_campaign_conversion_goals` | Which conversion goals each campaign optimizes toward |
| `google_ads_list_conversion_actions` | Conversion actions with attribution, counting and lookback settings |
| `google_ads_get_conversion_performance` | Conversions and value by conversion action |
| `google_ads_get_change_history` | Up to 200 recent changes: what, when, who, and from where |
| `google_ads_get_recommendations` | Google's recommendations with estimated impact |
| `google_ads_list_user_lists` | Remarketing and customer lists with size and status |
| `google_ads_get_audience_performance` | Results by audience at the ad group level |
| `google_ads_list_ad_group_audiences` | Audiences attached to ad groups and their mode |
| `google_ads_list_user_interests` | Google's in-market and affinity audience categories |

### Changes the account (30)

| Tool | What it changes | Notes |
|---|---|---|
| `google_ads_create_campaign` | New Search campaign and budget | Paused by default |
| `google_ads_push_campaign_spec` | Whole Search campaign: ad groups, ads, keywords | Paused by default; spec checked first |
| `google_ads_create_pmax_campaign` | New Performance Max campaign and budget | Paused by default |
| `google_ads_create_ad_group` | New ad group | Paused by default |
| `google_ads_create_responsive_ad` | New responsive search ad | Paused by default; copy length checked |
| `google_ads_create_asset_group` | New Performance Max asset group | Paused by default |
| `google_ads_create_keywords` | Adds keywords to an ad group | Keywords are enabled; they serve if the ad group is running |
| `google_ads_create_negative_keywords` | Adds campaign or ad group negatives | Takes effect immediately |
| `google_ads_create_callout_extensions` | Callout assets, optionally linked to a campaign | Length checked |
| `google_ads_create_sitelinks` | Sitelink assets, optionally linked to a campaign | Length checked |
| `google_ads_create_structured_snippet` | Structured snippet asset, optionally linked | Length and count checked |
| `google_ads_upload_image_asset` | Uploads an image from a public URL | |
| `google_ads_upload_video_asset` | Registers a YouTube video as an asset | |
| `google_ads_assign_audience_signals` | Search themes and audiences on an asset group | |
| `google_ads_update_status` | Pauses or enables a campaign or ad group | Enabling starts spend |
| `google_ads_update_campaign` | Name, budget, networks, dates, tracking template | Only the fields given change |
| `google_ads_update_campaign_bidding` | Bidding strategy and CPA or ROAS target | Takes effect immediately |
| `google_ads_update_ad_group` | Name, default bid, tracking | Only the fields given change |
| `google_ads_update_ad` | Ad headlines, descriptions, URL, paths, status | Copy length checked |
| `google_ads_update_keyword` | Keyword status, bid or URL | Can set REMOVED |
| `google_ads_manage_geo_targets` | Adds or removes locations and exclusions | |
| `google_ads_manage_ad_schedule` | Adds or removes ad schedule hours | Its LIST action only reads |
| `google_ads_manage_device_bids` | Device bid adjustments | |
| `google_ads_manage_demographic_bids` | Age, gender and parental status adjustments | |
| `google_ads_manage_ad_group_audiences` | Adds or removes remarketing audiences on an ad group | Targeting mode narrows reach |
| `google_ads_manage_ad_group_user_interests` | Adds or removes in-market and affinity audiences | Targeting mode narrows reach |
| `google_ads_create_user_list` | New rule-based remarketing list | Created empty |
| `google_ads_update_user_list` | List name, description, lifespan or status | |
| `google_ads_apply_recommendation` | Applies one Google recommendation | Some, like bidding changes, hit live campaigns at once |
| `google_ads_dismiss_recommendations` | Dismisses recommendations | Can be restored in the Google Ads UI |

## Setup

You need your own Google Ads API access. Nothing here works without it.

1. **Get API access:** a Google Ads manager (MCC) account with an approved developer token, and an OAuth client ID and secret (Desktop app type) from a Google Cloud project with the Google Ads API turned on.
2. **Install** (Python 3.10 or newer; I run 3.13):

   ```bash
   python3 -m venv .venv
   ```

   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

3. **Add credentials:** copy `google-ads.yaml.example` to `~/google-ads.yaml` and fill in the developer token, client ID and secret, and your manager account ID. To keep it elsewhere, set `GOOGLE_ADS_YAML` to its path.
4. **Get a refresh token:** run the script below. It opens a browser for Google sign-in, then writes the refresh token into `~/google-ads.yaml` (after making a backup). It asks for the Google Ads scope and the Data Manager scope; the server itself only uses the Google Ads one.

   ```bash
   .venv/bin/python mint_refresh_token.py
   ```

5. **Connect it to Claude.** For Claude Code:

   ```bash
   claude mcp add google-ads -- /full/path/to/.venv/bin/python /full/path/to/server.py
   ```

   Each tool takes a `customer_id` (the 10-digit account ID, dashes optional). To set a default instead, add `GOOGLE_ADS_CUSTOMER_ID` to the server's environment.

## Files

| File | What it does |
|---|---|
| `server.py` | Defines the 55 tools and routes each call |
| `auth.py` | Loads credentials and picks the account ID |
| `campaigns.py`, `ad_groups.py`, `ads.py`, `keywords.py` | Search campaign building and edits |
| `bulk.py` | One-call campaign builder from a spec |
| `pmax.py` | Performance Max campaigns, asset groups and signals |
| `assets.py` | Sitelinks, callouts, snippets, image and video assets |
| `targeting.py` | Locations, schedule, device and demographic bids |
| `audiences.py` | Remarketing lists and audience targeting |
| `reporting.py`, `conversions.py` | Performance, search terms, auction insights, change history, conversions |
| `keyword_planner.py` | Keyword ideas and metrics |
| `recommendations.py` | List, apply and dismiss recommendations |
| `utils.py` | Shared copy-length and value checks |
| `mint_refresh_token.py` | One-time OAuth sign-in to get a refresh token |

## Known limits

- **No tests and no dry-run.** Every write goes to the live account. Try new flows on a test account first.
- **Runs on Google Ads API v23** through the `google-ads` Python library 29.2 (checked 2026-12-08). Google retires API versions on a schedule, so this will need updates over time.
- **Some reports cap their rows** (for example, change history returns at most 200 entries). Date ranges are Google's presets (such as LAST_30_DAYS) or a start and end date.
- **Image upload fetches any public URL** you give it, with a 15-second timeout and no check of the file before upload.
- **Errors are passed back as text** from the Google Ads API; there is no retry logic. Keyword Planner often answers "too many requests" when called several times in a row; waiting about 30 seconds and asking again works.
- **No "How I use it" walk-through yet.** I'll add a dated example (audit, plan, change made) once I've written one up from my own account.
