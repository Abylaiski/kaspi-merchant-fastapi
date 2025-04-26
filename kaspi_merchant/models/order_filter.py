from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from kaspi_merchant.models.enums import OrdersState, OrdersStatus

class OrdersFilterParams(BaseModel):
    page_number: int = Field(1, alias="page[number]", gt=0)
    page_size: int = Field(10, alias="page[size]", gt=0, le=100)
    state: OrdersState = Field(..., alias="filter[orders][state]")
    status: Optional[OrdersStatus] = Field(None, alias="filter[orders][status]")
    creation_date_ge: Optional[datetime] = Field(None, alias="filter[orders][creationDate][$ge]")
    creation_date_le: Optional[datetime] = Field(None, alias="filter[orders][creationDate][$le]")

    class Config:
        validate_by_name = True

