from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import asdict
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook
from pypdf import PdfReader

from .models import ReferenceItem, ResearchChunk

logger = logging.getLogger(__name__)

EMBEDDING_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_CACHE_FILE = "artifacts/task3_embeddings_cache.json"
CHUNK_CACHE_FILE = "artifacts/task3_chunks_cache.json"


class ReportIndex:
    def __init__(self, project_root: Path, stock_meta_path: Path, industry_meta_path: Path, stock_dir: Path, industry_dir: Path) -> None:
        self.project_root = project_root
        self.stock_meta_path = stock_meta_path
        self.industry_meta_path = industry_meta_path
        self.stock_dir = stock_dir
        self.industry_dir = industry_dir
        self.chunks = self._load_or_build_index()
        self._prepare_retrievers()
        self._init_embedding_engine()

    def _load_or_build_index(self) -> list[ResearchChunk]:
        cache_path = self.project_root / CHUNK_CACHE_FILE
        signature = self._build_index_signature()
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("signature") == signature:
                    raw_chunks = cached.get("chunks", [])
                    chunks = [ResearchChunk(**item) for item in raw_chunks if isinstance(item, dict)]
                    if chunks:
                        logger.info("Loaded %d report chunks from cache: %s", len(chunks), cache_path)
                        return chunks
            except Exception as exc:
                logger.warning("Failed to load chunk cache, rebuilding index: %s", exc)

        logger.info("Building report index from PDFs (first run may be slow)...")
        chunks = self._build_index()
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_payload = {
                "signature": signature,
                "chunks": [asdict(chunk) for chunk in chunks],
            }
            cache_path.write_text(json.dumps(cache_payload, ensure_ascii=False), encoding="utf-8")
            logger.info("Saved %d report chunks cache: %s", len(chunks), cache_path)
        except Exception as exc:
            logger.warning("Failed to write chunk cache: %s", exc)
        return chunks

    def _build_index_signature(self) -> dict[str, object]:
        def _safe_mtime(path: Path) -> int:
            try:
                return int(path.stat().st_mtime)
            except FileNotFoundError:
                return 0

        stock_pdf_count = len(list(self.stock_dir.glob("*.pdf"))) if self.stock_dir.exists() else 0
        industry_pdf_count = len(list(self.industry_dir.glob("*.pdf"))) if self.industry_dir.exists() else 0
        return {
            "stock_meta_mtime": _safe_mtime(self.stock_meta_path),
            "industry_meta_mtime": _safe_mtime(self.industry_meta_path),
            "stock_dir_mtime": _safe_mtime(self.stock_dir),
            "industry_dir_mtime": _safe_mtime(self.industry_dir),
            "stock_pdf_count": stock_pdf_count,
            "industry_pdf_count": industry_pdf_count,
        }

    def _init_embedding_engine(self) -> None:
        self.embedding_model = None
        self.chunk_embeddings: dict[str, list[float]] = {}
        import os
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
        if os.getenv("TASK3_DISABLE_EMBEDDING", "0") == "1":
            logger.info("TASK3_DISABLE_EMBEDDING=1, skip embedding model and use TF-IDF only.")
            return
        try:
            from sentence_transformers import SentenceTransformer
            cache_path = self.project_root / EMBEDDING_CACHE_FILE
            if cache_path.exists():
                try:
                    cached = json.loads(cache_path.read_text(encoding="utf-8"))
                    self.chunk_embeddings = cached.get("embeddings", {})
                    model_name = cached.get("model", "")
                    cached_ids = set(self.chunk_embeddings.keys())
                    current_ids = {c.document_id for c in self.chunks}
                    if cached_ids == current_ids and model_name == EMBEDDING_MODEL_NAME:
                        logger.info("Loaded %d embeddings from cache", len(self.chunk_embeddings))
                        self.embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
                        return
                except (json.JSONDecodeError, KeyError):
                    pass

            self.embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
            logger.info("Computing embeddings for %d chunks...", len(self.chunks))
            texts_to_encode = [f"{c.title}\n{c.text}" for c in self.chunks]
            all_embeddings = self.embedding_model.encode(
                texts_to_encode,
                batch_size=32,
                show_progress_bar=False,
                normalize_embeddings=True,
            )
            for idx, chunk in enumerate(self.chunks):
                self.chunk_embeddings[chunk.document_id] = all_embeddings[idx].tolist()
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps({"model": EMBEDDING_MODEL_NAME, "embeddings": self.chunk_embeddings}, ensure_ascii=False),
                encoding="utf-8",
            )
            logger.info("Cached %d embeddings to %s", len(self.chunk_embeddings), cache_path)
        except Exception as exc:
            logger.warning("Embedding engine init failed, falling back to TF-IDF: %s", exc)
            self.embedding_model = None
            self.chunk_embeddings = {}

    @property
    def has_embedding(self) -> bool:
        return self.embedding_model is not None and len(self.chunk_embeddings) > 0

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        company_name: str | None = None,
        stock_code: str | None = None,
        industry_name: str | None = None,
    ) -> list[ResearchChunk]:
        query_lexical_terms = self._extract_lexical_terms(query)

        if self.has_embedding:
            query_embedding = self.embedding_model.encode([query], normalize_embeddings=True)[0].tolist()
            return self._retrieve_with_embedding(query, query_lexical_terms, query_embedding, top_k, company_name, stock_code, industry_name)

        query_vector_counter = Counter(self._extract_vector_terms(query))
        query_vector_norm = self._vector_norm(query_vector_counter, self.vector_idf)
        return self._retrieve_tfidf(query, query_lexical_terms, query_vector_counter, query_vector_norm, top_k, company_name, stock_code, industry_name)

    def _retrieve_with_embedding(
        self,
        query: str,
        query_lexical_terms: list[str],
        query_embedding: list[float],
        top_k: int,
        company_name: str | None,
        stock_code: str | None,
        industry_name: str | None,
    ) -> list[ResearchChunk]:
        candidate_scores: list[tuple[ResearchChunk, float, float, float, float]] = []
        for chunk in self.chunks:
            if not self._passes_metadata_filter(chunk, company_name, stock_code, industry_name):
                continue
            lexical_score = self._bm25_score(query_lexical_terms, chunk.document_id)
            semantic_score = self._embedding_cosine(query_embedding, chunk.document_id)
            kg_score = self._kg_relevance(chunk, query, company_name, stock_code, industry_name)
            rule_score = self._rule_score(chunk, query, company_name, stock_code, industry_name)
            if lexical_score <= 0 and semantic_score <= 0.01 and rule_score <= 0 and kg_score <= 0:
                continue
            candidate_scores.append((chunk, lexical_score, semantic_score, kg_score, rule_score))

        if not candidate_scores:
            return []

        lexical_norms = self._normalize_scores([item[1] for item in candidate_scores])
        semantic_norms = self._normalize_scores([item[2] for item in candidate_scores])
        kg_norms = self._normalize_scores([item[3] for item in candidate_scores])
        rule_norms = self._normalize_scores([item[4] for item in candidate_scores])

        ranked: list[ResearchChunk] = []
        for index, (chunk, lexical_score, semantic_score, kg_score, rule_score) in enumerate(candidate_scores):
            final_score = (
                0.25 * lexical_norms[index]
                + 0.40 * semantic_norms[index]
                + 0.15 * kg_norms[index]
                + 0.20 * rule_norms[index]
            )
            ranked.append(
                ResearchChunk(
                    document_id=chunk.document_id,
                    title=chunk.title,
                    paper_path=chunk.paper_path,
                    text=chunk.text,
                    stock_name=chunk.stock_name,
                    stock_code=chunk.stock_code,
                    industry_name=chunk.industry_name,
                    publish_date=chunk.publish_date,
                    org_name=chunk.org_name,
                    paper_image=chunk.paper_image,
                    score=final_score,
                    lexical_score=lexical_score,
                    vector_score=semantic_score,
                    rule_score=rule_score,
                )
            )

        ranked.sort(key=lambda item: (item.score, item.rule_score, item.lexical_score, item.vector_score), reverse=True)
        unique: list[ResearchChunk] = []
        seen = set()
        for item in ranked:
            key = (item.paper_path, item.text[:60])
            if key in seen:
                continue
            seen.add(key)
            unique.append(item)
            if len(unique) >= top_k:
                break
        return unique

    def _retrieve_tfidf(
        self,
        query: str,
        query_lexical_terms: list[str],
        query_counter: Counter[str],
        query_norm: float,
        top_k: int,
        company_name: str | None,
        stock_code: str | None,
        industry_name: str | None,
    ) -> list[ResearchChunk]:
        candidate_scores: list[tuple[ResearchChunk, float, float, float]] = []
        for chunk in self.chunks:
            if not self._passes_metadata_filter(chunk, company_name, stock_code, industry_name):
                continue
            lexical_score = self._bm25_score(query_lexical_terms, chunk.document_id)
            vector_score = self._tfidf_cosine(query_counter, query_norm, chunk.document_id)
            rule_score = self._rule_score(chunk, query, company_name, stock_code, industry_name)
            if lexical_score <= 0 and vector_score <= 0 and rule_score <= 0:
                continue
            candidate_scores.append((chunk, lexical_score, vector_score, rule_score))

        if not candidate_scores:
            return []

        lexical_norms = self._normalize_scores([item[1] for item in candidate_scores])
        vector_norms = self._normalize_scores([item[2] for item in candidate_scores])
        rule_norms = self._normalize_scores([item[3] for item in candidate_scores])

        ranked: list[ResearchChunk] = []
        for index, (chunk, lexical_score, vector_score, rule_score) in enumerate(candidate_scores):
            final_score = 0.45 * lexical_norms[index] + 0.35 * vector_norms[index] + 0.20 * rule_norms[index]
            ranked.append(
                ResearchChunk(
                    document_id=chunk.document_id,
                    title=chunk.title,
                    paper_path=chunk.paper_path,
                    text=chunk.text,
                    stock_name=chunk.stock_name,
                    stock_code=chunk.stock_code,
                    industry_name=chunk.industry_name,
                    publish_date=chunk.publish_date,
                    org_name=chunk.org_name,
                    paper_image=chunk.paper_image,
                    score=final_score,
                    lexical_score=lexical_score,
                    vector_score=vector_score,
                    rule_score=rule_score,
                )
            )

        ranked.sort(key=lambda item: (item.score, item.rule_score, item.lexical_score, item.vector_score), reverse=True)
        unique: list[ResearchChunk] = []
        seen = set()
        for item in ranked:
            key = (item.paper_path, item.text[:60])
            if key in seen:
                continue
            seen.add(key)
            unique.append(item)
            if len(unique) >= top_k:
                break
        return unique

    def build_references(self, chunks: list[ResearchChunk], limit: int = 2) -> list[ReferenceItem]:
        references: list[ReferenceItem] = []
        for chunk in chunks[:limit]:
            paper_name = self._extract_paper_name(chunk.paper_path)
            references.append(
                ReferenceItem(
                    paper_name=paper_name,
                    title=chunk.title,
                    paper_path=chunk.paper_path,
                    text=self._extract_reference_excerpt(chunk.text),
                    paper_image=chunk.paper_image,
                )
            )
        return references

    @staticmethod
    def _extract_paper_name(paper_path: str) -> str:
        name = Path(paper_path).stem
        if name:
            return name
        return "未知研报"

    def describe_chunks(self, chunks: list[ResearchChunk]) -> list[dict]:
        return [
            {
                "document_id": chunk.document_id,
                "title": chunk.title,
                "score": round(chunk.score, 4),
                "lexical_score": round(chunk.lexical_score, 4),
                "vector_score": round(chunk.vector_score, 4),
                "rule_score": round(chunk.rule_score, 4),
                "paper_path": chunk.paper_path,
            }
            for chunk in chunks
        ]

    def _prepare_retrievers(self) -> None:
        self.doc_count = max(1, len(self.chunks))
        self.lexical_doc_tf: dict[str, Counter[str]] = {}
        self.lexical_doc_len: dict[str, int] = {}
        lexical_df: Counter[str] = Counter()
        lexical_total_len = 0
        self.vector_doc_tf: dict[str, Counter[str]] = {}
        vector_df: Counter[str] = Counter()

        for chunk in self.chunks:
            lexical_terms = self._extract_lexical_terms(f"{chunk.title}\n{chunk.text}")
            lexical_tf = Counter(lexical_terms)
            self.lexical_doc_tf[chunk.document_id] = lexical_tf
            doc_len = sum(lexical_tf.values())
            self.lexical_doc_len[chunk.document_id] = doc_len
            lexical_total_len += doc_len
            for term in lexical_tf:
                lexical_df[term] += 1
            vector_terms = self._extract_vector_terms(f"{chunk.title}\n{chunk.text}")
            vector_tf = Counter(vector_terms)
            self.vector_doc_tf[chunk.document_id] = vector_tf
            for term in vector_tf:
                vector_df[term] += 1

        self.avg_lexical_doc_len = lexical_total_len / self.doc_count if lexical_total_len else 1.0
        self.lexical_idf = {
            term: math.log(1 + (self.doc_count - df + 0.5) / (df + 0.5))
            for term, df in lexical_df.items()
        }
        self.vector_idf = {
            term: math.log((1 + self.doc_count) / (1 + df)) + 1.0
            for term, df in vector_df.items()
        }
        self.vector_doc_norm = {
            doc_id: self._vector_norm(counter, self.vector_idf)
            for doc_id, counter in self.vector_doc_tf.items()
        }

    def _bm25_score(self, query_terms: list[str], document_id: str) -> float:
        if not query_terms:
            return 0.0
        tf = self.lexical_doc_tf.get(document_id)
        if not tf:
            return 0.0
        k1 = 1.5
        b = 0.75
        doc_len = self.lexical_doc_len.get(document_id, 0) or 1
        score = 0.0
        for term in query_terms:
            term_freq = tf.get(term, 0)
            if term_freq <= 0:
                continue
            idf = self.lexical_idf.get(term, 0.0)
            denominator = term_freq + k1 * (1 - b + b * doc_len / self.avg_lexical_doc_len)
            score += idf * term_freq * (k1 + 1) / denominator
        return score

    def _tfidf_cosine(self, query_counter: Counter[str], query_norm: float, document_id: str) -> float:
        if not query_counter or query_norm <= 0:
            return 0.0
        doc_counter = self.vector_doc_tf.get(document_id)
        doc_norm = self.vector_doc_norm.get(document_id, 0.0)
        if not doc_counter or doc_norm <= 0:
            return 0.0
        dot = 0.0
        for term, q_tf in query_counter.items():
            if term not in doc_counter:
                continue
            idf = self.vector_idf.get(term, 0.0)
            dot += q_tf * idf * doc_counter[term] * idf
        return dot / (query_norm * doc_norm)

    def _embedding_cosine(self, query_embedding: list[float], document_id: str) -> float:
        doc_emb = self.chunk_embeddings.get(document_id)
        if not doc_emb or not query_embedding:
            return 0.0
        dot = sum(q * d for q, d in zip(query_embedding, doc_emb))
        norm_q = math.sqrt(sum(x * x for x in query_embedding)) or 1.0
        norm_d = math.sqrt(sum(x * x for x in doc_emb)) or 1.0
        return dot / (norm_q * norm_d)

    def _kg_relevance(
        self,
        chunk: ResearchChunk,
        query: str,
        company_name: str | None,
        stock_code: str | None,
        industry_name: str | None,
    ) -> float:
        score = 0.0
        haystack_lower = f"{chunk.title}\n{chunk.text}".lower()
        entity_aliases: dict[str, list[str]] = {
            "华润三九": ["华润三九", "000999", "三九医药"],
            "以岭药业": ["以岭药业", "002603"],
            "片仔癀": ["片仔癀", "600436"],
            "云南白药": ["云南白药", "000538"],
            "康缘药业": ["康缘药业", "600557"],
            "方盛制药": ["方盛制药", "603998"],
        }

        for alias_list in entity_aliases.values():
            matched_query = any(a.lower() in query.lower() for a in alias_list)
            matched_chunk = any(a.lower() in haystack_lower for a in alias_list)
            if matched_query and matched_chunk:
                score += 3.0
            elif matched_query and chunk.stock_name:
                score += 1.0

        metric_pairs = [
            ("营业收入", ["营业总收入", "营收", "主营业务收入", "operating_revenue"]),
            ("净利润", ["净利润", "net_profit", "归母净利润"]),
            ("毛利率", ["毛利率", "gross_margin"]),
            ("现金流", ["现金流", "经营性现金流", "净现金流", "cash_flow"]),
        ]
        for metric_name, aliases in metric_pairs:
            if any(a in query for a in [metric_name] + aliases):
                if any(a in haystack_lower for a in aliases + [metric_name.lower()]):
                    score += 2.0

        event_keywords = ("医保目录", "医保谈判", "进保", "纳入医保", "中成药")
        if any(kw in query for kw in event_keywords):
            if any(kw in haystack_lower for kw in event_keywords):
                score += 2.5

        return score

    def _rule_score(
        self,
        chunk: ResearchChunk,
        query: str,
        company_name: str | None,
        stock_code: str | None,
        industry_name: str | None,
    ) -> float:
        haystack = f"{chunk.title}\n{chunk.text}"
        score = 0.0
        if company_name and company_name in haystack:
            score += 5.0
        if stock_code and stock_code in haystack:
            score += 2.5
        if industry_name and industry_name in haystack:
            score += 2.0
        if "医保目录" in query and "医保" in haystack:
            score += 4.0
        if "原因" in query and any(keyword in haystack for keyword in ("影响", "驱动", "恢复", "主因", "并表", "创新", "回落", "增长")):
            score += 4.0
        if any(keyword in query for keyword in ("主营业务收入", "营业收入", "营收")) and any(keyword in haystack for keyword in ("营业收入", "营收")):
            score += 2.0
        if "中药产品" in query and any(keyword in haystack for keyword in ("中成药", "产品", "目录")):
            score += 2.0
        return score

    def _build_index(self) -> list[ResearchChunk]:
        chunks: list[ResearchChunk] = []
        for doc in self._load_stock_documents():
            chunks.extend(self._split_document(doc))
        for doc in self._load_industry_documents():
            chunks.extend(self._split_document(doc))
        return chunks

    def _load_stock_documents(self) -> list[dict]:
        workbook = load_workbook(self.stock_meta_path, read_only=True, data_only=True)
        worksheet = workbook[workbook.sheetnames[0]]
        rows = list(worksheet.iter_rows(values_only=True))
        header = [str(value) for value in rows[0]]
        results = []
        for row in rows[1:]:
            data = dict(zip(header, row))
            pdf_path = self.stock_dir / f"{data['title']}.pdf"
            if not pdf_path.exists():
                continue
            results.append(
                {
                    "document_id": f"stock::{data['stockCode']}::{data['title']}",
                    "title": str(data["title"]),
                    "paper_path": self._to_relative(pdf_path),
                    "stock_name": str(data["stockName"]),
                    "stock_code": str(data["stockCode"]).zfill(6),
                    "industry_name": str(data.get("indvInduName") or ""),
                    "publish_date": str(data.get("publishDate") or ""),
                    "org_name": str(data.get("orgName") or ""),
                    "text": self._read_pdf(pdf_path),
                }
            )
        return results

    def _load_industry_documents(self) -> list[dict]:
        workbook = load_workbook(self.industry_meta_path, read_only=True, data_only=True)
        worksheet = workbook[workbook.sheetnames[0]]
        rows = list(worksheet.iter_rows(values_only=True))
        header = [str(value) for value in rows[0]]
        results = []
        for row in rows[1:]:
            data = dict(zip(header, row))
            pdf_path = self.industry_dir / f"{data['title']}.pdf"
            if not pdf_path.exists():
                continue
            results.append(
                {
                    "document_id": f"industry::{data['title']}",
                    "title": str(data["title"]),
                    "paper_path": self._to_relative(pdf_path),
                    "stock_name": None,
                    "stock_code": None,
                    "industry_name": str(data.get("industryName") or ""),
                    "publish_date": str(data.get("publishDate") or ""),
                    "org_name": str(data.get("orgName") or ""),
                    "text": self._read_pdf(pdf_path),
                }
            )
        return results

    def _split_document(self, doc: dict) -> list[ResearchChunk]:
        text = self._clean_text(doc["text"])
        paper_image = self._extract_first_chart_caption(text)
        paragraphs = [segment.strip() for segment in re.split(r"\n{2,}", text) if segment.strip()]
        chunks: list[ResearchChunk] = []
        current = ""
        index = 0
        for paragraph in paragraphs:
            candidate = f"{current}\n{paragraph}".strip() if current else paragraph
            if len(candidate) < 380:
                current = candidate
                continue
            chunks.append(
                ResearchChunk(
                    document_id=f"{doc['document_id']}::{index}",
                    title=doc["title"],
                    paper_path=doc["paper_path"],
                    text=current or paragraph,
                    stock_name=doc["stock_name"],
                    stock_code=doc["stock_code"],
                    industry_name=doc["industry_name"],
                    publish_date=doc["publish_date"],
                    org_name=doc["org_name"],
                    paper_image=paper_image,
                )
            )
            current = paragraph
            index += 1
        if current:
            chunks.append(
                ResearchChunk(
                    document_id=f"{doc['document_id']}::{index}",
                    title=doc["title"],
                    paper_path=doc["paper_path"],
                    text=current,
                    stock_name=doc["stock_name"],
                    stock_code=doc["stock_code"],
                    industry_name=doc["industry_name"],
                    publish_date=doc["publish_date"],
                    org_name=doc["org_name"],
                    paper_image=paper_image,
                )
            )
        return chunks

    @staticmethod
    def _read_pdf(pdf_path: Path) -> str:
        try:
            reader = PdfReader(str(pdf_path), strict=False)
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:
            logger.warning("Failed to read PDF %s: %s", pdf_path, exc)
            return ""

    @staticmethod
    def _clean_text(text: str) -> str:
        text = re.sub(r"\x00", " ", text)
        patterns = [
            r"\[T\s*able[_\s]*Report\]",
            r"\[Table[_\s*\d]*\]",
            r"\[图\s*表?\s*\d*[:：]?\s*[^\]]*\]",
            r"",
            r"",
            r"",
            r"",
            r"",
            r"●",
            r"▪",
            r"◆",
            r"■",
            r"►",
            r"◦",
            r"•",
            r"\u200b",
            r"\ufeff",
            r"\u200e",
            r"\u200f",
            r"\t+",
            r"[ \u3000]{2,}",
            r"\n{3,}",
        ]
        for pat in patterns:
            text = re.sub(pat, " ", text)
        text = re.sub(r"[^\S\n]+", " ", text)
        return text.strip()

    @staticmethod
    def _extract_lexical_terms(text: str) -> list[str]:
        terms: list[str] = []
        for segment in re.findall(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+", text.lower()):
            if re.fullmatch(r"[a-z0-9]+", segment):
                if len(segment) >= 2:
                    terms.append(segment)
                continue
            if len(segment) <= 1:
                continue
            terms.extend(ReportIndex._char_ngrams(segment, 2, 4))
        return terms

    @staticmethod
    def _extract_vector_terms(text: str) -> list[str]:
        terms: list[str] = []
        for segment in re.findall(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+", text.lower()):
            if re.fullmatch(r"[a-z0-9]+", segment):
                if len(segment) >= 2:
                    terms.append(segment)
                continue
            compact = segment.strip()
            if len(compact) <= 1:
                continue
            terms.extend(ReportIndex._char_ngrams(compact, 2, 3))
        return terms

    @staticmethod
    def _char_ngrams(text: str, min_n: int, max_n: int) -> list[str]:
        grams: list[str] = []
        for n in range(min_n, max_n + 1):
            if len(text) < n:
                continue
            grams.extend(text[index:index + n] for index in range(len(text) - n + 1))
        return grams

    @staticmethod
    def _vector_norm(counter: Counter[str], idf_map: dict[str, float]) -> float:
        return math.sqrt(sum((count * idf_map.get(term, 0.0)) ** 2 for term, count in counter.items()))

    @staticmethod
    def _passes_metadata_filter(
        chunk: ResearchChunk,
        company_name: str | None,
        stock_code: str | None,
        industry_name: str | None,
    ) -> bool:
        if company_name and chunk.stock_name and chunk.stock_name != company_name:
            return False
        if stock_code and chunk.stock_code and chunk.stock_code != stock_code:
            return False
        if industry_name and chunk.industry_name and industry_name not in chunk.industry_name:
            return False
        return True

    @staticmethod
    def _normalize_scores(scores: list[float]) -> list[float]:
        if not scores:
            return []
        max_score = max(scores)
        min_score = min(scores)
        if max_score == min_score:
            return [1.0 if max_score > 0 else 0.0 for _ in scores]
        return [(score - min_score) / (max_score - min_score) for score in scores]

    def _to_relative(self, path: Path) -> str:
        return "./" + path.relative_to(self.project_root).as_posix()

    @staticmethod
    def _extract_first_chart_caption(text: str) -> str | None:
        match = re.search(r"(图表\s*\d+[:：][^\n]+)", text)
        if match:
            return match.group(1).strip()
        return None

    @staticmethod
    def _extract_reference_excerpt(text: str) -> str:
        text = ReportIndex._clean_excerpt_text(text)
        sentences = re.split(r"[。；\n]", text)
        keywords = ("影响", "恢复", "主因", "并表", "创新", "赋能", "回落", "提升", "处方药", "渠道", "医保", "中成药", "纳入", "驱动", "增长", "放量")
        scored: list[tuple[int, str]] = []
        for sentence in sentences:
            cleaned = sentence.strip()
            if len(cleaned) < 18:
                continue
            if not ReportIndex._is_valid_sentence(cleaned):
                continue
            score = sum(1 for keyword in keywords if keyword in cleaned)
            if score > 0:
                scored.append((score, cleaned))
        if scored:
            scored.sort(key=lambda item: item[0], reverse=True)
            return scored[0][1][:220]
        valid_sentences = [s.strip() for s in sentences if ReportIndex._is_valid_sentence(s.strip()) and len(s.strip()) >= 18]
        if valid_sentences:
            return valid_sentences[0][:220]
        return text.strip()[:220]

    @staticmethod
    def _clean_excerpt_text(text: str) -> str:
        text = re.sub(r"\[T\s*able[_\s]*Report\]", "", text)
        text = re.sub(r"\[Table[_\s*\d]*\]", "", text)
        text = re.sub(r"", "", text)
        text = re.sub(r"", "", text)
        text = re.sub(r"[●▪◆■►◦•\u200b\ufeff\u200e\u200f]+", "", text)
        text = re.sub(r"[ \u3000]{2,}", " ", text)
        return text

    @staticmethod
    def _is_valid_sentence(text: str) -> bool:
        if not text:
            return False
        chinese_chars = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        total_chars = len(text.replace(" ", ""))
        if total_chars == 0 or chinese_chars / max(total_chars, 1) < 0.3:
            return False
        if re.match(r"^[\d\s\.\,\-\:\(\)\[\]\/]+$", text):
            return False
        if text.startswith(("[T", "[Table", "图表")):
            return False
        digit_ratio = sum(1 for c in text if c.isdigit()) / max(len(text), 1)
        if digit_ratio > 0.6 and chinese_chars < 5:
            return False
        return True
