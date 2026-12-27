"""Convert the downloaded UCI Online Retail II Excel file to Parquet (both sheets stacked).

Source: Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository.
        https://doi.org/10.24432/C5CG6D  (licence: CC BY 4.0)
Usage:  python -I scripts/prepare_data.py <input.xlsx> <output.parquet>
"""
import sys

import pandas as pd

src, dst = sys.argv[1], sys.argv[2]
frames = []
for sheet in ("Year 2009-2010", "Year 2010-2011"):
    df = pd.read_excel(src, sheet_name=sheet, engine="openpyxl")
    df["source_sheet"] = sheet
    frames.append(df)
    print(sheet, len(df), flush=True)
out = pd.concat(frames, ignore_index=True)
out["Customer ID"] = out["Customer ID"].astype("Float64")
out["Invoice"] = out["Invoice"].astype(str)
out["StockCode"] = out["StockCode"].astype(str)
out["Description"] = out["Description"].astype("string")
out["Country"] = out["Country"].astype("string")
out.to_parquet(dst, index=False)
print("rows", len(out), "->", dst)
