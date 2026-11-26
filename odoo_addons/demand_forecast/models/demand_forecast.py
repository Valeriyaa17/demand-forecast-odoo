import pandas as pd
from prophet import Prophet
from prophet.diagnostics import cross_validation

from odoo import api, fields, models

MAPE_LIMIT = 15.0
MIN_WEEKS = 104


class DemandForecast(models.Model):
    _name = "demand.forecast"
    _description = "Прогноз спроса"
    _order = "date_run desc"

    name = fields.Char(required=True)
    product_id = fields.Many2one("product.product", required=True)
    date_run = fields.Datetime(default=fields.Datetime.now)
    horizon = fields.Integer(default=26)
    seasonality_mode = fields.Selection(
        [("additive", "Аддитивная"), ("multiplicative", "Мультипликативная")],
        default="multiplicative")
    changepoint_prior_scale = fields.Float(default=0.05)
    seasonality_prior_scale = fields.Float(default=1.0)
    mape_cv = fields.Float("MAPE (кросс-валидация), %")
    mape_fact = fields.Float("MAPE (факт), %", compute="_compute_mape_fact")
    state = fields.Selection(
        [("draft", "Черновик"), ("review", "Требует проверки"),
         ("approved", "Утверждён")], default="draft")
    line_ids = fields.One2many("demand.forecast.line", "forecast_id")

    @api.depends("line_ids.ape")
    def _compute_mape_fact(self):
        for rec in self:
            closed = rec.line_ids.filtered(lambda line: line.qty_actual > 0)
            rec.mape_fact = (sum(closed.mapped("ape")) / len(closed)
                             if closed else 0.0)

    def _get_history(self):
        """Недельный ряд спроса из подтверждённых заказов клиентов."""
        lines = self.env["sale.order.line"].search([
            ("product_id", "=", self.product_id.id),
            ("order_id.state", "=", "sale"),
            ("order_id.date_order", "!=", False),
        ])
        if not lines:
            return pd.DataFrame(columns=["ds", "y"])
        df = pd.DataFrame({
            "ds": [line.order_id.date_order.date() for line in lines],
            "y": lines.mapped("product_uom_qty"),
        })
        df["ds"] = pd.to_datetime(df["ds"])
        df["ds"] -= pd.to_timedelta(df["ds"].dt.dayofweek, unit="D")
        return df.groupby("ds", as_index=False)["y"].sum()

    def _add_regressors(self, df):
        """Рабочие дни и доля дней акций в неделе."""
        cal = self.env.company.resource_calendar_id
        promo = self.env["demand.promo"]
        if cal:
            df["workdays"] = [cal.get_workdays_in_week(day) for day in df["ds"]]
        else:
            df["workdays"] = 5
        df["promo"] = [
            promo.share_in_week(self.product_id, day) for day in df["ds"]
        ]
        return df

    def _build_model(self):
        holidays = self.env["demand.promo"].new_year_weeks()
        model = Prophet(
            yearly_seasonality=True,
            weekly_seasonality=False,
            daily_seasonality=False,
            interval_width=0.8,
            seasonality_mode=self.seasonality_mode,
            changepoint_prior_scale=self.changepoint_prior_scale,
            seasonality_prior_scale=self.seasonality_prior_scale,
            holidays=holidays,
        )
        model.add_regressor("workdays", mode=self.seasonality_mode)
        model.add_regressor("promo", mode=self.seasonality_mode)
        return model

    def _seasonal_naive(self, hist):
        """Резервный прогноз: значение той же недели прошлого года."""
        self.ensure_one()
        self.line_ids.unlink()
        if hist.empty:
            return
        hist = hist.sort_values("ds")
        last = hist["ds"].max()
        rows = []
        for step in range(1, self.horizon + 1):
            target = last + pd.Timedelta(weeks=step)
            previous = hist[hist["ds"] == target - pd.Timedelta(weeks=52)]
            qty = float(previous["y"].sum()) if len(previous) else float(hist["y"].iloc[-1])
            rows.append((0, 0, {
                "date_start": target.date(),
                "qty_forecast": qty,
                "qty_lower": qty,
                "qty_upper": qty,
            }))
        self.line_ids = rows

    def action_run(self):
        for rec in self:
            hist = rec._get_history()
            if len(hist) < MIN_WEEKS:
                rec._seasonal_naive(hist)
                rec.state = "review"
                continue
            hist = rec._add_regressors(hist)
            model = rec._build_model().fit(hist)
            cv = cross_validation(
                model, initial="728 days", period="28 days", horizon="182 days")
            rec.mape_cv = float(
                ((cv["y"] - cv["yhat"]).abs() / cv["y"].replace(0, pd.NA)).mean() * 100)
            future = pd.DataFrame({
                "ds": pd.date_range(
                    hist["ds"].max() + pd.Timedelta(weeks=1),
                    periods=rec.horizon,
                    freq="W-MON",
                )
            })
            forecast = model.predict(rec._add_regressors(future))
            rec.line_ids.unlink()
            rec.line_ids = [(0, 0, {
                "date_start": row.ds.date(),
                "qty_forecast": max(row.yhat, 0.0),
                "qty_lower": max(row.yhat_lower, 0.0),
                "qty_upper": max(row.yhat_upper, 0.0),
            }) for row in forecast.itertuples()]
            rec.state = "draft" if rec.mape_cv <= MAPE_LIMIT else "review"

    @api.model
    def cron_run_all(self):
        """Еженедельный пересчёт прогнозов по всем позициям MPS."""
        products = self.env["mrp.production.schedule"].search([]).mapped("product_id")
        for product in products:
            self.create({
                "name": "Прогноз %s" % product.display_name,
                "product_id": product.id,
            }).action_run()


class DemandForecastLine(models.Model):
    _name = "demand.forecast.line"
    _description = "Строка прогноза спроса"
    _order = "date_start"

    forecast_id = fields.Many2one("demand.forecast", required=True, ondelete="cascade")
    date_start = fields.Date(required=True)
    qty_forecast = fields.Float()
    qty_lower = fields.Float()
    qty_upper = fields.Float()
    qty_actual = fields.Float(compute="_compute_actual")
    ape = fields.Float("Ошибка, %", compute="_compute_actual")

    def _compute_actual(self):
        for line in self:
            hist = line.forecast_id._get_history()
            if hist.empty:
                line.qty_actual = 0.0
                line.ape = 0.0
                continue
            row = hist[hist["ds"] == pd.Timestamp(line.date_start)]
            line.qty_actual = float(row["y"].sum()) if len(row) else 0.0
            line.ape = (
                abs(line.qty_actual - line.qty_forecast) / line.qty_actual * 100
                if line.qty_actual else 0.0
            )
