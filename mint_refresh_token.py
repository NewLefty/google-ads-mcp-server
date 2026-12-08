"""Mint a new refresh token covering Google Ads + Data Manager and write it into ~/google-ads.yaml.

Backs up the yaml first. Never prints the token.
"""

import shutil
import sys
from datetime import datetime
from pathlib import Path

import yaml
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/adwords",
    "https://www.googleapis.com/auth/datamanager",
]

yaml_path = Path.home() / "google-ads.yaml"
config = yaml.safe_load(yaml_path.read_text())

flow = InstalledAppFlow.from_client_config(
    {
        "installed": {
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    },
    scopes=SCOPES,
)
creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")

granted = set(creds.granted_scopes or [])
missing = [s for s in SCOPES if s not in granted]
if missing or not creds.refresh_token:
    sys.exit(f"Not saved. Missing scopes: {missing or 'none'}; refresh token returned: {bool(creds.refresh_token)}")

backup = yaml_path.with_name(f"google-ads.yaml.bak-{datetime.now():%Y%m%d-%H%M%S}")
shutil.copy2(yaml_path, backup)

lines = yaml_path.read_text().splitlines(keepends=True)
replaced = False
for i, line in enumerate(lines):
    if line.lstrip().startswith("refresh_token:"):
        indent = line[: len(line) - len(line.lstrip())]
        lines[i] = f'{indent}refresh_token: "{creds.refresh_token}"\n'
        replaced = True
if not replaced:
    sys.exit("Not saved. No refresh_token line found in google-ads.yaml.")
yaml_path.write_text("".join(lines))

print(f"Saved new refresh token with scopes: {', '.join(SCOPES)}")
print(f"Backup of the old file: {backup}")
