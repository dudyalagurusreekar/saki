"""
Saki Streaming Audio Sentence Chunker (Phase 3.3)
=================================================
Incremental token-to-sentence segmenter designed for real-time streaming TTS.
Buffers incoming LLM text deltas and emits complete, pronounceable sentence chunks
with strict abbreviation protection, decimal/version number preservation,
multilingual punctuation support, and clause-boundary fallbacks.
"""

import re
import uuid
from typing import List, Optional
from dataclasses import dataclass, field

from backend.services.tts_service import normalize_text_for_speech


@dataclass
class SentenceChunk:
    """Discrete sentence chunk ready for incremental speech synthesis."""
    chunk_id: str
    sequence_number: int
    text: str
    spoken_text: str
    is_final: bool = False
    char_count: int = 0
    word_count: int = 0

    def __post_init__(self):
        if not self.char_count:
            self.char_count = len(self.text)
        if not self.word_count:
            self.word_count = len(self.text.split())


class SentenceChunker:
    """
    Stateful stream processor that segments LLM token deltas into sentence chunks.
    Ensures Saki begins synthesizing and speaking the first sentence immediately
    while subsequent sentences are still generating.
    """

    # Protected abbreviations that must NOT trigger sentence splitting
    PROTECTED_ABBREVIATIONS = {
        "dr", "mr", "mrs", "ms", "prof", "sr", "jr", "st",
        "vs", "etc", "approx", "dept", "est", "fig", "inc", "ltd", "corp",
        "e.g", "i.e", "a.m", "p.m", "u.s", "u.k", "u.n"
    }

    # Sentence boundary regex: period, exclamation, question, newline, or Devanagari danda
    # Delimiter followed by whitespace or string end
    SENTENCE_END_PATTERN = re.compile(r'([.!?\n|।॥])(\s+|$)')

    # Clause boundary pattern for long-sentence fallback splitting
    CLAUSE_SPLIT_PATTERN = re.compile(r'([,;:—]|\s-\s)(\s+|$)')

    def __init__(
        self,
        min_chunk_chars: int = 12,
        max_chunk_chars: int = 200,
        clause_split_chars: int = 110
    ):
        self.min_chunk_chars = min_chunk_chars
        self.max_chunk_chars = max_chunk_chars
        self.clause_split_chars = clause_split_chars
        self._buffer: str = ""
        self._sequence_number: int = 0

    def reset(self):
        """Resets the internal buffer and sequence counter."""
        self._buffer = ""
        self._sequence_number = 0

    def push(self, delta: str) -> List[SentenceChunk]:
        """
        Pushes a new text delta token into the chunker and yields any completed chunks.
        """
        if not delta:
            return []

        self._buffer += delta
        emitted_chunks: List[SentenceChunk] = []

        while True:
            chunk = self._extract_next_chunk(is_flush=False)
            if not chunk:
                break
            emitted_chunks.append(chunk)

        return emitted_chunks

    def flush(self) -> List[SentenceChunk]:
        """
        Flushes any remaining text in the buffer as a final chunk.
        """
        emitted_chunks: List[SentenceChunk] = []
        while self._buffer.strip():
            chunk = self._extract_next_chunk(is_flush=True)
            if not chunk:
                break
            emitted_chunks.append(chunk)

        # Mark the last chunk as final
        if emitted_chunks:
            emitted_chunks[-1].is_final = True

        self.reset()
        return emitted_chunks

    def _extract_next_chunk(self, is_flush: bool = False) -> Optional[SentenceChunk]:
        """Inspects buffer and extracts one candidate sentence chunk if ready."""
        text = self._buffer
        if not text:
            return None

        # 1. Search for primary sentence terminators
        matches = list(self.SENTENCE_END_PATTERN.finditer(text))
        for m in matches:
            delimiter_end = m.end(1)
            candidate = text[:delimiter_end].strip()

            # Verify it's not a protected abbreviation
            if self._is_abbreviation_or_number(candidate, text, m.start(1)):
                continue

            # Verify minimum character length
            if len(candidate) < self.min_chunk_chars and not is_flush:
                continue

            # Valid sentence boundary found
            self._buffer = text[m.end():].lstrip()
            return self._build_chunk(candidate, is_final=False)

        # 2. Check for clause boundary split if buffer exceeds clause_split_chars
        if len(text) >= self.clause_split_chars:
            clause_matches = list(self.CLAUSE_SPLIT_PATTERN.finditer(text))
            for cm in reversed(clause_matches):
                split_idx = cm.end(1)
                candidate = text[:split_idx].strip()
                if len(candidate) >= self.min_chunk_chars:
                    self._buffer = text[cm.end():].lstrip()
                    return self._build_chunk(candidate, is_final=False)

        # 3. Buffer overflow protection: hard split on last whitespace if exceeds max_chunk_chars
        if len(text) >= self.max_chunk_chars:
            last_space = text[:self.max_chunk_chars].rfind(" ")
            if last_space > self.min_chunk_chars:
                candidate = text[:last_space].strip()
                self._buffer = text[last_space:].lstrip()
                return self._build_chunk(candidate, is_final=False)

        # 4. Flush mode: return whatever is left if flush is requested
        if is_flush:
            candidate = text.strip()
            self._buffer = ""
            if candidate:
                return self._build_chunk(candidate, is_final=True)

        return None

    def _is_abbreviation_or_number(self, candidate: str, full_text: str, delim_idx: int) -> bool:
        """Determines if the delimiter at delim_idx is part of an abbreviation, ellipsis, or number."""
        delim_char = full_text[delim_idx]

        # Case A: Decimal number or version (e.g. 3.14, v2.5, $10.50)
        if delim_char == ".":
            if delim_idx > 0 and delim_idx < len(full_text) - 1:
                prev_char = full_text[delim_idx - 1]
                next_char = full_text[delim_idx + 1]
                if prev_char.isdigit() and next_char.isdigit():
                    return True

        # Case B: Ellipsis (...)
        if delim_char == ".":
            if (delim_idx + 1 < len(full_text) and full_text[delim_idx + 1] == ".") or \
               (delim_idx > 0 and full_text[delim_idx - 1] == "."):
                return True

        # Case C: Protected abbreviations (Dr., Mr., etc., approx., e.g., i.e.)
        if delim_char == ".":
            words = candidate.split()
            if words:
                last_word = words[-1].lower().rstrip(".")
                if last_word in self.PROTECTED_ABBREVIATIONS:
                    return True
                # Check initials e.g. "J."
                if len(last_word) == 1 and last_word.isalpha():
                    return True

        return False

    def _build_chunk(self, raw_text: str, is_final: bool) -> SentenceChunk:
        """Constructs SentenceChunk with normalized spoken text."""
        self._sequence_number += 1
        spoken = normalize_text_for_speech(raw_text)
        return SentenceChunk(
            chunk_id=f"chk_{uuid.uuid4().hex[:10]}",
            sequence_number=self._sequence_number,
            text=raw_text,
            spoken_text=spoken,
            is_final=is_final
        )
