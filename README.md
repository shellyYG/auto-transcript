# CapCut SRT 稿件校正器

這個小工具適合以下流程：

1. 在 CapCut 國際版對影片執行「Auto Captions」。
2. 從 CapCut 匯出 `.srt`。
3. 把 SRT 上傳到本工具，並貼上你實際照著念的正確稿件。
4. 下載 `corrected.srt`，重新匯入 CapCut。

工具會：

- 保留原本字幕段數。
- 完整保留每段開始與結束時間碼。
- 以 CapCut 辨識文字作為定位依據，把文字換成正確稿件。
- 保留稿件中的標點。
- 顯示比對相似度與逐段預覽。
- 對照與校正流程完全在你的電腦本機處理，不上傳影片，也不呼叫任何 AI API。
- 選用：產生英文翻譯字幕（雙語或另存英文檔），使用 DeepL API，需要網路連線與免費 API 金鑰（至 deepl.com/pro-api 申請，每月 50 萬字元額度）。

## 安裝與執行

需要 Python 3.10 以上。

```bash
cd capcut_srt_fitter
python3 -m venv .venv
```

macOS / Linux：

```bash
source .venv/bin/activate
pip install -r requirements.txt (optional)
streamlit run app.py
```

Windows PowerShell：

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

瀏覽器通常會自動開啟；若沒有，前往終端顯示的本機網址，通常是 `http://localhost:8501`。

## 使用注意事項

這是「保留時間軸，只校正文字」模式，因此最適合：

- 影片大致照稿念。
- CapCut 已正確抓到每段語音時間。
- 主要問題是錯字、人名、地名或中英文混合辨識錯誤。

以下情況仍需要人工檢查：

- 漏念整句。
- 臨時加詞或自由發揮很多。
- 同一句重念數次。
- CapCut 完全漏掉一段語音。
- SRT 與稿件不是同一個版本。

畫面上的「文字相似度」低於 60% 時，不建議直接匯回 CapCut。

## 演算法概念

程式會先移除標點與空白，再以字元層級比較：

- CapCut 的所有辨識字幕。
- 你的完整正確稿件。

接著建立一條單調的文字位置映射，將每個 SRT 字幕區塊對應到稿件中的文字範圍。最後只替換字幕文字，不更動任何時間碼。
