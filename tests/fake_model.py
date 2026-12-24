"""A stand-in model for tests: answers instantly, sometimes badly, exactly like a small model can."""
import random

NOUNS = "杯子 窗簾 梯子 麵包 雨傘 鑰匙 黑板 棋子 顏料 燈泡 車票 石頭 海草 毛線 地圖 鉛筆 水壺 圍巾 鈴鐺 信封 腳印 影子 蘋果 收音機 望遠鏡 木板 釘子 種子 帽子 湯匙".split()
VERBS = "放在 藏進 掛上 搬到 借給 還給 忘在 畫進 埋在 寄到 對準 塞進 塗在 帶去 換成 丟向".split()
SPOTS = "月台 屋頂 書架 沙灘 樓梯 門口 吧台 樹下 走廊 草地 船艙 牆角 天窗 花圃 鐘塔 後院".split()
TAILS = "好嗎 才對 比較快 就算了 也沒關係 再說吧 我不反對 你先請 等一下 可以試試 明天見 有點可惜".split()


class FakeModel:
    label = "測試模型"

    def __init__(self, seed=1, bad=0.0, fail_after=None):
        self.rng, self.bad, self.fail_after, self.calls = random.Random(seed), bad, fail_after, 0

    def line(self):
        r = self.rng
        return f"把{r.choice(NOUNS)}{r.choice(VERBS)}{r.choice(SPOTS)}，{r.choice(NOUNS)}{r.choice(TAILS)}。"

    def chat(self, system, user, max_tokens=180, temperature=0.9, schema=None, slot=None, tries=2):
        from llm import ModelUnavailable
        self.calls += 1
        assert slot is None or 0 <= slot <= 5, slot
        assert len(system) + len(user) < 5200, len(system) + len(user)
        if self.fail_after is not None and self.calls > self.fail_after:
            raise ModelUnavailable("test failure")
        r = self.rng
        if schema:
            answer = {}
            for key, kind in schema["properties"].items():
                if "enum" in kind:
                    answer[key] = r.choice(list(kind["enum"]))
                elif kind["type"] == "boolean":
                    answer[key] = r.random() < 0.3
                else:
                    answer[key] = "" if r.random() < self.bad else self.line()
            return answer
        if r.random() < self.bad:
            return r.choice(["", "請看 https://example.com", "作為一個AI，我無法回答。", "可是我想等它自己開花。", "黎明：好。\nGrok：不好。"])
        return self.line() if r.random() < 0.7 else f"「{self.line()}」\n\n（笑）"
