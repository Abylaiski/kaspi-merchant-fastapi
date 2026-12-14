from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
from kaspi_merchant.models.enums import OrdersState, OrdersStatus


class OrdersFilterParams(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    # Kaspi Merchant API v2 pagination is 0-indexed (page[number]=0 is the first page)
    page_number: int = Field(0, alias="page[number]", ge=0)
    page_size: int = Field(20, alias="page[size]", gt=0, le=100)
    state: OrdersState = Field(OrdersState.NEW, alias="filter[orders][state]")
    status: Optional[OrdersStatus] = Field(None, alias="filter[orders][status]")
    creation_date_ge: Optional[datetime] = Field(None, alias="filter[orders][creationDate][$ge]")
    creation_date_le: Optional[datetime] = Field(None, alias="filter[orders][creationDate][$le]")
    include_user: bool = Field(False, description="Add include[orders]=user to fetch buyer details")
