"""Static exploratory data analysis plots saved under reports/figures."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def generate_figures(
    cleaned_dir: str | Path | None = None,
    figures_dir: str | Path | None = None,
) -> list[Path]:
    root = Path(cleaned_dir) if cleaned_dir else Path(__file__).resolve().parents[1] / "Dataset" / "cleaned"
    output = Path(figures_dir) if figures_dir else Path(__file__).resolve().parents[1] / "reports" / "figures"
    output.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for feeder_id in ("MH01", "BR02"):
        hourly = pd.read_csv(root / f"{feeder_id}_hourly.csv", parse_dates=["timestamp"])
        daily = pd.read_csv(root / f"{feeder_id}_daily.csv", parse_dates=["date"])
        monthly = pd.read_csv(root / f"{feeder_id}_monthly.csv", parse_dates=["month"])
        daily_values = daily.dropna(subset=["consumption_kwh"])
        hourly_values = hourly.dropna(subset=["consumption_kwh"]).copy()
        hourly_values["hour"] = hourly_values["timestamp"].dt.hour

        plots = (
            (
                "daily",
                daily_values["date"],
                daily_values["consumption_kwh"],
                "Date",
                "Daily consumption (kWh)",
                "Daily consumption trend",
            ),
            (
                "monthly",
                monthly["month"],
                monthly["consumption_kwh"],
                "Month",
                "Monthly consumption (kWh)",
                "Monthly seasonality",
            ),
        )
        for suffix, x, y, xlabel, ylabel, title in plots:
            fig, axis = plt.subplots(figsize=(10, 4))
            axis.plot(x, y, linewidth=1.2)
            axis.set(title=f"{feeder_id} — {title}", xlabel=xlabel, ylabel=ylabel)
            fig.tight_layout()
            path = output / f"{feeder_id}_{suffix}.png"
            fig.savefig(path, dpi=140)
            plt.close(fig)
            saved.append(path)

        fig, axis = plt.subplots(figsize=(8, 4))
        hourly_values.groupby("hour")["consumption_kwh"].mean().plot(
            ax=axis, marker="o"
        )
        axis.set(
            title=f"{feeder_id} — Average hourly load profile",
            xlabel="Hour of day",
            ylabel="Mean consumption (kWh)",
        )
        fig.tight_layout()
        path = output / f"{feeder_id}_hourly_profile.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        saved.append(path)

        fig, axis = plt.subplots(figsize=(8, 4))
        axis.hist(daily_values["consumption_kwh"], bins=30, edgecolor="white")
        axis.set(
            title=f"{feeder_id} — Daily consumption distribution",
            xlabel="Daily consumption (kWh)",
            ylabel="Frequency",
        )
        fig.tight_layout()
        path = output / f"{feeder_id}_distribution.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        saved.append(path)
    return saved


if __name__ == "__main__":
    print("\n".join(str(path) for path in generate_figures()))
