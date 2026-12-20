"""Recreate the hourly UCI 2008 sample from the original UCI ZIP archive."""
from pathlib import Path
import argparse
import zipfile
import pandas as pd

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path, help="UCI dataset ZIP (see data/README.md)")
    args = parser.parse_args()
    with zipfile.ZipFile(args.archive) as archive:
        with archive.open("household_power_consumption.txt") as stream:
            raw = pd.read_csv(stream, sep=";", usecols=["Date", "Time", "Global_active_power"],
                              na_values="?", low_memory=False)
    timestamps = pd.to_datetime(raw.Date + " " + raw.Time, format="%d/%m/%Y %H:%M:%S")
    series = pd.Series(raw.Global_active_power.to_numpy(), index=timestamps, name="load_kw")
    year = series.loc["2008-01-01":"2008-12-31 23:59"]
    hourly = year.resample("h").agg(["mean", "count"]).rename(columns={"mean":"load_kw","count":"valid_minutes"})
    assert len(year) == 366 * 24 * 60 and len(hourly) == 8784
    assert hourly.load_kw.notna().all() and hourly.valid_minutes.between(1,60).all()
    output = Path(__file__).resolve().parent / "data" / "uci_household_2008_hourly.csv"
    hourly.to_csv(output, index_label="local_time", float_format="%.8f")
    print(f"{len(hourly)} hours, {(hourly.valid_minutes==60).sum()} complete")

if __name__ == "__main__":
    main()
