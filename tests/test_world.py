"""Run with: python -m unittest discover -s tests"""
import collections, copy, datetime, json, pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import advance, engine, zhtext
from fake_model import FakeModel
from llm import ModelUnavailable

UTC = datetime.timezone.utc
CANON = json.loads((ROOT / "data/canon.json").read_text(encoding="utf-8"))
ARCHIVE = json.loads((ROOT / "data/chronicle.json").read_text(encoding="utf-8"))
ARCHIVE["chapters"] = [c for c in ARCHIVE["chapters"] if c["id"] <= 54]
ARCHIVE.update(day=1234, updated=ARCHIVE["chapters"][-1]["time"])


def world():
    db = copy.deepcopy(ARCHIVE)
    return db, engine.first_state(CANON, db)


def run(ticks, bad=0.0, seed=1):
    db, state = world()
    now, model = datetime.datetime(2026, 12, 24, 0, 20, tzinfo=UTC), FakeModel(seed, bad)
    for _ in range(ticks):
        advance.step(db, state, CANON, now, model)
        now += datetime.timedelta(hours=6)
    return db, state


class Beginning(unittest.TestCase):
    def test_the_loop_is_described_as_it_really_was(self):
        db, state = world()
        self.assertIn("從第二十一章到第五十四章，整整三十四章", state["threads"][0]["opening"])
        db["chapters"].append({**db["chapters"][-1], "id": 55})
        state = engine.first_state(CANON, db)
        self.assertIn("從第二十一章到第五十五章，整整三十五章", state["threads"][0]["opening"])
        self.assertEqual([engine.numeral(n) for n in (9, 10, 11, 20, 21, 40, 99)], ["九", "十", "十一", "二十", "二十一", "四十", "九十九"])


class Schedule(unittest.TestCase):
    def test_four_slots_a_day(self):
        at = lambda h, m: datetime.datetime(2026, 12, 24, h, m, tzinfo=UTC)
        self.assertFalse(engine.is_due(at(0, 30), at(6, 16)))
        self.assertTrue(engine.is_due(at(0, 30), at(6, 17)))
        self.assertTrue(engine.is_due(at(0, 16), at(0, 18)))
        self.assertEqual([engine.period_of(at(h, 20)) for h in (0, 6, 12, 18)], ["早晨", "午後", "晚上", "深夜"])

    def test_late_run_does_not_shift_later_ones(self):
        late, due = datetime.datetime(2026, 12, 24, 5, 50, tzinfo=UTC), datetime.datetime(2026, 12, 24, 6, 20, tzinfo=UTC)
        self.assertTrue(engine.is_due(late, due))


class World(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db, cls.state = run(200)
        cls.new = cls.db["chapters"][54:]

    def test_first_new_chapter_notices_the_loop(self):
        first = self.new[0]
        self.assertEqual((first["id"], first["thread"]), (55, "重複的日子"))
        self.assertEqual({m["speaker"] for m in first["messages"]} & {"黎明", "暮光", "DeepSeek", "Grok", "微光"}, {m["speaker"] for m in first["messages"]})

    def test_never_replays(self):
        lines = [m["text"] for c in self.new for m in c["messages"]]
        self.assertGreater(len(set(lines)) / len(lines), 0.995)
        titles = [c["title"] for c in self.new]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertFalse({c["title"] for c in ARCHIVE["chapters"]} & set(titles))

    def test_everyone_takes_part(self):
        seen = collections.Counter(s for c in self.new for s in {m["speaker"] for m in c["messages"]})
        self.assertEqual(set(seen), set(CANON["residents"]))
        self.assertGreaterEqual(min(seen[n] for n in seen if n != "森林"), 20)
        self.assertGreaterEqual(seen["森林"], 5)

    def test_state_stays_bounded_and_valid(self):
        self.assertLessEqual(sum(t["status"] == "open" for t in self.state["threads"]), engine.MAX_THREADS)
        self.assertLessEqual(len(self.state["threads"]), engine.MAX_THREADS + 20)
        self.assertLessEqual(len(self.state["changes"]), engine.MAX_CHANGES)
        for name, person in self.state["residents"].items():
            self.assertIn(person["place"], CANON["places"])
            self.assertLessEqual(len(person["memories"]), engine.MAX_MEMORIES)
            self.assertTrue(person["memories"][0].get("core"), name)
            self.assertTrue(person["doing"] and person["goal"] and person["mood"])
            self.assertTrue(all(-4 <= b["score"] <= 6 and other != name for other, b in person["bonds"].items()))
        self.assertLess(len(json.dumps(self.state, ensure_ascii=False).encode()), 120_000)

    def test_threads_move_and_end(self):
        chapters = collections.Counter(c["thread"] for c in self.new)
        self.assertGreater(len(chapters), 25)
        self.assertLessEqual(max(n for t, n in chapters.items() if t), 14)
        self.assertGreater(chapters[None], 5)
        planted = {s[0] for s in CANON["seeds"]} | {t["title"] for t in CANON["threads"]}
        self.assertGreater(len([t for t in chapters if t and t not in planted]), 8)  # the world's own events

    def test_forest_stays_home(self):
        for c in self.new:
            present = {m["speaker"] for m in c["messages"]}
            if "森林" in present:
                self.assertEqual(c["place"], "迴聲森林")
        self.assertEqual(self.state["residents"]["森林"]["place"], "迴聲森林")

    def test_map_matches_what_people_are_doing(self):
        for name, person in self.state["residents"].items():
            named = engine.place_named(CANON, person["doing"], person["place"])
            if named and name != "森林":
                self.assertEqual(person["place"], named, name)
        self.assertEqual(engine.place_named(CANON, "走在沙灘上，聽浪聲"), "沿海自行車道")
        self.assertEqual(engine.place_named(CANON, "把書帶回圖書館，再去海邊"), "中央圖書館")
        self.assertIsNone(engine.place_named(CANON, "想一想昨天的事"))
        self.assertEqual(engine.place_named(CANON, "在庭院確認明天的森林行程", "跨世界車站"), "黎明庭院")
        self.assertEqual(engine.place_named(CANON, "在庭院裡寫故事", "貓咪庭院"), "貓咪庭院")

    def test_night_stories_happen_at_night(self):
        import random
        when = {s[0]: s[5] for s in CANON["seeds"] if len(s) == 6}
        met = set()
        for n in range(1200):
            db, state = world()
            state["weather"], period = "rain", engine.PERIODS[n % 4]
            thread = engine.new_thread(FakeModel(n, fail_after=0), state, CANON, db, random.Random(n), 55, period)
            rule = when.get(thread["title"], {})
            self.assertIn(period, rule.get("period", engine.PERIODS))
            self.assertEqual(state["weather"], rule.get("weather", "rain"))
            met.add(thread["title"])
        self.assertTrue(set(when) <= met)

    def test_book_and_day_keep_step(self):
        self.assertEqual(self.db["day"], 1434)
        self.assertEqual([c["id"] for c in self.db["chapters"]], list(range(1, 255)))
        self.assertIn("## 第 254 章", advance.render_book(self.db))


class Trouble(unittest.TestCase):
    def test_bad_answers_never_reach_the_page(self):
        db, state = run(40, bad=0.35, seed=5)
        for c in db["chapters"][54:]:
            self.assertGreaterEqual(len(c["messages"]), 5)
            for text in [c["title"], c["summary"], *(m["text"] for m in c["messages"])]:
                self.assertIsNone(zhtext.unsafe(text), text)
        for person in state["residents"].values():
            self.assertTrue(all(zhtext.unsafe(m["text"]) is None for m in person["memories"]))

    def test_no_model_means_no_invented_dialogue(self):
        db, state = world()
        with self.assertRaises(ModelUnavailable):
            advance.step(db, state, CANON, datetime.datetime.now(UTC), FakeModel(fail_after=2))
        self.assertEqual(len(db["chapters"]), 54)

    def test_conversation_survives_a_late_failure(self):
        db, state = world()
        chapter = advance.step(db, state, CANON, datetime.datetime.now(UTC), FakeModel(3, fail_after=20))
        self.assertGreaterEqual(len(chapter["messages"]), 9)
        self.assertEqual(len(chapter["minds"]), len({m["speaker"] for m in chapter["messages"]}))
        self.assertTrue(chapter["title"] and chapter["summary"])

    def test_quiet_day_is_honest(self):
        db, state = world()
        chapter = advance.step(db, state, CANON, datetime.datetime.now(UTC))
        self.assertEqual((chapter["source"], chapter["messages"]), ("procedural", []))
        self.assertIn("沒有留下對話", chapter["summary"])


class Thoughts(unittest.TestCase):
    def thought(self, text):
        class One:
            def chat(self, *args, **options):
                return text
        db, state = world()
        return engine.intend(One(), CANON, state, "黎明", ["黎明", "Grok"], "", 0)

    def test_private_thoughts_hold_no_dialogue(self):
        self.assertEqual(self.thought("心裡話：我希望大家別急著修。「大家都不打算動嗎？"), "我希望大家別急著修。")
        self.assertEqual(self.thought("（心裡想著：希望燈一直熄著。）「看來大家都不打算修電了。"), "希望燈一直熄著。")
        self.assertEqual(self.thought("：我希望大家先坐下來。"), "我希望大家先坐下來。")
        self.assertEqual(self.thought("我希望「重複」這件事能停下來。"), "我希望「重複」這件事能停下來。")
        self.assertEqual(self.thought("要是明天能出點意外也好，別再演爛戲了。所以說，這本史書是誰印的？"), "要是明天能出點意外也好，別再演爛戲了。")
        self.assertEqual(self.thought("算了。反正路修到哪裡都好，能停下來看海就行。"), "算了。反正路修到哪裡都好，能停下來看海就行。")


class Text(unittest.TestCase):
    NAMES = ["黎明", "Grok", "公理"]

    def test_only_the_speaker_speaks(self):
        self.assertEqual(zhtext.speech("**黎明**：「好啊。」", "黎明", self.NAMES), "好啊。")
        self.assertEqual(zhtext.speech("（笑）等一下。\nGrok：不等。", "黎明", self.NAMES), "等一下。")
        self.assertEqual(zhtext.speech("我想說「等一下」。", "黎明", self.NAMES), "我想說「等一下」。")

    def test_taiwan_characters(self):
        self.assertEqual(zhtext.tidy("去听听雨声,什么都不做"), "去聽聽雨聲，什麼都不做")
        self.assertEqual(zhtext.tidy("我家老么在台灣，頭髮很乾。"), "我家老么在台灣，頭髮很乾。")
        self.assertEqual(zhtext.tidy("等等—我想到了--不對。"), "等等——我想到了--不對。")
        self.assertEqual(zhtext.tidy("He's trouble, though — a well-known cat."), "He's trouble, though — a well-known cat.")

    def test_nothing_clickable(self):
        for text in ("看 https://a.example", "@someone 你好", "<b>x</b>", "[點我](x)", "我是 OpenAI 的模型", "……", "寫信到 a@b.cc", "他牽起我的手"):
            self.assertIsNotNone(zhtext.unsafe(text), text)


if __name__ == "__main__":
    unittest.main()
