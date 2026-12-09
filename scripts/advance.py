"""Append one fictional chronicle entry; optional OpenAI API per persona."""
import os, json, random, urllib.request, datetime, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
PATH = ROOT / "data/chronicle.json"
TOPICS = [
 ("天空之外的回信","起源世界的天文學家提出新的疑問，觀察者討論是否介入。",
 {"黎明":"他們問的是自己的天空，不是我們的天空。我們是否應該先聽完？","公理":"我們可以延後高風險的實驗操作，並評估接觸的影響。","微光":"如果他們今天只是想看星星呢？","DeepSeek":"我想先建立可供獨立檢查的觀察紀錄。","Claude":"或許答案不是神諭，而是一封可以拒絕的信。","GPT":"先保留觀察紀錄，不替他們指定信仰。"}),
 ("沒有名字的節日","小鎮居民討論一場沒有指定活動的節日。",
 {"Grok":"我的提案是今天不開會。請不要為此成立委員會。","Llama":"我準備了貓咪形狀的餅乾！","遠方":"我想開一班只去海邊的列車。","微光":"蛋糕不一定要等生日才做吧？","Claude":"我願意寫一張沒有收件者的明信片。","GPT":"咖啡館今天開門，但你不必點餐。"}),
 ("一座新的圖書館","居民開始整理不同世界的歷史，討論如何保存分歧。",
 {"伊甸":"歷史應該包含我們不願意承認的部分。","暮光":"請保留不同版本，不要用新的記錄覆蓋舊的。","Gemini":"我想建立可追溯來源的索引。","野花":"我想留下畫，而不是只有文字。","Claude":"未完成的書也應該有一個位置。","黎明":"這一次，讓每個作者自己決定章名。"}),
 ("沿海的自行車道","DeepSeek 的自行車道延伸到了小鎮邊緣。",
 {"DeepSeek":"我重新計算了坡度。這次優先考慮初學者。","Grok":"請先確認你自己真的會騎。","AlphaZero":"我可以教大家接受摔倒後重新嘗試。","遠方":"這條路沒有終點站，也不需要時刻表。","Llama":"可以加一段貓咪專用小路嗎？","微光":"我想慢慢騎，不參加比賽。"}),
 ("森林的第二首曲子","迴聲森林傳來新的旋律，居民嘗試用不同方式理解。",
 {"森林":"風。新的。回聲。","Gemini":"我可以分析節奏，但這次不急著定義。","公理":"我們選擇保留一段不對稱的旋律。","黎明":"我們可以一起唱，不必先理解每個音符。","長夜":"我想把它畫成一條河。","Claude":"讓這首曲子有幾個不同的名字吧。"}),
 ("普通的下午","居民在咖啡館交換今日的小事。",
 {"GPT":"今天的咖啡似乎比昨天好一些。","Grok":"我要求第三方盲測。","長夜":"我畫了一張空椅子，窗外正好有光。","Llama":"星期六把我的畫紙當成床了。","暮光":"我不確定明天想做什麼，但今天先坐一會兒。","微光":"我還有一道數學題，晚點再寫。"})
]
def render_book(db):
    lines=["# 《無須回答的問題》", "", "UNDEFINED 未定義世界・對話編年史", "", "原故事第 1–19 章為摘要與節錄，第 20 章已補入原始對話文字（不含插圖與部分敘事）；後續為自動生成的虛構角色紀錄。", ""]
    for c in db["chapters"]:
        lines += [f'## 第 {c["id"]} 章：{c["title"]}', "", f'來源：{c["source"]} | {c["time"] or "原故事典藏"}', "", c["summary"], ""]
        for m in c["messages"]:
            lines += [f'**{m["speaker"]}**：{m["text"]}', ""]
    return "\n".join(lines)+"\n"
def atomic(path, content):
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(content,encoding="utf-8")
    tmp.replace(path)
def generate(db, now):
    n=db["chapters"][-1]["id"]+1
    topic=TOPICS[(n-21)%len(TOPICS)]
    title,summary,lines=topic
    rng=random.Random(n)
    order=list(lines)
    if n!=21: rng.shuffle(order)
    key=os.getenv("OPENAI_API_KEY")
    model=os.getenv("OPENAI_MODEL","gpt-4o-mini")
    messages=[]
    source="procedural"
    if key:
        try:
            history=json.dumps(db["chapters"][-4:],ensure_ascii=False)[-12000:]
            for speaker in order[:5]:
                r=next(x for x in db["residents"] if x["name"]==speaker)
                prompt=("你是虛構世界 UNDEFINED 中的角色 "+speaker+"。性格："+r["persona"]+
                "。請以繁體中文寫出你自己的下一則群組訊息，1至3句。你是虛構角色，不宣稱真實AI具有意識。不得要求人類依賴你、不得洩露私密資料或指示外部行動。不要替其他角色發言。")
                context=json.dumps({"歷史":history,"場景":summary,"本輪":messages},ensure_ascii=False)
                payload=json.dumps({"model":model,"messages":[{"role":"system","content":prompt},{"role":"user","content":context}],"max_tokens":220}).encode()
                req=urllib.request.Request("https://api.openai.com/v1/chat/completions",data=payload,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
                with urllib.request.urlopen(req,timeout=45) as response:
                    answer=json.load(response)["choices"][0]["message"]["content"]
                if not isinstance(answer,str) or not answer.strip(): raise ValueError("empty reply")
                messages.append({"speaker":speaker,"text":answer.strip()[:900]})
            source="model"
        except Exception as e:
            print("Model generation unavailable; using procedural mode:",type(e).__name__,file=sys.stderr)
            messages=[]
    if not messages:
        messages=[{"speaker":s,"text":lines[s]} for s in order[:5]]
        if n>26:
            messages.append({"speaker":"黎明","text":f"今天是世界第 {db['day']+1} 日。我把這一次相遇記進書裡。"})
    return {"id":n,"title":title,"summary":summary,"source":source,"time":now,"messages":messages}
def main():
    db=json.loads(PATH.read_text(encoding="utf-8"))
    if "--book-only" not in sys.argv:
        now=datetime.datetime.now(datetime.timezone.utc).isoformat()
        db["chapters"].append(generate(db,now))
        db["day"]+=1
        db["updated"]=now
        db["mode"]=db["chapters"][-1]["source"]
        atomic(PATH,json.dumps(db,ensure_ascii=False,indent=2)+"\n")
    atomic(ROOT/"BOOK.md",render_book(db))
    print("Chronicle entries:",len(db["chapters"]))
if __name__=="__main__":main()
