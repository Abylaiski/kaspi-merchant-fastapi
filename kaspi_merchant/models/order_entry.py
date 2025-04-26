from pydantic import BaseModel
from typing import List, Any
from .attributes import OrderEntryAttributes
from .relationships import Relationship

class OrderEntryLinks(BaseModel):
    self: str

class OrderEntryData(BaseModel):
    id: str
    type: str
    attributes: OrderEntryAttributes
    relationships: dict
    links: OrderEntryLinks

class OrderEntriesResponse(BaseModel):
    data: List[OrderEntryData]
    included: List[Any]

class OrderEntryResponse(BaseModel):
    data: OrderEntryData
    included: List[Any]
