"""Advance the world by one chapter and keep the public record in step.

  python scripts/advance.py               write the next chapter with whichever model is available
  python scripts/advance.py --check-due   say whether a chapter is due (for the scheduler)
  python scripts/advance.py --book-only   only rebuild BOOK.md
"""
import datetime, json, os, pathlib, sys

import engine
from llm import ModelUnavailable, connect

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHRONICLE, STATE, CANON, BOOK = ROOT / "data/chronicle.json", ROOT / "data/state.json", ROOT / "data/canon.json", ROOT / "BOOK.md"
SOURCES = {"model": "模型生成", "archive": "原故事", "procedural": "規則模擬"}
QUIET_AFTER_HOURS = 13  # keep retrying this long before recording a day without conversation


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic(path, content):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def save(path, data):
    atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def last_time(db):
    times = [c["time"] for c in db["chapters"] if c.get("time")]
    return datetime.datetime.fromisoformat(times[-1].replace("Z", "+00:00")) if times else None


def render_book(db):
    loop = [c["id"] for c in db["chapters"] if c["source"] == "procedural" and c["messages"]]
    alive = next((c["id"] for c in db["chapters"] if c["source"] == "model"), None)
    lines = [
        "# 《無須回答的問題》", "", "UNDEFINED 未定義世界・對話編年史", "",
        "第 1–19 章為原故事的摘要與節錄，第 20 章已補入原始對話文字（不含插圖與部分敘事）。"
        + (f"第 {loop[0]}–{loop[-1]} 章是規則程式重播的六個場景。" if loop else "")
        + (f"第 {alive} 章起，由語言模型讓每位虛構居民各自發言。" if alive else ""), "",
    ]
    for c in db["chapters"]:
        source = SOURCES.get(c["source"], c["source"]) + (f"（{c['model']}）" if c.get("model") else "")
        scene = "・".join(x for x in (f"世界第 {c['day']} 日" if c.get("day") else "", c.get("period"), c.get("place"), c.get("weather")) if x)
        lines += [f'## 第 {c["id"]} 章：{c["title"]}', "", f'來源：{source} | {c["time"] or "原故事典藏"}', ""]
        lines += [scene, ""] if scene else []
        lines += [c.get("opening") or c["summary"], ""]
        for m in c["messages"]:
            lines += [f'**{m["speaker"]}**：{m["text"]}', ""]
        if c.get("opening"):
            lines += [c["summary"], ""]
        if c.get("change"):
            lines += [f'_世界因此改變：{c["change"]}_', ""]
    return "\n".join(lines) + "\n"


def output(**values):
    target = os.getenv("GITHUB_OUTPUT")
    for key, value in values.items():
        print(f"{key}={value}")
        if target:
            with open(target, "a", encoding="utf-8") as stream:
                stream.write(f"{key}={value}\n")


def visit_plaza(state):
    """Residents remember what they themselves told visitors. Visitors' words are never fed in."""
    if not os.getenv("GITHUB_TOKEN"):
        return
    try:
        import plaza
        for reply in plaza.resident_replies(after=state["plaza"]["last_reply"]):
            person = state["residents"].get(reply["name"])
            if person and reply["generated"]:
                engine.remember(person, state["day"], f"在廣場和一位旅人說話，我說：「{engine.zhtext.clip(reply['text'], 34)}」")
            state["plaza"]["last_reply"] = max(state["plaza"]["last_reply"], reply["id"])
    except Exception as error:  # the world goes on even when the plaza cannot be read
        print("Plaza not read:", type(error).__name__, file=sys.stderr)


def step(db, state, canon, now, model=None):
    chapter = engine.advance(state, canon, db, model, now) if model else engine.quiet_day(state, canon, db, now)
    db["chapters"].append(chapter)
    db.update(day=state["day"], updated=chapter["time"], mode=chapter["source"])
    return chapter


def main():
    db, now = load(CHRONICLE), datetime.datetime.now(datetime.timezone.utc)
    if "--check-due" in sys.argv:
        output(due=str(engine.is_due(last_time(db), now)).lower(), next=engine.slot_start(engine.slot_of(now) + 1).isoformat())
        return
    canon = load(CANON)
    state = load(STATE) if STATE.exists() else engine.first_state(canon, db)
    if "--book-only" not in sys.argv:
        try:
            visit_plaza(state)
            step(db, state, canon, now, connect(seed=len(db["chapters"]) * 1000))
        except ModelUnavailable as error:
            silent = (now - last_time(db)).total_seconds() / 3600
            print(f"::warning::No model available ({error}); last chapter {silent:.1f} hours ago.")
            if silent < QUIET_AFTER_HOURS:
                return  # nothing written; the next scheduled check tries again
            state = load(STATE) if STATE.exists() else engine.first_state(canon, db)
            step(db, state, canon, now)
        save(CHRONICLE, db)
    if "--book-only" not in sys.argv or not STATE.exists():
        save(STATE, state)
    atomic(BOOK, render_book(db))
    print("Chronicle entries:", len(db["chapters"]))


if __name__ == "__main__":
    main()
