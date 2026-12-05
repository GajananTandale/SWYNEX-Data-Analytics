# Cleaning report: Titanic


## Overview
|  | Before | After |
|---|---|---|
| Rows | 891 | 891 |
| Columns | 12 | 11 |
| Duplicate rows | 0 | 0 |
| Missing cells | 866 | 0 |

## Missing values per column
| Column | Missing before | Missing after |
|---|---|---|
| age | 177 | 0 |
| cabin | 687 | dropped |
| embarked | 2 | 0 |

## What was changed
| Step | Column | Change | Cells/rows |
|---|---|---|---|
| Column names | (all) | converted to snake_case | 12 |
| Whitespace | name | trimmed leading/trailing/double spaces | 2 |
| Missing values | age | placeholder text (N/A, '', ?, -) converted to blank | 177 |
| Missing values | cabin | placeholder text (N/A, '', ?, -) converted to blank | 687 |
| Missing values | embarked | placeholder text (N/A, '', ?, -) converted to blank | 2 |
| Data types | passengerid | text converted to numeric (Int64) | 891 |
| Data types | survived | text converted to numeric (Int64) | 891 |
| Data types | pclass | text converted to numeric (Int64) | 891 |
| Data types | age | text converted to numeric (Float64) | 714 |
| Data types | sibsp | text converted to numeric (Int64) | 891 |
| Data types | parch | text converted to numeric (Int64) | 891 |
| Data types | fare | text converted to numeric (Float64) | 891 |
| Missing values | age | filled with median (28.0) | 177 |
| Missing values | cabin | column dropped (77% missing) | 687 |
| Missing values | embarked | filled with most common value (S) | 2 |

## Possible outliers (flagged, not removed)
| Column | Values outside 1.5 x IQR |
|---|---|
| age | 66 |
| sibsp | 46 |
| fare | 116 |
