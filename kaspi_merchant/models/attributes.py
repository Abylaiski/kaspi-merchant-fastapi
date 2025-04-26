from pydantic import BaseModel
from typing import Optional, Union

class Address(BaseModel):
    streetName: str
    streetNumber: str
    town: str
    district: Optional[Union[str, None]]
    building: Optional[Union[str, None]]
    formattedAddress: str

class DeliveryAddress(Address):
    latitude: float
    longitude: float

class CityAttributes(BaseModel):
    code: str
    name: str
    active: bool

class ProductAttributes(BaseModel):
    code: str
    name: str
    manufacturer: str

class PointOfServiceAttributes(BaseModel):
    displayName: str
    address: Address

class ReviewAttributes(BaseModel):
    rating: int
    comment: str
    userName: str

class OrderEntryAttributes(BaseModel):
    entryNumber: int
    quantity: int
    totalPrice: float
    deliveryCost: float
    basePrice: float

class Customer(BaseModel):
    id: str
    name: str
    firstName: str
    lastName: str
    cellPhone: str

class KaspiDelivery(BaseModel):
    waybill: str
    courierTransmissionDate: int
    courierTransmissionPlanningDate: int

class OrderAttributes(BaseModel):
    state: str
    status: str
    code: str
    totalPrice: float
    customer: Customer
    signatureRequired: bool
    preOrder: bool
    express: bool
    returnedToWarehouse: bool
    deliveryMode: str
    isKaspiDelivery: bool
    latitude: float
    longitude: float
    apartment: str
    deliveryAddress: DeliveryAddress
    kaspiDelivery: KaspiDelivery
    creditTerm: int
    paymentMode: str
    creationDate: int
    approvedByBankDate: int
    plannedDeliveryDate: int
    reservationDate: int
    courierTransmissionPlanningDate: int
    courierTransmissionDate: int
    deliveryCost: float
    deliveryCostForSeller: float
    waybill: str
    waybillNumber: str
    category: str
