from typing import List, Literal, Optional
from pydantic import BaseModel, Field


HealthLevel = Literal["OK", "WARNING", "CRITICAL_BAN_RISK"]


class PendingReturnItem(BaseModel):
    order_code: str = Field(..., examples=["408841290"])
    hours_waiting: float = Field(..., ge=0, description="Hours since KASPI_DELIVERY_RETURN_REQUESTED")


class SlaHealthRequest(BaseModel):
    total_orders: int = Field(..., ge=0)
    merchant_cancelled_orders: int = Field(0, ge=0, description="Out-of-stock or merchant-fault cancellations")
    late_dispatch_orders: int = Field(0, ge=0, description="Orders handed to Kaspi Delivery past SLA")
    defect_return_orders: int = Field(0, ge=0, description="Returns caused by defect or mismatch")
    average_rating: Optional[float] = Field(None, ge=1.0, le=5.0)
    pending_returns: List[PendingReturnItem] = Field(default_factory=list)


class MetricCheck(BaseModel):
    metric: str
    value: float
    threshold: str
    level: HealthLevel


class SlaHealthReport(BaseModel):
    overall_status: HealthLevel
    metrics: List[MetricCheck]
    overdue_return_codes: List[str]
    alerts: List[str]


def _rate(part: int, total: int) -> float:
    return round((part / total) * 100.0, 2) if total > 0 else 0.0


def evaluate_sla_health(req: SlaHealthRequest) -> SlaHealthReport:
    """
    Evaluate merchant quality against official guide.kaspi.kz/partner/ru/shop thresholds:
    - Merchant cancellations: strictly < 3.0% (warning >= 2.0%)
    - Late Kaspi Delivery dispatch: < 10.0% (warning >= 7.0%)
    - Defect/mismatch returns: < 2.0% (warning >= 1.5%)
    - Store/product rating: >= 4.0 stars (warning < 4.3)
    - Pending returns: must be inspected within ~72h (3 business days) to avoid auto-refund.
    """
    metrics: List[MetricCheck] = []
    alerts: List[str] = []
    overdue_returns: List[str] = []

    cancel_pct = _rate(req.merchant_cancelled_orders, req.total_orders)
    if cancel_pct >= 3.0:
        c_lvl: HealthLevel = "CRITICAL_BAN_RISK"
        alerts.append(
            f"Отмены по вине продавца {cancel_pct}% >= 3.0% — риск зоны «Плохо» (14 дней) и отключения Магазина. "
            "Увеличьте safety_buffer в XML-фиде kaspishopping.xsd."
        )
    elif cancel_pct >= 2.0:
        c_lvl = "WARNING"
        alerts.append(f"Отмены по вине продавца {cancel_pct}% приближаются к критическому порогу 3.0%.")
    else:
        c_lvl = "OK"
    metrics.append(MetricCheck(metric="merchant_cancellation_rate_pct", value=cancel_pct, threshold="< 3.0%", level=c_lvl))

    late_pct = _rate(req.late_dispatch_orders, req.total_orders)
    if late_pct >= 10.0:
        l_lvl: HealthLevel = "CRITICAL_BAN_RISK"
        alerts.append(f"Просрочка передачи в Kaspi Доставку {late_pct}% >= 10.0% — падение в выдаче и потеря BuyBox.")
    elif late_pct >= 7.0:
        l_lvl = "WARNING"
        alerts.append(f"Просрочка передачи в Kaspi Доставку {late_pct}% приближается к порогу 10.0%.")
    else:
        l_lvl = "OK"
    metrics.append(MetricCheck(metric="late_dispatch_rate_pct", value=late_pct, threshold="< 10.0%", level=l_lvl))

    defect_pct = _rate(req.defect_return_orders, req.total_orders)
    if defect_pct >= 2.0:
        d_lvl: HealthLevel = "CRITICAL_BAN_RISK"
        alerts.append(f"Возвраты по браку/несоответствию {defect_pct}% >= 2.0% — критический порог качества Kaspi.")
    elif defect_pct >= 1.5:
        d_lvl = "WARNING"
        alerts.append(f"Возвраты по браку {defect_pct}% приближаются к порогу 2.0%.")
    else:
        d_lvl = "OK"
    metrics.append(MetricCheck(metric="defect_return_rate_pct", value=defect_pct, threshold="< 2.0%", level=d_lvl))

    if req.average_rating is not None:
        if req.average_rating < 4.0:
            r_lvl: HealthLevel = "CRITICAL_BAN_RISK"
            alerts.append(f"Рейтинг магазина {req.average_rating} < 4.0 — риск санкций и отключения рекламы.")
        elif req.average_rating < 4.3:
            r_lvl = "WARNING"
            alerts.append(f"Рейтинг магазина {req.average_rating} близок к минимальному порогу 4.0.")
        else:
            r_lvl = "OK"
        metrics.append(MetricCheck(metric="average_rating", value=req.average_rating, threshold=">= 4.0", level=r_lvl))

    for pr in req.pending_returns:
        if pr.hours_waiting >= 72.0:
            overdue_returns.append(pr.order_code)
            alerts.append(
                f"Возврат по заказу {pr.order_code} ждёт проверки {pr.hours_waiting:.0f} ч (>= 72 ч) — риск автовозврата средств!"
            )
        elif pr.hours_waiting >= 48.0:
            alerts.append(
                f"Возврат по заказу {pr.order_code} ждёт проверки {pr.hours_waiting:.0f} ч — проверьте и вызовите accept-return."
            )

    levels = [m.level for m in metrics]
    if "CRITICAL_BAN_RISK" in levels or overdue_returns:
        overall: HealthLevel = "CRITICAL_BAN_RISK"
    elif "WARNING" in levels or alerts:
        overall = "WARNING"
    else:
        overall = "OK"

    return SlaHealthReport(
        overall_status=overall,
        metrics=metrics,
        overdue_return_codes=overdue_returns,
        alerts=alerts,
    )
