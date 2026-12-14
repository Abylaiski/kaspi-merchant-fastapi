import os
from contextlib import asynccontextmanager
from typing import Optional
import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from kaspi_merchant.api import KaspiMerchantAPI
from kaspi_merchant.clearing import (
    KNP_REGISTRY,
    SALES_PAYMENT_TYPE_TO_RAIL,
    ReconcileRequest,
    ReconcileSummary,
    reconcile_knp_ledger,
)
from kaspi_merchant.models.enums import CancellationReason
from kaspi_merchant.models.order_filter import OrdersFilterParams
from kaspi_merchant.sla import SlaHealthReport, SlaHealthRequest, evaluate_sla_health
from kaspi_merchant.xml_feed import XmlFeedRequest, build_kaspi_xml_feed

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    token = os.getenv("AUTH_TOKEN", "")
    app.state.kaspi_api = KaspiMerchantAPI(auth_token=token)
    try:
        yield
    finally:
        await app.state.kaspi_api.close()


app = FastAPI(
    title="Kaspi.kz Merchant & Pay Integration API",
    description=(
        "FastAPI-клиент для Kaspi Merchant API v2 (JSON:API + X-Auth-Token), "
        "генерации XML-прайса (kaspishopping.xsd), локального Smart POS (:8080) "
        "и сверки клиринга Kaspi Pay по кодам КНП."
    ),
    version="2.1.0",
    lifespan=lifespan,
)


def get_api() -> KaspiMerchantAPI:
    api: KaspiMerchantAPI = app.state.kaspi_api
    if not api.auth_token:
        raise HTTPException(
            status_code=500,
            detail="AUTH_TOKEN is not configured. Set X-Auth-Token from mc.shop.kaspi.kz in .env",
        )
    return api


@app.exception_handler(httpx.HTTPStatusError)
async def http_status_exception_handler(request, exc: httpx.HTTPStatusError):
    return JSONResponse(
        status_code=exc.response.status_code,
        content={
            "error": "Kaspi API Error",
            "status_code": exc.response.status_code,
            "detail": exc.response.text,
        },
    )


class OrderActionRequest(BaseModel):
    order_code: str = Field(..., examples=["408841290"])


class AssembleOrderRequest(OrderActionRequest):
    number_of_space: int = Field(1, ge=1, le=50)


class CompleteOrderRequest(OrderActionRequest):
    security_code: Optional[str] = Field(None, description="X-Security-Code from buyer")
    send_code: bool = Field(False, description="Send X-Send-Code: true to trigger SMS/push code")


class CancelOrderRequest(OrderActionRequest):
    reason: CancellationReason = CancellationReason.MERCHANT_OUT_OF_STOCK
    notes: Optional[str] = None


# --- Health ---


@app.get("/health", tags=["System"])
async def health():
    return {"status": "ok", "service": "kaspi-merchant-fastapi", "version": "2.1.0"}


# --- Reference Data ---


@app.get("/cities", tags=["Reference"])
async def get_cities(api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_cities()


@app.get("/pointofservices/{point_of_service_id}/city", tags=["Reference"])
async def get_city_by_pos(point_of_service_id: str, api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_city_by_point_of_service_id(point_of_service_id)


# --- Orders (Kaspi Merchant API v2: JSON:API) ---


@app.get("/orders", tags=["Orders"])
async def get_orders(
    params: OrdersFilterParams = Depends(),
    api: KaspiMerchantAPI = Depends(get_api),
):
    query = {
        "page[number]": params.page_number,
        "page[size]": params.page_size,
        "filter[orders][state]": params.state.value,
    }
    if params.status:
        query["filter[orders][status]"] = params.status.value
    if params.creation_date_ge:
        query["filter[orders][creationDate][$ge]"] = int(params.creation_date_ge.timestamp() * 1000)
    if params.creation_date_le:
        query["filter[orders][creationDate][$le]"] = int(params.creation_date_le.timestamp() * 1000)
    if params.include_user:
        query["include[orders]"] = "user"
    return await api.get_orders(query)


@app.get("/orders/by-code/{code}", tags=["Orders"])
async def get_order_by_code(code: str, api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_order_by_order_code(code)


@app.get("/orders/{order_id}/entries", tags=["Orders"])
async def get_order_entries(order_id: str, api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_order_entries(order_id)


@app.get("/orderentries/{entry_id}/product", tags=["Orders"])
async def get_entry_product(entry_id: str, api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_entry_product(entry_id)


@app.get("/orderentries/{entry_id}/pointOfService", tags=["Orders"])
async def get_entry_point_of_service(entry_id: str, api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_entry_point_of_service(entry_id)


@app.post("/orders/{order_id}/accept", tags=["Orders"])
async def accept_order(
    order_id: str, body: OrderActionRequest, api: KaspiMerchantAPI = Depends(get_api)
):
    return await api.accept_order(order_id=order_id, order_code=body.order_code)


@app.post("/orders/{order_id}/assemble", tags=["Orders"])
async def assemble_order(
    order_id: str, body: AssembleOrderRequest, api: KaspiMerchantAPI = Depends(get_api)
):
    return await api.assemble_order(
        order_id=order_id,
        order_code=body.order_code,
        number_of_space=body.number_of_space,
    )


@app.post("/orders/{order_id}/complete", tags=["Orders"])
async def complete_order(
    order_id: str, body: CompleteOrderRequest, api: KaspiMerchantAPI = Depends(get_api)
):
    return await api.complete_order(
        order_id=order_id,
        order_code=body.order_code,
        security_code=body.security_code,
        send_code=body.send_code,
    )


@app.get("/orders/returns/pending", tags=["Orders"])
async def get_pending_returns(
    page_number: int = 0,
    page_size: int = 50,
    api: KaspiMerchantAPI = Depends(get_api),
):
    return await api.get_return_requests(page_number=page_number, page_size=page_size)


@app.post("/orders/{order_id}/accept-return", tags=["Orders"])
async def accept_return(
    order_id: str, body: OrderActionRequest, api: KaspiMerchantAPI = Depends(get_api)
):
    return await api.accept_return(order_id=order_id, order_code=body.order_code)


@app.post("/orders/{order_id}/cancel", tags=["Orders"])
async def cancel_order(
    order_id: str, body: CancelOrderRequest, api: KaspiMerchantAPI = Depends(get_api)
):
    return await api.cancel_order(
        order_id=order_id,
        order_code=body.order_code,
        reason=body.reason.value,
        notes=body.notes,
    )


# --- Products & Reviews ---


@app.get("/products/{product_id}", tags=["Catalog"])
async def get_product(product_id: str, api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_product(product_id)


@app.get("/reviews", tags=["Reviews"])
async def get_reviews(
    page_number: int = 0,
    page_size: int = 20,
    api: KaspiMerchantAPI = Depends(get_api),
):
    return await api.get_reviews({"page[number]": page_number, "page[size]": page_size})


@app.get("/orders/{order_id}/review", tags=["Reviews"])
async def get_review_by_order_id(order_id: str, api: KaspiMerchantAPI = Depends(get_api)):
    return await api.get_review_by_order_id(order_id)


# --- Async XML Price-List Feed (kaspishopping.xsd) ---


@app.post("/feed/xml", tags=["XML Feed"])
async def generate_xml_feed(payload: XmlFeedRequest):
    xml_body = build_kaspi_xml_feed(payload)
    return Response(content=xml_body, media_type="application/xml")


# --- Kaspi Pay Clearing & Acquiring Rails (pay.kaspi.kz) ---


@app.post("/clearing/reconcile", response_model=ReconcileSummary, tags=["Kaspi Pay Clearing"])
async def reconcile_clearing(payload: ReconcileRequest):
    return reconcile_knp_ledger(payload.entries)


@app.get("/clearing/reference", tags=["Kaspi Pay Clearing"])
async def clearing_reference():
    return {
        "knp_registry": KNP_REGISTRY,
        "payment_types_to_acquiring_rails": {
            k: v.value for k, v in SALES_PAYMENT_TYPE_TO_RAIL.items()
        },
    }


# --- SLA & Ban-Risk Quality Analytics ---


@app.post("/analytics/sla-health", response_model=SlaHealthReport, tags=["SLA & Quality"])
async def sla_health(payload: SlaHealthRequest):
    return evaluate_sla_health(payload)
