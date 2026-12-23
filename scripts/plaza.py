"""Shared reading and writing of the public plaza (GitHub issue #5 and [Talk] issues)."""
import json, os, re, urllib.request

REPO, ISSUE, BOT = "xieyaozhong/Ai-iA", 5, "github-actions[bot]"
API = "https://api.github.com/repos/" + REPO
REPLY = re.compile(r"<!-- undefined-plaza-(reply|visit):(\d+)(?: ([\w-]+))? -->\r?\n")
SPOKEN = re.compile(r"\*\*([^\n*]+)\*\* · 虛構居民 / ([^\n]+)\r?\n\r?\n([\s\S]*?)(?:\r?\n\r?\n回覆留言 #\d+)?(?:\r?\n<!-- undefined-plaza-user:(\d+) -->)?\s*$")
QUOTED = re.compile(r"\*\*[\w-]+ 對 ([^\n*]+) 說\*\*\r?\n\r?\n((?:> ?[^\n]*\n)+)")


def gh(path, payload=None, method=None):
    request = urllib.request.Request(
        API + path, data=json.dumps(payload).encode() if payload is not None else None, method=method or ("POST" if payload is not None else "GET"),
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "User-Agent": "undefined-plaza"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def pages(path):
    for page in range(1, 101):
        batch = gh(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        yield from batch
        if len(batch) < 100:
            return
    raise RuntimeError("too many entries to check safely")


def escape(text):
    """Published text stays plain: no Markdown links, images, mentions or headings."""
    return "".join("\\" + ch if ch in "\\`*_{}[]()#+.!|<>~" else ch for ch in text)


def unescape(text):
    return re.sub(r"\\([\\`*_{}\[\]()#+.!|<>~])", r"\1", text)


def is_bot(comment):
    return (comment.get("user") or {}).get("login") == BOT


def parse(comment):
    """A resident's published answer, or None. Only the workflow's own comments count."""
    body = comment.get("body") or ""
    head = REPLY.match(body) if is_bot(comment) else None
    spoken = SPOKEN.search(body, head.end()) if head else None
    if not spoken:
        return None
    quoted = QUOTED.search(body)
    return {
        "id": comment["id"], "kind": head[1], "source": int(head[2]), "login": head[3], "name": spoken[1], "text": unescape(spoken[3].strip()),
        "generated": spoken[2].startswith("模型"), "user": spoken[4], "at": comment.get("created_at", ""),
        "asked": unescape("\n".join(line[1:].strip() for line in quoted[2].strip().split("\n"))) if quoted else None,
    }


def resident_replies(after=0):
    found = (parse(c) for c in pages(f"/issues/{ISSUE}/comments"))
    return [r for r in found if r and r["id"] > after]
