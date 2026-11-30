# ochinana-ads-mcp

[![test](https://github.com/nanako-dev/ochinana-ads-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/nanako-dev/ochinana-ads-mcp/actions/workflows/test.yml)

日本語版: [README.ja.md](README.ja.md)

An MCP server that helps you run ad accounts. Besides Google Ads, it can read Meta, ChatGPT, LINE Yahoo, Microsoft, TikTok and X ads, plus GA4 and Search Console. Platforms other than Google, Meta and ChatGPT have not been checked with a real account yet. An MCP server is a set of tools that an AI such as Claude can call.

**Language.** Tool replies, tool descriptions and terminal messages are in Japanese by default. Set the environment variable `ADS_LANG=en` to switch them to English. The knowledge base (`kb/`) is written in Japanese. An English translation is in progress and is not yet included in this repository; until it is, the knowledge-base tools return Japanese text marked as untranslated (`kb_language`). If you have the translated files, point `ADS_KB_DIR_EN` at them (only files listed as complete in its `_manifest.json` are used).

Each user **connects the ad accounts they run, with their own credentials**. You run it on your own computer.

| What the tools and the AI do | What you do |
|---|---|
| Read results, run checks, add up the numbers, prepare report material, suggest fixes, write draft change proposals | Review the proposals and decide. To make a change, do it in the ads UI, or run the draft yourself with `ochinana-ads-change` in your own terminal |

- **The tools the AI calls (the MCP server) only read your ad accounts.** The most the AI can do is write a draft change proposal to a local file.
  - Only a separate package, `ochinana_ads_change`, holds the calls that change an account. The MCP server does not load it (checked by tests).
  - Only the `ochinana-ads-change` command, which you run in your own terminal, uses it. It is off by default (it runs only with `ADS_ENABLE_CHANGES=1`). You must type a confirmation word, and it runs only within the limits. It can only add negative keywords, pause items, and change daily budgets. It cannot change bids or bid strategies, publish, or re-enable.
- **It reads only the accounts on an allowlist you set.** Add only accounts you are responsible for running, and whose owner has agreed to their use with AI tools. Any ID not on the list is refused before the API is called.
- **Keys (credential values) stay in files on your computer.** You give the tools only the file location. Neither the tools nor the AI read or show what is inside the keys.
- **The tools do the math.** The AI does not calculate in its head. The tools return the numbers behind each result together with their source.

This is not an official Google tool. An operations site where you can read the knowledge base as diagrams and tables: https://nanako-dev.github.io/ads-analytics-map/

## What it can do

### By ad platform

| Platform | Reading results | Reports | Knowledge base |
|---|---|---|---|
| Google Ads | **Read through the API** (read only) | Built from API numbers | Yes (the most detailed; includes the operating playbook, logic trees, tips and a glossary) |
| Meta ads | Read with your own token (the tools only read: `meta_list_accounts`, `meta_get_performance`, `meta_get_daily`). You do not have to set it up if you don't need it | Built from CSV exported from the ads UI | Yes (`media="meta"`, includes logic trees) |
| LINE Yahoo ads (Japan-specific) | Read with your own app and token (the tools only read: `lineyahoo_*`. Not verified with a real account) | Built from CSV exported from the ads UI | Yes (`media="lineyahoo"`) |
| Microsoft Advertising | Read with your own developer token and OAuth (the tools only read: `microsoft_*`. Not verified with a real account) | Built from CSV exported from the ads UI | No |
| TikTok ads | Read with a company developer app and a long-term token (the tools only read: `tiktok_*`. Not verified with a real account) | Built from CSV exported from the ads UI | No |
| X ads | Read with an Ads API application and an OAuth 2.0 (ads.read; recommended) or OAuth 1.0a (until 2027-01-31) key (the tools only read: `x_*`. Cost and real-account behavior not verified) | Built from CSV exported from the ads UI | No |
| ChatGPT ads | Read with your own API key (the tools only read: `chatgpt_*`) | Built from CSV exported from the ads UI | Yes (`media="chatgpt"`) |

- CSV column names follow each platform's official column descriptions. Not all of them have been tried with real export files yet.
- **Google Ads amounts are built for JPY (yen) accounts only.** The tools that read results refuse accounts in any other currency. The Meta ads tools return amounts in the account's own currency and add a note if it is not JPY.

### Tools (87)

| Group | Tools |
|---|---|
| Connect and check | `check_connection` (checks the credentials file → the API → each allowlisted account, in that order, and returns where it failed and how to fix it), `list_accounts` |
| Read (Google Ads) | `get_performance`, `get_search_terms`, `get_keywords`, `get_ads_and_assets`, `get_generated_text`, `get_change_history` |
| Read (Meta ads, only if you use it) | `meta_list_accounts` (allowlisted ad accounts), `meta_get_performance` (period totals by campaign / ad set / ad), `meta_get_daily` (daily; all rows go to CSV), `report_numbers_meta`, `meta_get_anomalies`, `meta_measure_effect`, `meta_run_checks` |
| Read (ChatGPT ads, only if you use it) | `chatgpt_list_accounts`, `chatgpt_get_performance`, `chatgpt_get_daily` |
| Read (LINE Yahoo and Microsoft ads, only if you use them; not verified with real accounts) | `lineyahoo_list_accounts`, `lineyahoo_get_performance`, `lineyahoo_get_daily`, `microsoft_list_accounts`, `microsoft_get_performance`, `microsoft_get_daily` |
| Read (TikTok ads, only if you use it; not verified with a real account) | `tiktok_list_accounts`, `tiktok_get_performance`, `tiktok_get_daily` |
| Read (X ads, only if you use it; not verified with a real account) | `x_list_accounts`, `x_get_performance`, `x_get_daily` |
| Read (GA4 and Search Console, only if you use them) | `ga4_list_properties`, `ga4_landing_pages` (results by landing page × source), `gsc_list_sites`, `gsc_search_analytics` (search traffic) |
| Check | `run_checks` (bidding and conversion settings, ad strength, assets (extensions), keyword–ad text mismatch, duplicates, search terms, locations, LP speed, impressions lost to ad rank and budget), `audit_landing_page` |
| Watch for changes | `measure_effect` (puts the before/after difference of a change next to the range of chance; does not judge cause), `get_anomalies` (departures from the usual level) |
| Forecast | `forecast_volume` (Keyword Planner; only at Basic access level or higher), `forecast_vs_actual` |
| Reports | `report_numbers` (a bundle of numbers), `report_numbers_csv` (builds the same bundle from a platform CSV; does not call any API), `report_number_check` (checks the numbers in your text against the bundle), `report_weekly_self` (weekly material and outline), `report_to_html`, `report_sheet_plan` and `report_sheet_check` (what to write to a spreadsheet, and checking it; they do not write to the sheet), `report_monthly` (monthly), `report_external` (to send outside) and `report_external_check` (check before sending) |
| Calculate (nothing is sent outside) | `ad_text_check`, `url_builder`, `unit_economics`, `cpa_roas_simulate`, `media_plan_simulate`, `fit_response_curve`, `budget_pace`, `image_spec_check`, `significance`, `data_needed`, `compare_variants`, `list_compare`, `feed_check`, `video_spec_check`, `video_storyboard_check` |
| Decision log | `log_decision`, `list_decisions` (write only to a local file) |
| Decide and morning routine | `next_actions` (up to 3 things to do now, and things not to do now), `next_actions_all` (the same across all connected platforms), `morning_routine` (runs anomalies → checks → what to do now across all accounts, and records the result) |
| Change (drafts only) | `propose_change` (writes a draft change proposal; does not call the API), `list_change_drafts`. You run drafts yourself with `ochinana-ads-change` in your own terminal |
| Operating principles | `get_principles` (reads `principles.md`) |
| Knowledge base | `kb_overview`, `kb_search`, `kb_read`, `kb_rules`, `kb_check_claim`, `kb_quiz`, `kb_logic_tree`, `kb_kata`, `kb_tips`, `kb_glossary` (pick the platform with `media`; if that platform has no notes of a given kind yet, the tool says so), `kb_video_guide` (Google Ads video) |
| Insight cards | `get_new_intel`, `search_cards`, `match_card_to_account` (cards are not included; point to them with `ADS_INTEL_DIR`) |

## What you need

- **A computer**: Mac, Windows or Linux, with [Python](https://www.python.org/) 3.12 or later, [uv](https://docs.astral.sh/uv/) and git.
- **A Google Ads account**: a Google login that you use to run the account and that has read access. If you manage an account for someone else, first check that the owner allows it to be used with AI tools.
- **A Google Cloud project**: create one yourself.
  - Link a billing account to the project. If the project is still on the Cloud free trial, the access level application is refused.
  - Using the Google Ads API itself is free.
- **A passkey**: register a passkey on the Google login that grants permission (a Google Ads API rule).
- **An AI app**: Claude Code, the Claude desktop app, or any app that supports MCP (stdio).

## Setup (in order)

### 1. Get the tools on your computer

```bash
git clone https://github.com/nanako-dev/ochinana-ads-mcp.git
cd ochinana-ads-mcp
uv sync
uv run pytest -q
```

If the tests pass, the tools work. The tests do not call the real API.

### 2. Turn on the Google Ads API in Google Cloud

1. Create a project in the [Google Cloud console](https://console.cloud.google.com/).
2. On the [Google Ads API page](https://console.cloud.google.com/apis/library/googleads.googleapis.com), click "Enable".

At this point the access level is **Test**. You can read test accounts only.

### 3. Raise the access level to Explorer

1. Open the [Google Ads API overview](https://console.cloud.google.com/google/ads-apis/overview) in Cloud.
2. Apply for Explorer from "Upgrade access level". In most cases it is reviewed automatically and approved in a few minutes.

| Access level | Accounts you can read | Daily limit (production accounts) | Keyword Planner (`forecast_volume`) |
|---|---|---|---|
| Test | Test accounts only | — | Not available |
| Explorer | Production too | 2,880 operations | **Not available** |
| Basic | Production too | 15,000 operations | Available (apply after brand verification) |

- The access level belongs to the Cloud project that owns the OAuth client.
- Developer tokens were retired on 2026-09-09. You do not need to get one or put one in your settings.

### 4. Create the OAuth consent screen and client

In Cloud, open "Google Auth Platform" and set these four things.

1. **Branding**: enter the app name and a support email.
2. **Audience**: choose "External" and **publish it to "In production"**.
   - If it stays in "Testing", authorization **expires after 7 days**.
3. **Data access**: add the scope `https://www.googleapis.com/auth/adwords`.
4. **Clients**: click "Create", create the type "**Desktop app**", and download the JSON.

Do not put the downloaded JSON in this folder. Keep it in a safe place on your computer.

### 5. Create the credentials file (run it in your own terminal)

```bash
uv run ochinana-ads-connect token --client-secret ~/Downloads/client_secret_XXXX.json --out ~/.config/ochinana-ads/google-ads.yaml
```

Your browser opens the Google sign-in and consent screens. Grant permission.

- The values it receives are written only to the credentials file. They are not shown on screen.
- The file is created so that only you can read it (permission 600).
- It cannot be created inside this tool's folder.
- To read through a manager account (MCC), add `--login-customer-id 1234567890` (the manager's 10-digit ID).
- **Run this in your own terminal. Do not let the AI run it.**

<details>
<summary>Other ways to get credentials (gcloud, service account)</summary>

**With gcloud** (one of the methods Google recommends; needs the [gcloud CLI](https://cloud.google.com/sdk/docs/install)):

```bash
gcloud auth application-default login --scopes=https://www.googleapis.com/auth/adwords,https://www.googleapis.com/auth/cloud-platform --client-id-file=~/Downloads/client_secret_XXXX.json
```

Put these two lines in the credentials file.

```yaml
use_application_default_credentials: true
use_proto_plus: true
```

**With a service account** (the method Google recommends):

1. In Cloud, create a service account and a JSON key.
2. In the Google Ads UI, add that service account's email as a user (Admin → Access and security; any access level other than "Email only").
3. Put these two lines in the credentials file.

```yaml
json_key_file_path: "/安全な場所/service-account.json"
use_proto_plus: true
```

(`/安全な場所/` means "a safe place". Replace it with the path to your key.)

An example is in `google-ads.yaml.example`.

</details>

### 6. Choose the accounts to read (run it in your own terminal)

```bash
GOOGLE_ADS_CONFIGURATION_FILE_PATH=~/.config/ochinana-ads/google-ads.yaml uv run ochinana-ads-connect check
```

This lists every account this login can read, including those under a manager account. Enter the numbers of the accounts the AI may read, and it prints one allowlist line.

```text
ADS_ALLOWED_CUSTOMER_IDS=1234567890
```

The list may include accounts you have not decided to let the AI read. That is why it is shown only in your terminal and is not passed to the AI. Do not paste the list into the AI.

Choose only accounts you are responsible for running, and whose owner has agreed to their use with AI tools ([operating principle 5](#operating-principles)). Putting an account on the allowlist is the user's responsibility.

### 7. Register the server in your AI app

Replace `/path/to/…` and the IDs with your own.

**Claude Code**

```bash
claude mcp add ochinana-ads -e GOOGLE_ADS_CONFIGURATION_FILE_PATH=/path/to/home/.config/ochinana-ads/google-ads.yaml -e ADS_ALLOWED_CUSTOMER_IDS=1234567890 -- /path/to/ochinana-ads-mcp/.venv/bin/ochinana-ads
```

**Claude desktop app**

Add it to `mcpServers` in the settings file `claude_desktop_config.json`.

- Location: `~/Library/Application Support/Claude/` on Mac, `%APPDATA%\Claude\` on Windows.
- After adding it, quit the app and open it again.

```json
{
  "mcpServers": {
    "ochinana-ads": {
      "command": "/path/to/ochinana-ads-mcp/.venv/bin/ochinana-ads",
      "env": {
        "GOOGLE_ADS_CONFIGURATION_FILE_PATH": "/path/to/home/.config/ochinana-ads/google-ads.yaml",
        "ADS_ALLOWED_CUSTOMER_IDS": "1234567890"
      }
    }
  }
}
```

- On Windows, set `command` to `C:\\path\\to\\ochinana-ads-mcp\\.venv\\Scripts\\ochinana-ads.exe`.
- Write full paths, starting from the drive letter or `/`. Do not shorten them.
- To get English replies, add `"ADS_LANG": "en"` to `env`.

**Other MCP apps**

Register it as a stdio server with these two settings.

- Command: `/path/to/ochinana-ads-mcp/.venv/bin/ochinana-ads` (`python -m ochinana_ads.server` does the same)
- Environment variables: `GOOGLE_ADS_CONFIGURATION_FILE_PATH` and `ADS_ALLOWED_CUSTOMER_IDS`

### 8. Check the connection

Ask the AI: "**Check with check_connection.**" It checks these three stages in order and returns the stage that failed and how to fix it.

1. The credentials file (it does not open the file; it only checks that it exists, its permission and its location)
2. The Google Ads API
3. Each allowlisted account

For the other platforms (Meta ads, ChatGPT ads, LINE Yahoo ads, Microsoft Advertising, TikTok ads, X ads, GA4, Search Console), it returns the same kind of stages (key file → allowlist → each account) under the platform's name.

- For a platform you have not set up, it only says "not connected yet" and what you need. If you don't use that platform, you can leave it.
- Each stage shows a "verification level": whether the platform was checked with a real account (Meta, ChatGPT), or built only from the official specs and tests with mock responses (LINE Yahoo, Microsoft, TikTok, X, GA4, Search Console).
- Choose the accounts to read for each platform in your own terminal (for example `uv run ochinana-ads-connect check --media meta`; `--media` takes `meta`, `chatgpt`, `lineyahoo`, `microsoft`, `tiktok`, `x`, `ga4` or `gsc`). The list may include accounts from your employer or others, so do not paste it into the AI.
- How to set up each platform is in [Reading Meta ads](#reading-meta-ads-optional) and the sections after it.

When it says "connected", you are done. Next, ask "Show me the accounts I can read with list_accounts" to see each account's name, currency and time zone.

## Reading Meta ads (optional)

You read your own Meta ad accounts with a token you create yourself. It only reads. There are no calls that change ads (the tools send only GET). If you don't use Meta, you can skip this section.

There are three layers of protection.

1. The tools send only GET and have no calls that change ads (checked by tests).
2. Assign the ad account to the system user with "View performance" only (view reports and ads). Do not give "Manage campaigns" or "Manage ad account". Then even if the token has write permissions, it cannot change ads.
3. If your app lets you limit the token to `ads_read` only, do so (some apps do not allow this).

If the token has write permissions, `check_connection` adds a note but does not stop.

1. Register as a Meta developer (developers.facebook.com) and create an app. Use case: "Measure ad performance data with Marketing API".
2. In Business settings, create a system user and assign it the app and the ad accounts to read. Turn on only "View performance" for the ad accounts.
3. Create a token with the system user. "60 days" is the recommended expiry (create a new one before it expires). For permissions, some apps have `ads_management` and `ads_read` attached from the start and you cannot remove them (seen on screen on 2026-11-25 for an app with the Marketing API use case). If your app lets you keep only `ads_read`, do so.
4. Put the token on a single line in a file **outside** this folder (for example `~/.config/ochinana-ads/meta-ads-token`) and run `chmod 600` on it. Do not paste it into chat.
5. Add `META_ADS_TOKEN_FILE=<path to that file>` to your AI app's settings (environment variables).
6. In your own terminal, choose the ad accounts to read (do not paste the list into the AI).

```bash
uv run ochinana-ads-connect check --media meta
```

7. Add the printed line (`ADS_ALLOWED_META_ACCOUNT_IDS=…`) to your settings, restart the AI app, and ask "Check with check_connection".

- The tools read the key from the file only right before each call, and send it in the `Authorization: Bearer` header. It never appears in URLs, replies, CSV files or error messages.
- Columns returned: impressions, reach, clicks (all), link clicks, CTR (link), CPC (link), CPM, amount spent, results, cost per result.
- Replies include these notes:
  - How "results" are counted depends on the objective and settings (results of different kinds are not added together).
  - The attribution window follows the ad set's attribution setting. The reporting date basis is mixed.
  - Numbers from the last 28 days can still change.
- When the rate-limit header goes over 80%, the tools wait a little before continuing.
- Sending the key in the `Authorization: Bearer` header was confirmed to work with a real ad account (2026-11-26). The structure of "results" in an account that is delivering ads has not been checked yet.

- Meta numbers can also go through the same tools as Google: `report_numbers_meta` (the report number bundle; check it with `report_number_check`), `meta_get_anomalies` (departures from the usual level; results use mixed reporting dates, so it looks at data up to 2 days ago), `meta_measure_effect` (before/after a change; does not judge cause), `meta_run_checks` (5 small checks for Meta; it states where each threshold comes from, and labels any that are not official numbers as rough guides).
- "Conversions" in the bundle are Meta's "results". If there are two or more kinds of result, it does not build the bundle and asks you to pick one with `result_kind`. Conversion value is not included, so ROAS is not shown.

## Reading ChatGPT ads (optional)

| Tool | What it returns | Arguments |
|---|---|---|
| `chatgpt_list_accounts` | ID, name, currency, time zone, status and review status of the ad accounts on the ChatGPT ads allowlist (environment variable `ADS_ALLOWED_CHATGPT_ACCOUNT_IDS`, `adacct_…`) | none |
| `chatgpt_get_performance` | Period totals by campaign / ad group / ad: impressions, clicks, CTR, CPC, CPM, spend, conversions, cost per conversion, post-click CVR, revenue (purchases), ROAS (purchases), and notes | `account_id`, `start`, `end`, `level`, `top_n`, `click_window_days`, `view_through_days`, `time_basis` |
| `chatgpt_get_daily` | The same, by day (`time_granularity=daily`). Returns daily totals; all rows go to a CSV in `out/` | `account_id`, `start`, `end`, `level`, `click_window_days`, `view_through_days`, `time_basis` |

- It calls only GET, and only three paths: `GET /v1/ad_account`, `GET /v1/ad_accounts` and `GET /v1/ad_account/insights` (`ochinana_ads/connectors/chatgpt.py`). The official docs mention a "read-only key", but do not say how to create one (unclear, checked 2026-11-30). So read-only access is enforced by the tool's code (GET only, fixed paths only).
- The key is an Advertiser API key that you create yourself in Ads Manager under "Settings > General > API keys". Put it on a single line in a file outside this folder (for example `~/.config/ochinana-ads/chatgpt-ads.key`), run `chmod 600`, and put its location in `ADS_CHATGPT_KEY_FILE`. The tool reads it right before each call and sends it with `Authorization: Bearer`. This is not the same as a Conversions API key.
- One key works for one ad account. Before reading, the tool checks that the key's ad account matches the given ID. If it doesn't, the tool does not read.
- You choose the allowlisted ad accounts yourself by running `uv run ochinana-ads-connect check --media chatgpt` in your terminal. `check_connection` also has a ChatGPT ads stage.
- By default, conversions use a 30-day click window plus a 1-day view window (the official default). To compare with Google's "conversions", fetch with `view_through_days=0`.
- The columns and notes are based on `kb/ChatGPT広告の基礎/65_APIとレポートの取り出し.md` and the official docs (learn.chatgpt.com/ads/api-overview, learn.chatgpt.com/ads/reporting, developers.openai.com/ads/openapi.json version 2.3.0). Verified on a real ad account that the account details and the period totals and daily results (campaign level) can be read (2026-12-01). The ad group and ad levels, and the shape of results on an account that has conversions, have not been checked yet.
- Because the tools read the sales columns, the start date must be 2026-04-15 or later (the API rejects earlier dates with a 400; checked on 2026-12-01).

## Reading LINE Yahoo ads (optional, Japan-specific; not verified with a real account)

LINE Yahoo ads is an ad platform that operates in Japan. The screen labels below are quoted in Japanese, with an English gloss.

| Tool | What it returns | Arguments |
|---|---|---|
| `lineyahoo_list_accounts` | ID, platform (search / display), name and status of the ad accounts on the allowlist (`ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS`) | none |
| `lineyahoo_get_performance` | Period totals by campaign / ad group / ad: impressions, clicks, CTR, CPC, spend, conversions, CVR, CPA, all conversions, value (for display, including via clicks), and notes | `account_id`, `start`, `end`, `level`, `top_n` |
| `lineyahoo_get_daily` | The same, by day (`DAY`). Returns daily totals; all rows go to a CSV in `out/` | `account_id`, `start`, `end`, `level` |

- In the LINE Yahoo Ads API, both listing and reporting are **specified as POST**. So `ochinana_ads/connectors/lineyahoo.py` sends POST only to six fixed operations (`BaseAccountService/get`, `AccountService/get`, `ReportDefinitionService/add`, `get`, `download`, `remove`) and to the token URL. It refuses any other URL or method without sending it.
- For reports, it **creates a report definition (job) in the account, reads it, and then deletes the job when done (even if it failed)** (`add` and `remove`). It deletes only jobs this tool created and does not change ad settings. If a job could not be deleted, it shows this under "Caution". Delete it by hand from the report list in the ads UI.
- The key is read from the JSON file that `ADS_LINEYAHOO_TOKEN_FILE` points to, right before each call. The 1-hour access token is created each time and kept in memory only.
- Search and display use different IDs, so write `search:1234567` or `display:7654321`.
- The columns and notes are based on `kb/LINEヤフー広告の基礎/65_APIとレポートの取り出し.md`.

You create the keys and the app and do the application yourself. The AI does not create, paste or read them.

1. Check that your LINE Yahoo ads sign-up is complete.
2. Using a Business ID that has admin rights on the root MCC, select the root MCC as the base account in the ads management tool. Then go to 「ツール」 (Tools) at the top right → 「LINEヤフー広告 API お申し込み」 (LINE Yahoo Ads API application) → fill in the form as guided → read and accept the terms of use (free; one per company). Wait for the 「登録完了のお知らせ」 (registration complete) email.
3. In the API management tool (https://connect-business.yahoo.co.jp/cooperation/ ), go to 「登録アプリケーション」 (Registered applications) → 「登録」 (Register). Enter a name, description and redirect URI (`oob` if you only use it locally) to get a client ID and secret. The app may be deleted if it is not used for 6 months.
4. **To keep it read-only, prepare a Business ID that has only "view" (参照権限) access to the ad accounts.** (There is only one scope, `yahooads`, and no read-only scope. Limiting by account permission is the second layer of protection.)
5. With that Business ID, open `https://biz-oauth.yahoo.co.jp/oauth/v1/authorize?response_type=code&client_id=…&redirect_uri=oob&scope=yahooads&state=…` in a browser and authorize. Take the authorization code (it expires in 10 minutes) and, in your own terminal, **POST** it to `https://biz-oauth.yahoo.co.jp/oauth/v1/token` (body: grant_type=authorization_code, client_id, client_secret, redirect_uri, code) to get a refresh token. The refresh token does not expire.
6. Put a JSON file in this shape outside this tool's folder and run `chmod 600` on it.

   ```json
   {"client_id": "…", "client_secret": "…", "refresh_token": "…"}
   ```

7. Add `ADS_LINEYAHOO_TOKEN_FILE=<path to that file>` to your AI app's settings (environment variables).
8. In your terminal, run `uv run ochinana-ads-connect check --media lineyahoo` and choose the ad accounts to read. Add the printed line (`ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS=search:…,display:…`) to your settings.
9. For accounts that show 「ベースアカウント …」 (base account …) in the list, also add that number to `ADS_LINEYAHOO_SEARCH_BASE_ACCOUNT_ID` (search) or `ADS_LINEYAHOO_DISPLAY_BASE_ACCOUNT_ID` (display). It goes into `x-z-base-account-id`. If it is not set, the ad account ID is used as is.
10. Restart the AI app and ask "Check with check_connection".
11. To stop access, remove the app from the approved apps in the API management tool, or send the token to `https://biz-oauth.yahoo.co.jp/oauth/v1/revoke`.

- The API version is v20 by default. To move to v21 (planned for December 9), set `ADS_LINEYAHOO_API_VERSION=v21` (check which fields change first).

## Reading Microsoft Advertising (optional; not verified with a real account)

| Tool | What it returns | Arguments |
|---|---|---|
| `microsoft_list_accounts` | ID, name, account number and status of the accounts on the allowlist (`ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS`) | none |
| `microsoft_get_performance` | Period totals by campaign / ad group / ad: impressions, clicks, CTR, CPC, spend, conversions, CVR, CPA, all conversions, revenue, and notes | `account_id`, `start`, `end`, `level`, `top_n` |
| `microsoft_get_daily` | The same, by day (`Aggregation=Daily`). Returns daily totals; all rows go to a CSV in `out/` | `account_id`, `start`, `end`, `level` |

- In the Bing Ads API REST interface, read operations are also **specified as POST**. `ochinana_ads/connectors/microsoft.py` sends POST only to `AccountsInfo/Query` (GetAccountsInfo), `GenerateReport/Submit`, `GenerateReport/Poll` and the token URL. The report file is downloaded with GET, without the key, from the URL that Poll returns (valid for 5 minutes only).
- Conversions use `ConversionsQualified` (the old `Conversions` column was retired in 2022; the official docs say it returns combined values that may be inaccurate, so it is not used).

1. As a Microsoft Advertising **Super Admin**, apply for a developer token from the developer settings (https://ads.microsoft.com/cc/Settings/DevSettings ). One universal token is enough.
2. Register an app under "App registrations" in Microsoft Entra (Azure). Supported account types: "Accounts in any organizational directory and personal Microsoft accounts". If you only use it locally, make it native (public client) with the redirect URI `https://login.microsoftonline.com/common/oauth2/nativeclient`.
3. **To keep it read-only, give the user who grants consent the "Viewer" role in Microsoft Advertising.** (In the official table, Viewer is "read only; can use the read operations of all services". There is only one scope, `msads.manage`, and no read-only scope.)
4. As that user, open `https://login.microsoftonline.com/common/oauth2/v2.0/authorize?client_id=…&scope=openid%20profile%20https://ads.microsoft.com/msads.manage%20offline_access&response_type=code&redirect_uri=…&state=…&prompt=login` in a browser and consent. In your own terminal, POST the returned code to `https://login.microsoftonline.com/common/oauth2/v2.0/token` to get a refresh token.
5. Note down `cid=…` (customer ID) and `aid=…` (account ID) from the URL of the "Campaigns" page in the ads UI. Do not use the alphanumeric "account number".
6. Put a JSON file in this shape outside this tool's folder and run `chmod 600` on it (add `client_secret` only if you registered it as a web app).

   ```json
   {"client_id": "…", "refresh_token": "…", "developer_token": "…", "customer_id": "…"}
   ```

7. Add `ADS_MICROSOFT_TOKEN_FILE=<path to that file>` to your AI app's settings.
8. In your terminal, run `uv run ochinana-ads-connect check --media microsoft` and choose the accounts to read. Add the printed line (`ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS=…`) to your settings.
9. Restart the AI app and ask "Check with check_connection".

- When Microsoft issues a token, it may return a new refresh token. The official docs say to discard the old one and replace it. Only in that case, the tool rewrites `refresh_token` in the same file (other fields stay as they are; permission stays 600). Refresh tokens for public clients expire, for example after 90 days. Changing your password can also invalidate them (if so, start again from step 4).
- The official docs say a native app's refresh token can only be refreshed on the device where it was obtained. Get the token on the same computer that runs the tool.

## Reading TikTok ads (optional; not verified with a real account)

The tools use the Marketing API of TikTok API for Business to read ad account information and performance reports. This tool cannot change campaigns or anything else.

In this section, "(docs: …)" means the statement comes from the official documentation page named after it; "(docs)" means the same page as above.

### Who can use it

- **Only companies** can register as developers. You need an email address on the company's domain and a company website (public, with complete content, and matching the email domain). The official docs say individual accounts and individual developers are not accepted at this time. (docs: register-as-a-developer)
- There are three registration types: Technology Company, Direct Advertiser and Agency. A company that runs its own ads is a Direct Advertiser. (docs)
- When registering as a company, first check that the company domain email and company website meet the conditions.

### Review and timing

| Stage | Time | Source |
|---|---|---|
| Developer registration review | Result within 3 business days | docs: register-as-a-developer |
| Developer app review | 2–3 business days | docs: create-a-developer-app |
| Adding permissions later | 2–3 business days | docs: app-permissions |

- Up to 5 apps per developer. Up to 10 redirect URLs (localhost is allowed). (docs)
- The app description must say what it is used for and whether it is for internal use only. (docs)

### Authentication flow

1. The advertiser (you) opens the app's "advertiser authorization URL" in a browser.
2. Review the list of permissions, accept the terms (Platform Service Agreement), and verify your identity with the code sent to the ad account's email.
3. You are returned to the redirect URL with an `auth_code`. The `auth_code` is valid for **1 hour and one use only**.
4. Call `/oauth2/access_token/` with the `auth_code` and the app's `app_id` and `secret` to get a **long-term access token**. **It does not expire.** It becomes invalid if the advertiser revokes authorization, or through `/oauth2/revoke_token/`.
5. The response contains `access_token`, `advertiser_ids` (the ad accounts you can access) and `scope` (permission numbers).

(All from docs: marketing-api-authorization, marketing-api-authentication, generic-authentication)

- When calling the API, send the token in the `Access-Token` header. (docs: the Request section of each endpoint)
- There is also a short-term access token (refreshed with `/oauth/token/`), but its expiry and when to use it are **not verified** (it is in the table of contents, but we have not read that page).

With this tool, you do steps 1–4 yourself, up to receiving the token. **This tool does not even exchange the auth_code** (because it does not handle the `secret`).

### Read-only permissions

When creating the app, choose only these two permissions (Scope of permission). (docs: permission-scope)

- Ad Account Management > Ad Account Information > **Read Ad Account Information** (`/advertiser/info/`)
- Reporting > **Consolidated Report** (`/report/integrated/get/`)

These two do not grant permission to create or change campaigns, ad groups or ads. However, Consolidated Report also includes creating async reports and subscribing to report delivery (such as `/report/subscription/subscribe/`). These do not change ads, but it is not a purely read-only permission. This tool does not call them. (docs)

Which endpoints you can use is decided **by the permissions the advertiser granted at authorization**, not by the permissions requested in the app. (docs)

### Credentials file format (this tool's rule)

```json
{"access_token": "（長期アクセストークン）", "advertiser_ids": ["（広告アカウント ID）", "…"]}
```

(`（長期アクセストークン）` = your long-term access token; `（広告アカウント ID）` = an ad account ID.)

- Copy `access_token` and `advertiser_ids` as they are from `data` in the `/oauth2/access_token/` response. Including `scope` is fine. **Do not** include the app's `secret`.
- A file with only the token on one line also works. In that case, the terminal list (`connect check --media tiktok`) cannot be used, so write the ad account IDs directly in the allowlist.
- Keep it outside this tool's folder, run `chmod 600`, and put its location in `ADS_TIKTOK_TOKEN_FILE`.
- The allowlist is `ADS_ALLOWED_TIKTOK_ADVERTISER_IDS` (numbers, comma-separated). When you run `ochinana-ads-connect check --media tiktok` in your terminal, it builds the line from the IDs you choose.

The official endpoint for listing advertisers (`GET /oauth2/advertiser/get/`) is specified to send `app_id` and `secret` as URL parameters. That conflicts with the rule of never putting keys in URLs, so this tool does not use it. (docs: get-authorized-ad-accounts)

### Endpoints called (GET only)

| Endpoint | Purpose | Source |
|---|---|---|
| `GET /open_api/v1.3/advertiser/info/` | Ad account name, currency, time zone and status | docs: get-ad-account-details |
| `GET /open_api/v1.3/report/integrated/get/` | Synchronous report (report_type=BASIC) | docs: run-a-synchronous-report |

- Report parameters: `advertiser_id`, `report_type`, `data_level` (`AUCTION_ADVERTISER` / `AUCTION_CAMPAIGN` / `AUCTION_ADGROUP` / `AUCTION_AD`), `dimensions`, `metrics`, `start_date`, `end_date` (both inclusive, in the ad account's time zone), `page`, `page_size` (1–1,000). Arrays are sent as JSON strings. (docs)
- Period: daily (`stat_time_day`) up to **30 days**; totals without a day dimension up to **365 days**. (docs)
- Paging: increase `page` up to `page_info.total_page` in the response. (docs)
- If there are more than **20,000** ads, only the top 20,000 are returned, and the `X-Tt-Ads-Throttle` header tells you so. (docs)
- Deleted campaigns and similar are excluded by the default filter (`STATUS_NOT_DELETE`). (docs)
- Tables downloaded from the ads UI are counted the same way as async reports and may not match synchronous reports. (docs)
- Metric names: `spend`, `impressions`, `clicks` (clicks to the destination), `ctr`, `cpc`, `cpm`, `reach`, `frequency`, `conversion` (count of the chosen optimization event), `cost_per_conversion`. All values are strings; meaningless values are `-`. (docs: basic-reports-supported-metrics)
- The value format of `ctr` and similar (whether 1.23 means 1.23% or 0.0123) is **not verified**. So this tool calculates CTR, CPC, CPM and CPA itself from impressions, clicks, spend and conversions.

### Limits

| Tier | Per second | Per minute | Per day |
|---|---|---|---|
| Basic (default) | 10 | 600 | 864,000 |
| Advanced | 20 | 1,200 | 1,728,000 |
| Premium | 30 | 1,800 | 2,592,000 |
| Ultimate | 50 | 3,000 | 4,320,000 |

- Limits are per app and per endpoint. When exceeded, the `code` in the response body is 40100. For the per-minute limit, wait 5 minutes; the daily limit resets at 00:00 UTC. Hitting a per-ad-account limit gives 40133. (docs: rate-limits, return-codes)
- In one run this tool calls only the ad account details once plus one call per report page, so it normally does not reach the limits.

### Cost

- No API usage fee was found in the official documentation (**not verified**). Third-party articles say it is free, but they are not official. Ad spend is separate.

### Error format

- Even with HTTP 200, a non-zero `code` in the body means failure. The body has `code`, `message` and `request_id`. 0 is success; 20001 is partial success. (docs: return-codes)
- Common codes: 40001 and 40125 (permissions), 40002 (parameters), 40100, 40016 and 40133 (limits), 40102, 40104 and 40105 (token), 40106 and 40119 (token and advertiser do not match), 40300 and 40301 (advertiser does not exist), 5xxxx (TikTok side), 60001 (maintenance). (docs)
- When contacting support, give the `request_id`. This tool adds the `request_id` to its error messages (with the token removed).

### Currency, time zone and delay

- Amounts are in the ad account's currency (ISO 4217). Precision is 1 for JPY and 0.01 for USD. (docs: currency-specific-precision, get-ad-account-details)
- Dates are in the ad account's time zone. The tool shows `display_timezone` from `/advertiser/info/` (for example Asia/Tokyo) at the top of its reply. (docs)
- Spend, impressions, clicks and conversions are usually 30 minutes late (rarely 2 hours or more) and are corrected the next day. A correction runs daily at 12:00 (UTC), so the docs suggest fetching after that. People-based metrics such as reach take 16 hours. (docs: data-latency-for-reports)

### Versions

- The current build uses v1.3. The end date of v1.3 is "to be determined". (docs: timelines)
- Report **v2.0** was released on 2026-10-23 (basic, audience and DSA reports are merged into one Ad Report, up to 20 advertisers per call, week and month dimensions, names made singular). The v2.0 API reference does not have `/advertiser/info/` yet, so the tool was built on v1.3. (docs: changelog/v2.0, api-reference/v2.0)

### Not verified yet

- It has never been called on a real account. The response shapes were checked with mock responses modeled on the official examples.
- The API usage fee, the value format of `ctr` and similar, how many IDs `/advertiser/info/` accepts at once, the full list of ad account `status` values (only `STATUS_ENABLE` was checked), and the rules for short-term tokens.

---

### Decisions for the user (TikTok)

1. **Whether to register as a developer as a company.** Individuals are not allowed. The user checks whether the company email domain and company website meet the conditions.
2. **Whether it is OK not to use the advertiser list endpoint (`/oauth2/advertiser/get/`).** It is specified to put the `secret` in the URL, so it is not used. Instead, you put `advertiser_ids` in the credentials file together with the token.
3. **How to choose permissions.** Consolidated Report also includes subscribing to report delivery and similar, so it is not purely read-only. This tool does not call those, but the token itself can.
4. **Whether to stay on v1.3.** Report v2.0 was released on 2026-10-23. The end date of v1.3 is not set. If moving to v2.0, first check how `/advertiser/info/` is handled.

## Reading X ads (optional; not verified with a real account)

In this section, [Docs] means the official documentation, [Screen] means what was seen on screen, and [Not verified] means it has not been confirmed.

**Who can use it, and applying**
- Create an X developer account (console.x.com), create an app, and apply for each app with the "Ads API Access Form". [Docs]
  https://docs.x.com/x-ads-api/getting-started/step-by-step-guide
- Form fields: company, company X account, city, state/prefecture, contact person (name, title, email, phone), Developer App ID, purpose of use. [Screen]
  https://help.x.com/en/forms/xdev/conversion-api-request (where docs.x.com/forms/ads-api-access redirects)
- Whether individuals can apply or a company is required is not stated. The fields assume a "company". [Not verified]
- Whether a paid developer plan is needed: the developer account itself is pay-as-you-go (no monthly fee), with prepaid credits.
  Whether you need to buy credits to use the Ads API is not stated. [Not verified]

**Review**
- Up to 3 business days. [Docs] https://docs.x.com/x-ads-api/introduction
- The tiers are Conversion Only and Standard Access (read & write for Analytics, Campaign Management, Creatives, Custom Audiences and Conversion).
  **There is no read-only tier in the application.** (Applications before July 2023 had an Analytics read-only option.) [Docs]
  This is only about the application tier. The token itself can be made read-only with the OAuth 2.0 scope ads.read (see "Authentication" below).
  The Ads API terms (effective 2025-02-23) say X decides between read and read/write. [Docs]
- After approval, create a token (for OAuth 1.0a, regenerate the Access Token). [Docs]

**Authentication** (two ways; OAuth 2.0 is recommended)
- X is retiring OAuth 1.0a user authentication. **Apps must move to OAuth 2.0 by 2027-01-31; after that, OAuth 1.0a-signed requests stop working.**
  The Ads API (ads-api.x.com) also accepts OAuth 2.0 user tokens, sent as `Authorization: Bearer` instead of a signature. [Docs]
  https://docs.x.com/fundamentals/authentication/oauth-2-0/oauth-1-0a-token-exchange
  (Conflict: the Ads API authentication page https://docs.x.com/x-ads-api/fundamentals/making-authenticated-requests still describes only OAuth 1.0a.)
- Base URL: https://ads-api.x.com, version /12/. [Docs]
- Either way, the tool sends only GET to the Ads API (enforced in code; checked by tests).

*OAuth 2.0 (ads.read; recommended)*
- With only the `ads.read` and `offline.access` scopes (no `ads.write`), **the token itself is read-only**.
  The 1.0a "Ads read" permission maps to ads.read. [Docs] https://docs.x.com/x-ads-api/mcp
- Getting a token (the tool does not sign in; you do):
  (1) sign in with the authorization code flow (PKCE; code_challenge_method is S256 or plain) and choose `ads.read offline.access`.
  (2) If you already have OAuth 1.0a tokens, exchange them with X's official 1.0a-to-2.0 token exchange (exchanged tokens always include offline.access). [Docs]
  https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code
- Access tokens expire after **2 hours**. Without offline.access you get no refresh token and cannot refresh. [Docs]
- Refresh tokens last **about 6 months and are single-use**. Each refresh returns a new refresh token, and the old one stops working. [Docs]
- The tool refreshes the access token 5 minutes before it expires, or when a 401 comes back.
  It sends only `POST https://api.x.com/2/oauth2/token` (values go in the body, never in the URL; Basic for confidential apps, client_id in the body for public apps).
  New values are written only to access_token, refresh_token, expires_at and scope in the key file (other fields stay as they are; permissions stay 600).
- X keeps **one live grant per (app, user)**. Signing in to the same app from another client (for example the official X Ads MCP)
  revokes this tool's tokens. **Use an app dedicated to this tool.** [Docs]
- Whether an `ads.read` token can read all 9 paths the tool calls (accounts, stats and so on) is not listed per endpoint in the docs. [Not verified]

*OAuth 1.0a (until 2027-01-31)*
- Each request carries an OAuth 1.0a (HMAC-SHA1) Authorization header, signed per request. [Docs]
- Four values: API Key (consumer key), API Key Secret (consumer secret), Access Token, Access Token Secret.
  The app's Access Token works for the app owner's account (for single-user use, no 3-legged flow is needed). The tokens do not expire. [Docs]
- OAuth 1.0a has no read-only scope. Ways to get closer to read-only:
  - App permissions (OAuth 1.0a) include Read only. [Docs] But whether the Ads API can be read with it is not stated. [Not verified]
  - Use the token of a user whose ad account role is Campaign analyst (can only view campaigns and statistics). [Docs (role description)]
    Whether the API returns statistics with this role must be checked with a real account. [Not verified]

**Key file** (pointed to by `ADS_X_CREDENTIALS_FILE`; keep it outside this tool's folder, chmod 600; values are fake)

OAuth 2.0 (recommended):

```json
{
  "access_token": "(access token)",
  "refresh_token": "(refresh token)",
  "client_id": "(OAuth 2.0 Client ID)",
  "client_secret": "(confidential apps only; leave out for public apps)",
  "expires_at": 1798000000,
  "scope": "ads.read offline.access"
}
```
- `access_token` is required. With `refresh_token` and `client_id`, the tool refreshes the token when it expires.
- `expires_at` is the expiry time (UNIX seconds). You can leave it out (then the tool refreshes when a 401 comes back).
- `scope` is the scope you got. If written, `check_connection` shows it.

OAuth 1.0a (until 2027-01-31):

```json
{
  "consumer_key": "(API Key)",
  "consumer_secret": "(API Key Secret)",
  "access_token": "(Access Token)",
  "access_token_secret": "(Access Token Secret)"
}
```
  (The names `api_key` and `api_key_secret` are also read.)
- If any of consumer key, consumer secret or access token secret is present, the file is read as OAuth 1.0a. Do not mix both in one file.
- Values never appear in replies, error messages, CSV files or URLs. The X section of `check_connection` shows the auth method (OAuth 2.0 or 1.0a) and the scopes.
- Allowlist: `ADS_ALLOWED_X_ACCOUNT_IDS=<ad account ID>,…` (alphanumeric; running `ochinana-ads-connect check --media x` in your terminal builds the line).

**Limits** [Docs] https://docs.x.com/x-ads-api/fundamentals/rate-limiting , https://docs.x.com/x-ads-api/analytics
- Synchronous statistics: 250 requests / 15 minutes. Reads with an ad account ID: 10,000 or 2,000 requests / 15 minutes. GET accounts without an ID: 5 requests / 15 minutes.
- Synchronous statistics allow up to 7 days per request, up to 20 entities, and one placement at a time. This tool splits calls into 7-day and 20-entity chunks,
  and if one tool call would need more than 120 requests, it refuses before calling. The period is up to 31 days (longer periods need async statistics via POST, which is not built).
- On 429, wait until the x-rate-limit-reset time; on 503, wait for retry-after (not doing so can get you blocked).
- Limits cannot be raised. [Docs]

**Cost**
- **Not verified.** The X API pricing pages (https://docs.x.com/x-api/getting-started/pricing [Docs] and
  https://developer.x.com/#pricing [Screen]) cover only X API v2 pay-as-you-go pricing (for example $0.005 per post read),
  with no Ads API item. The Ads API terms also contain no clause about X charging a usage fee.
  Whether the Ads API is free or uses credits should be confirmed with X when applying.

**Rules for the numbers** [Docs]
- Amounts are in micros (divide by 1,000,000). The currency is the `currency` of the campaign, ad group or funding instrument (the ad account has none). JPY has no decimals.
- Times are returned in UTC. Days are split at midnight in the ad account's time zone, using today's offset. The API's end_time is exclusive.
- Metrics are final after 24 hours. Only spend is an estimate for about 3 days and can change for up to 14 days (it can go down).
- clicks includes clicks such as likes. To compare with Google, use link clicks (url_clicks).
- Conversions use the official formula (the sum of custom, site_visits, sign_ups, downloads and purchases). The official CVR formula is per impression.
- To match the ads UI, add three placements (ALL_ON_TWITTER, SPOTLIGHT, TREND) (placements='all').

**To check with a real account**
- The shape of conversion metrics (the conversion_* JSON). For now, the metric array is read as counts, and if it cannot be read, it is not set to 0 but noted. Revenue (sale_amount) is not returned.
- The rate-limit category of active_entities. Whether GET works with Read only app permissions and the Campaign analyst role. The cost of the Ads API.
- Whether an OAuth 2.0 `ads.read` token can read the 9 paths. Whether the token refresh (POST) works for real.

**Terms to watch** (Ads API terms, section 8.4 and Exhibit A-1 and A-2 [Docs]. This tool is only for the user's own internal use and has no screens shown to other companies.)
https://docs.x.com/developer-terms/ads-api-agreement
- **How long to keep received data (section 8.4)**: data received from X (X Materials in the agreement, including metrics and other data)
  must be deleted once there is no legitimate business need, and in any case by the earlier of 90 days after first receiving it or 30 days after the agreement ends.
  Delete it immediately when X asks in writing (email is enough). No exception for aggregated data or your own campaign data is stated. [Docs]
  - The X CSV files this tool writes to out/ (`x_performance_*.csv`, `x_daily_*.csv`): **do not keep them more than 90 days after retrieval.**
  - Reports, spreadsheets and notes that copy those numbers may also count (our reading). Do not pile X rows into long-lived daily sheets.
  - Whether this section also applies when a company reads only its own ads is not stated in the agreement. [Not verified] Treat it as applying.
- When a service for other companies shows X numbers, there is a display rule that X's objective-specific metrics (CPE, CPF and so on) must be shown alongside.
  Check this when showing X next to other platforms in a report.

## Reading GA4 and Search Console (optional)

| Tool | What it returns | Arguments |
|---|---|---|
| `ga4_list_properties` | ID, name, time zone and currency of the properties on the GA4 allowlist (`ADS_ALLOWED_GA4_PROPERTY_IDS`) | none |
| `ga4_landing_pages` | By landing page × source/medium: sessions, engaged sessions, engagement rate, bounce rate, key events, key events per session, revenue, users, new users, average session duration. All rows go to a CSV in `out/` | `property_id`, `start`, `end`, `top_n`, `by_source`, `with_query`, `page_contains`, `source_contains` |
| `gsc_list_sites` | Sites and permissions on the Search Console allowlist (`ADS_ALLOWED_GSC_SITES`) | none |
| `gsc_search_analytics` | Clicks, impressions, CTR and position by query, page, date and so on. Overall totals (including anonymized queries) and row totals. All rows go to a CSV in `out/` | `site`, `start`, `end`, `dimensions`, `top_n`, `search_type`, `data_state`, `page_contains`, `query_contains` |

Protection:
- The key is a JSON file (a service account or authorized_user). Put its location in `ADS_GA4_CREDENTIALS_FILE` and `ADS_GSC_CREDENTIALS_FILE` (the same file is fine). Its contents are read only right before each call and never appear in return values, error messages or CSV files.
- The only scopes requested are `analytics.readonly` and `webmasters.readonly`.
- **About POST**: GA4 runReport and Search Console searchAnalytics.query are POST (read queries) by Google's spec. This tool sends POST only to these two fixed URLs and never sends any other POST, PUT, PATCH or DELETE (checked in `connectors/google_read.py` and tests). Because the scopes are readonly, the API side also cannot write.
- Properties and sites not on the allowlist are refused before the API is called.

Setup (you do this yourself):
1. In a Google Cloud project (the same one as for the Google Ads API is fine), enable the **Google Analytics Data API**, the **Google Analytics Admin API** and the **Google Search Console API**.
2. Create a service account under "IAM & Admin → Service Accounts" (no role needed). Download a key with "Keys → Add key → JSON", put it outside this tool's folder (for example `~/.config/ochinana-ads/google-read.json`) and run `chmod 600`.
   Your organization's policy may block creating keys. (In that case use an authorized_user JSON. How to create one is not verified here.)
3. GA4: under "Admin → Property access management → + → Add users", add the service account's email (`client_email` in the key) as **Viewer**. Do this for each property to read.
4. Search Console: under "Settings → Users and permissions → Add user", add the same email as **Restricted**. (Whether Restricted works is not verified. The official docs only describe adding it as an owner.)
5. Add `ADS_GA4_CREDENTIALS_FILE=<path to the key>` and `ADS_GSC_CREDENTIALS_FILE=<path to the key>` to your AI app's settings (environment variables).
6. In your terminal, run `uv run ochinana-ads-connect check --media ga4` and `--media gsc`, and choose the properties and sites to read. Add the printed lines (`ADS_ALLOWED_GA4_PROPERTY_IDS=…`, `ADS_ALLOWED_GSC_SITES=…`) to your settings and restart the AI app.
7. Ask the AI "Check with check_connection". When the GA4 and Search Console stages show "good", you can read them.

Notes (checked in the official docs; sources are at the top of the code):
- GA4 data can take 24–48 hours to process, and late-arriving data can come up to 7 days later. Limits for a standard property: 200,000 tokens per day and 40,000 tokens per hour (a normal query uses 10 tokens or fewer).
- Search Console data is usually 2–3 days late. Anonymized queries do not appear as rows (they are included in the overall totals). The API returns up to 50,000 rows per day, per site, per search type.
- Not yet tried with a real property or site (tested only with mock responses).

## Deciding, the morning routine, and making changes

### Deciding what to do now (`next_actions`)

From checks (`run_checks`), anomalies (`get_anomalies`) and the decision log (`list_decisions`), it returns **what to do now (up to 3 items)** and **what not to do now (with reasons)**. It only reads.

- Order: anomalies (large, medium) → check findings in the order of the operating playbook stages (measurement → defining conversions → narrowing → assets → structure → bids and budgets → expanding) → within the same stage, most serious first.
- Moved to "not now": campaigns under test (`ADS_FROZEN_CAMPAIGNS`), items within 14 days of the previous decision (the evaluation period), and bids and budgets when an upstream stage has findings (quality comes first).
- Everything it returns is a "tool proposal (not approved)". When you decide, record it with `log_decision`, and from then on the item is in its evaluation period.

### Morning routine (`morning_routine`)

For each allowlisted account, it runs anomalies → checks → what to do now, and saves text (Markdown) and data (JSON) to `out/morning/`. It only reads and does not make changes. It does not call an AI through a pay-per-use API.

To run it every morning, register a request like the one below as a scheduled task in Claude Code (you register it yourself).

> Every morning at 8:00, call morning_routine in ochinana-ads and send me a short summary of "what to do now" for each account. Do not make any changes.

### Making changes (draft → check → approve and run → undo)

The AI can only go **as far as a draft**. Running a change happens only in your own terminal.

1. The AI writes a draft with `propose_change`. The kinds are `negative_keywords` (add negative keywords), `pause_keywords` and `pause_ads` (pause), and `budget` (daily budget; always goes through the approval stage). It does not even draft bids, bid strategies, publishing or re-enabling. Drafts go into `changes/drafts/` (no API call).
2. In your own terminal, review the contents and the check result (it sends a check-only call, `validate_only`; the account does not change). It keeps a review record (a fingerprint of the contents), so if the draft is changed after review, apply stops. Apply also stops if more than 24 hours have passed since review.

```bash
uv run ochinana-ads-change review C-20261130-090000-ab12
```

3. If it looks right, run it. It runs only when all six of these are true:
   - You run it with `ADS_ENABLE_CHANGES=1` (do not put this in the AI app's settings)
   - You run it directly from your own terminal (it refuses if input and output are not a terminal. This is only an accident guard; it cannot stop a program that fakes a terminal)
   - You type the confirmation word shown on screen
   - It is within the limits (`ADS_CHANGE_LIMITS`)
   - The account is on the allowlist
   - It reads the affected campaigns through the API and they are not campaigns under test (if it cannot read them, it stops)

```bash
ADS_ENABLE_CHANGES=1 uv run ochinana-ads-change apply C-20261130-090000-ab12
```

4. It always runs the check before sending. After running, it records when, what, and the data needed to undo in `changes/log.jsonl`. Undo with `undo`.

```bash
ADS_ENABLE_CHANGES=1 uv run ochinana-ads-change undo X-20261130-091500-cd34
```

- Default limits (change them with JSON in `ADS_CHANGE_LIMITS`): 20 items per run, 50 items per day (undos count too). Budget increases are **0 JPY** both per run and per day (so budgets cannot be raised), with a rate cap of 20%. Decreases are capped at 50%, with a floor of 500 JPY. You decide whether to allow increases and by how much.
- For budgets, it re-reads the current amount right before apply, and stops if it differs from the amount at review. Undo goes through the same allowlist, campaigns-under-test check and limits (undoing a budget decrease counts as an increase).
- Pausing stops only items that are currently enabled, and records their original state. Items that were already paused are not touched, including on undo.
- The tests did not change a single real account (they use fake components only). Before using it on a real account, try `review` (check only) first.

## Quick start with uvx

To try the tools without cloning, you can run the server straight from GitHub with [uvx](https://docs.astral.sh/uv/guides/tools/):

```bash
uvx --from git+https://github.com/nanako-dev/ochinana-ads-mcp ochinana-ads
```

The server speaks MCP over stdio, so you normally put this command in your AI app instead of running it by hand:

```bash
claude mcp add ochinana-ads -- uvx --from git+https://github.com/nanako-dev/ochinana-ads-mcp ochinana-ads
```

This is a trial mode. Know its limits:

- **The knowledge base is not included.** `kb/` lives outside the Python package, so `kb_*` tools and `get_principles` return "not found". Calculation tools (`unit_economics`, `ad_text_check`, `url_builder`, `significance` and so on) work.
- **Saved files go to a temporary place.** Without settings, reports and the decision log are written inside uv's cache, which uv may delete. Set `OCHINANA_ADS_OUT_DIR` and `OCHINANA_ADS_LOG_DIR` to your own folders if you save anything.
- **Dependencies are not locked.** uvx resolves the newest versions allowed by `pyproject.toml` and does not read `uv.lock`. Pin the code with `@<commit>` (for example `git+https://github.com/nanako-dev/ochinana-ads-mcp@<commit>`) if you need the same code every time.

To use the knowledge base, clone the repository and follow [Setup](#setup-in-order). The clone brings `kb/` with it, and `uv sync` installs the locked versions.

### CI

Every push and pull request runs the tests on GitHub Actions (`.github/workflows/test.yml`, Ubuntu, Python 3.12 / 3.13 / 3.14). The workflow uses no secrets and calls no real API: it runs the same two commands you can run yourself:

```bash
uv sync --locked
uv run --locked pytest -q
```

`--locked` stops with an error if `uv.lock` does not match `pyproject.toml`. After you change dependencies, run `uv lock` and commit `uv.lock`.

---

## Troubleshooting

| What you see | Why | How to fix |
|---|---|---|
| `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION` | The access level is still Test | Apply for Explorer in [Setup step 3](#3-raise-the-access-level-to-explorer) |
| The Explorer application is refused | The project is on the free trial, or billing is stopped | Upgrade the billing account to paid, or restore billing |
| Authorization fails after about a week with `invalid_grant` or similar | The consent screen is still in "Testing" (expires after 7 days) | Set it to "In production" and run [Setup step 5](#5-create-the-credentials-file-run-it-in-your-own-terminal) again |
| `USER_PERMISSION_DENIED` | This login has no access to the account, or you read through a manager account without `login_customer_id` | Add `login_customer_id` (the manager's 10-digit ID) to the credentials file |
| `AUTHORIZATION_ERROR` on production only, after upgrading after 2026-09-09 | A known Google issue | The official workaround is to apply for Explorer again in a new Cloud project |
| `forecast_volume` does not work | Keyword Planner needs Basic | Apply for Basic after brand verification. Until then, you can pass monthly search volumes you saw in the UI and it will calculate |
| `RESOURCE_EXHAUSTED` | The daily limit (Explorer: 2,880 operations) | It is counted over a rolling 24 hours, so wait |
| `connect check` stops with "run it directly in a terminal" | It was run by the AI or another program | Run it directly in your own terminal |
| A non-JPY account is refused | The tools are built for JPY accounts | — |
| "Knowledge base folder not found" | `kb/` is missing, or `ADS_KB_DIR` points to the wrong place | Check the location |
| Meta `code 190` | The token is invalid or expired | Create a new system user token and update the key file |
| Meta `code 200` or `code 10` | Not enough permission | Check that the token has `ads_read` and that the ad account is assigned to the system user |
| Meta "not on the allowlist" | The ad account is not in `ADS_ALLOWED_META_ACCOUNT_IDS` | Choose again with `connect check --media meta` |

Where possible, the tools' error messages include "how to fix".

## Settings (environment variables)

| Variable | What it holds | If not set |
|---|---|---|
| `ADS_LANG` | Language of tool replies, tool descriptions and terminal messages (`en` for English) | Japanese |
| `ADS_KB_DIR_EN` | Folder of the English knowledge base (only files listed as complete in its `_manifest.json` are used) | Japanese text, marked as untranslated |
| `GOOGLE_ADS_CONFIGURATION_FILE_PATH` | Location of the credentials file | The Google Ads reading tools refuse |
| `ADS_ALLOWED_CUSTOMER_IDS` | IDs of accounts that may be read (comma-separated, 10 digits) | Every account is refused |
| `ADS_FROZEN_CAMPAIGNS` | Campaigns under test that must not be changed (JSON: `{"名前": ["最終日", "理由"]}`, i.e. name: [last day, reason]). In the report's "next steps", change proposals for them are moved to "wait and see" | None frozen |
| `ADS_GA4_CREDENTIALS_FILE`, `ADS_GSC_CREDENTIALS_FILE` | Location of the key (service account or authorized_user JSON) for reading GA4 and Search Console. The same file is fine | That tool returns setup instructions |
| `ADS_ALLOWED_GA4_PROPERTY_IDS`, `ADS_ALLOWED_GSC_SITES` | GA4 properties (numbers) and Search Console sites (`sc-domain:example.com` or `https://example.com/`) that may be read | That tool refuses |
| `ADS_CHATGPT_KEY_FILE`, `ADS_ALLOWED_CHATGPT_ACCOUNT_IDS` | Location of the ChatGPT ads API key file, and ad accounts that may be read (`adacct_…`) | That tool returns setup instructions or refuses |
| `ADS_LINEYAHOO_TOKEN_FILE`, `ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS`, `ADS_LINEYAHOO_API_VERSION` | Location of the LINE Yahoo ads key (JSON), accounts that may be read (`search:<number>`, `display:<number>`), and the API version (Japan-specific) | That tool returns setup instructions or refuses |
| `ADS_MICROSOFT_TOKEN_FILE`, `ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS` | Location of the Microsoft Advertising key (JSON), and accounts that may be read | That tool returns setup instructions or refuses |
| `ADS_TIKTOK_TOKEN_FILE`, `ADS_ALLOWED_TIKTOK_ADVERTISER_IDS` | Location of the TikTok ads key (JSON or one line), and advertiser IDs that may be read | That tool returns setup instructions or refuses |
| `ADS_X_CREDENTIALS_FILE`, `ADS_ALLOWED_X_ACCOUNT_IDS` | Location of the X ads key JSON (for OAuth 2.0, access_token, refresh_token, client_id and so on; for OAuth 1.0a, the four values), and ad account IDs that may be read | That tool returns setup instructions or refuses |
| `ADS_CHANGES_DIR` | Where change drafts and the run log are kept | `changes/` in this folder |
| `ADS_ENABLE_CHANGES` | Only when `1`, `ochinana-ads-change apply` and `undo` run. **Set it only in your terminal. Do not put it in the AI app's settings** | Running is refused |
| `ADS_CHANGE_LIMITS` | Limits on changes (JSON: `{"1 回の件数": 20, "1 日の件数": 50, "1 回の予算の増額（円）": 0, "1 日の予算の増額（円）": 0, "予算の増額の率（%）": 20, "予算の減額の率（%）": 50, "予算の下限（円）": 500}`; see the key list below) | These default values |
| `META_ADS_TOKEN_FILE` | Location of the file holding the Meta system user token (for example `~/.config/ochinana-ads/meta-ads-token`) | The Meta tools return setup instructions |
| `ADS_ALLOWED_META_ACCOUNT_IDS` | IDs of Meta ad accounts that may be read (comma-separated; the `act_` prefix is optional) | The Meta tools refuse |
| `META_ADS_API_VERSION` | Marketing API version | `v27.0` |
| `ADS_KB_DIR` | Google Ads knowledge base folder | The bundled `kb/Google広告の基礎` |
| `ADS_KB_DIR_META`, `ADS_KB_DIR_LINEYAHOO`, `ADS_KB_DIR_CHATGPT` | Knowledge base folders for the other platforms | `Meta広告の基礎` and so on, at the same level as `ADS_KB_DIR` |
| `ADS_INTEL_DIR` | Folder of insight cards (`cards/`) | The card tools refuse |
| `ADS_BENCHMARK_FILE` | JSON of industry averages | The bundled `kb/_ベンチマーク/benchmarks.json` |
| `OCHINANA_ADS_OUT_DIR`, `OCHINANA_ADS_LOG_DIR` | Where exports and the decision log are kept | `out/` and `log/` in this folder |
| `OCHINANA_FFPROBE_BIN`, `OCHINANA_FFMPEG_BIN`, `OCHINANA_LIGHTHOUSE_BIN` | Location of your local ffprobe, ffmpeg and Lighthouse | Looked up on PATH |

The keys in `ADS_CHANGE_LIMITS` are in Japanese. They mean:

- `1 回の件数`: items per run
- `1 日の件数`: items per day
- `1 回の予算の増額（円）`: budget increase per run (JPY)
- `1 日の予算の増額（円）`: budget increase per day (JPY)
- `予算の増額の率（%）`: maximum budget increase rate (%)
- `予算の減額の率（%）`: maximum budget decrease rate (%)
- `予算の下限（円）`: budget floor (JPY)

Do not commit real keys to the repository or paste them into chat. `.gitignore` excludes `*.yaml`, `*.json` and `.env`.

## What is sent outside

- Read queries (GAQL) to the Google Ads API. The AI tools (the MCP server) have no calls that change anything.
- Only when you run `ochinana-ads-change review`, `apply` or `undo` in your own terminal are check calls (`validate_only`) and change calls sent to the Google Ads API.
- The LP checks in `audit_landing_page` and `run_checks` send the LP URL to PageSpeed Insights (Google's public measurement service). Only the URL is sent.
- `forecast_volume` sends keywords, locations and languages to the Google Ads API (Keyword Planner).
- The `meta_*` tools send read GET requests to Meta's Graph API (graph.facebook.com) (ad account information and Insights).
- The `chatgpt_*` tools send read GET requests to the ChatGPT ads API (api.ads.openai.com).
- LINE Yahoo ads (Japan-specific): `ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS` (search:<number> / display:<number>). Requests go only to six fixed operations on ads-search.yahooapis.jp and ads-display.yahooapis.jp (five read operations, plus `ReportDefinitionService/remove` to delete the report jobs this tool created), and to token issuance at biz-oauth.yahoo.co.jp.
- Microsoft Advertising: `ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS` (numbers). Requests go to three fixed operations on clientcenter / reporting.api.bingads.microsoft.com, and to token issuance at login.microsoftonline.com. The report file is downloaded without the key from the URL that Poll returns (the domain is not fixed, because the official docs say it can change; https only).
- The `tiktok_*` tools send read GET requests to TikTok's Marketing API (business-api.tiktok.com) (advertiser information and reports).
- The `x_*` tools send read GET requests to X's Ads API (ads-api.x.com) (ad accounts and synchronous statistics).
- The `ga4_*` and `gsc_*` tools send read queries to the GA4 Data API, the Admin API and the Search Console API. GA4 runReport and Search Console searchAnalytics.query are POST by Google's spec, but requests go only to these two fixed URLs, and only readonly scopes are requested.
- `ochinana-ads-connect token` talks to the Google sign-in screens to get permission.
- No other tool sends anything outside.

## Knowledge base

`kb/` contains Markdown notes on ad specs and ways of thinking about running ads: `Google広告の基礎/` (Google Ads basics), `Meta広告の基礎/` (Meta ads basics), `LINEヤフー広告の基礎/` (LINE Yahoo ads basics, Japan-specific), `ChatGPT広告の基礎/` (ChatGPT ads basics), and industry averages. The notes are written in Japanese (see the language note at the top).

- The `kb_*` tools look things up here. For other platforms, add `media` (`meta`, `lineyahoo`, `chatgpt`).
- The folder is re-read on every call, so new notes (chapters) can be looked up right away.
- The notes separate facts checked in official help pages and documents from practitioners' public information (treated as hypotheses). They carry markers (`✅`, `△`, `❓`) and a check date. For items whose check date is getting old, check the sources again.
- The public version leaves out some sections and lines. So some of the lines the tools cite as evidence return "not found in the knowledge base". Even then, the calculations use the values built into the tools.

## Spreadsheet version of the report

`report_sheet_plan` only builds the requests to send to Google Sheets (tabs, values and formulas, formatting, charts). Writing to the sheet is done by the AI with a separate tool (a Google Sheets tool).

- The tabs are in this order:
  Summary (サマリー) → Weekly trend (週別の推移) → Daily (日別) → By campaign (キャンペーン別) → By ad group (広告グループ別) → By ad (広告別) → By keyword (キーワード別) → By search term (検索語句別) → Decision log (判断の記録) → Settings (設定) → Daily data (日別データ) → Daily data, detail (日別データ_詳細) → Data sources (データの出どころ)
- The period is set by the dates in the "Settings" tab. Numbers in the other tabs are formulas that count from the "Daily data" tab.
- `report_sheet_check` compares what the sheet shows with the bundle, cell by cell.

## Script that adds daily data every day (draft)

`スクリプト/日別データを書き出す.js` is a draft Google Ads script.

- It reads results by campaign and by day, and writes them to the "Daily data" tab of the operations spreadsheet.
- It has no calls that change the ad account.
- `DRY_RUN` defaults to `true` (it only logs and does not write).
- Setup steps are in `スクリプト/入れ方.md`. Installing, authorizing and scheduling it must be done by the account owner.

## Operating principles

`principles.md` sets out the principles for using these tools.

1. Quality first, bids later.
2. The AI only proposes. Changes happen only after approval.
3. Do not spend ad money just to test something.
4. Use conversion points that do not collect personal information.
5. Read only accounts whose owner has agreed. Do not mix data between accounts. Each person creates their own keys, keeps them locally, and does not give them to the AI.

## Tests

```bash
uv run pytest -q
```

- The tests do not call any real API (they use fake responses).
- Account IDs in the tests are made up.

## Official sources (checked 2026-11-22)

- [Developer token](https://developers.google.com/google-ads/api/docs/api-policy/developer-token) (retirement, how access levels carry over, known issues)
- [Access levels and permissible use](https://developers.google.com/google-ads/api/docs/api-policy/access-levels) (limits per access level, and features not available)
- [Python client authentication](https://developers.google.com/google-ads/api/docs/client-libs/python/authentication), [Service accounts](https://developers.google.com/google-ads/api/docs/oauth/service-accounts)
- [Using OAuth 2.0 to Access Google APIs](https://developers.google.com/identity/protocols/oauth2) (the 7-day expiry in Testing)
- [Connect to local MCP servers](https://modelcontextprotocol.io/docs/2026-07-28/develop/connect-local-servers) (the desktop app's settings file)

## License

[MIT License](LICENSE) (Copyright: 株式会社OCHINANA, 2026).

- You may use, copy, modify, distribute and sell it. When you do, keep the copyright notice and the license text.
- The tools are provided "as is", with no warranty. What you do with your ad accounts is your decision and your responsibility.
- The text and tables of the notes in the knowledge base (`kb/`) are also under the same MIT License. However, text from each company's official help pages and documents quoted in the notes belongs to its owners. The MIT License does not cover it (the notes include source URLs).
