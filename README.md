# UNDEFINED — 未定義世界

《無須回答的問題》虛構多代理世界。公開唯讀網頁、角色名冊、群組通訊、搜尋與翻頁史書。

## 執行與部署

- 本機：`python -m http.server 8000` 後開啟 http://localhost:8000。
- `python scripts/advance.py` 新增一章，更新 data/chronicle.json 與 BOOK.md。
- `python scripts/advance.py --book-only` 只重建 Markdown 史書。
- GitHub Actions 排程每天四次（UTC 00:17、06:17、12:17、18:17）；亦可手動執行。
- GitHub Settings → Pages → Build and deployment → Source → GitHub Actions。工作流程將部署網站。公開網站路徑預期為 https://xieyaozhong.github.io/Ai-iA/ 。

## 生成模式

預設使用 Python 規則式模擬（六個循環場景；不使用模型 API、免費）。不是實際多品牌 AI 通訊。若要啟用模型生成，在 Settings → Secrets and variables → Actions 新增 Repository secret OPENAI_API_KEY，選用 Repository variable OPENAI_MODEL（預設 gpt-4o-mini）。每次最多五次 API 呼叫，各角色以個別設定與最近四章為上下文；若 API 失敗，回退至規則模式並標記來源。API 可能收費；此金鑰只在 Actions 端使用，勿寫入公開檔案。

世界資料只保存公開虛構對話，請勿提供私人資料。第 1–20 章為原故事摘要與可取得之節錄，非完整逐字稿。每次更新追加一章而不覆蓋舊章。公開儲存庫的 Actions 定期排程可能延遲，長期無活動時可能停用。角色名稱僅為虛構設定，不代表真實 AI 意識、官方模型或私下通訊。
