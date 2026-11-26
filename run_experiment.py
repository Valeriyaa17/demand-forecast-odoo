# -*- coding: utf-8 -*-
"""Прогноз спроса: модельные продажи мебели, Prophet и сравнение методов.

Запуск из корня проекта:
    python run_experiment.py
"""

from __future__ import annotations

import warnings
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "weekly_demand.csv"
RESULT_PATH = ROOT / "results" / "mape_test.csv"
FORECAST_PATH = ROOT / "results" / "forecast_test.csv"

TRAIN_WEEKS = 208
TEST_WEEKS = 26
SEED = 2026
FIRST_MONDAY = date(2022, 1, 3)

# Параметры, выбранные скользящей кросс-валидацией (таблица 3.2 курсового проекта).
TUNED = {
    "FURN-001": ("multiplicative", 0.05, 1.0),
    "FURN-002": ("additive", 0.2, 10.0),
    "FURN-003": ("multiplicative", 0.05, 1.0),
    "FURN-004": ("multiplicative", 0.05, 1.0),
    "FURN-005": ("additive", 0.005, 10.0),
}

PRODUCTS = [
    ("FURN-001", "Шкаф-купе «Неман»", 340, 1.625, 10, 0.30, 0.07),
    ("FURN-002", "Кухонный гарнитур «Августов»", 155, 1.487, 10, 0.20, 0.09),
    ("FURN-003", "Стол письменный «Лида»", 520, 1.115, 8, 0.48, 0.07),
    ("FURN-004", "Комод «Свислочь»", 270, 1.258, 10, 0.16, 0.08),
    ("FURN-005", "Кровать «Гродно»", 190, 1.658, 4, 0.24, 0.08),
]

FIXED_HOLIDAYS = {
    (1, 1), (1, 2), (1, 7),
    (3, 8),
    (5, 1), (5, 9),
    (7, 3),
    (11, 7),
    (12, 25),
}

# Плановые акции: март, август, ноябрь, по две недели.
PROMO_WINDOWS = ((3, 7, 20), (8, 4, 17), (11, 3, 16))


def mondays(n_weeks: int) -> list[date]:
    return [FIRST_MONDAY + timedelta(days=7 * i) for i in range(n_weeks)]


def is_holiday(day: date) -> bool:
    return (day.month, day.day) in FIXED_HOLIDAYS


def workdays_in_week(monday: date) -> int:
    count = 0
    for offset in range(7):
        day = monday + timedelta(days=offset)
        if day.weekday() < 5 and not is_holiday(day):
            count += 1
    return count


def promo_share(monday: date) -> float:
    covered = 0
    for offset in range(7):
        day = monday + timedelta(days=offset)
        for month, start_day, end_day in PROMO_WINDOWS:
            if day.month == month and start_day <= day.day <= end_day:
                covered += 1
                break
    return covered / 7.0


def is_new_year_week(monday: date) -> bool:
    for offset in range(7):
        day = monday + timedelta(days=offset)
        if (day.month == 12 and day.day >= 21) or (day.month == 1 and day.day <= 9):
            return True
    return False


def new_year_holidays(weeks: list[date]) -> pd.DataFrame:
    rows = [
        {"holiday": "new_year", "ds": pd.Timestamp(day)}
        for day in weeks
        if is_new_year_week(day)
    ]
    return pd.DataFrame(rows)


def build_weekly() -> pd.DataFrame:
    """Дневные отгрузки сворачиваются в 234 недели по каждой позиции."""
    weeks = mondays(TRAIN_WEEKS + TEST_WEEKS)
    rng = np.random.default_rng(SEED)
    frames = []
    for code, name, level0, growth, peak_month, amplitude, noise in PRODUCTS:
        level1 = level0 * growth
        rows = []
        for index, monday in enumerate(weeks):
            level = level0 + (level1 - level0) * min(index, TRAIN_WEEKS - 1) / (TRAIN_WEEKS - 1)
            # После обучающего окна тренд продолжается с тем же шагом.
            if index >= TRAIN_WEEKS:
                step = (level1 - level0) / (TRAIN_WEEKS - 1)
                level = level1 + step * (index - (TRAIN_WEEKS - 1))
            peak = date(monday.year, peak_month, 15)
            shift = ((monday - peak).days) / 365.25
            season = 1.0 + amplitude * np.cos(2 * np.pi * shift)
            promo = promo_share(monday)
            season *= 1.0 + 0.35 * promo
            if is_new_year_week(monday):
                season *= 0.72
            daily = []
            for offset in range(7):
                day = monday + timedelta(days=offset)
                if day.weekday() == 6 or is_holiday(day):
                    continue
                factor = 0.5 if day.weekday() == 5 else 1.0
                qty = level / 5.5 * factor * season
                qty *= float(rng.lognormal(0.0, noise))
                daily.append(max(qty, 0.0))
            rows.append({
                "default_code": code,
                "name": name,
                "ds": pd.Timestamp(monday),
                "y": float(np.sum(daily)),
                "workdays": workdays_in_week(monday),
                "promo": promo,
            })
        frames.append(pd.DataFrame(rows))
    return pd.concat(frames, ignore_index=True)


def mape(actual, predicted) -> float:
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    mask = actual > 0
    return float(np.mean(np.abs(actual[mask] - predicted[mask]) / actual[mask]) * 100)


def seasonal_naive(train_y: np.ndarray, horizon: int) -> np.ndarray:
    return np.asarray(train_y[-52:][:horizon] if horizon <= 52 else train_y[-52:], dtype=float)[:horizon]


def holt_winters(train_y: np.ndarray, horizon: int) -> np.ndarray:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    model = ExponentialSmoothing(
        train_y,
        trend="add",
        seasonal="mul",
        seasonal_periods=52,
        initialization_method="estimated",
    ).fit(optimized=True)
    return np.clip(np.asarray(model.forecast(horizon), dtype=float), 0, None)


def sarima_forecast(train_y: np.ndarray, horizon: int) -> np.ndarray:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    model = SARIMAX(
        train_y,
        order=(1, 0, 1),
        seasonal_order=(0, 1, 1, 52),
        enforce_stationarity=False,
        enforce_invertibility=False,
    ).fit(disp=False, maxiter=50)
    return np.clip(np.asarray(model.forecast(horizon), dtype=float), 0, None)


def prophet_forecast(train: pd.DataFrame, test: pd.DataFrame, holidays: pd.DataFrame,
                     mode: str, changepoint: float, seasonality: float,
                     use_regressors: bool) -> np.ndarray:
    from prophet import Prophet

    model = Prophet(
        yearly_seasonality=True,
        weekly_seasonality=False,
        daily_seasonality=False,
        interval_width=0.8,
        seasonality_mode=mode,
        changepoint_prior_scale=changepoint,
        seasonality_prior_scale=seasonality,
        holidays=holidays if use_regressors else None,
    )
    frame = train[["ds", "y"]].copy()
    future = test[["ds"]].copy()
    if use_regressors:
        model.add_regressor("workdays", mode=mode)
        model.add_regressor("promo", mode=mode)
        frame["workdays"] = train["workdays"].to_numpy()
        frame["promo"] = train["promo"].to_numpy()
        future["workdays"] = test["workdays"].to_numpy()
        future["promo"] = test["promo"].to_numpy()
    model.fit(frame)
    forecast = model.predict(future)
    return np.clip(forecast["yhat"].to_numpy(), 0, None)


def safe_call(func, *args):
    try:
        return func(*args)
    except Exception as error:
        print(f"  метод не посчитался: {error}")
        return None


def main() -> None:
    weekly = build_weekly()
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    weekly.to_csv(DATA_PATH, index=False)
    weeks = mondays(TRAIN_WEEKS + TEST_WEEKS)
    holidays = new_year_holidays(weeks)

    rows = []
    forecast_rows = []
    for code, part in weekly.groupby("default_code", sort=True):
        part = part.sort_values("ds").reset_index(drop=True)
        train = part.iloc[:TRAIN_WEEKS]
        test = part.iloc[TRAIN_WEEKS:TRAIN_WEEKS + TEST_WEEKS]
        actual = test["y"].to_numpy()
        print(f"{code}  {part['name'].iloc[0]}")

        naive = seasonal_naive(train["y"].to_numpy(), TEST_WEEKS)
        hw = safe_call(holt_winters, train["y"].to_numpy(), TEST_WEEKS)
        sarima = safe_call(sarima_forecast, train["y"].to_numpy(), TEST_WEEKS)
        base = safe_call(
            prophet_forecast, train, test, holidays, "additive", 0.05, 10.0, False)
        mode, changepoint, seasonality = TUNED[code]
        tuned = safe_call(
            prophet_forecast, train, test, holidays, mode, changepoint, seasonality, True)

        scores = {
            "default_code": code,
            "seasonal_naive": mape(actual, naive),
            "holt_winters": mape(actual, hw) if hw is not None else np.nan,
            "sarima": mape(actual, sarima) if sarima is not None else np.nan,
            "prophet_base": mape(actual, base) if base is not None else np.nan,
            "prophet_tuned": mape(actual, tuned) if tuned is not None else np.nan,
        }
        rows.append(scores)
        print(
            "  MAPE %: наивный {seasonal_naive:.2f}; Хольт–Уинтерс {holt_winters:.2f}; "
            "SARIMA {sarima:.2f}; Prophet базовая {prophet_base:.2f}; "
            "Prophet настроенная {prophet_tuned:.2f}".format(**scores)
        )
        if tuned is not None:
            for stamp, fact, pred in zip(test["ds"], actual, tuned):
                forecast_rows.append({
                    "default_code": code,
                    "ds": stamp.date().isoformat(),
                    "y": fact,
                    "yhat": pred,
                })

    table = pd.DataFrame(rows)
    mean = {"default_code": "Среднее"}
    for column in table.columns:
        if column == "default_code":
            continue
        mean[column] = float(table[column].mean())
    table = pd.concat([table, pd.DataFrame([mean])], ignore_index=True)

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULT_PATH, index=False)
    pd.DataFrame(forecast_rows).to_csv(FORECAST_PATH, index=False)
    print()
    print(table.to_string(index=False, float_format=lambda value: f"{value:.2f}"))
    print()
    print(f"Ряд сохранён: {DATA_PATH}")
    print(f"MAPE сохранён: {RESULT_PATH}")


if __name__ == "__main__":
    main()
