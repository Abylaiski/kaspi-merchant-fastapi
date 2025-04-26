import httpx
import logging
from typing import Optional

BASE_URL = "https://kaspi.kz/shop/api/v2"

# Настройка логирования
logger = logging.getLogger("kaspi_api")
logging.basicConfig(level=logging.INFO)

class API:
    def __init__(self, auth_token: str):
        self.auth_token = auth_token
        self.client = httpx.AsyncClient()
        self.base_url = BASE_URL
        self._cities_cache: Optional[dict] = None

    async def do(self, method: str, url: str, params: dict = None, headers: dict = None):
        full_url = f"{self.base_url}/{url}"
        if headers is None:
            headers = {
                "Authorization": f"Bearer {self.auth_token}",
                "Content-Type": "application/json",
            }
        headers = {k: str(v) for k, v in headers.items()}

        logger.info(f"Request: {method} {full_url} Params: {params}")
        response = await self.client.request(method, full_url, headers=headers, params=params)

        response.raise_for_status()
        return response.json()

    async def get_cities(self):
        if self._cities_cache is not None:
            logger.info("Returning cached cities data")
            return self._cities_cache
        self._cities_cache = await self.do("GET", "cities")
        return self._cities_cache

    async def get_city_by_point_of_service_id(self, point_of_service_id: int):
        endpoint = f"city/{point_of_service_id}"
        response = await self.do("GET", endpoint)
        return response

    def clear_cache(self):
        self._cities_cache = None

    async def close(self):
        await self.client.aclose()
