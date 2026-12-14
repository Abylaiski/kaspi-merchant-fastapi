from datetime import datetime, timezone
import json
import xml.etree.ElementTree as ET
import httpx
import pytest
from fastapi.testclient import TestClient

from kaspi_merchant.api import JSON_API_MEDIA_TYPE, KaspiMerchantAPI
from kaspi_merchant.clearing import LedgerEntry, classify_payment_rail, reconcile_knp_ledger
from kaspi_merchant.main import app, get_api
from kaspi_merchant.models.enums import AcquiringRail, OrdersState
from kaspi_merchant.sla import PendingReturnItem, SlaHealthRequest, evaluate_sla_health
from kaspi_merchant.smart_pos import KaspiSmartPosClient, SmartPosPaymentRequest, SmartPosRefundRequest
from kaspi_merchant.xml_feed import StoreAvailability, XmlFeedRequest, XmlOfferItem, build_kaspi_xml_feed


@pytest.mark.asyncio
async def test_kaspi_api_uses_real_x_auth_token_and_json_api_headers():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"data": []})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        api = KaspiMerchantAPI(auth_token="secret-merchant-token", client=mock_client)
        res = await api.get_orders({"page[number]": 0, "filter[orders][state]": "NEW"})

    assert res == {"data": []}
    assert captured["headers"]["x-auth-token"] == "secret-merchant-token"
    assert captured["headers"]["content-type"] == JSON_API_MEDIA_TYPE
    assert "authorization" not in captured["headers"]
    assert "page%5Bnumber%5D=0" in captured["url"]


@pytest.mark.asyncio
async def test_order_assemble_and_complete_with_security_code():
    requests_log = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_log.append((request.method, str(request.url), dict(request.headers), request.read().decode()))
        return httpx.Response(200, json={"data": {"type": "orders", "id": "MjM0NTY3"}})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        api = KaspiMerchantAPI(auth_token="tok", client=mock_client)
        await api.assemble_order(order_id="MjM0NTY3", order_code="408841290", number_of_space=2)
        await api.complete_order(
            order_id="MjM0NTY3",
            order_code="408841290",
            security_code="7419",
            send_code=False,
        )

    assert len(requests_log) == 2
    import json
    body0 = json.loads(requests_log[0][3])
    body1 = json.loads(requests_log[1][3])
    assert body0["data"]["attributes"]["status"] == "ASSEMBLE"
    assert body0["data"]["attributes"]["numberOfSpace"] == "2"
    assert requests_log[1][2]["x-security-code"] == "7419"
    assert body1["data"]["attributes"]["status"] == "COMPLETED"


def test_xml_feed_generator_and_safety_buffer():
    req = XmlFeedRequest(
        company="TOO Example",
        merchant_id="M-441",
        offers=[
            XmlOfferItem(
                sku="IPH16-128",
                model="Apple iPhone 16 128GB",
                brand="Apple",
                availabilities=[
                    StoreAvailability(store_id="PP1", stock_count=5, pre_order_days=0),
                    StoreAvailability(store_id="PP2", stock_count=1, pre_order_days=0),
                ],
                city_prices={"750000000": 420000},
                safety_buffer=1,
            )
        ],
    )
    xml_str = build_kaspi_xml_feed(req)
    root = ET.fromstring(xml_str)
    ns = {"k": "kaspiShopping"}
    avails = root.findall(".//k:availability", ns)
    assert len(avails) == 2
    # PP1: 5 - 1 = 4 -> available="yes"
    assert avails[0].attrib["available"] == "yes"
    assert avails[0].find("k:stockCount", ns).text == "4"
    # PP2: 1 - 1 = 0 -> available="no" (protects against offline oversell)
    assert avails[1].attrib["available"] == "no"
    assert avails[1].find("k:stockCount", ns).text == "0"


@pytest.mark.asyncio
async def test_smart_pos_same_rail_refund_guard_and_actualize():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"processId": "pos-101", "status": "SUCCESS"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        pos = KaspiSmartPosClient("192.168.1.45", "pos-tok", client=mock_client)
        pay = await pos.create_payment(SmartPosPaymentRequest(amount=15000))
        assert pay["processId"] == "pos-101"

        act = await pos.actualize("pos-101")
        assert act["status"] == "SUCCESS"

        with pytest.raises(ValueError, match="same-rail refund"):
            await pos.refund(
                SmartPosRefundRequest(
                    amount=15000,
                    original_process_id="pos-101",
                    original_rail=AcquiringRail.CLOSED_LOOP_ON_US,
                    refund_rail=AcquiringRail.OPEN_LOOP_IPS_CARD,
                )
            )


def test_knp_clearing_reconciliation_and_rail_classification():
    summary = reconcile_knp_ledger(
        [
            LedgerEntry(knp="190", direction="credit", amount_kzt=420000),
            LedgerEntry(knp="851", direction="debit", amount_kzt=3990),
            LedgerEntry(knp="858", direction="debit", amount_kzt=2500),
            LedgerEntry(knp="421", direction="debit", amount_kzt=50000),
        ]
    )
    assert summary.gross_payouts_kzt == 420000
    assert summary.processing_fees_kzt == 3990
    assert summary.advertising_fees_kzt == 2500
    assert summary.business_credit_reserved_kzt == 50000
    assert summary.net_cashflow_kzt == 363510
    assert summary.effective_fee_rate_pct == 1.55
    assert classify_payment_rail("Kaspi GOLD") == AcquiringRail.CLOSED_LOOP_ON_US
    assert classify_payment_rail("Счет другого банка через Kaspi QR") == AcquiringRail.INTERBANK_QR_NBK
    assert classify_payment_rail("Kaspi Alaqan") == AcquiringRail.BIOMETRIC_ALAQAN


def test_fastapi_endpoints_smoke():
    with TestClient(app) as client:
        r_health = client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json()["version"] == "2.1.0"

        r_ref = client.get("/clearing/reference")
        assert r_ref.status_code == 200
        assert "190" in r_ref.json()["knp_registry"]

        r_xml = client.post(
            "/feed/xml",
            json={
                "company": "TOO Test",
                "merchant_id": "M-1",
                "offers": [
                    {
                        "sku": "SKU-1",
                        "model": "Test Item",
                        "brand": "Brand",
                        "availabilities": [{"store_id": "PP1", "stock_count": 3}],
                        "city_prices": {"750000000": 9990},
                        "safety_buffer": 1,
                    }
                ],
            },
        )
        assert r_xml.status_code == 200
        assert "<stockCount>2</stockCount>" in r_xml.text

        r_sla = client.post(
            "/analytics/sla-health",
            json={
                "total_orders": 100,
                "merchant_cancelled_orders": 3,
                "late_dispatch_orders": 4,
                "defect_return_orders": 1,
                "average_rating": 4.6,
                "pending_returns": [{"order_code": "408841290", "hours_waiting": 75}],
            },
        )
        assert r_sla.status_code == 200
        data = r_sla.json()
        assert data["overall_status"] == "CRITICAL_BAN_RISK"
        assert "408841290" in data["overdue_return_codes"]


@pytest.mark.asyncio
async def test_rate_limit_429_retry_with_retry_after():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 3:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": "rate_limited"})
        return httpx.Response(200, json={"data": [{"id": "ord-1"}]})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        api = KaspiMerchantAPI(
            auth_token="tok",
            max_retries=3,
            base_backoff_sec=0.0,
            client=mock_client,
        )
        res = await api.get_orders({"page[number]": 0})

    assert attempts["count"] == 3
    assert res["data"][0]["id"] == "ord-1"


@pytest.mark.asyncio
async def test_incremental_cursor_polling_deduplicates_across_pages():
    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params.get("page[number]")
        if page == "0":
            return httpx.Response(
                200,
                json={
                    "data": [{"id": "o1"}, {"id": "o2"}],
                    "meta": {"pageCount": 2, "totalCount": 3},
                },
            )
        return httpx.Response(
            200,
            json={
                "data": [{"id": "o2"}, {"id": "o3"}],
                "meta": {"pageCount": 2, "totalCount": 3},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        api = KaspiMerchantAPI(auth_token="tok", base_backoff_sec=0.0, client=mock_client)
        orders = await api.fetch_orders_since(
            since=datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc),
            state=OrdersState.NEW,
            overlap_minutes=10,
            page_size=2,
        )

    assert [o["id"] for o in orders] == ["o1", "o2", "o3"]


@pytest.mark.asyncio
async def test_accept_return_mutation_payload():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.read().decode())
        return httpx.Response(200, json={"data": {"id": "ret-1"}})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        api = KaspiMerchantAPI(auth_token="tok", client=mock_client)
        await api.accept_return(order_id="ret-1", order_code="408841290")

    assert captured["body"]["data"]["attributes"]["status"] == "RETURN_ACCEPTED_BY_MERCHANT"
    assert captured["body"]["data"]["attributes"]["code"] == "408841290"


def test_sla_health_levels_ok_warning_critical():
    ok = evaluate_sla_health(
        SlaHealthRequest(
            total_orders=200,
            merchant_cancelled_orders=2,
            late_dispatch_orders=5,
            defect_return_orders=1,
            average_rating=4.8,
        )
    )
    assert ok.overall_status == "OK"
    assert ok.alerts == []

    warn = evaluate_sla_health(
        SlaHealthRequest(
            total_orders=100,
            merchant_cancelled_orders=2,  # 2.0% -> warning
            late_dispatch_orders=3,
            defect_return_orders=0,
            average_rating=4.5,
            pending_returns=[PendingReturnItem(order_code="501", hours_waiting=50)],
        )
    )
    assert warn.overall_status == "WARNING"
    assert len(warn.alerts) == 2

    crit = evaluate_sla_health(
        SlaHealthRequest(
            total_orders=100,
            merchant_cancelled_orders=1,
            late_dispatch_orders=11,  # 11% >= 10% -> critical
            defect_return_orders=0,
            average_rating=3.8,       # < 4.0 -> critical
        )
    )
    assert crit.overall_status == "CRITICAL_BAN_RISK"
