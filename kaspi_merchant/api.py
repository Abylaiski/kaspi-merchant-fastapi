import asyncio
from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional
import httpx

from kaspi_merchant.models.enums import OrdersState, OrdersStatus

BASE_URL = "https://kaspi.kz/shop/api/v2"
JSON_API_MEDIA_TYPE = "application/vnd.api+json"
RETRYABLE_STATUS_CODES = {429, 502, 503, 504}

logger = logging.getLogger("kaspi_api")
logging.basicConfig(level=logging.INFO)


class KaspiMerchantAPI:
    """Async client for official Kaspi.kz Merchant API v2 (JSON:API + X-Auth-Token)."""

    def __init__(
        self,
        auth_token: str,
        base_url: str = BASE_URL,
        timeout: float = 15.0,
        max_retries: int = 3,
        base_backoff_sec: float = 1.0,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self.auth_token = auth_token or ""
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.base_backoff_sec = base_backoff_sec
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(timeout=timeout)
        self._cities_cache: Optional[dict] = None

    def _build_headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {
            "X-Auth-Token": self.auth_token,
            "Content-Type": JSON_API_MEDIA_TYPE,
            "Accept": JSON_API_MEDIA_TYPE,
        }
        if extra:
            headers.update({k: str(v) for k, v in extra.items()})
        return headers

    def _retry_delay(self, attempt: int, response: httpx.Response) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return min(float(retry_after), 30.0)
            except ValueError:
                pass
        return self.base_backoff_sec * (2 ** attempt)

    async def do(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> dict:
        full_url = f"{self.base_url}/{path.lstrip('/')}"
        headers = self._build_headers(extra_headers)

        for attempt in range(self.max_retries + 1):
            logger.info("Kaspi API %s %s params=%s attempt=%d", method, full_url, params, attempt + 1)
            response = await self.client.request(
                method=method,
                url=full_url,
                headers=headers,
                params=params,
                json=json_body,
            )
            if response.status_code in RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                delay = self._retry_delay(attempt, response)
                logger.warning(
                    "Kaspi API HTTP %d on %s %s — retrying in %.2fs",
                    response.status_code,
                    method,
                    path,
                    delay,
                )
                if delay > 0:
                    await asyncio.sleep(delay)
                continue

            response.raise_for_status()
            return response.json()

        response.raise_for_status()
        return {}

    # --- Reference Data ---

    async def get_cities(self) -> dict:
        if self._cities_cache is not None:
            return self._cities_cache
        self._cities_cache = await self.do("GET", "cities")
        return self._cities_cache

    async def get_city_by_point_of_service_id(self, point_of_service_id: str) -> dict:
        return await self.do("GET", f"pointofservices/{point_of_service_id}/city")

    # --- Orders (Read & Incremental Cursor Polling) ---

    async def get_orders(self, params: Dict[str, Any]) -> dict:
        return await self.do("GET", "orders", params=params)

    async def get_order_by_order_code(self, code: str) -> dict:
        return await self.do("GET", "orders", params={"filter[orders][code]": code})

    async def get_return_requests(self, page_number: int = 0, page_size: int = 50) -> dict:
        """Fetch orders in KASPI_DELIVERY_RETURN_REQUESTED awaiting 3-day merchant decision."""
        return await self.do(
            "GET",
            "orders",
            params={
                "page[number]": page_number,
                "page[size]": page_size,
                "filter[orders][state]": OrdersState.KASPI_DELIVERY.value,
                "filter[orders][status]": OrdersStatus.KASPI_DELIVERY_RETURN_REQUESTED.value,
            },
        )

    async def fetch_orders_since(
        self,
        since: datetime,
        state: OrdersState = OrdersState.NEW,
        status: Optional[OrdersStatus] = None,
        overlap_minutes: int = 10,
        page_size: int = 50,
        max_pages: int = 20,
    ) -> List[dict]:
        """
        Safe incremental cursor polling across pages with overlap window and deduplication.

        Recommended polling interval: every 1-5 minutes (to avoid 429 rate limits).
        The overlap window prevents missing orders transitioning from SIGN_REQUIRED to APPROVED_BY_BANK.
        """
        if since.tzinfo is None:
            since = since.replace(tzinfo=timezone.utc)
        window_start = since - timedelta(minutes=max(0, overlap_minutes))
        since_ms = int(window_start.timestamp() * 1000)

        seen_ids = set()
        collected: List[dict] = []

        for page in range(max_pages):
            params: Dict[str, Any] = {
                "page[number]": page,
                "page[size]": page_size,
                "filter[orders][state]": state.value,
                "filter[orders][creationDate][$ge]": since_ms,
            }
            if status:
                params["filter[orders][status]"] = status.value

            resp = await self.get_orders(params)
            items = resp.get("data", [])
            for item in items:
                oid = item.get("id")
                if oid not in seen_ids:
                    seen_ids.add(oid)
                    collected.append(item)

            meta = resp.get("meta", {})
            page_count = meta.get("pageCount")
            if not items or len(items) < page_size:
                break
            if page_count is not None and page + 1 >= int(page_count):
                break

        return collected

    async def get_order_entries(self, order_id: str) -> dict:
        return await self.do("GET", f"orders/{order_id}/entries")

    async def get_order_entry(self, entry_id: str) -> dict:
        return await self.do("GET", f"orderentries/{entry_id}")

    async def get_entry_product(self, entry_id: str) -> dict:
        return await self.do("GET", f"orderentries/{entry_id}/product")

    async def get_entry_point_of_service(self, entry_id: str) -> dict:
        return await self.do("GET", f"orderentries/{entry_id}/pointOfService")

    async def get_product(self, product_id: str) -> dict:
        return await self.do("GET", f"masterproducts/{product_id}")

    # --- Orders (Lifecycle Mutations via JSON:API POST /orders) ---

    async def accept_order(self, order_id: str, order_code: str) -> dict:
        payload = {
            "data": {
                "type": "orders",
                "id": order_id,
                "attributes": {
                    "code": order_code,
                    "status": OrdersStatus.ACCEPTED_BY_MERCHANT.value,
                },
            }
        }
        return await self.do("POST", "orders", json_body=payload)

    async def assemble_order(
        self, order_id: str, order_code: str, number_of_space: int = 1
    ) -> dict:
        payload = {
            "data": {
                "type": "orders",
                "id": order_id,
                "attributes": {
                    "code": order_code,
                    "status": OrdersStatus.ASSEMBLE.value,
                    "numberOfSpace": str(number_of_space),
                },
            }
        }
        return await self.do("POST", "orders", json_body=payload)

    async def complete_order(
        self,
        order_id: str,
        order_code: str,
        security_code: Optional[str] = None,
        send_code: bool = False,
    ) -> dict:
        extra: Dict[str, str] = {}
        if send_code:
            extra["X-Send-Code"] = "true"
        if security_code:
            extra["X-Security-Code"] = security_code
        payload = {
            "data": {
                "type": "orders",
                "id": order_id,
                "attributes": {
                    "code": order_code,
                    "status": OrdersStatus.COMPLETED.value,
                },
            }
        }
        return await self.do("POST", "orders", json_body=payload, extra_headers=extra)

    async def accept_return(self, order_id: str, order_code: str) -> dict:
        """Confirm return inspection within the 3-business-day Kaspi Postomat return SLA."""
        payload = {
            "data": {
                "type": "orders",
                "id": order_id,
                "attributes": {
                    "code": order_code,
                    "status": OrdersStatus.RETURN_ACCEPTED_BY_MERCHANT.value,
                },
            }
        }
        return await self.do("POST", "orders", json_body=payload)

    async def cancel_order(
        self,
        order_id: str,
        order_code: str,
        reason: str = "MERCHANT_OUT_OF_STOCK",
        notes: Optional[str] = None,
    ) -> dict:
        attrs: Dict[str, Any] = {
            "code": order_code,
            "status": OrdersStatus.CANCELLED.value,
            "cancellationReason": reason,
        }
        if notes:
            attrs["cancellationNote"] = notes
        payload = {"data": {"type": "orders", "id": order_id, "attributes": attrs}}
        return await self.do("POST", "orders", json_body=payload)

    # --- Reviews ---

    async def get_reviews(self, params: Dict[str, Any]) -> dict:
        return await self.do("GET", "reviews", params=params)

    async def get_review_by_order_id(self, order_id: str) -> dict:
        return await self.do("GET", f"orders/{order_id}/review")

    def clear_cache(self) -> None:
        self._cities_cache = None

    async def close(self) -> None:
        if self._owns_client:
            await self.client.aclose()


# Backward-compatible alias
API = KaspiMerchantAPI
