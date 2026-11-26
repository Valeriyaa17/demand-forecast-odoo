from datetime import date, timedelta

import pandas as pd

from odoo import api, fields, models


class DemandPromo(models.Model):
    _name = "demand.promo"
    _description = "График акций"
    _order = "date_start"

    name = fields.Char(required=True)
    product_id = fields.Many2one("product.product", required=True)
    date_start = fields.Date(required=True)
    date_end = fields.Date(required=True)

    def share_in_week(self, product, monday):
        """Доля дней недели, в которые по позиции действует акция."""
        monday = fields.Date.to_date(monday)
        if not monday:
            return 0.0
        week_end = monday + timedelta(days=6)
        promos = self.search([
            ("product_id", "=", product.id),
            ("date_start", "<=", week_end),
            ("date_end", ">=", monday),
        ])
        if not promos:
            return 0.0
        covered = 0
        for offset in range(7):
            day = monday + timedelta(days=offset)
            if any(promo.date_start <= day <= promo.date_end for promo in promos):
                covered += 1
        return covered / 7.0

    @api.model
    def new_year_weeks(self):
        """Недели новогоднего спада (21 декабря — 9 января) для Prophet."""
        rows = []
        for year in range(2021, 2032):
            start = date(year, 12, 21)
            end = date(year + 1, 1, 9)
            day = start - timedelta(days=start.weekday())
            while day <= end:
                rows.append({"holiday": "new_year", "ds": pd.Timestamp(day)})
                day += timedelta(days=7)
        return pd.DataFrame(rows).drop_duplicates(subset=["ds"])
