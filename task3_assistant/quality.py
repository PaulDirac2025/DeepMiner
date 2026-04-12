from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .models import ReferenceItem

EMPTY_SQL_TOKENS = {"", "无", "鏃?"}

CLAIM_KEYWORDS = (
    "\u539f\u56e0",
    "\u9a71\u52a8",
    "\u53d7\u76ca",
    "\u8bc1\u636e",
    "\u7814\u62a5",
    "\u4e0a\u5347",
    "\u4e0b\u964d",
    "\u589e\u957f",
    "\u63d0\u5347",
    "\u6bd4\u8f83",
    "\u5bf9\u6bd4",
)

DATA_QUESTION_KEYWORDS = (
    "\u540c\u6bd4",
    "\u73af\u6bd4",
    "\u6392\u540d",
    "\u8d8b\u52bf",
    "\u7edf\u8ba1",
    "\u5e74",
    "\u5b63",
    "top",
    "TOP",
)

REPORT_CLAIM_KEYWORDS = (
    "\u6839\u636e\u7814\u62a5",
    "\u62a5\u544a\u663e\u793a",
    "\u7814\u7a76\u8ba4\u4e3a",
    "\u6765\u6e90",
    "\u8bc1\u636e",
)


@dataclass
class CitationAlignment:
    content: str
    citation_map: list[dict[str, Any]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


class AnswerQualityValidator:
    def is_empty_sql(self, sql_text: str | None) -> bool:
        value = (sql_text or "").strip()
        return value in EMPTY_SQL_TOKENS

    def align_claims_with_references(self, content: str, references: list[ReferenceItem]) -> CitationAlignment:
        clean_content = (content or "").strip()
        if not clean_content:
            return CitationAlignment(content="", issues=["empty_content"])
        if not references:
            return CitationAlignment(content=clean_content, issues=["no_references_for_alignment"])

        merged_sentences: list[str] = []
        citation_map: list[dict[str, Any]] = []

        for sentence in self._split_sentences(clean_content):
            text = sentence.strip()
            if not text:
                continue
            if not self._is_claim_sentence(text):
                merged_sentences.append(sentence)
                continue

            ref_index = self._pick_reference_index(text, references)
            marker = f"[R{ref_index + 1}]"
            if marker not in text:
                sentence = self._attach_marker(sentence, marker)
            citation_map.append(
                {
                    "sentence": text[:120],
                    "reference_tag": marker,
                    "reference_index": ref_index,
                }
            )
            merged_sentences.append(sentence)

        return CitationAlignment(content="".join(merged_sentences), citation_map=citation_map)

    def validate_consistency(
        self,
        question: str,
        content: str,
        sql_text: str | None,
        references: list[ReferenceItem],
    ) -> dict[str, Any]:
        issues: list[str] = []
        blockers: list[str] = []
        answer = (content or "").strip()

        if not answer:
            blockers.append("empty_answer")
            return {"ok": False, "issues": issues, "blockers": blockers}

        if any(token in question for token in DATA_QUESTION_KEYWORDS):
            if self.is_empty_sql(sql_text) and not references:
                issues.append("data_question_without_sql_or_reference")

        if any(token in answer for token in REPORT_CLAIM_KEYWORDS) and not references:
            issues.append("report_claim_without_reference")

        marker_ids = [int(value) for value in re.findall(r"\[R(\d+)\]", answer)]
        if marker_ids:
            max_marker = max(marker_ids)
            if max_marker > len(references):
                issues.append("citation_marker_out_of_range")

        if re.search(r"(-\d+(?:\.\d+)?)\s*%", answer) and any(word in answer for word in ("\u4e0a\u5347", "\u589e\u957f", "\u63d0\u5347")):
            issues.append("positive_word_with_negative_percent")

        if re.search(r"(?<!-)\b\d+(?:\.\d+)?\s*%", answer) and any(word in answer for word in ("\u4e0b\u964d", "\u4e0b\u6ed1", "\u51cf\u5c11")):
            issues.append("negative_word_with_positive_percent")

        return {"ok": len(blockers) == 0, "issues": issues, "blockers": blockers}

    def apply_guardrail(self, content: str, validation: dict[str, Any]) -> str:
        answer = (content or "").strip()
        blockers = validation.get("blockers", [])
        issues = validation.get("issues", [])

        if blockers:
            return "\u62b1\u6b49\uff0c\u672c\u6b21\u672a\u80fd\u751f\u6210\u53ef\u7528\u56de\u7b54\uff0c\u8bf7\u7a0d\u540e\u91cd\u8bd5\u6216\u7f29\u5c0f\u95ee\u9898\u8303\u56f4\u3002"

        if not issues:
            return answer

        if "report_claim_without_reference" in issues and "\u53c2\u8003\u6765\u6e90" not in answer:
            answer += "\n\n\u6ce8\uff1a\u8be5\u7ed3\u8bba\u6682\u7f3a\u660e\u786e\u7814\u62a5\u5f15\u7528\uff0c\u5efa\u8bae\u7ed3\u5408\u53c2\u8003\u6765\u6e90\u590d\u6838\u3002"
        elif "data_question_without_sql_or_reference" in issues and "\u53e3\u5f84" not in answer:
            answer += "\n\n\u6ce8\uff1a\u672c\u7ed3\u8bba\u4e3a\u6587\u672c\u8bc1\u636e\u63a8\u65ad\uff0c\u65e0\u53ef\u6267\u884c SQL \u53e3\u5f84\u3002"

        return answer

    @staticmethod
    def _split_sentences(content: str) -> list[str]:
        parts = re.split(r"([。！？；\n])", content)
        if len(parts) == 1:
            return [content]
        merged: list[str] = []
        index = 0
        while index < len(parts):
            text = parts[index]
            punctuation = parts[index + 1] if index + 1 < len(parts) else ""
            merged.append(f"{text}{punctuation}")
            index += 2
        return merged

    @staticmethod
    def _is_claim_sentence(sentence: str) -> bool:
        if re.search(r"\[R\d+\]", sentence):
            return False
        return any(keyword in sentence for keyword in CLAIM_KEYWORDS)

    @staticmethod
    def _attach_marker(sentence: str, marker: str) -> str:
        stripped = sentence.rstrip()
        if not stripped:
            return sentence
        if stripped[-1] in "。！？；":
            return f"{stripped[:-1]} {marker}{stripped[-1]}"
        return f"{stripped} {marker}"

    def _pick_reference_index(self, sentence: str, references: list[ReferenceItem]) -> int:
        sentence_terms = self._extract_terms(sentence)
        best_index = 0
        best_score = -1

        for index, reference in enumerate(references):
            haystack = f"{reference.title} {reference.text} {reference.paper_name}"
            haystack_terms = self._extract_terms(haystack)
            overlap = len(sentence_terms & haystack_terms)
            if overlap > best_score:
                best_score = overlap
                best_index = index

        return best_index

    @staticmethod
    def _extract_terms(text: str) -> set[str]:
        return {
            token
            for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", text.lower())
            if len(token) >= 2
        }
