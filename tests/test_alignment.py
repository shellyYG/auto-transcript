from core import align_srt_to_manuscript, parse_srt, render_srt


def test_keeps_cue_count_and_timestamps() -> None:
    raw = """1
00:00:01,200 --> 00:00:03,600
以前一直以為我有招一日

2
00:00:03,600 --> 00:00:06,200
生小孩一定會回台灣生

3
00:00:06,200 --> 00:00:08,800
爽爽住在月子中心
"""
    manuscript = "以前一直以為我有朝一日生小孩一定會回台灣生，爽爽住在月子中心。"
    cues = parse_srt(raw)
    result = align_srt_to_manuscript(cues, manuscript)

    assert len(result.corrected_cues) == 3
    assert [c.timestamp_line for c in result.corrected_cues] == [
        c.timestamp_line for c in cues
    ]
    assert "朝一日" in result.corrected_cues[0].text
    assert result.corrected_cues[-1].text.endswith("。")
    assert render_srt(result.corrected_cues).startswith("\ufeff1")


def test_manuscript_omission_is_reinserted_without_changing_timing() -> None:
    raw = """1
00:00:00,000 --> 00:00:01,000
我今天去雪梨

2
00:00:01,000 --> 00:00:02,000
吃晚餐
"""
    manuscript = "我今天下午去雪梨，吃晚餐。"
    cues = parse_srt(raw)
    result = align_srt_to_manuscript(cues, manuscript)

    combined = "".join(c.text for c in result.corrected_cues)
    assert "下午" in combined
    assert [c.timestamp_line for c in result.corrected_cues] == [c.timestamp_line for c in cues]


def test_english_is_case_insensitive_but_preserves_manuscript_case() -> None:
    raw = """1
00:00:00,000 --> 00:00:02,000
welcome to sydney abc
"""
    manuscript = "Welcome to Sydney ABC!"
    result = align_srt_to_manuscript(parse_srt(raw), manuscript)
    assert result.corrected_cues[0].text == "Welcome to Sydney ABC!"
