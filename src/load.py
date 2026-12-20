"""Load the documented yearly CEEW smart-meter CSV files in bounded chunks."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


FEEDERS = {
    "MH01": {
        "location": "Mathura",
        "feeder_type": "Peri-Urban",
        "description": "Mathura — Peri-Urban feeder",
    },
    "BR02": {
        "location": "Bareilly",
        "feeder_type": "Urban Municipal",
        "description": "Bareilly — Urban Municipal feeder",
    },
}

SOURCE_FILES = {
    "MH01": (
        "CEEW - Smart meter data Mathura 2019.csv",
        "CEEW - Smart meter data Mathura 2020.csv",
        "SM Cleaned Data MH2021.csv",
    ),
    "BR02": (
        "SM Cleaned Data BR2019.csv",
        "CEEW - Smart meter data Bareilly 2020.csv",
        "CEEW - Smart meter data Bareilly 2021.csv",
    ),
}
CHUNK_SIZE = 200_000
SOURCE_TIMESTAMP_COLUMN = "x_Timestamp"
SOURCE_VALUE_COLUMN = "t_kWh"
SOURCE_METER_COLUMN = "meter"


def load_feeder(feeder_id: str, raw_dir: str | Path | None = None) -> pd.DataFrame:
    """Read three yearly source files and retain only the requested meter."""
    feeder_id = feeder_id.upper()
    if feeder_id not in FEEDERS:
        raise ValueError(f"Unsupported feeder ID: {feeder_id}")

    if raw_dir is None:
        raw_dir = Path(__file__).resolve().parents[1] / "Dataset" / "raw"
    raw_path = Path(raw_dir)
    if not raw_path.is_dir():
        raise FileNotFoundError(f"Raw dataset directory does not exist: {raw_path}")

    files_by_name = {
        path.name.casefold(): path
        for path in raw_path.rglob("*")
        if path.is_file() and path.suffix.casefold() == ".csv"
    }
    missing = [
        filename
        for filename in SOURCE_FILES[feeder_id]
        if filename.casefold() not in files_by_name
    ]
    if missing:
        raise FileNotFoundError(
            f"Missing required {feeder_id} yearly source file(s) in {raw_path}: "
            + ", ".join(missing)
        )

    frames = []
    for filename in SOURCE_FILES[feeder_id]:
        path = files_by_name[filename.casefold()]
        chunks = pd.read_csv(
            path,
            usecols=[
                SOURCE_TIMESTAMP_COLUMN,
                SOURCE_VALUE_COLUMN,
                SOURCE_METER_COLUMN,
            ],
            dtype={SOURCE_METER_COLUMN: "string"},
            chunksize=CHUNK_SIZE,
        )
        for chunk in chunks:
            meter_mask = (
                chunk[SOURCE_METER_COLUMN].str.strip().eq(feeder_id).fillna(False)
            )
            selected = chunk.loc[meter_mask].copy()
            if selected.empty:
                continue
            selected["_source_file"] = path.name
            frames.append(selected)
    if not frames:
        raise ValueError(
            f"No rows for meter {feeder_id} were found in its yearly source files."
        )

    result = pd.concat(frames, ignore_index=True, sort=False)
    result["_feeder_id"] = feeder_id
    result["_location"] = FEEDERS[feeder_id]["location"]
    result["_feeder_type"] = FEEDERS[feeder_id]["feeder_type"]
    return result


def load_datasets(raw_dir: str | Path | None = None) -> dict[str, pd.DataFrame]:
    """Load both Phase 1 feeders from the raw data directory."""
    return {feeder_id: load_feeder(feeder_id, raw_dir) for feeder_id in FEEDERS}


if __name__ == "__main__":
    for _feeder, _frame in load_datasets().items():
        print(f"{_feeder}: loaded {_frame.shape[0]} source rows")
