from pydantic import BaseModel
from typing import List, Any
from .attributes import ProductAttributes
from .relationships import Relationship

class ProductLinks(BaseModel):
    self: str

class ProductData(BaseModel):
    id: str
    type: str
    attributes: ProductAttributes
    relationships: dict
    links: ProductLinks

class ProductResponse(BaseModel):
    data: ProductData
    included: List[Any]
