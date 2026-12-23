"""Deterministic estimates — the LLM never does the financial arithmetic."""
from schemas import PresaleRequest

def estimate(req: PresaleRequest) -> dict:
    hours = req.packages_per_month * (req.manual_minutes - req.assisted_minutes) / 60
    gross = hours * req.hourly_cost_rub
    net = gross - req.subscription_rub
    annual_cost = req.implementation_rub + 12 * req.subscription_rub
    annual_value = 12 * gross
    return {
        "monthly_hours_saved": round(hours, 2),
        "monthly_gross_savings_rub": round(gross, 2),
        "monthly_net_benefit_rub": round(net, 2),
        "year1_roi_percent": round((annual_value - annual_cost) / annual_cost * 100, 2) if annual_cost > 0 else None,
        "payback_months": round(req.implementation_rub / net, 2) if net > 0 else None,
        "break_even_minutes_per_package": round(req.subscription_rub / (req.packages_per_month * req.hourly_cost_rub) * 60, 2),
        "assumption": "Гипотеза экономии рабочего времени, не подтверждённое сокращение ФОТ. Сверить с замерами пилота."
    }

