"""The words around a post's numbers: the cover line (hook), one or two
sentences under the slides (body), and the caption.

Claude writes them when ANTHROPIC_API_KEY is set; a template writes them
otherwise. Either way `check_text` reads the result before it can be posted:

- every number in it must be one the post's data put in `spec.numbers`;
- every capitalised word must be a name from `spec.names` or a common word.

Anything that fails, or any API error, falls back to the template, which
passes by construction. A wrong number in public is worse than a dull line.
This is the same idea as the rest of the repo: the model may propose, a
checker that doesn't trust it decides.
"""
from __future__ import annotations

import json
import os
import re

from content_posts import HORIZON, PostSpec, hashtags

MAX_HOOK = 60
MAX_BODY = 300
MODEL = "claude-opus-5-5"

# Capitalised words a hook or body may use without being a player or club name.
COMMON = {
    "a", "ai", "all", "an", "and", "avoid", "best", "both", "buy", "captain", "captaincy", "don't", "each",
    "every", "fantasy", "for", "fpl", "free", "gw", "he", "here", "his", "how", "if", "in", "is", "it",
    "last", "league", "model", "model's", "most", "next", "no", "not", "now", "one", "only", "our", "over",
    "pick", "picks", "points", "popular", "predicted", "premier", "same", "sell", "skip", "so", "swipe",
    "that", "the", "their", "these", "they", "this", "three", "top", "transfer", "transfers", "two",
    "wait", "we", "week", "what", "which", "who", "why", "with", "you", "your", "engine", "ai's",
    "armband", "data", "numbers", "every", "scored", "average", "real", "team", "plays", "public",
}


def template_text(spec: PostSpec) -> dict:
    """A hook and body that only restate the spec. Always passes check_text."""
    body = {
        "avoid": (f"Popular picks the model rates below someone at the same position who costs "
                  f"at most £0.5m more. Predicted points over the next {HORIZON} gameweeks."),
        "targets": f"The highest predicted points over the next {HORIZON} gameweeks at each position.",
        "captain": f"The highest predicted points for GW{spec.gw} alone.",
        "ai_team": (f"An AI plays FPL in public: every move is posted before the deadline. "
                    f"Predicted: {spec.extra.get('expected', '')} points this week."),
        "results": "An AI plays FPL in public, scored like FPL: auto-subs, captain and hits included.",
    }[spec.slot]
    return {"hook": spec.hook, "body": body}


def numbers_in(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]


def _name_words(names: list[str]) -> set[str]:
    words = set()
    for name in names:
        for w in re.split(r"[\s→/+()]+", str(name)):
            if w:
                words.add(w.strip(".,").lower())
    return words


def check_text(text: dict, spec: PostSpec) -> list[str]:
    """Problems with a hook/body pair; [] means it may be posted."""
    problems = []
    if len(text.get("hook", "")) > MAX_HOOK:
        problems.append(f"hook longer than {MAX_HOOK} characters")
    if len(text.get("body", "")) > MAX_BODY:
        problems.append(f"body longer than {MAX_BODY} characters")
    allowed_numbers = [float(x) for x in spec.numbers] + [float(spec.gw), 0.5]
    allowed_words = _name_words(spec.names) | COMMON
    for part in ("hook", "body"):
        s = text.get(part, "")
        for x in numbers_in(s):
            if not any(abs(x - a) < 1e-6 for a in allowed_numbers):
                problems.append(f"{part}: number {x:g} is not in the post's data")
        for m in re.finditer(r"[^\W\d_][\w'’.-]*", s):
            word = m.group().rstrip(".,!?:;'’").replace("’", "'")
            if word[:1].isupper() and re.sub(r"\d+$", "", word).lower() not in allowed_words:
                problems.append(f"{part}: '{word}' is not a name in the post's data")
    return problems


PROMPT = """You write the text for one Fantasy Premier League social post (TikTok photo slideshow and Instagram carousel) for FPL Engine, a model that predicts FPL points.

The slides already show these numbers. Your words go on the cover slide (the hook) and under the post (the body).

Post data:
{data}

Write:
- "hook": the cover line, at most {max_hook} characters. It must make an FPL player stop scrolling and swipe: tease the answer, a little bold, plain words. No hashtags.
- "body": one or two sentences, at most {max_body} characters, saying what the numbers are (predictions, not certainties).

Rules: use only numbers and names that appear in the post data. No other players, clubs or people. No emojis. Never say a player "will" score; say the model predicts or rates.

Reply with only a JSON object: {{"hook": "...", "body": "..."}}"""


def claude_writer():
    """A callable prompt -> text using Claude, or None without an API key."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    client = anthropic.Anthropic()

    def write(prompt: str) -> str:
        response = client.beta.messages.create(
            model=MODEL, max_tokens=2000,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": prompt}])
        if response.stop_reason == "refusal":
            raise RuntimeError("declined")
        return next(b.text for b in response.content if b.type == "text")
    return write


def write_text(spec: PostSpec, writer=None) -> dict:
    """Claude's hook and body if they pass check_text, else the template."""
    template = template_text(spec)
    if writer is None:
        return template
    data = {k: v for k, v in spec.to_dict().items() if k in ("title", "hook", "rows", "numbers", "names", "extra")}
    try:
        raw = writer(PROMPT.format(data=json.dumps(data, ensure_ascii=False), max_hook=MAX_HOOK, max_body=MAX_BODY))
        obj = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
        text = {"hook": str(obj["hook"]).strip(), "body": str(obj["body"]).strip()}
    except Exception:
        return template
    if not text["hook"] or check_text(text, spec):
        return template
    return text


def caption(spec: PostSpec, text: dict, platform: str) -> str:
    """Title (the searchable "... For FPL GW15🚨"), body, the link-in-bio line, tags."""
    return (f"{spec.title}\n\n{text['body']}\n\n"
            f"📲 Free transfer plan for your own team: link in bio\n\n"
            + " ".join(hashtags(spec.gw, platform)))[:2200]
