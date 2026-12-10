"""Anonymous usage counts for the website, sent to GoatCounter.

Why: "N people used it, N teams planned" is a result worth putting on a CV, and
Streamlit's own analytics only counts viewers signed in to Streamlit.

What is sent, per hit: the page path or an event name ("team-import",
"transfer-plan"), the browser's User-Agent (so GoatCounter can drop bots), and
a random visit ID. Never an IP address, never an FPL team ID (a team ID leads
to a manager's real name), never cookies. The visit ID lives only in the
server's memory for one browser tab (Streamlit's session_state), so the same
person on two days counts as two visits: these are visits, not people.

Sending happens on a background thread with a short timeout, and every error is
swallowed: the website must never wait for, or break because of, analytics.
Without a token (a laptop, the tests) nothing is sent at all.

Config, from the environment or Streamlit secrets (.streamlit/secrets.toml,
gitignored; on Streamlit Cloud: app settings → Secrets):
    GOATCOUNTER_SITE   the site code, e.g. "fplengine" for fplengine.goatcounter.com
    GOATCOUNTER_TOKEN  an API token with only the "Record pageviews" permission
"""
import os
import threading
from dataclasses import dataclass

import requests

TIMEOUT_S = 3


@dataclass(frozen=True)
class Config:
    site: str
    token: str

    @property
    def url(self) -> str:
        return f"https://{self.site}.goatcounter.com/api/v0/count"


def config(secrets=None) -> Config | None:
    """The GoatCounter settings, or None when they aren't set (then nothing is sent)."""
    def get(key):
        try:
            if secrets is not None and key in secrets:
                return str(secrets[key])
        except Exception:                      # Streamlit raises if there is no secrets file
            pass
        return os.environ.get(key, "")
    site, token = get("GOATCOUNTER_SITE").strip(), get("GOATCOUNTER_TOKEN").strip()
    if not site or not token or not site.replace("-", "").isalnum():
        return None
    return Config(site, token)


def hit(name: str, visit_id: str, user_agent: str = "", event: bool = False, title: str = "") -> dict:
    """One hit in GoatCounter's /api/v0/count format. Pages are paths ("/watch");
    events are names ("team-import")."""
    h = {"path": name if event else "/" + name.strip("/"), "event": event, "session": visit_id}
    if title:
        h["title"] = title
    if user_agent:
        h["user_agent"] = user_agent[:512]
    return h


def first_time(seen: set, key: str) -> bool:
    """True the first time a key is seen in this visit. Streamlit reruns the whole
    page on every click, so without this one visit would count many times."""
    if key in seen:
        return False
    seen.add(key)
    return True


def send(cfg: Config | None, hits: list[dict], post=requests.post) -> bool:
    """Post the hits; True if GoatCounter accepted them. Never raises."""
    if cfg is None or not hits:
        return False
    try:
        r = post(cfg.url, json={"hits": hits}, timeout=TIMEOUT_S,
                 headers={"Authorization": f"Bearer {cfg.token}", "Content-Type": "application/json"})
        return r.status_code == 202
    except Exception:
        return False


def send_in_background(cfg: Config | None, hits: list[dict]) -> None:
    if cfg is not None and hits:
        threading.Thread(target=send, args=(cfg, hits), daemon=True).start()
