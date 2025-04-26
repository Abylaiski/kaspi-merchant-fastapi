from pydantic import BaseModel
from typing import List, Any
from .attributes import ReviewAttributes
from .relationships import Relationship

class ReviewLinks(BaseModel):
    self: str

class ReviewData(BaseModel):
    id: str
    type: str
    attributes: ReviewAttributes
    relationships: dict
    links: ReviewLinks

class ReviewsResponse(BaseModel):
    data: ReviewData
    included: List[Any]

class ReviewResponse(BaseModel):
    data: ReviewData
    included: List[Any]
