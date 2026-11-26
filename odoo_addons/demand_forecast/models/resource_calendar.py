from datetime import timedelta

from odoo import models

# Нерабочие дни, не сводимые к субботе и воскресенью.
# Переносы конкретного года задаются в календаре компании;
# здесь оставлены устойчивые государственные праздники.
FIXED_HOLIDAYS = {
    (1, 1), (1, 2), (1, 7),
    (3, 8),
    (5, 1), (5, 9),
    (7, 3),
    (11, 7),
    (12, 25),
}


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    def get_workdays_in_week(self, monday):
        """Число рабочих дней в неделе, начинающейся в понедельник."""
        monday = monday.date() if hasattr(monday, "date") else monday
        count = 0
        for offset in range(7):
            day = monday + timedelta(days=offset)
            if day.weekday() >= 5:
                continue
            if (day.month, day.day) in FIXED_HOLIDAYS:
                continue
            count += 1
        return count
