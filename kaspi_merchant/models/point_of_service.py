from pydantic import BaseModel
from typing import List, Any
from .attributes import PointOfServiceAttributes
from .relationships import Relationship

class PointOfServiceLinks(BaseModel):
    self: str

class PointOfServiceData(BaseModel):
    id: str
    type: str
    attributes: PointOfServiceAttributes
    relationships: dict
    links: PointOfServiceLinks

class PointOfServiceResponse(BaseModel):
    data: PointOfServiceData
    included: List[Any]
