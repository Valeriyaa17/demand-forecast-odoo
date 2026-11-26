{
    "name": "Demand Forecast (Prophet)",
    "version": "19.0.1.0.0",
    "summary": "Прогноз спроса по истории заказов клиентов",
    "depends": ["sale_management", "stock", "mrp"],
    "external_dependencies": {"python": ["pandas", "prophet"]},
    "data": [
        "security/ir.model.access.csv",
        "views/demand_forecast_views.xml",
        "data/ir_cron.xml",
    ],
    "license": "LGPL-3",
}
