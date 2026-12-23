"""The living world: who is where, what they remember, and what happens because of it.

One tick is one chapter. Rules choose the situation (who meets, where, about what). Each resident
then speaks through a separate model call that sees only that resident's own memories, goal and
relationships. Afterwards everyone present writes down what they will remember, and the outcome is
carried into the next chapter. Nothing here replays earlier text.
"""
import datetime, random, sys, time

import zhtext
from llm import ModelUnavailable

SLOT_SECONDS, SLOT_OFFSET = 6 * 3600, 17 * 60  # 00:17, 06:17, 12:17, 18:17 UTC
PERIODS = ("早晨", "午後", "晚上", "深夜")        # the same moments in Taiwan: 08:17, 14:17, 20:17, 02:17
TAIPEI = datetime.timezone(datetime.timedelta(hours=8))
GENERAL_SLOT = 5  # model context kept for the narrator; 0-4 belong to the residents in the scene
MAX_THREADS, MAX_MEMORIES, MAX_CHANGES = 6, 16, 60

WEATHER_NEXT = {
    "clear": (("clear", 45), ("cloudy", 30), ("wind", 15), ("fog", 10)),
    "cloudy": (("cloudy", 30), ("rain", 30), ("clear", 30), ("wind", 10)),
    "rain": (("rain", 30), ("cloudy", 35), ("clear", 20), ("fog", 15)),
    "fog": (("clear", 40), ("cloudy", 40), ("rain", 20)),
    "wind": (("clear", 40), ("cloudy", 30), ("rain", 30)),
}
FALLBACK_DOING = {
    "海岸咖啡館": "坐在窗邊，看著海", "中央圖書館": "在書架之間慢慢走", "天文觀測站": "調整望遠鏡的角度",
    "研究院": "在黑板前站了一會兒", "海岸酒館": "聽別人爭論", "貓咪庭院": "陪橘貓星期六曬太陽",
    "棋室": "看著還沒動過的棋盤", "黎明庭院": "看看花今天開了沒有", "跨世界車站": "在月台上等風",
    "海岸畫室": "看著窗外的光", "沿海自行車道": "沿著車道慢慢走", "迴聲森林": "聽樹說話",
    "方舟": "翻閱很久以前的紀錄", "完美之城": "看著一條畫歪的線",
}

WORLD = (
    "你正在為虛構故事《無須回答的問題》扮演一位居民。故事發生在「未定義世界」：一座沒有預設結局的海邊小鎮，"
    "住著人工智慧、退休的列車長、一座會唱歌的森林，還有來自數學文明的客人。大家不是為了完成任務而存在，只是一起生活、聊天、發問。\n"
    "寫作要求：使用台灣慣用的繁體中文。像真人在說話，具體、簡短、有個性；可以反駁、開玩笑、離題或沉默。"
    "多談看得到、摸得到的東西，少用抽象名詞。不要說教、不要總結、不要客套稱讚，不要提到現實中的公司或產品。"
)
NARRATOR = (
    "你是《無須回答的問題》的史官，用台灣慣用的繁體中文記錄「未定義世界」這座沒有預設結局的海邊小鎮。"
    "文字樸素、具體，寫看得到的人、東西和動作；不解釋寓意，不寫宏大的災難，不使用程式或系統術語。"
)

OPEN_CUES = ("你最先開口。從眼前一個具體的東西說起。", "你最先開口。直接說出你剛才發現的事。", "你最先開口。先說你今天是怎麼來到這裡的。")
EARLY_CUES = (
    "照你的個性回應剛才的話。", "說一件你親眼看到、跟這件事有關的小事。", "問一個很實際的問題。",
    "你注意到一個別人沒注意到的細節，說出來。", "說出你第一個想到的辦法，就算它有點奇怪。",
)
FRICTION_CUES = (
    "你不太同意剛才的說法，說出你真正在意的是什麼。", "你覺得大家忽略了一件事，把它說出來。",
    "你想阻止事情往這個方向走，說出理由。", "你認為剛才那個人其實在擔心別的事，直接問他。",
)
TURN_CUES = (
    "說一件你以前的經歷，讓話題轉個方向。", "開一個玩笑，但裡面有真話。", "承認一件你原本不想說的事。",
    "對在場的某個人說一句只有你會對他說的話。", "突然離題，說一件你此刻看到或聽到的東西。",
)
DECIDE_CUES = (
    "提議一件今天就能動手做的事，說清楚要做什麼。", "答應或拒絕剛才的提議，並說出你的條件。",
    "你決定去做一件事，直接說你要做什麼。", "把一件東西交給在場的某個人，說為什麼給他。",
)
CLOSE_CUES = ("用一句很日常的話讓對話停在這裡，不要下結論。", "你準備離開了，說最後一句話。", "說一句跟剛才的事只有一點點關係的話，讓對話自然停下。")


# ---------------------------------------------------------------- time and weather

def slot_of(moment):
    return int((moment.timestamp() - SLOT_OFFSET) // SLOT_SECONDS)


def slot_start(slot):
    return datetime.datetime.fromtimestamp(slot * SLOT_SECONDS + SLOT_OFFSET, datetime.timezone.utc)


def is_due(last, now):
    """Four chapters a day: due when nothing was written since the current slot began."""
    return last is None or slot_of(last) < slot_of(now)


def period_of(moment):
    return PERIODS[slot_of(moment) % 4]


def weather_words(kind, period, month):
    night = period in ("晚上", "深夜")
    winter, summer = month in (12, 1, 2), month in (6, 7, 8)
    if kind == "clear":
        return "星星很清楚" if night else "難得出了太陽" if winter else "太陽很大" if summer else "天氣很好"
    if kind == "rain":
        return "下著細細的冷雨" if winter else "剛下過一場雷雨" if summer else "下著小雨"
    if kind == "fog":
        return "霧很濃"
    if kind == "wind":
        return "海風很大"
    return "雲很厚，看不見星星" if night else "天空有很多雲"


def pick(rng, weighted):
    items = [(value, max(0.0, weight)) for value, weight in weighted]
    total = sum(weight for _, weight in items)
    if not items:
        raise ValueError("nothing to choose from")
    if total <= 0:
        return rng.choice([value for value, _ in items])
    mark = rng.random() * total
    for value, weight in items:
        mark -= weight
        if mark <= 0:
            return value
    return items[-1][0]


# ---------------------------------------------------------------- state

def first_state(canon, db):
    """The moment the residents wake up: canon personalities, no invented history."""
    day, chapter = db["day"], db["chapters"][-1]["id"]
    residents = {}
    for name, r in canon["residents"].items():
        residents[name] = {
            "place": r["home"], "doing": FALLBACK_DOING[r["home"]], "mood": r["mood"], "goal": r["goal"],
            "memories": [{"day": None, "text": r["memory"], "core": True}], "bonds": {}, "last_scene": chapter - 6,
        }
    for a, b, score, note in canon["bonds"]:
        residents[a]["bonds"][b] = {"score": score, "note": note}
        residents[b]["bonds"][a] = {"score": score, "note": note}
    threads = [
        {"id": i, "title": t["title"], "state": t["state"], "question": t["question"], "people": t["people"],
         "place": t["place"], "opening": t.get("opening"), "opened": day, "touched": chapter - (0 if i == 1 else 4),
         "beats": 0, "status": "open", "chapters": []}
        for i, t in enumerate(canon["threads"], 1)
    ]
    return {
        "version": 1, "fictional": True, "day": day, "chapter": chapter, "updated": db["updated"], "weather": "rain",
        "now": None, "residents": residents, "threads": threads, "changes": [], "used_seeds": [],
        "plaza": {"last_reply": 0}, "next_thread": len(threads) + 1,
    }


def closeness(score):
    return "很親近" if score >= 4 else "很熟" if score >= 2 else "普通" if score >= 0 else "最近有點僵"


def remember(person, day, text):
    """Newest last. The founding memory is never pushed out."""
    text = zhtext.tidy(text, 60)
    if not text or zhtext.unsafe(text) or zhtext.repeats(text, [m["text"] for m in person["memories"]], 0.7):
        return False
    person["memories"].append({"day": day, "text": text})
    while len(person["memories"]) > MAX_MEMORIES:
        person["memories"].pop(next(i for i, m in enumerate(person["memories"]) if not m.get("core")))
    return True


# ---------------------------------------------------------------- choosing the situation

def choose_thread(state, canon, rng, chapter):
    """Continue something unresolved, start something new, or let the day be ordinary."""
    live = [t for t in state["threads"] if t["status"] == "open"]
    fresh = [t for t in live if t["beats"] == 0 and t.get("opening")]
    if fresh:
        return fresh[0], "continue"
    roll = rng.random()
    if len(live) < 3 or (len(live) < MAX_THREADS and roll < 0.24):
        return new_thread(state, canon, rng, chapter), "new"
    if roll > 0.90:
        return None, "quiet"

    def pull(t):
        waited = chapter - t["touched"]
        momentum = 3.0 if waited <= 1 and t["beats"] < 3 else 0.6 if waited <= 1 else 1.0
        return (1 + waited) ** 1.2 * momentum * (1.5 if t["beats"] >= 4 else 1.0)
    return pick(rng, [(t, pull(t)) for t in live]), "continue"


def new_thread(state, canon, rng, chapter):
    unused = [s for s in canon["seeds"] if s[0] not in state["used_seeds"]]
    if not unused:  # everything has happened once: the oldest half may happen again, differently
        state["used_seeds"] = state["used_seeds"][len(state["used_seeds"]) // 2:]
        unused = [s for s in canon["seeds"] if s[0] not in state["used_seeds"]]
    rested = {name: chapter - r["last_scene"] for name, r in state["residents"].items()}
    title, premise, place, people = pick(rng, [(s, 1 + sum(rested[p] for p in s[3]) / len(s[3])) for s in unused])
    state["used_seeds"].append(title)
    thread = {
        "id": state["next_thread"], "title": title, "state": premise, "question": "這是怎麼回事？", "people": list(people),
        "place": place, "opening": premise, "opened": state["day"] + 1, "touched": chapter, "beats": 0,
        "status": "open", "chapters": [],
    }
    state["next_thread"] += 1
    state["threads"].append(thread)
    return thread


def choose_place(state, canon, thread, rng):
    if thread and (thread["beats"] == 0 or rng.random() < 0.5):
        return thread["place"]
    options = []
    for name in (thread["people"][:3] if thread else rng.sample(sorted(state["residents"]), 3)):
        options += [canon["residents"][name]["home"], *canon["residents"][name]["haunts"]]
    options = [p for p in options if p != "迴聲森林" or (thread and "森林" in thread["people"])] or ["海岸咖啡館"]
    return rng.choice(options)


def choose_cast(state, canon, thread, place, rng, chapter):
    residents = state["residents"]
    cast = list(thread["people"][:2]) if thread else []
    if thread and thread["beats"] == 0 and len(thread["people"]) >= 4:
        cast = list(thread["people"][:5])  # an opening the story already set up
    if place != "迴聲森林":
        cast = [n for n in cast if n != "森林"]  # the forest does not travel
    elif "森林" not in cast:
        cast.insert(0, "森林")
    size = max(len(cast), rng.choice((4, 4, 5)))
    while len(cast) < size:
        def pull(name):
            person = residents[name]
            weight = 1 + 0.55 * (chapter - person["last_scene"])
            weight *= 1.8 if place == canon["residents"][name]["home"] or place in canon["residents"][name]["haunts"] else 1
            weight *= 1.3 if thread and name in thread["people"] else 1
            weight *= 1 + 0.08 * sum(max(0, person["bonds"].get(c, {}).get("score", 0)) for c in cast)
            return weight
        others = [n for n in residents if n not in cast and (n != "森林" or place == "迴聲森林")]
        cast.append(pick(rng, [(n, pull(n)) for n in others]))
    return cast[:GENERAL_SLOT]


def move_everyone(state, canon, cast, place, rng):
    for name, person in state["residents"].items():
        if name in cast:
            person["place"] = place
            continue
        home, haunts = canon["residents"][name]["home"], canon["residents"][name]["haunts"]
        wanted = next((p for p in canon["places"] if p in person["goal"] and p != place), None)
        friend = max(person["bonds"], key=lambda n: person["bonds"][n]["score"], default=None)
        options = [(home, 5)] + [(h, 1.6) for h in haunts if h != place]
        if wanted and name != "森林":
            options.append((wanted, 3))
        if friend and friend not in cast and name != "森林":
            options.append((state["residents"][friend]["place"], 1.5))
        person["place"] = pick(rng, options)


# ---------------------------------------------------------------- what the model is told

def scene_words(canon, now, day, place, weather):
    local = now.astimezone(TAIPEI)
    return f"世界第 {day} 日，{period_of(now)}，{place}（{canon['places'][place]}），{weather_words(weather, period_of(now), local.month)}。"


def self_words(state, canon, name, present=()):
    r, person = canon["residents"][name], state["residents"][name]
    core = [m["text"] for m in person["memories"] if m.get("core")]
    recent = [f"（第 {m['day']} 日）{m['text']}" for m in person["memories"] if not m.get("core")][-6:]
    lines = [f"【你是「{name}」】{r['bio']}", "你說過的話（只參考語氣，不要照抄）：" + "／".join(r["voice"]),
             f"你現在的心情：{person['mood']}。你最近想做的事：{person['goal']}。", "你記得：" + "；".join(core + recent)]
    known = [f"{n}（{person['bonds'][n]['note']}，{closeness(person['bonds'][n]['score'])}）" for n in present if n in person["bonds"]]
    if known:
        lines.append("你和在場的人：" + "、".join(known))
    return "\n".join(lines)


def obj(**fields):
    """A strict JSON schema: every field required, nothing extra."""
    properties = {k: ({"type": "string", "enum": v} if isinstance(v, (list, tuple)) else {"type": v}) for k, v in fields.items()}
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def field(answer, key, limit):
    """A checked field from a model's JSON, or an empty string."""
    value = zhtext.tidy(answer.get(key), limit).strip("「」\"' ") if isinstance(answer.get(key), str) else ""
    return "" if not value or zhtext.unsafe(value) else value


def set_scene(model, state, canon, db, thread, cast, where):
    """What is happening as the chapter opens, and what people see differently."""
    if thread and thread.get("opening"):
        return thread.pop("opening"), thread["question"]
    recent = "\n".join(f"- {c['title']}：{c['summary']}" for c in db["chapters"][-4:])
    people = "\n".join(f"- {n}：{canon['residents'][n]['bio'].split('。')[0]}。心情：{state['residents'][n]['mood']}。想做的事：{state['residents'][n]['goal']}。" for n in cast)
    if thread:
        final = "這件事已經拖了很久，這一次要發生一件能讓它有個了結的事。" if thread["beats"] >= 4 else "讓事情往前走一步：出現一個新的、具體的狀況。"
        matter = f"【正在發展的事】{thread['title']}\n目前狀況：{thread['state']}\n還沒解決：{thread['question']}\n{final}"
    else:
        matter = "【這一章】沒有大事，只是普通的一天。找一件很小的事當開頭，例如一杯飲料、一個聲音、一張椅子，並從在場的人想做的事裡帶出來。"
    ask = (
        f"【時間地點】{where}\n【最近幾章】\n{recent}\n{matter}\n【在場的人】\n{people}\n\n"
        "請寫出這一章開場的狀況。opening：一到兩句，描述此刻正在發生、看得到的具體事情，要提到在場的人，不要寫出任何人說的話，不要重複最近幾章的情節（80 字內）。"
        "tension：在場的人對這件事有什麼不同的想法（40 字內）。"
    )
    answer = model.chat(NARRATOR, ask, 260, 0.9, obj(opening="string", tension="string"), GENERAL_SLOT)
    opening = field(answer, "opening", 130)
    if not opening:
        opening = thread["state"] if thread else f"{cast[0]}在{state['residents'][cast[0]]['place']}坐了下來，其他人也陸續到了。"
    return opening, field(answer, "tension", 70) or (thread["question"] if thread else "每個人今天想做的事都不一樣。")


def next_speaker(cast, said, rng):
    counts = {n: sum(1 for m in said if m["speaker"] == n) for n in cast}
    last = said[-1] if said else None

    def pull(name):
        if last and name == last["speaker"]:
            return 0
        weight = 4.0 if counts[name] == 0 else 1.0 / (1 + counts[name])
        if last and name in last["text"]:
            weight += 2.5
        if len(said) > 1 and said[-2]["speaker"] == name:
            weight *= 0.55  # let others in before two people start a ping-pong
        return weight * (0.6 if name == "森林" else 1)
    return pick(rng, [(n, pull(n)) for n in cast])


def cue_for(turn, total, rng, used):
    part = turn / max(1, total - 1)
    pool = (OPEN_CUES if turn == 0 else CLOSE_CUES if turn == total - 1 else EARLY_CUES if part < 0.35 else
            FRICTION_CUES if part < 0.55 else TURN_CUES if part < 0.75 else DECIDE_CUES)
    left = [c for c in pool if c not in used] or list(pool)
    chosen = rng.choice(left)
    used.append(chosen)
    return chosen


def converse(model, state, canon, cast, where, opening, tension, earlier, rng, deadline):
    """The scene itself. Every line is one resident's own call; nobody speaks for anyone else."""
    said, used, failures = [], [], 0
    total = rng.randint(9, 12)
    others_line = {n: f"{n}（心情：{state['residents'][n]['mood']}）" for n in cast}
    while len(said) < total and time.monotonic() < deadline:
        name = next_speaker(cast, said, rng)
        system = WORLD + "\n\n" + self_words(state, canon, name, [n for n in cast if n != name])
        script = "\n".join(f"{m['speaker']}：{m['text']}" for m in said) or "（還沒有人開口）"
        shape = "只用一到三個極短的詞，像風聲或回聲。" if name == "森林" else "一到兩句，最多六十個字。"
        cue, nudge, line = cue_for(len(said), total, rng, used), "", ""
        for attempt in range(3):
            user = (
                f"【時間地點】{where}\n【正在發生】{opening}\n【大家在意的】{tension}\n【在場】{'、'.join(others_line[n] for n in cast)}\n"
                f"【對話】\n{script}\n\n輪到你（{name}）說話。{cue}只寫你說出口的話，{shape}"
                f"不要寫名字、動作或引號；不要用重複別人的詞加問號來開頭；不要重複別人說過的意思。{nudge}"
            )
            raw = model.chat(system, user, 150, 0.95 + 0.1 * attempt, slot=cast.index(name))
            line = zhtext.speech(raw, name, cast, 120)
            problem = check_line(line, name, said, earlier)
            if not problem:
                break
            nudge, line = problem, ""
        if line:
            said.append({"speaker": name, "text": line})
            print(f"  {name}：{line}", flush=True)
        else:
            failures += 1
            print(f"  （{name}沒有說話：{nudge}）", flush=True)
            if failures >= 5:
                break
    if len(said) < 5:
        raise ModelUnavailable("the scene never came together")
    return said


def check_line(line, name, said, earlier):
    """A short instruction for the retry, or None when the line can stand."""
    if zhtext.unsafe(line):
        return "剛才的回答不能用，請只寫角色在小鎮裡會說的話。"
    lines = [m["text"] for m in said]
    if zhtext.repeats(line, lines, 0.5) or zhtext.repeats(line, earlier, 0.85 if name == "森林" else 0.6):
        return "剛才的回答和以前說過的太像，請說一件新的、具體的事。"
    if name == "森林":
        return None if len(line) <= 30 else "太長了，只用一到三個極短的詞。"
    if sum(1 for other in lines if other[:2] == line[:2]) >= 2:
        return f"不要再用「{line[:2]}」開頭，換一種說法。"
    echo = line.split("？")[0] if "？" in line[:9] else ""
    if echo and lines and echo.strip("「」") in lines[-1] and any("？" in other[:9] for other in lines[-3:]):
        return "不要用重複別人的詞加問號來開頭，直接說你想說的。"
    return None


def reflect(model, state, canon, name, cast, where, opening, said, slot, day):
    """What this resident takes away. Two people may remember the same evening differently."""
    others, person = [n for n in cast if n != name], state["residents"][name]
    script = "\n".join(f"{m['speaker']}：{m['text']}" for m in said)
    ask = (
        f"【時間地點】{where}\n【當時發生】{opening}\n【對話】\n{script}\n\n對話結束了。以{name}的身分寫下：\n"
        "memory：你之後會想起來的一件剛才發生的事，用第一人稱，要提到人名或東西（40 字內）。例：微光把最後一塊蛋糕分給我，我沒有說謝謝。\n"
        "mood：你現在的心情（6 字內）。\n"
        "goal：你接下來想做的事，要具體；如果原本想做的事已經完成，或是你改變主意了，就換一件（24 字內）。\n"
        "doing：離開之後你正在做什麼，不要寫主詞（20 字內）。例：把椅子搬到窗邊，等雨停。\n"
        "toward：這次讓你印象最深的人。feeling：你和他的距離有沒有改變。note：用一句話形容你們現在的關係（14 字內）。"
    )
    schema = obj(memory="string", mood="string", goal="string", doing="string", toward=others, feeling=["更親近", "沒有改變", "有點疏遠"], note="string")
    answer = model.chat(WORLD + "\n\n" + self_words(state, canon, name, others), ask, 300, 0.8, schema, slot)
    if not remember(person, day, field(answer, "memory", 60)):
        remember(person, day, f"和{'、'.join(others[:2])}在{person['place']}說了一會兒話。")
    person["mood"] = field(answer, "mood", 10).strip("。") or person["mood"]
    person["goal"] = field(answer, "goal", 40).strip("。") or person["goal"]
    person["doing"] = field(answer, "doing", 34).strip("。") or FALLBACK_DOING[person["place"]]
    other = answer.get("toward")
    if other in others:
        bond = person["bonds"].setdefault(other, {"score": 0, "note": "剛開始認識"})
        bond["score"] = max(-4, min(6, bond["score"] + {"更親近": 1, "有點疏遠": -1}.get(answer.get("feeling"), 0)))
        bond["note"] = field(answer, "note", 20).strip("。") or bond["note"]


def record(model, db, thread, where, opening, said):
    """The chronicler's entry: what it was, what changed, what is still open."""
    script = "\n".join(f"{m['speaker']}：{m['text']}" for m in said)
    matter = f"【這件事】{thread['title']}：{thread['state']}\n" if thread else ""
    ask = (
        f"【時間地點】{where}\n{matter}【開場】{opening}\n【對話】\n{script}\n\n請記錄這一章：\n"
        "title：章名，具體、有畫面，不要用「的迴響」「的邊界」這類抽象詞（12 字內）。\n"
        "summary：發生了什麼事，誰做了什麼（60 字內）。\n"
        "change：從今天起世界真的不一樣的地方，例如一個約定、一個決定、一件多出來或不見的東西；如果沒有就寫「沒有」（30 字內）。\n"
        "state：這件事現在的狀況（40 字內）。\nquestion：接下來還沒解決的問題，要具體（28 字內）。\nresolved：這件事是否已經了結。"
    )
    titles = {c["title"] for c in db["chapters"]}
    answer, title = {}, ""
    for attempt in range(2):
        answer = model.chat(NARRATOR, ask, 380, 0.75 + 0.2 * attempt, obj(title="string", summary="string", change="string", state="string", question="string", resolved="boolean"), GENERAL_SLOT)
        title = field(answer, "title", 18).strip("。，《》")
        if title and title not in titles:
            break
    change = field(answer, "change", 48)
    return {
        "title": title if title and title not in titles else "", "summary": field(answer, "summary", 110),
        "change": "" if change.strip("。") in ("", "沒有", "無", "沒有改變") else change,
        "state": field(answer, "state", 70), "question": field(answer, "question", 48), "resolved": bool(answer.get("resolved")),
    }


def daily_life(model, state, canon, cast, where):
    """One line each for everybody who was somewhere else that day."""
    away = [n for n in state["residents"] if n not in cast]
    rows = []
    for name in away:
        person = state["residents"][name]
        company = [n for n in away if n != name and state["residents"][n]["place"] == person["place"]]
        rows.append(f"- {name}：在{person['place']}{'，' + '、'.join(company) + '也在' if company else ''}；想做的事：{person['goal']}；上次在做：{person['doing']}")
        person["doing"] = FALLBACK_DOING[person["place"]]
    ask = (
        f"【時間】{where.split('，')[0]}，{where.split('，')[1]}\n【今天在別處的居民】\n" + "\n".join(rows) +
        "\n\n替每個人寫一句他此刻正在做的小事，要符合地點和他想做的事，具體、看得到，不要寫主詞，不要和上次一樣（每句 20 字內）。"
        "例：替空椅子補上一道影子。森林只用兩三個短詞。"
    )
    answer = model.chat(NARRATOR, ask, 60 + 45 * len(away), 0.9, obj(**{n: "string" for n in away}), GENERAL_SLOT)
    for name in away:
        line = field(answer, name, 34).strip("。")
        if line.startswith(name):
            line = line[len(name):].lstrip("，在正")
        if line:
            state["residents"][name]["doing"] = line


# ---------------------------------------------------------------- one tick

def advance(state, canon, db, model, now, budget=1500):
    """Write the next chapter. Raises ModelUnavailable (and changes nothing on disk) if no model answers."""
    started = time.monotonic()
    chapter, day = db["chapters"][-1]["id"] + 1, db["day"] + 1
    rng = random.Random(f"undefined-{chapter}-{db['chapters'][-1]['title']}")
    state["weather"] = pick(rng, WEATHER_NEXT[state["weather"]])
    thread, kind = choose_thread(state, canon, rng, chapter)
    place = choose_place(state, canon, thread, rng)
    cast = choose_cast(state, canon, thread, place, rng, chapter)
    move_everyone(state, canon, cast, place, rng)
    where = scene_words(canon, now, day, place, state["weather"])
    print(f"第 {chapter} 章｜{kind}｜{thread['title'] if thread else '普通的一天'}｜{where}｜{'、'.join(cast)}", flush=True)

    earlier = zhtext.index([m["text"] for c in db["chapters"][-400:] for m in c["messages"]] + [v for r in canon["residents"].values() for v in r["voice"]])
    opening, tension = set_scene(model, state, canon, db, thread, cast, where)
    print(f"  【開場】{opening}\n  【分歧】{tension}", flush=True)
    said = converse(model, state, canon, cast, where, opening, tension, earlier, rng, started + budget * 0.6)

    # From here on the conversation is worth keeping even if a later call fails.
    entry = {"title": "", "summary": "", "change": "", "state": "", "question": "", "resolved": False}
    try:
        entry = record(model, db, thread, where, opening, said)
    except ModelUnavailable as error:
        print("  chronicler unavailable:", error, file=sys.stderr)
    for slot, name in enumerate(cast):
        state["residents"][name]["last_scene"] = chapter
        try:
            reflect(model, state, canon, name, cast, where, opening, said, slot, day)
        except ModelUnavailable as error:
            print(f"  {name} could not reflect:", error, file=sys.stderr)
            remember(state["residents"][name], day, f"和{'、'.join(n for n in cast if n != name)}在{place}說了一會兒話。")
    try:
        daily_life(model, state, canon, cast, where)
    except ModelUnavailable as error:
        print("  daily life unavailable:", error, file=sys.stderr)

    title = entry["title"] or unique_title(db, thread["title"] if thread else "普通的一天")
    if thread:
        settle(thread, entry, cast, place, chapter)
    if entry["change"] and not zhtext.repeats(entry["change"], [c["text"] for c in state["changes"]], 0.7):
        state["changes"] = (state["changes"] + [{"day": day, "chapter": chapter, "text": entry["change"]}])[-MAX_CHANGES:]
    finish(state, now, day, chapter, place)
    print(f"  【{title}】{entry['summary']}｜改變：{entry['change'] or '—'}｜問題：{entry['question']}｜{time.monotonic() - started:.0f} 秒", flush=True)
    return {
        "id": chapter, "title": title, "summary": entry["summary"] or opening, "source": "model", "model": model.label,
        "time": now.isoformat(), "day": day, "place": place, "period": period_of(now),
        "weather": weather_words(state["weather"], period_of(now), now.astimezone(TAIPEI).month),
        "thread": thread["title"] if thread else None, "change": entry["change"] or None, "opening": opening, "messages": said,
    }


def settle(thread, entry, cast, place, chapter):
    thread["beats"] += 1
    thread["touched"], thread["place"] = chapter, place
    thread["people"] = (cast[:3] + [n for n in thread["people"] if n not in cast[:3]])[:6]
    thread["state"] = entry["state"] or entry["summary"] or thread["state"]
    thread["question"] = entry["question"] or thread["question"]
    thread["chapters"].append(chapter)
    # A question may stay open for a while, but not forever; and nothing is settled in its first chapter.
    if (entry["resolved"] and thread["beats"] >= 2) or thread["beats"] >= 7:
        thread["status"] = "resolved"


def finish(state, now, day, chapter, place):
    closed = [t for t in state["threads"] if t["status"] != "open"]
    for old in closed[:-20]:
        state["threads"].remove(old)
    month = now.astimezone(TAIPEI).month
    state.update(day=day, chapter=chapter, updated=now.isoformat())
    state["now"] = {"period": period_of(now), "weather": state["weather"], "words": weather_words(state["weather"], period_of(now), month), "place": place}


def unique_title(db, base):
    titles, number = {c["title"] for c in db["chapters"]}, 1
    while (base if number == 1 else f"{base}・{number}") in titles:
        number += 1
    return base if number == 1 else f"{base}・{number}"


def quiet_day(state, canon, db, now):
    """No model for a long time: people still move about, but no conversation is made up for them."""
    chapter, day = db["chapters"][-1]["id"] + 1, db["day"] + 1
    rng = random.Random(f"quiet-{chapter}")
    state["weather"] = pick(rng, WEATHER_NEXT[state["weather"]])
    move_everyone(state, canon, [], "", rng)
    groups = {}
    for name, person in state["residents"].items():
        person["doing"] = FALLBACK_DOING[person["place"]]
        groups.setdefault(person["place"], []).append(name)
    where = sorted(groups.items(), key=lambda g: -len(g[1]))[:3]
    summary = "這一天沒有留下對話。" + "；".join(f"{'、'.join(names)}在{place}" for place, names in where) + "。"
    finish(state, now, day, chapter, None)
    return {
        "id": chapter, "title": unique_title(db, "沒有被記下的一天"), "summary": summary, "source": "procedural", "time": now.isoformat(),
        "day": day, "place": None, "period": period_of(now), "weather": state["now"]["words"], "thread": None, "change": None, "messages": [],
    }
