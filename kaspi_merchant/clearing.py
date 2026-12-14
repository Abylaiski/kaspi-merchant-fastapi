from typing import Dict, List, Literal
from pydantic import BaseModel, Field
from kaspi_merchant.models.enums import AcquiringRail


# Real 3-entity Kaspi Pay clearing KNP registry observed in pay.kaspi.kz/account
KNP_REGISTRY: Dict[str, Dict[str, str]] = {
    "190": {
        "entity": "АО «KASPI BANK»",
        "category": "marketplace_and_acquiring_payout",
        "description": "Зачисление выручки (Продажи с Kaspi.kz / эквайринг)",
    },
    "851": {
        "entity": "ТОО «Kaspi Pay»",
        "category": "acquiring_processing_fee",
        "description": "Оплата за услуги процессинга / комиссия эквайринга",
    },
    "858": {
        "entity": "АО «Kaspi.kz»",
        "category": "advertising_and_marketplace_fee",
        "description": "Оплата рекламных и маркетинговых услуг",
    },
    "421": {
        "entity": "АО «KASPI BANK»",
        "category": "business_credit_reserve",
        "description": "Резервирование средств на погашение Бизнес Кредита",
    },
    "841": {
        "entity": "АО «KASPI BANK»",
        "category": "tariff_maintenance_fee",
        "description": "Обслуживание тарифного плана Kaspi Pay",
    },
    "342": {
        "entity": "Собственный счёт",
        "category": "own_funds_transfer",
        "description": "Перевод собственных средств",
    },
}

# All 10 real payment types observed in pay.kaspi.kz/sales mapped to 4 acquiring rails
SALES_PAYMENT_TYPE_TO_RAIL: Dict[str, AcquiringRail] = {
    "Kaspi GOLD": AcquiringRail.CLOSED_LOOP_ON_US,
    "Kaspi RED": AcquiringRail.CLOSED_LOOP_ON_US,
    "Кредит на Покупки": AcquiringRail.CLOSED_LOOP_ON_US,
    "Магазин на Kaspi.kz": AcquiringRail.CLOSED_LOOP_ON_US,
    "Счет в Kaspi Pay": AcquiringRail.CLOSED_LOOP_ON_US,
    "Закуп в рассрочку": AcquiringRail.CLOSED_LOOP_ON_US,
    "Kaspi Alaqan": AcquiringRail.BIOMETRIC_ALAQAN,
    "Счет другого банка через Kaspi QR": AcquiringRail.INTERBANK_QR_NBK,
    "Другие карты": AcquiringRail.OPEN_LOOP_IPS_CARD,
    "POS другого банка": AcquiringRail.OPEN_LOOP_IPS_CARD,
    "Наличные": AcquiringRail.CASH,
}


class LedgerEntry(BaseModel):
    knp: str = Field(..., examples=["190", "851", "858", "421"])
    direction: Literal["credit", "debit"]
    amount_kzt: float = Field(..., gt=0)
    purpose: str = ""


class ReconcileRequest(BaseModel):
    entries: List[LedgerEntry]


class ReconcileSummary(BaseModel):
    gross_payouts_kzt: float
    processing_fees_kzt: float
    advertising_fees_kzt: float
    business_credit_reserved_kzt: float
    tariff_fees_kzt: float
    net_cashflow_kzt: float
    effective_fee_rate_pct: float
    by_entity: Dict[str, float]
    unclassified_knp: List[str]


def reconcile_knp_ledger(entries: List[LedgerEntry]) -> ReconcileSummary:
    gross = 0.0
    proc_fee = 0.0
    ads_fee = 0.0
    credit_res = 0.0
    tariff_fee = 0.0
    by_entity: Dict[str, float] = {}
    unclassified: List[str] = []

    for e in entries:
        signed = e.amount_kzt if e.direction == "credit" else -e.amount_kzt
        meta = KNP_REGISTRY.get(e.knp)
        if not meta:
            unclassified.append(e.knp)
            by_entity["Неизвестный контрагент"] = round(
                by_entity.get("Неизвестный контрагент", 0.0) + signed, 2
            )
            continue

        ent = meta["entity"]
        by_entity[ent] = round(by_entity.get(ent, 0.0) + signed, 2)

        if e.knp == "190" and e.direction == "credit":
            gross += e.amount_kzt
        elif e.knp == "851" and e.direction == "debit":
            proc_fee += e.amount_kzt
        elif e.knp == "858" and e.direction == "debit":
            ads_fee += e.amount_kzt
        elif e.knp == "421" and e.direction == "debit":
            credit_res += e.amount_kzt
        elif e.knp == "841" and e.direction == "debit":
            tariff_fee += e.amount_kzt

    total_fees = proc_fee + ads_fee + tariff_fee
    net = gross - total_fees - credit_res
    eff_rate = round((total_fees / gross) * 100.0, 2) if gross > 0 else 0.0

    return ReconcileSummary(
        gross_payouts_kzt=round(gross, 2),
        processing_fees_kzt=round(proc_fee, 2),
        advertising_fees_kzt=round(ads_fee, 2),
        business_credit_reserved_kzt=round(credit_res, 2),
        tariff_fees_kzt=round(tariff_fee, 2),
        net_cashflow_kzt=round(net, 2),
        effective_fee_rate_pct=eff_rate,
        by_entity=by_entity,
        unclassified_knp=sorted(set(unclassified)),
    )


def classify_payment_rail(payment_type: str) -> AcquiringRail:
    return SALES_PAYMENT_TYPE_TO_RAIL.get(payment_type, AcquiringRail.OPEN_LOOP_IPS_CARD)
