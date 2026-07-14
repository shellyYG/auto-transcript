from __future__ import annotations

import streamlit as st

from core import (
    TIMESTAMP_RE,
    align_srt_to_manuscript,
    parse_srt,
    render_srt,
    timestamp_parts,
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

        st.subheader("校正預覽")
        preview_rows = []
        for original, corrected in zip(cues, result.corrected_cues):
            start, end = timestamp_parts(original.timestamp_line)
            preview_rows.append(
                {
                    "段落": original.index,
                    "開始": start,
                    "結束": end,
                    "CapCut 辨識": original.text.replace("\n", " "),
                    "校正後": corrected.text.replace("\n", " / "),
                }
            )
        st.dataframe(preview_rows, use_container_width=True, hide_index=True, height=500)

    except (ValueError, UnicodeDecodeError) as exc:
        st.error(str(exc))
    except Exception as exc:  # pragma: no cover - UI safety net
        st.exception(exc)


if __name__ == "__main__":
    app()
