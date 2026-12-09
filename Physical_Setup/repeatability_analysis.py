"""Calculate manual pouring repeatability from one CSV per trial.

Place this script inside `Physical Setup`, beside h_17_v_40 and h_17_v_60.
Run: python repeatability_analysis.py

Expected folder layout (subfolders can have additional levels):
    Physical Setup/
        repeatability_analysis.py
        h_17_v_40/
            D-70/  trial_1.csv, trial_2.csv, ...
            D-80/  ...
            D-90/  ...
            D-100/ ...
        h_17_v_60/
            D-70/  ...
            D-80/  ...
            D-90/  ...
            D-100/ ...
"""

from pathlib import Path
import re
import pandas as pd

# ------------------------- SETTINGS -------------------------
BASE_DIR = Path(__file__).resolve().parent
FOLDERS = {40: BASE_DIR / "h_17_v_40", 60: BASE_DIR / "h_17_v_60"}
ANGLES = (70, 80, 90, 100)

# "difference": last stable reading - first stable reading. Use when the
# recording starts BEFORE the pouring begins (recommended).
# "final": use the final reading itself. Use when the scale is already
# zeroed and your CSV contains only the final/cumulative measurement.
MEASUREMENT_MODE = "difference"  # Change to "final" if appropriate.

# For water, approximately 1 g = 1 mL at laboratory temperature.
GRAMS_PER_ML = 1.0
OUTPUT_DIR = BASE_DIR / "repeatability_results"
# ------------------------------------------------------------


def identify_angle(path: Path, experiment_folder: Path):
    """Read angle from D-70, D80, angle_90, etc., in folders or filename."""
    relative = path.relative_to(experiment_folder)
    for part in reversed(relative.parts):
        match = re.search(
            r"(?i)(?:^|[^a-z0-9])(?:angle|d)[ _-]*(70|80|90|100)(?!\d)",
            part,
        )
        if match:
            return int(match.group(1))
        # Also allow a folder named exactly "70", "80deg", etc.
        match = re.fullmatch(r"(70|80|90|100)(?:\s*deg|°)?", part, re.I)
        if match:
            return int(match.group(1))
    return None


def normalized(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")


def find_measurement_column(df):
    """Prefer collected volume; otherwise use receiving load-cell mass."""
    keys = {normalized(col): col for col in df.columns}
    preferred = (
        "collected_volume_ml", "received_volume_ml", "collected_ml",
        "collected_volume", "volume_collected_ml",
        "weight_g", "load_cell_weight_g", "loadcell_weight_g",
        "load_cell_g", "loadcell_g", "mass_g", "collected_mass_g",
        "water_weight_g", "weight", "mass",
    )
    for key in preferred:
        if key in keys:
            unit = "ml" if "volume" in key or key == "collected_ml" else "g"
            return keys[key], unit

    # Handles variant names such as 'Load Cell (grams)' / 'Weight (g)'.
    for key, original in keys.items():
        if "rate" in key or "initial" in key or "target" in key:
            continue
        if "collected" in key and ("volume" in key or key.endswith("ml")):
            return original, "ml"
        if "weight" in key or "loadcell" in key or "load_cell" in key:
            return original, "g"
    raise ValueError(f"No collected-volume or load-cell column. Columns: {list(df.columns)}")


def measure_trial(csv_path):
    """Read a trial CSV and return its collected water volume in mL."""
    df = pd.read_csv(csv_path, sep=None, engine="python", encoding="utf-8-sig")
    column, unit = find_measurement_column(df)
    values = pd.to_numeric(
        df[column].astype(str).str.strip().str.replace(",", ".", regex=False),
        errors="coerce",
    ).dropna()
    if values.empty:
        raise ValueError(f"No numeric data in {column!r}")

    # Median of small windows reduces sensor noise. The first and last windows
    # must not overlap for short recordings.
    n = len(values)
    window = min(max(3, round(n * 0.05)), 25, max(1, n // 4))
    first = float(values.iloc[:window].median())
    last = float(values.iloc[-window:].median())

    if MEASUREMENT_MODE == "difference" and n > 1:
        measured = last - first
    elif MEASUREMENT_MODE == "final":
        measured = last
    elif n == 1:
        measured = last  # A single-row summary cannot have a baseline.
    else:
        raise ValueError(f"Unknown MEASUREMENT_MODE: {MEASUREMENT_MODE}")

    volume_ml = measured / GRAMS_PER_ML if unit == "g" else measured
    return round(volume_ml, 4), n, column


def fmt_cell(data):
    if data is None or data["count"] == 0:
        return "—"
    if data["count"] == 1:
        return f'{data["mean_ml"]:.2f} ± N/A (n=1)'
    return f'{data["mean_ml"]:.2f} ± {data["sd_ml"]:.2f}'


def main():
    if MEASUREMENT_MODE not in {"difference", "final"}:
        raise ValueError("MEASUREMENT_MODE must be 'difference' or 'final'")

    trials, problems = [], []
    for input_ml, folder in FOLDERS.items():
        if not folder.exists():
            problems.append(f"MISSING FOLDER: {folder}")
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.suffix.lower() != ".csv":
                continue
            angle = identify_angle(path, folder)
            if angle not in ANGLES:
                problems.append(f"UNKNOWN ANGLE (skipped): {path.relative_to(BASE_DIR)}")
                continue
            try:
                collected_ml, samples, source_col = measure_trial(path)
                if collected_ml < 0:
                    problems.append(
                        f"NEGATIVE VOLUME (check): {path.relative_to(BASE_DIR)} "
                        f"-> {collected_ml:.2f} mL"
                    )
                trials.append({
                    "input_ml": input_ml, "angle_deg": angle,
                    "trial_file": str(path.relative_to(BASE_DIR)),
                    "collected_ml": collected_ml, "samples": samples,
                    "source_column": source_col,
                })
            except Exception as exc:
                problems.append(f"COULD NOT READ {path.relative_to(BASE_DIR)}: {exc}")

    if not trials:
        print("No readable trials found. Verify your folder names and CSV headers.")
        if problems:
            print("\n".join(problems))
        return

    OUTPUT_DIR.mkdir(exist_ok=True)
    per_trial = pd.DataFrame(trials).sort_values(
        ["input_ml", "angle_deg", "trial_file"]
    )
    per_trial.to_csv(OUTPUT_DIR / "repeatability_trials.csv", index=False)

    grouped = per_trial.groupby(["input_ml", "angle_deg"])["collected_ml"]
    stats = grouped.agg(count="count", mean_ml="mean", sd_ml="std").reset_index()
    stats["cv_percent"] = 100 * stats["sd_ml"] / stats["mean_ml"].replace(0, float("nan"))
    stats = stats.round({"mean_ml": 3, "sd_ml": 3, "cv_percent": 2})
    stats.to_csv(OUTPUT_DIR / "repeatability_summary.csv", index=False)

    lookup = {(int(row["input_ml"]), int(row["angle_deg"])): row
              for _, row in stats.iterrows()}

    lines = [
        "| Angle | 40 mL: Mean ± SD (mL) | 60 mL: Mean ± SD (mL) |",
        "|:---:|:---:|:---:|",
    ]
    for angle in ANGLES:
        lines.append(f"| {angle}° | {fmt_cell(lookup.get((40, angle)))} "
                     f"| {fmt_cell(lookup.get((60, angle)))} |")

    table = "\n".join(lines)
    (OUTPUT_DIR / "repeatability_table.md").write_text(table + "\n", encoding="utf-8")

    print(f"\nProcessed {len(per_trial)} CSV trials. Measurement mode: {MEASUREMENT_MODE}")
    if len(per_trial) != 164:
        print(f"CHECK: expected 164 trials from your project description, found {len(per_trial)}. "
              "Check missing/extra CSVs or whether multiple trials share a file.")
    print(f"SD uses sample standard deviation (n - 1).\n\n{table}")
    print("\nTrial counts by condition:")
    print(stats[["input_ml", "angle_deg", "count"]].to_string(index=False))
    print(f"\nResults saved to: {OUTPUT_DIR}")
    if problems:
        print(f"\n{len(problems)} warning(s):")
        for problem in problems:
            print(" -", problem)


if __name__ == "__main__":
    main()
