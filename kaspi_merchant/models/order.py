from pydantic import BaseModel
from typing import List, Optional, Any
from .attributes import OrderAttributes
from .relationships import EntriesRelationship, Relationship

class OrderLinks(BaseModel):
    self: str

class OrderData(BaseModel):
    id: str
    type: str
    attributes: OrderAttributes
    relationships: Optional[dict]  # Можно уточнить, если нужна строгая типизация
    links: OrderLinks

class IncludedUser(BaseModel):
    id: str
    type: str
    attributes: dict
    relationships: dict
    links: dict

class OrdersMeta(BaseModel):
    pageCount: int
    totalCount: int

class OrdersResponse(BaseModel):
    data: List[OrderData]
    included: List[IncludedUser]
    meta: OrdersMeta

class OrderByCodeResponse(BaseModel):
    data: List[OrderData]
    included: List[Any]
    meta: OrdersMeta
