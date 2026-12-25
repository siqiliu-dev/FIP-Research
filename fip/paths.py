"""Input contracts and output directories for both entry points."""
from pathlib import Path
import shutil
import os

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference"
RAW = Path(os.environ.get("FIP_RAW", ROOT / "data" / "raw")).expanduser()
WORK = Path(os.environ.get("FIP_WORK", ROOT / "work")).expanduser()
FILES = (
    "Stock1925-1999.csv", "Stock2000-2025.csv", "StockMonth1925-2025.csv",
    "Compustat_Annual1950-2025.csv", "Linking Table.csv",
    "CRSP_Delisting_Information.csv", "CRSP_Delisting1925-2026.csv",
    "F-F_Research_Data_Factors_CSV.zip", "F-F_Research_Data_Factors_daily_CSV.zip",
    "F-F_Momentum_Factor_daily_CSV.zip",
)


def initialize(raw, work):
    missing = [name for name in FILES if not (raw / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Check FIP_RAW ({raw}) and SOURCES.md. Missing " + ", ".join(missing))
    data = work / "aggregates"
    data.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCE / "inputs/published.csv", data / "published.csv")
    return data


def output_dir(dest):
    for sub in ("tables", "figures", "series"):
        (dest / sub).mkdir(exist_ok=True, parents=True)
    return dest
