from typing import Any, Dict, Optional
import httpx
from pydantic import BaseModel, Field
from kaspi_merchant.models.enums import AcquiringRail


class SmartPosPaymentRequest(BaseModel):
    amount: int = Field(..., gt=0, description="Payment amount in KZT")
    own_cheque: bool = Field(
        False,
        description="If false, terminal/Kaspi Kassa handles fiscalization via Kaspi OFD",
    )


class SmartPosRefundRequest(BaseModel):
    amount: int = Field(..., gt=0)
    original_process_id: str
    original_rail: AcquiringRail
    refund_rail: AcquiringRail


class KaspiSmartPosClient:
    """
    Client for Kaspi Smart POS Local HTTPS API (default port 8080 on merchant LAN).

    Architecture notes from official guide.kaspi.kz/partner/ru/pos/integration:
    - Merchant POS/1C acts as HTTPS client; Kaspi Smart POS terminal is the server on :8080.
    - Assign a static LAN IP to the terminal to avoid DHCP disconnects mid-payment.
    - On network timeout, call `actualize(process_id)` instead of creating a duplicate charge.
    - Refunds must be executed strictly on the same payment rail as the original transaction.
    """

    def __init__(
        self,
        terminal_ip: str,
        access_token: str,
        port: int = 8080,
        verify_ssl: bool = False,
        timeout: float = 10.0,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self.base_url = f"https://{terminal_ip}:{port}"
        self.access_token = access_token
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(verify=verify_ssl, timeout=timeout)

    def _headers(self) -> Dict[str, str]:
        return {
            "accesstoken": self.access_token,
            "Content-Type": "application/json",
        }

    async def register(self, pos_name: str) -> dict:
        resp = await self.client.get(
            f"{self.base_url}/v2/register",
            params={"name": pos_name},
        )
        resp.raise_for_status()
        return resp.json()

    async def create_payment(self, req: SmartPosPaymentRequest) -> dict:
        resp = await self.client.get(
            f"{self.base_url}/v2/payment",
            params={"amount": req.amount, "owncheque": str(req.own_cheque).lower()},
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json()

    async def get_status(self, process_id: str) -> dict:
        resp = await self.client.get(
            f"{self.base_url}/v2/status",
            params={"processId": process_id},
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json()

    async def actualize(self, process_id: str) -> dict:
        """Idempotent status recovery after LAN/Wi-Fi timeout to prevent double charges."""
        resp = await self.client.get(
            f"{self.base_url}/v2/actualize",
            params={"processId": process_id},
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json()

    async def refund(self, req: SmartPosRefundRequest) -> dict:
        if req.original_rail != req.refund_rail:
            raise ValueError(
                f"Kaspi Smart POS requires same-rail refund: original={req.original_rail.value}, "
                f"requested={req.refund_rail.value}"
            )
        resp = await self.client.get(
            f"{self.base_url}/v2/refund",
            params={"amount": req.amount, "method": req.refund_rail.value},
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json()

    async def close(self) -> None:
        if self._owns_client:
            await self.client.aclose()
