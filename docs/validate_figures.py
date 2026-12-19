"""Recompute the report's headline figures from the raw CSV.

Usage: python docs/validate_figures.py path/to/layoffs.csv
"""
import sys

import pandas as pd

df = pd.read_csv(sys.argv[1], na_values=["NULL"])
total = pd.to_numeric(df["total_laid_off"], errors="coerce")
dates = pd.to_datetime(df["date"], format="%m/%d/%Y", errors="coerce")

print("Rows:", len(df))
print("Rows with no total_laid_off:", int(total.isna().sum()))
print("Rows with a layoff count:", int(total.notna().sum()))
print("Exact duplicate rows:", int(df.duplicated().sum()))
print("Rows with 'United States.':", int((df["country"] == "United States.").sum()))
print("Total recorded layoffs:", int(total.sum()))
print("United States total:", int(total[df["country"] == "United States"].sum()))
print("Amazon total:", int(total[df["company"] == "Amazon"].sum()))
monthly = total.groupby(dates.dt.to_period("M")).sum()
print("Highest month:", monthly.idxmax(), int(monthly.max()))
