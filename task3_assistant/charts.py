from __future__ import annotations

import logging
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
os_has_matplotlib = True
try:
    import matplotlib.pyplot as plt
except Exception:
    os_has_matplotlib = False

logger = logging.getLogger(__name__)

if os_has_matplotlib:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS"]
    plt.rcParams["axes.unicode_minus"] = False


class Task3ChartRenderer:
    def __init__(self, output_dir: str | Path) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def render_waterfall(
        self,
        question_id: str,
        title: str,
        categories: list[str],
        values: list[float],
        index: int = 1,
        unit: str = "万元",
    ) -> str | None:
        if not os_has_matplotlib or not categories or not values:
            return None
        try:
            n = len(categories)
            running_total = [0.0] * n
            current = 0.0
            for i in range(n):
                if i == n - 1:
                    values[i] = sum(values[:n - 1])
                    running_total[i] = 0
                else:
                    running_total[i] = max(current, 0) if values[i] >= 0 else min(current + values[i], 0)
                    current += values[i]

            colors = []
            for i in range(n):
                if i == 0:
                    colors.append("#4472C4")
                elif i == n - 1:
                    colors.append("#2E75B6")
                else:
                    colors.append("#70AD47" if values[i] >= 0 else "#C00000")

            fig, ax = plt.subplots(figsize=(max(8, n * 1.2), 5.5))
            bar_width = 0.55
            bars = []
            for i in range(n):
                bar = ax.bar(i, abs(values[i]), bottom=running_total[i], width=bar_width, color=colors[i], edgecolor="white", linewidth=1.5)
                bars.append(bar)

                label_y = running_total[i] + abs(values[i]) / 2
                sign = "+" if values[i] > 0 else ""
                ax.text(i, label_y, f"{sign}{values[i]:,.0f}", ha="center", va="center", fontsize=9, fontweight="bold", color="white")

                total_y = running_total[i] + abs(values[i])
                connector_style = "solid"
                ax.plot([i + bar_width / 2, i + 1 - bar_width / 2], [total_y, total_y], color="#666666", linestyle="--", linewidth=0.8)

            ax.set_xticks(range(n))
            ax.set_xticklabels(categories, fontsize=10, rotation=20, ha="right")
            ax.set_title(title, fontsize=13, fontweight="bold", pad=15)
            ax.set_ylabel(unit, fontsize=10)
            ax.grid(axis="y", alpha=0.25, linestyle="--")
            ax.axhline(y=0, color="#333333", linewidth=0.8)

            for spine in ["top", "right"]:
                ax.spines[spine].set_visible(False)

            fig.tight_layout()
            output_path = self._save_fig(fig, question_id, index)
            plt.close(fig)
            return self._relative_path(output_path)

        except Exception as e:
            logger.warning("Waterfall chart failed: %s", e)
            return None

    def render_combo_chart(
        self,
        question_id: str,
        title: str,
        categories: list[str],
        bar_values: list[float],
        line_values: list[float],
        bar_label: str = "",
        line_label: str = "同比%",
        index: int = 1,
        unit: str = "万元",
    ) -> str | None:
        if not os_has_matplotlib or not categories or len(bar_values) != len(line_values):
            return None
        try:
            x = np.arange(len(categories))
            fig, ax1 = plt.subplots(figsize=(max(8, len(categories) * 1.0), 5))

            bar_color = "#4472C4"
            bars = ax1.bar(x, bar_values, width=0.55, color=bar_color, alpha=0.85, edgecolor="white", label=bar_label or "数值")
            ax1.set_ylabel(bar_label or unit, fontsize=10, color=bar_color)
            ax1.tick_params(axis="y", labelcolor=bar_color)
            for bar in bars:
                height = bar.get_height()
                ax1.text(
                    bar.get_x() + bar.get_width() / 2,
                    height + height * 0.01,
                    f"{height:,.0f}",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    rotation=45 if height > max(bar_values) * 0.8 else 0,
                )

            ax2 = ax1.twinx()
            line_color = "#ED7D31"
            line = ax2.plot(x, line_values, marker="o", linewidth=2.2, color=line_color, markersize=7, markerfacecolor="white", markeredgewidth=2, label=line_label)
            ax2.set_ylabel(line_label, fontsize=10, color=line_color)
            ax2.tick_params(axis="y", labelcolor=line_color)
            for i, (xi, yi) in enumerate(zip(x, line_values)):
                offset = 3 if yi >= 0 else -12
                ax2.text(xi, yi + offset, f"{yi:.1f}%", ha="center", va="bottom" if yi >= 0 else "top", fontsize=7.5, color=line_color, fontweight="bold")

            ax1.set_xticks(x)
            ax1.set_xticklabels(categories, fontsize=9.5, rotation=25, ha="right")
            ax1.set_title(title, fontsize=13, fontweight="bold", pad=15)
            ax1.grid(axis="y", alpha=0.25, linestyle="--")

            lines1, labels1 = ax1.get_legend_handles_labels()
            lines2, labels2 = ax2.get_legend_handles_labels()
            ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=8.5, framealpha=0.9)

            for spine in ["top"]:
                ax1.spines[spine].set_visible(False)
                ax2.spines[spine].set_visible(False)

            fig.tight_layout()
            output_path = self._save_fig(fig, question_id, index)
            plt.close(fig)
            return self._relative_path(output_path)

        except Exception as e:
            logger.warning("Combo chart failed: %s", e)
            return None

    def render_attribution_bar(
        self,
        question_id: str,
        title: str,
        factors: list[str],
        contributions: list[float],
        confidences: list[float] | None = None,
        index: int = 1,
        max_factors: int = 6,
    ) -> str | None:
        if not os_has_matplotlib or not factors or not contributions:
            return None
        try:
            display_factors = factors[:max_factors]
            display_contributions = contributions[:max_factors]
            display_confidences = confidences[:max_factors] if confidences else None

            sorted_pairs = sorted(zip(display_factors, display_contributions), key=lambda x: abs(x[1]), reverse=True)
            sorted_factors = [p[0] for p in sorted_pairs]
            sorted_values = [p[1] for p in sorted_pairs]

            if display_confidences:
                conf_map = dict(zip(display_factors, display_confidences))
                sorted_confidences = [conf_map[f] for f in sorted_factors]

            fig, ax = plt.subplots(figsize=(8, max(4.0, len(sorted_factors) * 0.65)))

            positive_colors = plt.cm.Greens(np.linspace(0.35, 0.85, len(sorted_values)))
            negative_colors = plt.cm.Reds(np.linspace(0.85, 0.35, len(sorted_values)))
            colors = []
            for v in sorted_values:
                if v >= 0:
                    colors.append(positive_colors[list(sorted_values).index(v)])
                else:
                    colors.append(negative_colors[list(sorted_values).index(v)])

            bars = ax.barh(range(len(sorted_factors)), sorted_values, color=colors, edgecolor="white", height=0.55)

            for i, (bar, val) in enumerate(zip(bars, sorted_values)):
                width = bar.get_width()
                sign = "+" if val > 0 else ""
                text_x = width + (abs(val) * 0.02 if val != 0 else 0.5)
                ha = "left" if val >= 0 else "right"
                ax.text(text_x, bar.get_y() + bar.get_height() / 2, f"{sign}{val:.1%}", va="center", ha=ha, fontsize=9, fontweight="bold")

                if display_confidences:
                    conf_text = f" (置信度{sorted_confidences[i]:.0%})"
                    text_x_conf = width + (abs(val) * 0.15 if val != 0 else 3)
                    ax.text(
                        text_x_conf,
                        bar.get_y() + bar.get_height() / 2,
                        conf_text,
                        va="center",
                        ha="left" if val >= 0 else "right",
                        fontsize=7.5,
                        color="#666666",
                    )

            ax.set_yticks(range(len(sorted_factors)))
            ax.set_yticklabels(sorted_factors, fontsize=10)
            ax.set_xlabel("贡献度", fontsize=10)
            ax.axvline(x=0, color="#333333", linewidth=0.9)
            ax.set_title(title, fontsize=13, fontweight="bold", pad=12)
            ax.grid(axis="x", alpha=0.2, linestyle="--")

            for spine in ["top", "right"]:
                ax.spines[spine].set_visible(False)

            fig.tight_layout()
            output_path = self._save_fig(fig, question_id, index)
            plt.close(fig)
            return self._relative_path(output_path)

        except Exception as e:
            logger.warning("Attribution chart failed: %s", e)
            return None

    def _save_fig(self, fig, question_id: str, index: int) -> Path:
        filename = f"{question_id}_{index}.jpg"
        output_path = self.output_dir / filename
        fig.savefig(output_path, dpi=180, bbox_inches="tight")
        return output_path

    @staticmethod
    def _relative_path(path: Path) -> str:
        return f"./result/{path.name}"
