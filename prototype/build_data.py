# -*- coding: utf-8 -*-
"""Собирает data.js для кликабельного прототипа из результатов расчёта."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
weekly = pd.read_csv(ROOT / "data" / "weekly_demand.csv", parse_dates=["ds"])
forecast = pd.read_csv(ROOT / "results" / "forecast_test.csv", parse_dates=["ds"])
mape = pd.read_csv(ROOT / "results" / "mape_test.csv")
mape = mape[mape["default_code"] != "Среднее"]

TUNED = {
    "FURN-001": ("Мультипликативная", 0.05, 1),
    "FURN-002": ("Аддитивная", 0.2, 10),
    "FURN-003": ("Мультипликативная", 0.05, 1),
    "FURN-004": ("Мультипликативная", 0.05, 1),
    "FURN-005": ("Аддитивная", 0.005, 10),
}

products = []
for code, part in weekly.groupby("default_code", sort=True):
    part = part.sort_values("ds")
    name = part["name"].iloc[0]
    fc = forecast[forecast["default_code"] == code].sort_values("ds")
    row = mape[mape["default_code"] == code].iloc[0]
    tail = part.tail(52)
    points = []
    for _, item in tail.iterrows():
        hit = fc[fc["ds"] == item["ds"]]
        points.append({
            "ds": item["ds"].strftime("%Y-%m-%d"),
            "y": round(float(item["y"]), 1),
            "yhat": round(float(hit["yhat"].iloc[0]), 1) if len(hit) else None,
            "workdays": int(item["workdays"]),
            "promo": round(float(item["promo"]), 2),
        })
    test = [p for p in points if p["yhat"] is not None]
    errors = [p["y"] - p["yhat"] for p in test]
    sigma = float(pd.Series(errors).std(ddof=1))
    months = {}
    for p in test:
        monday = datetime.strptime(p["ds"], "%Y-%m-%d")
        thursday = monday + timedelta(days=3)
        key = thursday.strftime("%Y-%m")
        bucket = months.setdefault(key, {"y": 0.0, "yhat": 0.0})
        bucket["y"] += p["y"]
        bucket["yhat"] += p["yhat"]
    monthly = []
    for key in sorted(months):
        fact = months[key]["y"]
        pred = months[key]["yhat"]
        monthly.append({
            "month": key,
            "y": round(fact, 1),
            "yhat": round(pred, 1),
            "ape": round(abs(fact - pred) / fact * 100, 1) if fact else 0,
        })
    mode, cps, sps = TUNED[code]
    products.append({
        "code": code,
        "name": name,
        "mode": mode,
        "cps": cps,
        "sps": sps,
        "shortHistory": False,
        "mape": {
            "naive": round(float(row["seasonal_naive"]), 2),
            "hw": round(float(row["holt_winters"]), 2),
            "sarima": round(float(row["sarima"]), 2),
            "base": round(float(row["prophet_base"]), 2),
            "tuned": round(float(row["prophet_tuned"]), 2),
        },
        "sigma": round(sigma, 1),
        "safety": round(1.65 * sigma * (4 ** 0.5), 1),
        "points": points,
        "monthly": monthly,
    })

# Позиция с короткой историей показывает защитное правило модуля.
products.append({
    "code": "FURN-006",
    "name": "Тумба «Лида» (новая)",
    "mode": "Сезонный наивный",
    "cps": None,
    "sps": None,
    "shortHistory": True,
    "mape": {"naive": None, "hw": None, "sarima": None, "base": None, "tuned": None},
    "sigma": None,
    "safety": None,
    "points": [],
    "monthly": [],
    "weeks": 40,
})

out = ROOT / "prototype" / "data.js"
out.write_text("window.FORECAST_DATA = " + json.dumps({"limit": 15, "products": products}, ensure_ascii=False) + ";\n", encoding="utf-8")
print(out, "products", len(products))
