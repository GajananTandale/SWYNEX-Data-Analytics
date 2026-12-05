# Titanic - Data Cleaning & Preparation

Cleaning and preparing a raw public dataset for analysis using Python (pandas).

## Dataset
- **Name:** Titanic
- **Source:** https://www.kaggle.com/c/titanic
- **Raw file:** `titanic.csv` (891 rows x 12 columns)
- **Cleaned file:** `titanic_cleaned.csv` (891 rows x 11 columns)

## Problems found
| Problem | Found |
|---|---|
| Missing values | 866 cells |
| Duplicate records | 0 rows |
| Incorrect data types | 7 columns |
| Inconsistent values | 0 columns |

## What I changed
- **Column names** (`(all)`): converted to snake_case (12)
- **Whitespace** (`name`): trimmed leading/trailing/double spaces (2)
- **Missing values** (`age`): placeholder text (N/A, '', ?, -) converted to blank (177)
- **Missing values** (`cabin`): placeholder text (N/A, '', ?, -) converted to blank (687)
- **Missing values** (`embarked`): placeholder text (N/A, '', ?, -) converted to blank (2)
- **Data types** (`passengerid`): text converted to numeric (Int64) (891)
- **Data types** (`survived`): text converted to numeric (Int64) (891)
- **Data types** (`pclass`): text converted to numeric (Int64) (891)
- **Data types** (`age`): text converted to numeric (Float64) (714)
- **Data types** (`sibsp`): text converted to numeric (Int64) (891)
- **Data types** (`parch`): text converted to numeric (Int64) (891)
- **Data types** (`fare`): text converted to numeric (Float64) (891)
- **Missing values** (`age`): filled with median (28.0) (177)
- **Missing values** (`cabin`): column dropped (77% missing) (687)
- **Missing values** (`embarked`): filled with most common value (S) (2)

Missing values: numeric columns were filled with the median, categorical columns with the most common value (or "Unknown" when more than 30% was missing), and columns with more than 60% missing were dropped. Outliers were only flagged, never deleted. See `cleaning_report.md` for the full before/after details.

## How to run
```bash
pip install pandas
python clean_data.py titanic.csv --name "Titanic" --source "https://www.kaggle.com/c/titanic"
```

## Files
- `clean_data.py` - the cleaning script
- `titanic.csv` - original dataset
- `titanic_cleaned.csv` - cleaned dataset
- `cleaning_report.md` - detailed log of every change
