import logging
from typing import Any, Dict, Optional
import httpx

BASE_URL = "https://kaspi.kz/shop/api/v2"
JSON_API_MEDIA_TYPE = "application/vnd.api+json"

logger = logging.getLogger("kaspi_api")
logging.basicConfig(level=logging.INFO)


class KaspiMerchantAPI:
    """Async client for official Kaspi.kz Merchant API v2 (JSON:API + X-Auth-Token)."""

    def __init__(
        self,
        auth_token: str,
        base_url: str = BASE_URL,
        timeout: float = 15.0,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self.auth_token = auth_token or ""
        self.base_url = base_url.rstrip("/")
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
        logger.info("Kaspi API %s %s params=%s", method, full_url, params)
        response = await self.client.request(
            method=method,
            url=full_url,
            headers=headers,
            params=params,
            json=json_body,
        )
        response.raise_for_status()
        return response.json()

    # --- Reference Data ---

    async def get_cities(self) -> dict:
        if self._cities_cache is not None:
            return self._cities_cache
        self._cities_cache = await self.do("GET", "cities")
        return self._cities_cache

    async def get_city_by_point_of_service_id(self, point_of_service_id: str) -> dict:
        return await self.do("GET", f"pointofservices/{point_of_service_id}/city")

    # --- Orders (Read) ---

    async def get_orders(self, params: Dict[str, Any]) -> dict:
        return await self.do("GET", "orders", params=params)

    async def get_order_by_order_code(self, code: str) -> dict:
        return await self.do("GET", "orders", params={"filter[orders][code]": code})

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
                    "status": "ACCEPTED_BY_MERCHANT",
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
                    "status": "ASSEMBLE",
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
                    "status": "COMPLETED",
                },
            }
        }
        return await self.do("POST", "orders", json_body=payload, extra_headers=extra)

    async def cancel_order(
        self,
        order_id: str,
        order_code: str,
        reason: str = "MERCHANT_OUT_OF_STOCK",
        notes: Optional[str] = None,
    ) -> dict:
        attrs: Dict[str, Any] = {
            "code": order_code,
            "status": "CANCELLED",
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
