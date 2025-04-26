from pydantic import BaseModel
from typing import List, Any
from .attributes import CityAttributes

class Links(BaseModel):
    self: str

class Relationships(BaseModel):
    pass  # Пустая структура, как в Go-коде

class CityData(BaseModel):
    id: str
    type: str
    attributes: CityAttributes
    relationships: Relationships
    links: Links

class CitiesResponse(BaseModel):
    data: List[CityData]
    included: List[Any]

class CityResponse(BaseModel):
    data: CityData
    included: List[Any]
