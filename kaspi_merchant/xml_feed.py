from datetime import datetime, timezone
from typing import Dict, List, Optional
import xml.etree.ElementTree as ET
from pydantic import BaseModel, Field


KASPI_XML_NS = "kaspiShopping"
KASPI_XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
KASPI_SCHEMA_LOC = "kaspiShopping http://kaspi.kz/kaspishopping.xsd"


class StoreAvailability(BaseModel):
    store_id: str = Field(..., examples=["PP1"])
    stock_count: int = Field(..., ge=0)
    pre_order_days: int = Field(0, ge=0, le=30)


class XmlOfferItem(BaseModel):
    sku: str = Field(..., examples=["IPH16-128-BLK"])
    model: str = Field(..., examples=["Apple iPhone 16 128GB Black"])
    brand: str = Field(..., examples=["Apple"])
    availabilities: List[StoreAvailability]
    city_prices: Dict[str, int] = Field(
        ...,
        description="Mapping of Kaspi cityId (e.g. '750000000' for Almaty) to price in KZT",
        examples=[{"750000000": 420000}],
    )
    safety_buffer: int = Field(
        0,
        ge=0,
        description="Units reserved for offline POS to prevent oversell between XML polling intervals",
    )


class XmlFeedRequest(BaseModel):
    company: str = Field(..., examples=["TOO Example Trade"])
    merchant_id: str = Field(..., examples=["M-441"])
    offers: List[XmlOfferItem]
    generated_at: Optional[datetime] = None


def build_kaspi_xml_feed(req: XmlFeedRequest) -> str:
    """
    Generate an official Kaspi.kz XML price list conforming to kaspishopping.xsd.

    In Kaspi Магазин, stock levels and multi-city prices are updated asynchronously
    via XML polling rather than REST endpoints. Applying `safety_buffer` helps prevent
    offline-vs-online oversells that penalize merchant quality rating in mc.shop.kaspi.kz.
    """
    ts = (req.generated_at or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    root = ET.Element(
        "kaspi_catalog",
        attrib={
            "date": ts,
            "xmlns": KASPI_XML_NS,
            "xmlns:xsi": KASPI_XSI_NS,
            "xsi:schemaLocation": KASPI_SCHEMA_LOC,
        },
    )

    ET.SubElement(root, "company").text = req.company
    ET.SubElement(root, "merchantid").text = req.merchant_id
    offers_el = ET.SubElement(root, "offers")

    for offer in req.offers:
        offer_el = ET.SubElement(offers_el, "offer", attrib={"sku": offer.sku})
        ET.SubElement(offer_el, "model").text = offer.model
        ET.SubElement(offer_el, "brand").text = offer.brand

        avails_el = ET.SubElement(offer_el, "availabilities")
        for av in offer.availabilities:
            effective_stock = max(0, av.stock_count - offer.safety_buffer)
            avail_el = ET.SubElement(
                avails_el,
                "availability",
                attrib={
                    "available": "yes" if effective_stock > 0 else "no",
                    "storeId": av.store_id,
                    "preOrder": str(av.pre_order_days),
                },
            )
            ET.SubElement(avail_el, "stockCount").text = str(effective_stock)

        prices_el = ET.SubElement(offer_el, "cityprices")
        for city_id, price in offer.city_prices.items():
            price_el = ET.SubElement(prices_el, "price", attrib={"cityId": str(city_id)})
            price_el.text = str(price)

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode")
