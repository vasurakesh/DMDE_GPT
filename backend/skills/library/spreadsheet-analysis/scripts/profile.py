"""Describe each column of the CSV files in the folder: gaps, repeated rows, outliers."""

import csv
import statistics
from collections import Counter
from pathlib import Path


def number(text):
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def describe(path):
    with path.open(newline="", encoding="utf-8") as file:
        names, *rows = csv.reader(file)
    print(f"{path.name}: {len(rows)} rows, {len(names)} columns")
    repeated = sum(count - 1 for count in Counter(map(tuple, rows)).values())
    print(f"Rows that are there more than once: {repeated}")
    for index, name in enumerate(names):
        values = [row[index].strip() for row in rows if index < len(row)]
        filled = [value for value in values if value]
        line = f"- {name}: {len(values) - len(filled)} empty, {len(set(filled))} different"
        numbers = [n for n in map(number, filled) if n is not None]
        if filled and len(numbers) >= 0.8 * len(filled):
            line += f", from {min(numbers):g} to {max(numbers):g}"
            line += f", median {statistics.median(numbers):g}"
            if len(numbers) != len(filled):
                line += f", {len(filled) - len(numbers)} are not numbers"
            if len(numbers) >= 4:
                low, _, high = statistics.quantiles(numbers, n=4)
                reach = 1.5 * (high - low)
                odd = [n for n in numbers if n < low - reach or n > high + reach]
                if odd:
                    shown = ", ".join(f"{n:g}" for n in sorted(odd, key=abs)[-5:])
                    line += f", {len(odd)} outliers such as {shown}"
        print(line)


files = sorted(Path().glob("*.csv"))
for file in files:
    describe(file)
if not files:
    print("There is no CSV file. Give a spreadsheet to the script.")
