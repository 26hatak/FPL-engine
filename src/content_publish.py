"""Where finished posts go: Instagram (automatic), Telegram (TikTok hand-off),
GitHub (image hosting and approval issues).

Every credential comes from an environment variable that the GitHub job fills
from repository secrets. A missing one skips that destination; it never fails.

- Instagram: the official Content Publishing API (Graph API with a Facebook
  Page token, which doesn't expire). It downloads each image from a public URL,
  so the images are uploaded to the "content-media" GitHub release first.
- TikTok: its API only lets audited apps post publicly, so the slides go to the
  owner's phone through a Telegram bot; posting takes a tap in the TikTok app,
  which is also where the trending sound is chosen (the API can't add one).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import requests

GRAPH = os.environ.get("IG_GRAPH", "https://graph.facebook.com/v23.0")
REPO = os.environ.get("GITHUB_REPOSITORY", "26hatak/FPL-engine")
MEDIA_TAG = "content-media"


def graph_json(r) -> dict:
    """The reply, or an error saying why Instagram refused. The reason is only in the
    reply's body: raise_for_status() would report just "400 Bad Request"."""
    if r.ok:
        return r.json()
    try:
        e = r.json()["error"]
    except (ValueError, KeyError, TypeError):
        raise RuntimeError(f"Instagram {r.status_code} with no explanation") from None
    raise RuntimeError(f"Instagram {r.status_code}: {e.get('message')} (code {e.get('code')}, "
                       f"subcode {e.get('error_subcode')}) {e.get('error_user_msg') or ''}".rstrip())


class Instagram:
    """create container(s) -> wait until Instagram has fetched the media -> publish."""

    def __init__(self, token: str, user_id: str, graph: str = GRAPH):
        self.token, self.user_id, self.graph = token, user_id, graph

    @classmethod
    def from_env(cls) -> "Instagram | None":
        token, user = os.environ.get("IG_TOKEN"), os.environ.get("IG_USER_ID")
        return cls(token, user) if token and user else None

    def _post(self, path: str, data: dict) -> dict:
        return graph_json(requests.post(f"{self.graph}/{path}", data={**data, "access_token": self.token},
                                        timeout=60))

    def _status(self, container: str) -> str | None:
        return graph_json(requests.get(f"{self.graph}/{container}",
                                       params={"fields": "status_code", "access_token": self.token},
                                       timeout=60)).get("status_code")

    def _wait(self, container: str, tries: int = 60) -> None:
        for _ in range(tries):
            status = self._status(container)
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram couldn't process container {container}: {status}")
            time.sleep(5)
        raise TimeoutError(f"Instagram container {container} not ready")

    def _publish(self, container: str) -> str:
        self._wait(container)
        try:
            return self._post(f"{self.user_id}/media_publish", {"creation_id": container})["id"]
        except Exception:
            # An error can arrive after the post went live (e.g. a timeout). Ask before
            # giving up: the next run retries a failure, which would post it twice.
            if self._status(container) == "PUBLISHED":
                return container
            raise

    def post_carousel(self, image_urls: list[str], caption: str) -> str:
        children = [self._post(f"{self.user_id}/media", {"image_url": u, "is_carousel_item": "true"})["id"]
                    for u in image_urls]
        for c in children:
            self._wait(c)
        parent = self._post(f"{self.user_id}/media", {"media_type": "CAROUSEL",
                                                       "children": ",".join(children), "caption": caption})["id"]
        return self._publish(parent)

    def post_reel(self, video_url: str, caption: str) -> str:
        """For voiced videos later; the weekly posts are carousels."""
        container = self._post(f"{self.user_id}/media", {"media_type": "REELS", "video_url": video_url,
                                                          "caption": caption})["id"]
        return self._publish(container)


def upload_media(paths: list[Path], tag: str = MEDIA_TAG) -> list[str]:
    """Upload files to a GitHub release (created if missing); return their public URLs."""
    if subprocess.run(["gh", "release", "view", tag], capture_output=True).returncode != 0:
        subprocess.run(["gh", "release", "create", tag, "--title", "Social media images", "--latest=false",
                        "--notes", "Slides for the content agent (src/content_run.py)."], check=True)
    subprocess.run(["gh", "release", "upload", tag, *map(str, paths), "--clobber"], check=True)
    return [f"https://github.com/{REPO}/releases/download/{tag}/{Path(p).name}" for p in paths]


def send_telegram(paths: list[Path], caption: str, note: str = "") -> bool:
    """The TikTok post, then the caption as its own message (easy to copy).
    One .mp4 goes as a file (sendDocument: Telegram re-compresses anything sent as a
    video); slides go as albums of up to 10. False when the bot isn't set up."""
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    api = f"https://api.telegram.org/bot{token}"
    if len(paths) == 1 and Path(paths[0]).suffix == ".mp4":
        with open(paths[0], "rb") as f:
            requests.post(f"{api}/sendDocument", data={"chat_id": chat}, files={"document": f},
                          timeout=300).raise_for_status()
    else:
        # An album holds 2-10 photos, so longer posts go as several albums, in order;
        # a single photo left over goes on its own.
        for start in range(0, len(paths), 10):
            chunk = paths[start:start + 10]
            files = {f"p{k}": open(p, "rb") for k, p in enumerate(chunk)}
            try:
                if len(chunk) == 1:
                    r = requests.post(f"{api}/sendPhoto", data={"chat_id": chat},
                                      files={"photo": files["p0"]}, timeout=120)
                else:
                    media = [{"type": "photo", "media": f"attach://p{k}"} for k in range(len(chunk))]
                    r = requests.post(f"{api}/sendMediaGroup", data={"chat_id": chat, "media": json.dumps(media)},
                                      files=files, timeout=120)
                r.raise_for_status()
            finally:
                for f in files.values():
                    f.close()
    for text in filter(None, [note, caption]):
        requests.post(f"{api}/sendMessage", data={"chat_id": chat, "text": text}, timeout=60).raise_for_status()
    return True


def open_approval_issue(post_id: str, image_urls: list[str], caption: str) -> str:
    """A GitHub issue showing the post; commenting "post" publishes it (content-approve.yml)."""
    body = (f"This post names a real FPL creator, so it waits for a yes.\n\n"
            f"**Comment `post` to publish it. Close the issue to drop it.**\n\n"
            f"Caption:\n\n```\n{caption}\n```\n\n" + "\n".join(f"![slide]({u})" for u in image_urls)
            + f"\n\n<!-- post_id: {post_id} -->")
    subprocess.run(["gh", "label", "create", "content-approval", "--color", "1F7A4D", "--force"],
                   capture_output=True)
    out = subprocess.run(["gh", "issue", "create", "--title", f"Approve post: {post_id}",
                          "--label", "content-approval", "--body", body],
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()
