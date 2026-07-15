from __future__ import annotations

import os

import streamlit as st


def _load_dotenv(path: str = ".env") -> None:
    """Populate os.environ from a local .env file (git-ignored), if present."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

from core import (
    TIMESTAMP_RE,
    Cue,
    align_srt_to_manuscript,
    parse_srt,
    render_srt,
    timestamp_parts,
    translate_cue_texts,
    wrap_caption,
)


def app() -> None:
    st.set_page_config(page_title="CapCut SRT 稿件校正器", page_icon="🎬", layout="wide")
    st.title("CapCut SRT 稿件校正器")
    st.caption("保留 CapCut 的字幕段數與所有時間碼，只把辨識文字校正成你的正確稿件。檔案全程在本機執行，不需上傳 MP4。")

    uploaded_file = st.file_uploader("1. 上傳 CapCut 匯出的 SRT", type=["srt"])
    manuscript = st.text_area(
        "2. 貼上完整正確稿件",
        height=280,
        placeholder="把你照著念的完整稿件貼在這裡……",
    )

    with st.expander("顯示設定", expanded=False):
        wrap_enabled = st.checkbox("字幕過長時自動換行（不改時間碼）", value=False)
        max_chars = st.slider("每行最多字元", 8, 30, 16, disabled=not wrap_enabled)
        include_bom = st.checkbox("輸出 UTF-8 BOM（建議保留，CapCut 中文相容性較好）", value=True)

    with st.expander("英文翻譯（選用）", expanded=False):
        translation_enabled = st.checkbox(
            "產生英文翻譯（使用 DeepL API，需要網路連線，非本機處理）", value=False
        )
        deepl_api_key = st.text_input(
            "DeepL API 金鑰",
            value=os.environ.get("DEEPL_API_KEY", ""),
            type="password",
            disabled=not translation_enabled,
            help="到 deepl.com/pro-api 免費註冊即可取得（每月 50 萬字元額度）。"
            "也可以設定環境變數 DEEPL_API_KEY，就不用每次輸入。",
        )

    if uploaded_file is None:
        st.info("請先上傳 `.srt`，再貼上稿件。")
        return

    try:
        raw_bytes = uploaded_file.getvalue()
        try:
            srt_content = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            srt_content = raw_bytes.decode("utf-8")

        cues = parse_srt(srt_content)
        st.success(f"已讀取 {len(cues)} 段字幕。")

        if not manuscript.strip():
            return

        result = align_srt_to_manuscript(
            cues,
            manuscript,
            max_chars_per_line=max_chars if wrap_enabled else 0,
        )
        output_srt = render_srt(result.corrected_cues, include_bom=include_bom)

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("字幕段數", len(result.corrected_cues))
        col2.metric("文字相似度", f"{result.similarity:.0%}")
        col3.metric("CapCut 字元", result.asr_char_count)
        col4.metric("稿件字元", result.script_char_count)

        if result.similarity < 0.60:
            st.error("相似度偏低。可能是拿錯稿、漏念／加念很多內容，或 SRT 語言辨識錯誤；請務必逐段檢查。")
        elif result.similarity < 0.80:
            st.warning("有部分內容差異較大，建議檢查預覽中字幕段落的切點。")
        else:
            st.success("比對結果良好。仍建議快速掃過預覽，確認重念或漏念的位置。")

        if result.empty_cue_count:
            st.warning(f"有 {result.empty_cue_count} 段字幕沒有對應到稿件文字，通常代表 CapCut 多辨識、重念或稿件漏字。")

        st.download_button(
            "下載 corrected.srt",
            data=output_srt.encode("utf-8"),
            file_name="corrected.srt",
            mime="application/x-subrip",
            use_container_width=True,
        )

        english_texts = None
        if translation_enabled:
            if not deepl_api_key.strip():
                st.warning("請輸入 DeepL API 金鑰才能產生英文翻譯。")
            else:
                with st.spinner("翻譯中，請稍候…"):
                    try:
                        english_texts = translate_cue_texts(
                            [cue.text.replace("\n", " ") for cue in result.corrected_cues],
                            deepl_api_key=deepl_api_key,
                        )
                    except ValueError as exc:
                        st.error(str(exc))
                        english_texts = None

            if english_texts is not None:
                translated_cues = [
                    Cue(
                        index=cue.index,
                        timestamp_line=cue.timestamp_line,
                        text=wrap_caption(en, max_chars) if wrap_enabled else en,
                    )
                    for cue, en in zip(result.corrected_cues, english_texts)
                ]
                file_name = "corrected_en.srt"
                button_label = "下載 corrected_en.srt"

                translated_srt = render_srt(translated_cues, include_bom=include_bom)
                st.download_button(
                    button_label,
                    data=translated_srt.encode("utf-8"),
                    file_name=file_name,
                    mime="application/x-subrip",
                    use_container_width=True,
                )

        st.subheader("校正預覽")
        preview_rows = []
        for row_index, (original, corrected) in enumerate(zip(cues, result.corrected_cues)):
            start, end = timestamp_parts(original.timestamp_line)
            row = {
                "段落": original.index,
                "開始": start,
                "結束": end,
                "CapCut 辨識": original.text.replace("\n", " "),
                "校正後": corrected.text.replace("\n", " / "),
            }
            if english_texts is not None:
                row["英文翻譯"] = english_texts[row_index]
            preview_rows.append(row)
        st.dataframe(preview_rows, use_container_width=True, hide_index=True, height=500)

    except (ValueError, UnicodeDecodeError) as exc:
        st.error(str(exc))
    except Exception as exc:  # pragma: no cover - UI safety net
        st.exception(exc)


if __name__ == "__main__":
    app()
