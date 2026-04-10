from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .models import QueryPlan

logger = logging.getLogger(__name__)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False


class ChartRenderer:
    def __init__(self, output_dir: str | Path) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def render(self, question_id: str, plan: QueryPlan, rows: list[dict]) -> list[str]:
        if not plan.need_chart or not rows:
            return []

        images: list[str] = []
        chart_type = plan.chart_type or "无"

        try:
            if chart_type == "表格":
                table_imgs = self._render_table(question_id, plan, rows, index=1)
                if table_imgs:
                    images.extend(table_imgs)
                else:
                    imgs = self._auto_render(question_id, plan, rows)
                    images.extend(imgs)

            elif chart_type == "折线图":
                line_imgs = self._render_line(question_id, plan, rows, index=1)
                images.extend(line_imgs)

            elif chart_type == "柱状图":
                bar_imgs = self._render_bar(question_id, plan, rows, index=1)
                images.extend(bar_imgs)

            elif chart_type == "饼图":
                pie_imgs = self._render_pie(question_id, plan, rows, index=1)
                images.extend(pie_imgs)

            else:
                auto_imgs = self._auto_render(question_id, plan, rows)
                images.extend(auto_imgs)

        except Exception as e:
            logger.warning("Chart render failed for %s: %s", question_id, e)
            try:
                fallback_imgs = self._render_fallback_table(question_id, plan, rows)
                images.extend(fallback_imgs)
            except Exception as e2:
                logger.error("Fallback table render also failed: %s", e2)

        return images

    def _auto_render(self, question_id: str, plan: QueryPlan, rows: list[dict]) -> list[str]:
        images: list[str] = []
        idx = 1

        try:
            if plan.analysis_type == "trend":
                imgs = self._render_line(question_id, plan, rows, index=idx)
                images.extend(imgs)
                idx += len(imgs) if imgs else 1
                if len(rows) <= 12:
                    imgs2 = self._render_table(question_id, plan, rows, index=idx)
                    if imgs2:
                        images.extend(imgs2)

            elif plan.analysis_type == "ranking":
                imgs = self._render_ranking_bar(question_id, plan, rows, index=idx)
                images.extend(imgs)
                idx += len(imgs) if imgs else 1
                if len(rows) <= 15:
                    imgs2 = self._render_table(question_id, plan, rows, index=idx)
                    if imgs2:
                        images.extend(imgs2)

            elif plan.analysis_type == "comparison":
                imgs = self._render_comparison_bar(question_id, plan, rows, index=idx)
                images.extend(imgs)
                idx += len(imgs) if imgs else 1
                imgs2 = self._render_table(question_id, plan, rows, index=idx)
                if imgs2:
                    images.extend(imgs2)

            elif plan.analysis_type == "aggregation":
                if plan.group_by and len(rows) > 1:
                    imgs = self._render_grouped_bar(question_id, plan, rows, index=idx)
                else:
                    imgs = self._render_aggregation_bar(question_id, plan, rows, index=idx)
                images.extend(imgs)
                idx += len(imgs) if imgs else 1
                if rows:
                    imgs2 = self._render_table(question_id, plan, rows, index=idx)
                    if imgs2:
                        images.extend(imgs2)

            else:
                imgs = self._render_generic_bar(question_id, plan, rows, index=idx)
                images.extend(imgs)

        except Exception as e:
            logger.warning("Auto-render failed: %s", e)
            fallback = self._render_fallback_table(question_id, plan, rows)
            images.extend(fallback)

        return images

    def _render_line(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        x_col = self._detect_x_column(rows)
        x_values = [str(row.get(x_col, "")) for row in rows]
        y_values = [self._coerce_number(row.get(plan.metric_column, 0)) for row in rows]

        if not x_values or not y_values:
            return []

        fig, ax = plt.subplots(figsize=(8, 4.5))
        ax.plot(x_values, y_values, marker="o", linewidth=2, color="#4472C4", markersize=6)
        ax.set_title(f"{plan.company_name or ''}{plan.metric_name or ''}趋势".strip(), fontsize=13, fontweight="bold")
        ax.set_xlabel(self._label_for_x(x_col), fontsize=10)
        ax.set_ylabel(plan.metric_name or "", fontsize=10)
        ax.grid(alpha=0.3, linestyle="--")

        for i, (x, y) in enumerate(zip(x_values, y_values)):
            ax.annotate(f"{y:,.2f}", (x, y), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=7)

        max_idx = np.argmax(y_values) if y_values else 0
        min_idx = np.argmin(y_values) if y_values else 0
        ax.scatter([x_values[max_idx]], [y_values[max_idx]], color="red", s=80, zorder=5, label=f"最高:{y_values[max_idx]:,.2f}")
        ax.scatter([x_values[min_idx]], [y_values[min_idx]], color="green", s=80, zorder=5, label=f"最低:{y_values[min_idx]:,.2f}")
        ax.legend(fontsize=8, loc="best")

        fig.tight_layout()
        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_bar(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        if plan.analysis_type == "comparison":
            return self._render_comparison_bar(question_id, plan, rows, index=index)
        if plan.analysis_type == "ranking":
            return self._render_ranking_bar(question_id, plan, rows, index=index)
        return self._render_generic_bar(question_id, plan, rows, index=index)

    def _render_comparison_bar(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        label_col = self._detect_label_column(rows, fallback="stock_abbr")
        labels = [str(row.get(label_col, "")) for row in rows]
        values = [self._coerce_number(row.get(plan.metric_column, 0)) for row in rows]
        colors = ["#4472C4", "#ED7D31", "#A5A5A5", "#FFC000", "#70AD47"][: len(labels)]

        fig, ax = plt.subplots(figsize=(6, 4.5))
        bars = ax.bar(labels, values, color=colors, edgecolor="white", width=0.5)
        ax.set_title(f"{plan.metric_name or ''}对比（{self._readable_period(plan.report_period)}）".strip(), fontsize=13, fontweight="bold")
        ax.set_ylabel(plan.metric_name or "", fontsize=10)
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        self._add_value_labels(ax, bars)
        fig.tight_layout()

        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_ranking_bar(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        label_col = self._detect_label_column(rows, fallback="stock_abbr")
        labels = [str(row.get(label_col, "")) for row in rows]
        values = [self._coerce_number(row.get(plan.metric_column, 0)) for row in rows]
        labels = labels[::-1]
        values = values[::-1]

        fig, ax = plt.subplots(figsize=(8, max(4.5, len(rows) * 0.5)))
        colors = plt.cm.Blues(np.linspace(0.4, 0.9, len(values)))
        bars = ax.barh(labels, values, color=colors, edgecolor="white", height=0.6)
        ax.set_title(f"{plan.metric_name or ''}排名（{self._readable_period(plan.report_period)}）".strip(), fontsize=13, fontweight="bold")
        ax.set_xlabel(plan.metric_name or "", fontsize=10)
        ax.grid(axis="x", alpha=0.3, linestyle="--")
        self._add_value_labels(ax, bars, horizontal=True)
        fig.tight_layout()

        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_grouped_bar(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        group_col = plan.group_by or "industry"
        labels = [str(row.get(group_col, "")) for row in rows]
        display_col = f"avg_{plan.metric_column}" if plan.aggregation_type in ("avg", None) else plan.metric_column
        values = [self._coerce_number(row.get(display_col, row.get(plan.metric_column, 0))) for row in rows]

        fig, ax = plt.subplots(figsize=(max(6, len(rows) * 0.8), 5))
        colors = plt.cm.Set2(np.linspace(0, 1, len(values)))
        bars = ax.bar(labels, values, color=colors, edgecolor="white", width=0.6)
        group_label = {"industry": "行业", "exchange": "交易所"}.get(group_col, group_col)
        ax.set_title(f"按{group_label}分组的{plan.metric_name or ''}".strip(), fontsize=13, fontweight="bold")
        ax.set_ylabel(plan.metric_name or "", fontsize=10)
        ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=9)
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        self._add_value_labels(ax, bars)
        fig.tight_layout()

        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_generic_bar(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        label_col = self._detect_label_column(rows)
        labels = [str(row.get(label_col, row.get("report_period", ""))) for row in rows]
        values = [self._coerce_number(row.get(plan.metric_column, 0)) for row in rows]

        fig, ax = plt.subplots(figsize=(8, 4.5))
        bars = ax.bar(labels, values, color="#4472C4", edgecolor="white")
        ax.set_title(f"{plan.metric_name or ''}柱状图".strip(), fontsize=13, fontweight="bold")
        ax.set_ylabel(plan.metric_name or "", fontsize=10)
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        self._add_value_labels(ax, bars)
        fig.tight_layout()

        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_aggregation_bar(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        agg_label = {"avg": "平均", "sum": "合计", "max": "最大", "min": "最小"}.get(plan.aggregation_type or "avg", "平均")
        value = self._coerce_number(rows[0].get(plan.metric_column, 0)) if rows else 0

        fig, ax = plt.subplots(figsize=(5, 4))
        categories = [f"{plan.metric_name or ''}{agg_label}值".strip()]
        colors = ["#4472C4"]
        bars = ax.bar(categories, [value], color=colors, edgecolor="white", width=0.4)
        ax.set_title(f"{self._readable_period(plan.report_period)}{plan.metric_name or ''}{agg_label}".strip(), fontsize=13, fontweight="bold")
        ax.set_ylabel(plan.metric_name or "", fontsize=10)
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        self._add_value_labels(ax, bars)
        fig.tight_layout()

        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_pie(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        label_col = self._detect_label_column(rows)
        labels = [str(row.get(label_col, row.get("report_period", ""))) for row in rows]
        values = [self._coerce_number(row.get(plan.metric_column, 0)) for row in rows]
        filtered = [(l, v) for l, v in zip(labels, values) if v > 0]
        if len(filtered) < 2:
            return []
        labels, values = zip(*filtered)

        fig, ax = plt.subplots(figsize=(7, 5.5))
        wedges, texts, autotexts = ax.pie(
            values,
            labels=labels,
            autopct="%1.1f%%",
            startangle=90,
            pctdistance=0.75,
            colors=plt.cm.Set3(np.linspace(0, 1, len(values))),
        )
        for text in texts:
            text.set_fontsize(9)
        for autotext in autotexts:
            autotext.set_fontsize(8)
        ax.set_title(f"{plan.metric_name or ''}占比（{self._readable_period(plan.report_period)}）".strip(), fontsize=13, fontweight="bold")
        fig.tight_layout()

        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_table(self, question_id: str, plan: QueryPlan, rows: list[dict], index: int = 1) -> list[str]:
        if not rows:
            return []

        headers = list(rows[0].keys())
        if not headers:
            return []

        cell_text = []
        for row in rows:
            cell_text.append([self._format_cell(row.get(h)) for h in headers])

        fig_height = max(2.5, min(10.0, 0.45 * (len(cell_text) + 1)))
        fig_width = max(6, min(14, 1.2 * len(headers)))
        fig, ax = plt.subplots(figsize=(fig_width, fig_height))
        ax.axis("off")

        title = self._build_table_title(plan)

        table = ax.table(
            cellText=cell_text,
            colLabels=headers,
            loc="center",
            cellLoc="center",
        )
        table.auto_set_font_size(False)
        table.set_fontsize(8.5)
        table.scale(1.15, 1.35)

        for (row, col), cell in table.get_celld().items():
            if row == 0:
                cell.set_facecolor("#4472C4")
                cell.set_text_props(color="white", fontweight="bold", fontsize=9)
            else:
                if row % 2 == 0:
                    cell.set_facecolor("#F2F2F2")

        ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
        fig.tight_layout()

        output_path = self._save_fig(fig, question_id, index)
        plt.close(fig)
        return [self._relative_path(output_path)]

    def _render_fallback_table(self, question_id: str, plan: QueryPlan, rows: list[dict]) -> list[str]:
        if not rows:
            return []
        try:
            return self._render_table(question_id, plan, rows, index=1)
        except Exception:
            return []

    def _build_table_title(self, plan: QueryPlan) -> str:
        if plan.analysis_type == "ranking":
            return f"{plan.metric_name or ''}排名明细（{self._readable_period(plan.report_period)}）".strip()
        if plan.analysis_type == "comparison":
            return f"{plan.metric_name or ''}对比明细（{self._readable_period(plan.report_period)}）".strip()
        if plan.analysis_type == "trend":
            return f"{plan.company_name or ''}{plan.metric_name or ''}趋势明细".strip()
        if plan.analysis_type == "aggregation":
            agg_label = {"avg": "平均", "sum": "合计", "max": "最大", "min": "最小"}.get(plan.aggregation_type or "avg", "平均")
            base = f"{self._readable_period(plan.report_period)}" if plan.report_period else ""
            return f"{base}{plan.metric_name or ''}{agg_label}".strip()
        if plan.group_by:
            group_label = {"industry": "行业", "exchange": "交易所"}.get(plan.group_by, plan.group_by)
            return f"按{group_label}分组明细".strip()
        return f"{plan.company_name or ''}{plan.metric_name or ''}明细表".strip()

    @staticmethod
    def _detect_x_column(rows: list[dict]) -> str:
        if not rows:
            return "report_period"
        first_keys = set(rows[0].keys())
        for candidate in ["report_period", "period", "日期", "时间", "year"]:
            if candidate in first_keys:
                return candidate
        return list(first_keys)[0] if first_keys else "report_period"

    @staticmethod
    def _detect_label_column(rows: list[dict], fallback: str = "stock_abbr") -> str:
        if not rows:
            return fallback
        first_keys = set(rows[0].keys())
        for candidate in ["stock_abbr", "company", "name", "行业", "industry", "exchange"]:
            if candidate in first_keys:
                return candidate
        for key in first_keys:
            if key not in ("net_profit", "total_operating_revenue", plan_metric_exclude := "") and "_yoy" not in key and "_qoq" not in key:
                return key
        return fallback

    @staticmethod
    def _label_for_x(x_col: str) -> str:
        labels = {
            "report_period": "报告期",
            "period": "报告期",
            "year": "年份",
            "日期": "日期",
            "时间": "时间",
        }
        return labels.get(x_col, x_col)

    def _save_fig(self, fig, question_id: str, index: int) -> Path:
        filename = f"{question_id}_{index}.jpg"
        output_path = self.output_dir / filename
        fig.savefig(output_path, dpi=180, bbox_inches="tight")
        return output_path

    @staticmethod
    def _relative_path(path: Path) -> str:
        return f"./result/{path.name}"

    @staticmethod
    def _add_value_labels(ax, bars, horizontal: bool = False) -> None:
        for bar in bars:
            if horizontal:
                width = bar.get_width()
                ax.text(
                    width + width * 0.01,
                    bar.get_y() + bar.get_height() / 2,
                    f"{width:,.2f}",
                    va="center",
                    fontsize=8,
                )
            else:
                height = bar.get_height()
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    height + height * 0.01,
                    f"{height:,.2f}",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )

    @staticmethod
    def _coerce_number(value) -> float:
        if value is None:
            return 0.0
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _format_cell(value) -> str:
        if value is None:
            return "-"
        if isinstance(value, float):
            if abs(value) >= 10000 or abs(value) < 0.01:
                return f"{value:,.2f}"
            return f"{value:.2f}"
        if isinstance(value, (int, bool)):
            return str(value)
        return str(value)[:50]

    @staticmethod
    def _readable_period(report_period: str | None) -> str:
        if not report_period:
            return ""
        mapping = {
            "Q1": "第一季度",
            "HY": "半年度",
            "H1": "半年度",
            "Q3": "第三季度",
            "FY": "年度",
        }
        for suffix, label in mapping.items():
            if report_period.endswith(suffix):
                return f"{report_period[:len(report_period) - len(suffix)]}年{label}"
        return report_period
