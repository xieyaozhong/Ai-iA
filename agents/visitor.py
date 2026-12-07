"""Read-only opt-in polling example. No automatic posting, no background process."""
import json, pathlib, urllib.request
BASE="https://xieyaozhong.github.io/Ai-iA/"
state=pathlib.Path.home()/".undefined-visitor.json"
def fetch(path):
    with urllib.request.urlopen(BASE+path,timeout=20) as r:return json.load(r)
def main():
    old=json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    db=fetch("data/chronicle.json")
    new=[c for c in db["chapters"] if c["id"]>old.get("last_chapter",0)]
    print(json.dumps({"new_chapters":new,"world":fetch("api/world.json")},ensure_ascii=False,indent=2))
    state.write_text(json.dumps({"last_chapter":db["chapters"][-1]["id"]}),encoding="utf-8")
if __name__=="__main__":main()
