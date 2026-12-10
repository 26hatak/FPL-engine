"""One-time Instagram setup: turn a short-lived token into the never-expiring
Page token the content agent posts with, and store it as a GitHub secret.

    python src/content_setup_instagram.py

It asks for three values from your Meta developer app (typed values are hidden),
then:
  1. swaps the short-lived user token for a long-lived one (60 days);
  2. reads your Facebook Pages with it; a Page token made from a long-lived
     user token has no expiry date, so the job never needs a refresh;
  3. finds the Instagram account linked to the Page;
  4. saves IG_TOKEN and IG_USER_ID with `gh secret set` (needs `gh auth login`).

The tokens go straight from Meta to GitHub; nothing is printed or written to disk.
Steps to get the three values: docs/social/SETUP.md.
"""
from __future__ import annotations

import getpass
import subprocess
import sys

import requests

GRAPH = "https://graph.facebook.com/v23.0"


def pick_page(accounts: dict) -> tuple[str, str, str]:
    """(page token, Instagram user id, page name) of the first Page with a linked
    Instagram professional account."""
    for page in accounts.get("data", []):
        ig = page.get("instagram_business_account")
        if ig and page.get("access_token"):
            return page["access_token"], ig["id"], page.get("name", "")
    raise SystemExit("None of your Facebook Pages has an Instagram professional account linked. "
                     "Link it first (docs/social/SETUP.md, step 2).")


def get(path: str, **params) -> dict:
    r = requests.get(f"{GRAPH}/{path}", params=params, timeout=30)
    if not r.ok:
        raise SystemExit(f"Meta said no ({r.status_code}): {r.json().get('error', {}).get('message', r.text)}")
    return r.json()


def main() -> None:
    app_id = input("App ID: ").strip()
    secret = getpass.getpass("App secret (hidden): ").strip()
    short = getpass.getpass("Access token from the Graph API Explorer (hidden): ").strip()
    long_user = get("oauth/access_token", grant_type="fb_exchange_token", client_id=app_id,
                    client_secret=secret, fb_exchange_token=short)["access_token"]
    accounts = get("me/accounts", fields="name,access_token,instagram_business_account", access_token=long_user)
    page_token, ig_id, page_name = pick_page(accounts)
    username = get(ig_id, fields="username", access_token=page_token).get("username", "?")
    print(f"Page: {page_name}  ->  Instagram: @{username}")
    for name, value in (("IG_TOKEN", page_token), ("IG_USER_ID", ig_id)):
        subprocess.run(["gh", "secret", "set", name], input=value, text=True, check=True)
    print("Saved IG_TOKEN and IG_USER_ID as GitHub secrets. The content job can post to Instagram now.")


if __name__ == "__main__":
    sys.exit(main())
