---
name: spreadsheet-analysis
description: Analyze a spreadsheet. Check its quality, compute totals and trends, and explain what the figures say. Use it for Excel or CSV files that are open as a spreadsheet in DMDEGPT.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: data
  inputs: The spreadsheet, and the question
allowed-tools: find_artifacts read_artifact analyze_table calculate make_artifact run_script
---

# Spreadsheet analysis

1. Find the spreadsheet and look at its columns.
2. Check the data before you calculate. If scripts can run here, run `scripts/profile.py` with the spreadsheet as its file: it counts empty cells, repeated rows and outliers in each column. If not, look at the columns with the tool for tables.
3. Turn the question of the user into figures: which column, which measure, grouped by what. Get every figure from a tool. Never add up in your head.
4. Answer in this order:
   - the answer in one sentence with its figure
   - a small table with the figures behind it
   - what stands out: the largest, the smallest, a change, an outlier
   - what to be careful about: empty cells, repeated rows, a short period
5. Offer a dashboard if the user wants to follow the figures.

## Rules

- Say which spreadsheet and which columns a figure comes from.
- Two things that change together do not prove that one causes the other.
- Round only at the end, and give the unit.
