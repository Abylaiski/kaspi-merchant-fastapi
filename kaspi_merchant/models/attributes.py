from pydantic import BaseModel
from typing import Optional


class Address(BaseModel):
    streetName: Optional[str] = None
    streetNumber: Optional[str] = None
    town: Optional[str] = None
    district: Optional[str] = None
    building: Optional[str] = None
    formattedAddress: Optional[str] = None


class DeliveryAddress(Address):
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class CityAttributes(BaseModel):
    code: str
    name: str
    active: bool = True


class ProductAttributes(BaseModel):
    code: str
    name: str
    manufacturer: Optional[str] = None


class PointOfServiceAttributes(BaseModel):
    displayName: str
    address: Optional[Address] = None


class ReviewAttributes(BaseModel):
    rating: int
    comment: Optional[str] = None
    userName: Optional[str] = None


class OrderEntryAttributes(BaseModel):
    entryNumber: int
    quantity: int
    totalPrice: float
    deliveryCost: Optional[float] = 0.0
    basePrice: Optional[float] = None


class Customer(BaseModel):
    id: str
    name: Optional[str] = None
    firstName: Optional[str] = None
    lastName: Optional[str] = None
    cellPhone: Optional[str] = None


class KaspiDelivery(BaseModel):
    waybill: Optional[str] = None
    courierTransmissionDate: Optional[int] = None
    courierTransmissionPlanningDate: Optional[int] = None
    express: Optional[bool] = None
    returnedToWarehouse: Optional[bool] = None
    firstMileCourier: Optional[str] = None


class OrderAttributes(BaseModel):
    state: str
    status: str
    code: str
    totalPrice: float
    customer: Optional[Customer] = None
    signatureRequired: Optional[bool] = False
    preOrder: Optional[bool] = False
    express: Optional[bool] = False
    returnedToWarehouse: Optional[bool] = False
    deliveryMode: Optional[str] = None
    isKaspiDelivery: Optional[bool] = False
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    apartment: Optional[str] = None
    deliveryAddress: Optional[DeliveryAddress] = None
    kaspiDelivery: Optional[KaspiDelivery] = None
    creditTerm: Optional[int] = None
    paymentMode: Optional[str] = None
    creationDate: Optional[int] = None
    approvedByBankDate: Optional[int] = None
    plannedDeliveryDate: Optional[int] = None
    reservationDate: Optional[int] = None
    courierTransmissionPlanningDate: Optional[int] = None
    courierTransmissionDate: Optional[int] = None
    deliveryCost: Optional[float] = None
    deliveryCostForSeller: Optional[float] = None
    waybill: Optional[str] = None
    waybillNumber: Optional[str] = None
    category: Optional[str] = None
