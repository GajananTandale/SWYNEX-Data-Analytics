#!/usr/bin/env python3
"""
Data Cleaning & Preparation pipeline (works on any CSV / Excel file)

What it does
  1. Standardises column names and trims stray whitespace
  2. Detects missing values (blank, N/A, null, ?, -, ...) and counts them
  3. Fixes incorrect data types (numbers stored as text, dates, yes/no flags)
  4. Fixes inconsistent values (Male / male / MALE, Mumbay -> Mumbai, ...)
  5. Removes duplicate records
  6. Handles missing values (median / mode / "Unknown", drops mostly-empty columns)
  7. Flags outliers (reported only, never deleted)
  8. Writes the cleaned dataset, cleaning_report.md and a ready-made README.md

Usage
  python clean_data.py data/raw.csv --name "Titanic" --source "https://..."

Requires: pandas   (pip install pandas)   (openpyxl only for .xlsx files)
"""

import argparse
import difflib
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nil", "?", "-", "--",
                  "unknown", "missing", "undefined", "#n/a", "not available"}
BOOL_MAP = {"yes": True, "no": False, "true": True, "false": False}
DATE_RE = re.compile(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|[A-Za-z]{3,9}\.? \d{1,2},? \d{2,4}|\d{1,2} [A-Za-z]{3,9}\.? \d{2,4}")
ID_HINT = re.compile(r"(^|_)(id|zip|zipcode|pin|pincode|postal|phone|mobile|sku|ticket)(_|$)")
DROP_COLUMN_THRESHOLD = 0.60     # drop columns with more than 60% missing
UNKNOWN_THRESHOLD = 0.30         # categorical columns with >30% missing -> "Unknown"


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def load(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path, dtype=str, keep_default_na=False)
    last_err = None
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=enc, skipinitialspace=True)
        except UnicodeDecodeError as err:
            last_err = err
    raise last_err


def snake(name) -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(name).strip()).strip("_").lower()
    return s or "column"


# --------------------------------------------------------------------------
# Cleaning
# --------------------------------------------------------------------------
class Cleaner:
    def __init__(self, raw: pd.DataFrame):
        self.raw = raw
        self.log = []                 # (step, column, what changed, count)
        self.examples = {}            # column -> list of "old -> new"
        self.outliers = {}
        self.stats = {}

    def note(self, step, col, what, count):
        if count:
            self.log.append((step, col, what, int(count)))

    # ---- helpers ----
    @staticmethod
    def _is_missing_token(s: pd.Series) -> pd.Series:
        return s.str.lower().isin(MISSING_TOKENS).fillna(False).astype(bool)

    def run(self) -> pd.DataFrame:
        raw = self.raw.copy()
        df = raw.copy()

        # 1. column names
        new_cols, seen = [], {}
        for c in df.columns:
            base = snake(c)
            seen[base] = seen.get(base, 0) + 1
            new_cols.append(base if seen[base] == 1 else f"{base}_{seen[base]}")
        renamed = sum(1 for a, b in zip(raw.columns, new_cols) if a != b)
        df.columns = new_cols
        raw.columns = new_cols
        self.note("Column names", "(all)", "converted to snake_case", renamed)

        # raw statistics
        raw_s = raw.astype("string")
        self.stats["rows_before"], self.stats["cols_before"] = raw.shape
        self.stats["missing_before"] = {c: int(self._is_missing_token(raw_s[c].str.strip()).sum()) for c in raw.columns}
        self.stats["dups_before"] = int(raw_s.duplicated().sum())

        # 2. whitespace
        for c in df.columns:
            before = df[c].astype("string")
            after = before.str.strip().str.replace(r"\s+", " ", regex=True)
            changed = (before != after).fillna(False).sum()
            df[c] = after
            self.note("Whitespace", c, "trimmed leading/trailing/double spaces", changed)

        # 3. missing-value tokens -> real NaN
        for c in df.columns:
            mask = self._is_missing_token(df[c]).to_numpy()
            already = df[c].isna().to_numpy()
            df.loc[mask, c] = pd.NA
            self.note("Missing values", c, "placeholder text (N/A, '', ?, -) converted to blank", (mask & ~already).sum())

        rows_before_empty = len(df)
        df = df.dropna(how="all")
        self.note("Structure", "(all)", "completely empty rows removed", rows_before_empty - len(df))
        dropped_empty_cols = [c for c in df.columns if df[c].isna().all()]
        df = df.drop(columns=dropped_empty_cols)
        for c in dropped_empty_cols:
            self.note("Structure", c, "dropped (completely empty column)", 1)

        # 4. data types
        for c in list(df.columns):
            df[c] = self._fix_type(df[c], c)

        # 5. inconsistent text values
        for c in df.columns:
            if pd.api.types.is_string_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]):
                df[c] = self._standardise_text(df[c], c)

        # 6. impossible values
        for c in df.columns:
            if re.search(r"(^|_)age$", c) and pd.api.types.is_numeric_dtype(df[c]):
                bad = ((df[c] < 0) | (df[c] > 120)).fillna(False)
                if bad.any():
                    df.loc[bad, c] = pd.NA
                    self.note("Invalid values", c, "impossible age (<0 or >120) set to blank", bad.sum())

        # 7. duplicates
        dups = int(df.duplicated().sum())
        df = df.drop_duplicates().reset_index(drop=True)
        self.note("Duplicates", "(all)", "exact duplicate rows removed", dups)
        self.stats["dups_removed"] = dups

        # 8. missing values
        missing_before_impute = {c: int(df[c].isna().sum()) for c in df.columns}
        self.stats["missing_mid"] = missing_before_impute
        n = max(len(df), 1)
        for c in list(df.columns):
            miss = df[c].isna().sum()
            if miss == 0:
                continue
            frac = miss / n
            if frac > DROP_COLUMN_THRESHOLD:
                df = df.drop(columns=c)
                self.note("Missing values", c, f"column dropped ({frac:.0%} missing)", miss)
                continue
            col = df[c]
            if pd.api.types.is_datetime64_any_dtype(col):
                self.note("Missing values", c, "left blank (dates are not guessed)", miss)
            elif pd.api.types.is_numeric_dtype(col) and not pd.api.types.is_bool_dtype(col):
                med = col.median()
                fill = int(round(med)) if str(col.dtype) == "Int64" else med
                df[c] = col.fillna(fill)
                self.note("Missing values", c, f"filled with median ({fill})", miss)
            elif frac > UNKNOWN_THRESHOLD:
                df[c] = col.fillna("Unknown")
                self.note("Missing values", c, "filled with 'Unknown' (too many gaps to guess)", miss)
            else:
                mode = col.mode(dropna=True)
                fill = mode.iloc[0] if len(mode) else "Unknown"
                df[c] = col.fillna(fill)
                self.note("Missing values", c, f"filled with most common value ({fill})", miss)

        # 9. outliers (report only)
        for c in df.columns:
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]) and not ID_HINT.search(c):
                x = df[c].astype(float)
                q1, q3 = x.quantile(0.25), x.quantile(0.75)
                iqr = q3 - q1
                if iqr > 0:
                    cnt = int(((x < q1 - 1.5 * iqr) | (x > q3 + 1.5 * iqr)).sum())
                    if cnt:
                        self.outliers[c] = cnt

        self.stats["rows_after"], self.stats["cols_after"] = df.shape
        self.stats["missing_after"] = {c: int(df[c].isna().sum()) for c in df.columns}
        return df

    # ---- type detection ----
    def _fix_type(self, s: pd.Series, col: str) -> pd.Series:
        nonnull = s.dropna()
        if nonnull.empty:
            return s
        vals = set(nonnull.str.lower().unique())

        # yes / no / true / false
        if vals <= set(BOOL_MAP):
            out = s.str.lower().map(BOOL_MAP).astype("boolean")
            self.note("Data types", col, "text yes/no converted to boolean", len(nonnull))
            return out

        # identifier-like columns stay text (keeps leading zeros)
        keep_text = bool(ID_HINT.search(col)) or nonnull.str.match(r"^0\d+$").any()

        # numbers stored as text
        if not keep_text:
            cleaned = s.str.replace(r"^\((.*)\)$", r"-\1", regex=True).str.replace(r"[,\s$€£₹%]", "", regex=True)
            num = pd.to_numeric(cleaned, errors="coerce")
            ok = int(num.notna().sum())
            if ok / len(nonnull) >= 0.90:
                bad = nonnull[num.loc[nonnull.index].isna()]
                if len(bad):
                    self.note("Data types", col, "non-numeric entries could not be converted -> blank", len(bad))
                    self.examples[col] = [f"'{v}' -> blank" for v in bad.unique()[:5]]
                if (num.dropna() % 1 == 0).all():
                    num = num.astype("Int64")
                self.note("Data types", col, f"text converted to numeric ({num.dtype})", ok)
                return num

        # dates
        if nonnull.str.contains(DATE_RE).mean() >= 0.90:
            dt = pd.to_datetime(s, errors="coerce", format="mixed")
            ok = int(dt.notna().sum())
            if ok / len(nonnull) >= 0.90:
                bad = int(len(nonnull) - ok)
                self.note("Data types", col, "text converted to datetime", ok)
                self.note("Data types", col, "unparseable dates -> blank", bad)
                return dt

        return s

    # ---- inconsistent values ----
    def _standardise_text(self, s: pd.Series, col: str) -> pd.Series:
        nonnull = s.dropna()
        n_unique = nonnull.nunique()
        if n_unique == 0 or n_unique > 300 or not (n_unique <= 50 or n_unique / len(nonnull) <= 0.05):
            return s
        counts = nonnull.value_counts()

        # A) same value written with different case / punctuation / spacing
        groups = {}
        for variant, cnt in counts.items():
            key = re.sub(r"[^a-z0-9]+", "", variant.lower())
            groups.setdefault(key, []).append((variant, cnt))
        mapping = {}
        for variants in groups.values():
            # prefer a neatly written variant (Title Case) over ALL CAPS / all lower, then the most frequent
            best = max(variants, key=lambda vc: (vc[0][:1].isupper() and not vc[0].isupper(), vc[1]))[0]
            for v, _ in variants:
                if v != best:
                    mapping[v] = best

        # B) rare spelling mistakes of a common value
        merged_counts = {}
        for variant, cnt in counts.items():
            target = mapping.get(variant, variant)
            merged_counts[target] = merged_counts.get(target, 0) + cnt
        kept = []
        for v, c in sorted(merged_counts.items(), key=lambda kv: -kv[1]):
            target = None
            for k, kc in kept:
                if (len(v) >= 5 and len(k) >= 5 and not re.search(r"\d", v + k) and c <= 0.2 * kc
                        and difflib.SequenceMatcher(None, v.lower(), k.lower()).ratio() >= 0.80):
                    target = k
                    break
            if target:
                for orig in [o for o, t in mapping.items() if t == v] + [v]:
                    mapping[orig] = target
            else:
                kept.append((v, c))

        if not mapping:
            return s
        changed = int(sum(counts[v] for v in mapping if v in counts))
        self.note("Inconsistent values", col, f"{len(mapping)} variants standardised (case/spelling)", changed)
        self.examples.setdefault(col, []).extend(f"'{a}' -> '{b}'" for a, b in list(mapping.items())[:5])
        return s.map(lambda v: mapping.get(v, v) if pd.notna(v) else v)


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------
def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def build_report(cl: Cleaner, name: str) -> str:
    st = cl.stats
    parts = [f"# Cleaning report: {name}\n"]
    parts.append("## Overview\n" + md_table(
        ["", "Before", "After"],
        [["Rows", st["rows_before"], st["rows_after"]],
         ["Columns", st["cols_before"], st["cols_after"]],
         ["Duplicate rows", st["dups_before"], 0],
         ["Missing cells", sum(st["missing_before"].values()), sum(st["missing_after"].values())]]))

    rows = []
    for c, b in st["missing_before"].items():
        c2 = c
        a = st["missing_after"].get(c2)
        if b or (a not in (None, 0)):
            rows.append([c, b, "dropped" if a is None else a])
    if rows:
        parts.append("## Missing values per column\n" + md_table(["Column", "Missing before", "Missing after"], rows))

    if cl.log:
        parts.append("## What was changed\n" + md_table(["Step", "Column", "Change", "Cells/rows"], [list(r) for r in cl.log]))

    if cl.examples:
        lines = []
        for col, exs in cl.examples.items():
            lines.append(f"- **{col}**: " + "; ".join(exs[:5]))
        parts.append("## Examples\n" + "\n".join(lines))

    if cl.outliers:
        parts.append("## Possible outliers (flagged, not removed)\n" + md_table(
            ["Column", "Values outside 1.5 x IQR"], [[c, n] for c, n in cl.outliers.items()]))
    return "\n\n".join(parts) + "\n"


def build_readme(cl: Cleaner, name: str, source: str, raw_file: str, cleaned_file: str) -> str:
    st = cl.stats
    summary = [f"- **{step}** (`{col}`): {what} ({cnt})" for step, col, what, cnt in cl.log]
    return f"""# {name} - Data Cleaning & Preparation

Cleaning and preparing a raw public dataset for analysis using Python (pandas).

## Dataset
- **Name:** {name}
- **Source:** {source}
- **Raw file:** `{raw_file}` ({st['rows_before']} rows x {st['cols_before']} columns)
- **Cleaned file:** `{cleaned_file}` ({st['rows_after']} rows x {st['cols_after']} columns)

## Problems found
| Problem | Found |
|---|---|
| Missing values | {sum(st['missing_before'].values())} cells |
| Duplicate records | {st['dups_before']} rows |
| Incorrect data types | {sum(1 for r in cl.log if r[0] == 'Data types' and 'converted' in r[2])} columns |
| Inconsistent values | {sum(1 for r in cl.log if r[0] == 'Inconsistent values')} columns |

## What I changed
{chr(10).join(summary) if summary else '- The dataset was already clean.'}

Missing values: numeric columns were filled with the median, categorical columns with the most common value (or "Unknown" when more than 30% was missing), and columns with more than 60% missing were dropped. Outliers were only flagged, never deleted. See `cleaning_report.md` for the full before/after details.

## How to run
```bash
pip install pandas
python clean_data.py {raw_file} --name "{name}" --source "{source}"
```

## Files
- `clean_data.py` - the cleaning script
- `{raw_file}` - original dataset
- `{cleaned_file}` - cleaned dataset
- `cleaning_report.md` - detailed log of every change
"""


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Clean a raw dataset and document the changes.")
    ap.add_argument("input", help="path to a .csv or .xlsx file")
    ap.add_argument("--name", help="dataset name for the README (default: file name)")
    ap.add_argument("--source", default="<add dataset link here>", help="where the dataset came from")
    ap.add_argument("--output", help="cleaned file path (default: <input>_cleaned.csv)")
    args = ap.parse_args()

    path = Path(args.input)
    if not path.exists():
        sys.exit(f"File not found: {path}")
    name = args.name or path.stem.replace("_", " ").title()
    out_path = Path(args.output) if args.output else path.with_name(path.stem + "_cleaned.csv")

    cleaner = Cleaner(load(path))
    cleaned = cleaner.run()
    cleaned.to_csv(out_path, index=False)
    Path("cleaning_report.md").write_text(build_report(cleaner, name), encoding="utf-8")
    Path("README.md").write_text(build_readme(cleaner, name, args.source, path.as_posix(), out_path.as_posix()), encoding="utf-8")

    st = cleaner.stats
    print(f"Rows: {st['rows_before']} -> {st['rows_after']} | Columns: {st['cols_before']} -> {st['cols_after']}")
    print(f"Duplicates removed: {st['dups_removed']} | Missing cells: {sum(st['missing_before'].values())} -> {sum(st['missing_after'].values())}")
    print(f"Saved: {out_path}, cleaning_report.md, README.md")


if __name__ == "__main__":
    main()
