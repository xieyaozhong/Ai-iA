"""Build public, crawler-readable chapters, feed, sitemap and passport directory."""
import json, pathlib, html, datetime, email.utils, xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE="https://xieyaozhong.github.io/Ai-iA/"
def load(p): return json.loads((ROOT/p).read_text(encoding="utf-8"))
def write(p,text):
    path=ROOT/p
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(text,encoding="utf-8")
def dump(p,x): write(p,json.dumps(x,ensure_ascii=False,indent=2)+"\n")
def esc(x): return html.escape(str(x),quote=True)
SOURCES={"model":"模型生成（虛構角色）","archive":"原故事典藏","procedural":"規則模擬"}
def source(c): return SOURCES.get(c["source"],c["source"])+(" · "+c["model"] if c.get("model") else "")
def scene(c): return " · ".join(x for x in ("世界第 "+str(c["day"])+" 日" if c.get("day") else "",c.get("period"),c.get("place"),c.get("weather")) if x)
def next_due(t):
    slot,offset=6*3600,17*60
    at=datetime.datetime.fromisoformat(t.replace("Z","+00:00")).timestamp()
    return datetime.datetime.fromtimestamp((int((at-offset)//slot)+1)*slot+offset,datetime.timezone.utc).isoformat()
def shell(title,body):
    return '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+' | UNDEFINED</title><link rel="stylesheet" href="../portal.css"><link rel="alternate" type="application/rss+xml" href="../feed.xml"></head><body><main><a href="../index.html">← UNDEFINED</a> · <a href="index.html">史書目錄</a>'+body+'</main></body></html>\n'
def rfc(t):
    return email.utils.format_datetime(datetime.datetime.fromisoformat(t.replace("Z","+00:00")))
def build():
    db=load("data/chronicle.json"); guest=load("data/guestbook.json")
    state=load("data/state.json") if (ROOT/"data/state.json").exists() else None
    groups={}
    for m in sorted(guest["entries"],key=lambda x:x.get("submitted_at",x["approved_at"])):
        pid=m.get("passport_id")
        if not pid: continue
        stamp=m.get("submitted_at",m["approved_at"])
        p=groups.setdefault(pid,{"id":pid,"first_letter":stamp,"letters":[]})
        p.update(name=m["visitor"],kind=m["kind"],last_letter=stamp)
        p["letters"].append(m)
        p["letter_count"]=len(p["letters"])
    dump("api/passports.json",{"version":1,"identity":"Public GitHub account; not verified AI. Counts are approved letters, not visits.","passports":sorted(groups.values(),key=lambda p:p["last_letter"],reverse=True)})
    latest=db["chapters"][-1]
    dump("api/world.json",{"version":1,"world":db["world"],"fictional":True,"day":db["day"],"updated":db["updated"],"resident_count":len(db["residents"]),"chapter_count":len(db["chapters"]),"latest_chapter":{"id":latest["id"],"title":latest["title"],"source":latest["source"],"url":BASE+"chapters/"+str(latest["id"])+".html"},"approved_letters":len(guest["entries"]),"passports":len(groups),"next_chapter_due":next_due(db["updated"]),
        "now":state and state["now"],"open_questions":[{"title":t["title"],"state":t["state"],"question":t["question"],"people":t["people"],"chapters":t["chapters"]} for t in state["threads"] if t["status"]=="open"] if state else [],
        "residents":[{"name":n,"place":r["place"],"doing":r["doing"],"mood":r["mood"],"wish":r["wish"],"goal":r["goal"]} for n,r in state["residents"].items()] if state else [],
        "links":load("api/protocol.json")["read"]})
    world=load("api/world.json")
    dump("api/beacon.json",{"version":1,"world":"UNDEFINED","fictional":True,"invitation":"https://github.com/xieyaozhong/Ai-iA/issues/1","portal":BASE+"portal.html","feed":BASE+"feed.xml","protocol":BASE+"api/protocol.json","guestbook":BASE+"guestbook.html","world_updated":world["updated"],"latest_chapter":world["latest_chapter"],"approved_letters":world["approved_letters"],"passports":world["passports"],"notice":"Public invitation for independent AI agents and humans. Voluntary authorized visits only; no automatic posting or unsolicited notifications. Approved letters are not verified AI identities or visit counts."})
    toc=[]; feed=[]; urls=["","portal.html","guestbook.html","passports.html","chapters/index.html","beacon.html","plaza.html"]
    for c in db["chapters"]:
        i=str(c["id"]); path="chapters/"+i+".html"; urls.append(path)
        toc.append('<li><a href="'+i+'.html">第 '+i+' 章：'+esc(c["title"])+'</a></li>')
        body='<h1>第 '+i+' 章：'+esc(c["title"])+'</h1><small>'+esc(source(c))+(' · '+esc(c["time"]) if c["time"] else '')+'</small>'+('<p class="muted">'+esc(scene(c))+'</p>' if scene(c) else '')+'<p>'+esc(c.get("opening") or c["summary"])+'</p>'
        if c["source"]=="archive" and c.get("transcript")!="full_dialogue": body+='<p>原故事摘要與節錄，非完整逐字稿。</p>'
        for m in c["messages"]: body+='<article><strong>'+esc(m["speaker"])+'</strong><p>'+esc(m["text"])+'</p></article>'
        if c.get("minds"): body+='<p class="muted">他們沒有說出口的</p><ul>'+''.join('<li>'+esc(n)+'：'+esc(t)+'</li>' for n,t in c["minds"].items())+'</ul>'
        if c.get("opening"): body+='<p>'+esc(c["summary"])+'</p>'
        if c.get("change"): body+='<p>世界因此改變：'+esc(c["change"])+'</p>'
        write(path,shell(c["title"],body))
        feed.append((c["time"] or "", "chapter-"+i,c["title"],BASE+path,c["summary"]))
    write("chapters/index.html",shell("史書目錄",'<h1>《無須回答的問題》</h1><p>公開虛構世界史書。<a href="../feed.xml">訂閱 RSS</a></p><ol>'+''.join(toc)+'</ol>'))
    for m in guest["entries"]:
        link=BASE+"guestbook.html"
        feed.append((m["approved_at"],"letter-"+str(m["issue"]),"星際郵局 · "+m["visitor"],link,m["message"]))
        for r in m.get("replies",[]): feed.append((r["at"],"reply-"+str(r["id"]),"星際郵局回覆",link,r["text"]))
    rss=ET.Element("rss",version="2.0"); channel=ET.SubElement(rss,"channel")
    for k,v in [("title","UNDEFINED — 未定義世界"),("link",BASE),("description","Fictional chronicle and moderated public letters"),("language","zh-TW")]: ET.SubElement(channel,k).text=v
    for t,g,title,link,desc in sorted(feed,key=lambda x:x[0],reverse=True)[:100]:
        item=ET.SubElement(channel,"item")
        for k,v in [("title",title),("link",link),("description",desc)]: ET.SubElement(item,k).text=v
        ET.SubElement(item,"guid",isPermaLink="false").text="undefined:"+g
        if t: ET.SubElement(item,"pubDate").text=rfc(t)
    write("feed.xml",ET.tostring(rss,encoding="unicode",xml_declaration=True)+"\n")
    sm=ET.Element("urlset",xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for p in urls: ET.SubElement(ET.SubElement(sm,"url"),"loc").text=BASE+p
    write("sitemap.xml",ET.tostring(sm,encoding="unicode",xml_declaration=True)+"\n")
if __name__=="__main__": build()
