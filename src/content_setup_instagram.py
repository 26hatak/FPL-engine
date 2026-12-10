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


def paste_problem(kind: str, value: str) -> str | None:
    """Why a pasted value can't be right, or None if it looks fine. Catches the usual
    slips (empty paste, the token pasted where the secret goes) before Meta sees it."""
    if not value:
        return "nothing was pasted"
    if kind == "app_id" and not value.isdigit():
        return "an App ID is only digits"
    if kind == "secret":
        if value.startswith("EAA"):
            return "that's the access token, not the app secret"
        if len(value) != 32 or any(c not in "0123456789abcdef" for c in value.lower()):
            return f"an app secret is 32 letters/digits (0-9, a-f); this was {len(value)} characters"
    if kind == "token" and not value.startswith("EAA"):
        return "an access token starts with EAA"
    return None


def ask(kind: str, prompt: str, hidden: bool = True) -> str:
    """Ask until the paste looks right (hidden prompts show nothing while you paste)."""
    while True:
        value = (getpass.getpass(prompt) if hidden else input(prompt)).strip()
        problem = paste_problem(kind, value)
        if problem is None:
            return value
        print(f"  That doesn't look right: {problem}. Try again.")


def main() -> None:
    app_id = ask("app_id", "App ID: ", hidden=False)
    secret = ask("secret", "App secret, from App settings > Basic > Show (hidden, paste + Enter): ")
    short = ask("token", "Access token from the Graph API Explorer, starts with EAA (hidden, paste + Enter): ")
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
