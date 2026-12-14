#!/usr/bin/env python3
"""Analyse repeated beaker-pouring experiments.

Install:  py -m pip install numpy pandas matplotlib
Run:      py analyse_pouring.py
Place this script beside h_17_v_40 and h_17_v_60, or edit DATA_ROOT below.
Optional: py analyse_pouring.py --root "C:\\Users\\YourName\\pouring_data"

Inputs: h_<height_cm>_v_<initial_volume_ml>/D_<angle>_<trial>.csv
Saves exactly THREE PNG graphs per height in a NEW dated pouring_png folder:
  collected_volume_vs_pouring_angle, rate_vs_time, volume_vs_time.
Raw CSVs are never changed. No PDFs, summary tables or motion plots are saved.

Calculations: initial offset = median of the first three pre-pour samples;
volume = (weight - offset) / density. Time curves align to detected onset and
show individual trials plus the mean over their shared recorded interval.
The angle graph shows individual final volumes and means +/- sample SD.
Only trials with a settled ending contribute to final-volume statistics.
Editable thresholds below define onset and settling; review console flags.
"""

from pathlib import Path
from datetime import datetime
import argparse
import re

try:
    import numpy as np
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")  # Save images without requiring a desktop display.
    import matplotlib.pyplot as plt
except ImportError as exc:
    raise SystemExit("Missing package. Run: py -m pip install numpy pandas matplotlib") from exc


# ---------------- SETTINGS YOU CAN CHANGE ----------------
DATA_ROOT = Path(__file__).resolve().parent
# Example alternative: DATA_ROOT = Path(r"C:\Users\YourName\Desktop\pouring_data")
LIQUID_DENSITY_G_ML = 1.0       # Approximate water density.
BASELINE_SAMPLES = 3           # These must be recorded BEFORE any water lands.
ONSET_MIN_RISE_G = 0.30        # Rise above baseline required to detect pouring.
ONSET_NOISE_MULTIPLIER = 5.0   # Also require rise > 5 x baseline sample SD.
ONSET_CONSECUTIVE_SAMPLES = 2  # Reject isolated weight spikes.
END_WINDOW_S = 2.0            # Estimate final weight from this tail window.
END_SLOPE_LIMIT_G_S = 0.20    # Heuristic for a settled end, not a physical standard.
END_RANGE_LIMIT_G = 0.50      # Maximum tail weight range for a settled end.
GRID_STEP_S = 0.5             # Grid for averaging onset-aligned curves.
PNG_DPI = 300                # High-resolution PNG images.
# ---------------------------------------------------------

REQUIRED = ["elapsed_s", "angle_y_deg", "gy_deg_s", "weight_g", "pouring_rate_g_s"]
GROUP_KEYS = ["height_cm", "initial_volume_ml", "nominal_angle_deg"]
FOLDER_RE = re.compile(r"h_([\d.]+)_v_([\d.]+)", re.I)
FILE_RE = re.compile(r"D[_-](-?\d+(?:\.\d+)?)_(\d+)\.csv", re.I)


def analyse_trial(path, height, initial_volume, angle, trial):
    df = pd.read_csv(path, encoding="utf-8-sig")
    df.columns = df.columns.str.strip()
    missing = set(REQUIRED) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    df = df[REQUIRED].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(df.to_numpy()).all():
        raise ValueError("Non-numeric, missing or infinite measurements; fix the CSV first")
    if len(df) < max(BASELINE_SAMPLES + ONSET_CONSECUTIVE_SAMPLES, 6):
        raise ValueError("Too few rows")
    t = df.elapsed_s.to_numpy()
    if np.any(np.diff(t) <= 0):
        raise ValueError("Timestamps must strictly increase; duplicate/reset timestamps found")
    w = df.weight_g.to_numpy()
    baseline = float(np.median(w[:BASELINE_SAMPLES]))
    noise = float(np.std(w[:BASELINE_SAMPLES], ddof=1))
    threshold = max(ONSET_MIN_RISE_G, ONSET_NOISE_MULTIPLIER * noise)
    volume = (w - baseline) / LIQUID_DENSITY_G_ML
    rate = df.pouring_rate_g_s.to_numpy() / LIQUID_DENSITY_G_ML
    onset_index = None
    for i in range(BASELINE_SAMPLES, len(w) - ONSET_CONSECUTIVE_SAMPLES + 1):
        if np.all(w[i:i + ONSET_CONSECUTIVE_SAMPLES] - baseline >= threshold):
            onset_index = i
            break
    onset = float(t[onset_index]) if onset_index is not None else np.nan

    tail = t >= t[-1] - END_WINDOW_S
    tail_duration = float(np.ptp(t[tail]))
    tail_slope = float(np.polyfit(t[tail] - t[tail][0], w[tail], 1)[0]) if tail.sum() >= 2 else np.nan
    end_volume = float((np.median(w[tail]) - baseline) / LIQUID_DENSITY_G_ML)
    settled = bool(tail.sum() >= 3 and tail_duration >= 0.75 * END_WINDOW_S
                   and abs(tail_slope) <= END_SLOPE_LIMIT_G_S
                   and np.ptp(w[tail]) <= END_RANGE_LIMIT_G)
    detected = onset_index is not None
    completed = detected and settled and end_volume > threshold / LIQUID_DENSITY_G_ML
    final = end_volume if completed else np.nan
    flags = []
    if not detected:
        flags.append("no_pour_detected")
    elif not completed:
        flags.append("end_not_settled_or_insufficient_tail; final_volume_unavailable")
    if np.ptp(w[:BASELINE_SAMPLES]) > ONSET_MIN_RISE_G:
        flags.append("unstable_baseline_check_first_samples")
    if end_volume > initial_volume * 1.05:
        flags.append("collected_volume_exceeds_start_check_offset_density_or_label")
    if np.max(np.diff(t)) > 2.5 * np.median(np.diff(t)):
        flags.append("large_timestamp_gap")
    summary = dict(source_file=str(path.resolve()), height_cm=height,
                   initial_volume_ml=initial_volume, nominal_angle_deg=angle, trial=trial,
                   samples=len(df), baseline_g=baseline, onset_threshold_g=threshold,
                   onset_elapsed_s=onset, median_sample_interval_s=float(np.median(np.diff(t))),
                   recording_duration_s=float(t[-1] - t[0]), end_settled=settled,
                   tail_slope_g_s=tail_slope, end_collected_ml=end_volume,
                   final_collected_ml=final,
                   flags="; ".join(flags))
    df["collected_ml"] = volume
    df["rate_ml_s"] = rate
    df["time_from_onset_s"] = t - onset
    return summary, df


def save_figure(fig, output, name):
    fig.savefig(output / f"{name}.png", dpi=PNG_DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def plot_time_curves(records, height, output):
    volumes = sorted({s["initial_volume_ml"] for s, _ in records})
    angles = sorted({s["nominal_angle_deg"] for s, _ in records})
    colours = {a: plt.get_cmap("tab10")(i % 10) for i, a in enumerate(angles)}
    for column, label, filename in [("collected_ml", "Collected volume (mL)", "volume_vs_time"),
                                    ("rate_ml_s", "Recorded pouring rate (mL/s)", "rate_vs_time")]:
        fig, axes = plt.subplots(1, len(volumes), figsize=(6.5 * len(volumes), 5.4),
                                 squeeze=False, layout="constrained")
        for ax, initial in zip(axes.flat, volumes):
            for angle in angles:
                trials = [d for s, d in records if s["initial_volume_ml"] == initial
                          and s["nominal_angle_deg"] == angle and np.isfinite(s["onset_elapsed_s"])]
                if not trials:
                    continue
                for d in trials:
                    ax.plot(d.time_from_onset_s, d[column], color=colours[angle], alpha=0.20, lw=1)
                # Mean only over time covered by EVERY trial; never pad shorter recordings.
                start = max(d.time_from_onset_s.iloc[0] for d in trials)
                end = min(d.time_from_onset_s.iloc[-1] for d in trials)
                grid = np.arange(np.ceil(start / GRID_STEP_S) * GRID_STEP_S, end + 1e-9, GRID_STEP_S)
                if len(grid):
                    ys = np.array([np.interp(grid, d.time_from_onset_s, d[column]) for d in trials])
                    ax.plot(grid, ys.mean(axis=0), color=colours[angle], lw=2.4,
                            label=f"{angle:g}° (n={len(trials)})")
            ax.axvline(0, color="grey", lw=0.8, ls="--")
            ax.set(title=f"Starting volume: {initial:g} mL", xlabel="Time from detected pouring onset (s)", ylabel=label)
            if ax.get_legend_handles_labels()[0]:
                ax.legend(fontsize=9)
        fig.suptitle(f"Height {height:g} cm | faint: individual trials; thick: mean over shared time")
        save_figure(fig, output, f"h_{height:g}_{filename}")


def plot_collected_volume_vs_angle(table, height, output):
    fig, ax = plt.subplots(figsize=(8, 6), layout="constrained")
    for vi, initial in enumerate(sorted(table.initial_volume_ml.unique())):
        subset = table[table.initial_volume_ml == initial]
        colour = plt.get_cmap("tab10")(vi % 10)
        stat = subset.groupby("nominal_angle_deg")["final_collected_ml"].agg(["mean", "std", "count"])
        stat = stat[stat["count"] > 0]
        if stat.empty:
            continue
        ax.plot(stat.index, stat["mean"], "o-", color=colour, lw=2, label=f"{initial:g} mL")
        repeated = stat[stat["count"] >= 2]
        ax.errorbar(repeated.index, repeated["mean"], yerr=repeated["std"],
                    fmt="none", ecolor=colour, capsize=5)
        for angle, group in subset.groupby("nominal_angle_deg"):
            values = group["final_collected_ml"].dropna().to_numpy()
            jitter = np.linspace(-0.65, 0.65, len(values)) if len(values) > 1 else np.zeros(len(values))
            ax.scatter(angle + jitter, values, s=24, color=colour, alpha=0.35)
    ax.set(xlabel="Pouring angle (degrees)", ylabel="Final collected volume (mL)",
           title=f"Collected Volume vs Pouring Angle | Height {height:g} cm")
    ax.set_xticks(sorted(table.nominal_angle_deg.unique()))
    ax.set_xlim(table.nominal_angle_deg.min() - 2, table.nominal_angle_deg.max() + 2)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(title="Starting water volume")
    else:
        ax.text(0.5, 0.5, "No trials with a settled recording end", ha="center", transform=ax.transAxes)
    save_figure(fig, output, f"h_{height:g}_collected_volume_vs_pouring_angle")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=DATA_ROOT, help="Parent directory containing experiment folders")
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"Folder does not exist: {root}")
    if LIQUID_DENSITY_G_ML <= 0 or GRID_STEP_S <= 0 or BASELINE_SAMPLES < 2:
        raise SystemExit("Density and grid step must be positive; baseline needs at least 2 samples.")
    records, skipped = [], []
    folders = sorted(p for p in root.rglob("*") if p.is_dir() and FOLDER_RE.fullmatch(p.name))
    if FOLDER_RE.fullmatch(root.name):
        folders.insert(0, root)
    for folder in folders:
        height, initial = map(float, FOLDER_RE.fullmatch(folder.name).groups())
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() != ".csv":
                continue
            match = FILE_RE.fullmatch(path.name)
            if not match:
                skipped.append({"file": str(path), "reason": "Expected filename D_70_1.csv (angle, trial)"})
                continue
            try:
                if initial <= 0 or height < 0:
                    raise ValueError("Folder volume must be positive and height nonnegative")
                records.append(analyse_trial(path, height, initial, abs(float(match[1])), int(match[2])))
            except (ValueError, OSError, pd.errors.ParserError) as exc:
                skipped.append({"file": str(path), "reason": str(exc)})
    if not records:
        for item in skipped:
            print(f"SKIPPED {item['file']}: {item['reason']}")
        raise SystemExit(f"No usable trials in {root}. Expected h_17_v_40/D_70_1.csv and similar files.")

    output = root / ("pouring_png_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    output.mkdir()
    table = pd.DataFrame([s for s, _ in records]).sort_values(GROUP_KEYS + ["trial"])
    duplicate = table.duplicated(GROUP_KEYS + ["trial"], keep=False)
    table.loc[duplicate, "flags"] = table.loc[duplicate, "flags"] + "; duplicate_condition_trial_check_source_files"
    plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.22,
                         "axes.spines.top": False, "axes.spines.right": False})
    for height in sorted(table.height_cm.unique()):
        selected = [(s, d) for s, d in records if s["height_cm"] == height]
        plot_time_curves(selected, height, output)
        plot_collected_volume_vs_angle(table[table.height_cm == height], height, output)
    for _, row in table[table["flags"].astype(bool)].iterrows():
        print(f"CHECK {row['source_file']}: {row['flags']}")
    for item in skipped:
        print(f"SKIPPED {item['file']}: {item['reason']}")
    print(f"Analysed {len(records)} trials. Saved {3 * table.height_cm.nunique()} PNG images.")
    print(f"Results saved to: {output}")


if __name__ == "__main__":
    main()
