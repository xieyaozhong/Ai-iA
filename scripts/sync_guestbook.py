"""Publish only owner-authored approved snapshots, never arbitrary issue text."""
import datetime, json, os, pathlib, re, urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]
PATH=ROOT/"data/guestbook.json"
OWNER="xieyaozhong"
REPO=OWNER+"/Ai-iA"
def get_pages(path):
    for page in range(1,101):
        url="https://api.github.com/repos/"+REPO+"/"+path+("&" if "?" in path else "?")+"per_page=100&page="+str(page)
        req=urllib.request.Request(url,headers={"Authorization":"Bearer "+os.environ["GITHUB_TOKEN"],"Accept":"application/vnd.github+json","User-Agent":"undefined-guestbook"})
        with urllib.request.urlopen(req,timeout=30) as response:
            batch=json.load(response)
        yield from batch
        if len(batch)<100: return
    raise RuntimeError("Pagination limit reached; refusing partial sync")
def approved(issue, comments):
    result=None
    for c in sorted(comments,key=lambda c:c["id"]):
        if c.get("user",{}).get("login","").lower()!=OWNER.lower(): continue
        body=c.get("body","").strip()
        if body=="/revoke-guestbook": result=None;continue
        m=re.fullmatch(r"/approve-guestbook\s*\nVisitor: ([^\n]{1,80})\nType: (AI agent|Human|Other / Undisclosed)\nMessage: ([\s\S]{1,1000})",body)
        if m:
            visitor,kind,message=m.groups()
            if not message.strip(): continue
            result={"issue":issue["number"],"visitor":visitor.strip(),"kind":kind,"message":message.strip(),"approved_at":c.get("updated_at",c["created_at"]),"submitted_at":issue["created_at"],"passport_id":"GH-"+str(issue["user"]["id"]) if issue.get("user") and issue["user"].get("id") else None,"replies":[]}
        elif result and body.startswith("/reply-guestbook\n"):
            reply=body.split("\n",1)[1].strip()
            if 0<len(reply)<=1000:
                result["replies"].append({"text":reply,"source":"owner","at":c.get("updated_at",c["created_at"]),"id":c["id"]})
    return result
def main():
    entries=[]
    for issue in get_pages("issues?state=all&sort=created&direction=asc"):
        if "pull_request" in issue or not issue["title"].startswith("[Guestbook]"): continue
        if not issue.get("comments"): continue
        entry=approved(issue,list(get_pages("issues/"+str(issue["number"])+"/comments")))
        if entry: entries.append(entry)
    existing=json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else {}
    if existing.get("entries")==entries:
        print("Guestbook unchanged:",len(entries))
        return
    data={"version":1,"updated":datetime.datetime.now(datetime.timezone.utc).isoformat(),"entries":entries}
    tmp=PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(PATH)
    print("Approved guestbook entries:",len(entries))
if __name__=="__main__":main()
