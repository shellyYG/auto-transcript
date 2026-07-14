from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable



TIMESTAMP_RE = re.compile(
    r"^\s*(?P<start>\d{1,2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*"
    r"(?P<end>\d{1,2}:\d{2}:\d{2}[,.]\d{3})(?P<settings>.*)$"
)


@dataclass(frozen=True)
class Cue:
    index: str
    timestamp_line: str
    text: str


@dataclass(frozen=True)
class AlignmentResult:
    corrected_cues: list[Cue]
    similarity: float
    empty_cue_count: int
    asr_char_count: int
    script_char_count: int


def parse_srt(content: str) -> list[Cue]:
    """Parse a conventional SRT file while preserving timestamp lines exactly."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    blocks = re.split(r"\n{2,}", normalized.strip())
    cues: list[Cue] = []

    for block_number, block in enumerate(blocks, start=1):
        lines = block.split("\n")
        timestamp_pos = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timestamp_pos is None:
            continue

        timestamp_line = lines[timestamp_pos].strip()
        if not TIMESTAMP_RE.match(timestamp_line):
            raise ValueError(f"第 {block_number} 個字幕區塊的時間碼格式無法辨識：{timestamp_line}")

        index = lines[timestamp_pos - 1].strip() if timestamp_pos > 0 else str(len(cues) + 1)
        text = "\n".join(lines[timestamp_pos + 1 :]).strip()
        cues.append(Cue(index=index or str(len(cues) + 1), timestamp_line=timestamp_line, text=text))

    if not cues:
        raise ValueError("找不到任何有效的 SRT 字幕區塊。")
    return cues


def should_keep_character(ch: str) -> bool:
    """Keep letters and numbers; discard spaces, punctuation, symbols, and control chars."""
    category = unicodedata.category(ch)
    return category[0] in {"L", "N"}


def normalize_with_positions(text: str) -> tuple[str, list[int]]:
    """
    Return normalized text and the original index of each retained character.

    NFKC makes full-width Latin letters and numbers comparable. Case folding helps
    English matching without altering the manuscript that is later written back.
    """
    normalized_chars: list[str] = []
    original_positions: list[int] = []

    for original_index, original_char in enumerate(text):
        expanded = unicodedata.normalize("NFKC", original_char).casefold()
        for ch in expanded:
            if should_keep_character(ch):
                normalized_chars.append(ch)
                original_positions.append(original_index)

    return "".join(normalized_chars), original_positions


def manuscript_boundary_to_original_index(
    normalized_boundary: int,
    original_positions: list[int],
    original_length: int,
) -> int:
    """Map a normalized manuscript boundary to an index in the original manuscript."""
    if normalized_boundary <= 0:
        return 0
    if normalized_boundary >= len(original_positions):
        return original_length
    # Punctuation and whitespace before the next retained character stay with the
    # preceding subtitle, which usually produces natural-looking caption endings.
    return original_positions[normalized_boundary]


def build_boundary_map(source: str, target: str) -> tuple[list[int], float]:
    """
    Build a monotonic map from every source boundary to a target boundary.

    SequenceMatcher identifies matching regions. Within replacement regions, the
    target span is distributed proportionally across the source span. Target-only
    insertions are attached to the preceding source boundary so omitted ASR words
    can still appear in the corrected manuscript text.
    """
    matcher = SequenceMatcher(None, source, target, autojunk=False)
    mapping: list[int | None] = [None] * (len(source) + 1)

    def assign(position: int, value: int) -> None:
        current = mapping[position]
        mapping[position] = value if current is None else max(current, value)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if i1 == i2:  # target-only insertion
            assign(i1, j2)
            continue

        source_span = i2 - i1
        target_span = j2 - j1
        for source_boundary in range(i1, i2 + 1):
            relative = source_boundary - i1
            target_boundary = j1 + round(relative * target_span / source_span)
            assign(source_boundary, target_boundary)

    mapping[0] = 0
    mapping[-1] = len(target)

    # Fill any theoretically unassigned positions, then enforce monotonicity.
    last = 0
    for i, value in enumerate(mapping):
        if value is None:
            mapping[i] = last
        else:
            last = value

    monotonic: list[int] = []
    last = 0
    for value in mapping:
        bounded = min(max(int(value), last), len(target))
        monotonic.append(bounded)
        last = bounded

    monotonic[-1] = len(target)
    return monotonic, matcher.ratio()


def clean_caption_text(text: str) -> str:
    """Collapse manuscript whitespace into caption-friendly single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def wrap_caption(text: str, max_chars_per_line: int) -> str:
    """Optionally wrap a cue without changing its timing or cue count."""
    if max_chars_per_line <= 0 or len(text) <= max_chars_per_line:
        return text

    lines: list[str] = []
    remaining = text
    while len(remaining) > max_chars_per_line:
        preferred_breaks = [
            remaining.rfind(mark, 0, max_chars_per_line + 1)
            for mark in "，。！？；、,.!?; "
        ]
        break_at = max(preferred_breaks)
        if break_at < max_chars_per_line // 2:
            break_at = max_chars_per_line
        else:
            break_at += 1
        lines.append(remaining[:break_at].strip())
        remaining = remaining[break_at:].strip()
    if remaining:
        lines.append(remaining)
    return "\n".join(lines)


def align_srt_to_manuscript(
    cues: list[Cue],
    manuscript: str,
    max_chars_per_line: int = 0,
) -> AlignmentResult:
    """Keep all cue timestamps and cue count, replacing text with manuscript slices."""
    if not manuscript.strip():
        raise ValueError("請貼上正確稿件。")

    cue_normalized_lengths: list[int] = []
    asr_parts: list[str] = []
    for cue in cues:
        normalized, _ = normalize_with_positions(cue.text)
        asr_parts.append(normalized)
        cue_normalized_lengths.append(len(normalized))

    asr_text = "".join(asr_parts)
    script_text, script_positions = normalize_with_positions(manuscript)

    if not asr_text:
        raise ValueError("SRT 裡沒有可用來比對的文字。請先在 CapCut 產生自動字幕。")
    if not script_text:
        raise ValueError("稿件裡沒有可用來比對的中文、英文或數字。")

    boundary_map, similarity = build_boundary_map(asr_text, script_text)

    source_boundaries = [0]
    running_total = 0
    for length in cue_normalized_lengths:
        running_total += length
        source_boundaries.append(running_total)

    script_boundaries = [boundary_map[position] for position in source_boundaries]
    script_boundaries[0] = 0
    script_boundaries[-1] = len(script_text)

    corrected: list[Cue] = []
    empty_count = 0

    for cue_index, cue in enumerate(cues):
        normalized_start = script_boundaries[cue_index]
        normalized_end = script_boundaries[cue_index + 1]
        original_start = manuscript_boundary_to_original_index(
            normalized_start, script_positions, len(manuscript)
        )
        original_end = manuscript_boundary_to_original_index(
            normalized_end, script_positions, len(manuscript)
        )

        corrected_text = clean_caption_text(manuscript[original_start:original_end])
        corrected_text = wrap_caption(corrected_text, max_chars_per_line)
        if not corrected_text:
            empty_count += 1

        corrected.append(
            Cue(index=cue.index, timestamp_line=cue.timestamp_line, text=corrected_text)
        )

    return AlignmentResult(
        corrected_cues=corrected,
        similarity=similarity,
        empty_cue_count=empty_count,
        asr_char_count=len(asr_text),
        script_char_count=len(script_text),
    )


def render_srt(cues: Iterable[Cue], include_bom: bool = True) -> str:
    body = "\n\n".join(
        f"{cue.index}\n{cue.timestamp_line}\n{cue.text}" for cue in cues
    ) + "\n"
    return ("\ufeff" + body) if include_bom else body


def timestamp_parts(timestamp_line: str) -> tuple[str, str]:
    match = TIMESTAMP_RE.match(timestamp_line)
    if not match:
        return "", ""
    return match.group("start"), match.group("end")


