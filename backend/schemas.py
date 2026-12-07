"""Pydantic schemas for the Canteen Web Application Backend."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=120, description="College email for students, or personal/work email for staff/manager")
    campus_id: str = Field(..., min_length=2, max_length=40, description="USN for students, or 10-digit phone number for staff/manager")
    role: Literal["student", "staff", "manager"] = "student"
    password: str = Field(..., min_length=4, max_length=100)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120, description="Registered email ID")
    password: str = Field(..., min_length=4, max_length=100)
    role: Optional[Literal["student", "staff", "manager"]] = None


class CartItemInput(BaseModel):
    menu_item_id: int = Field(..., ge=1)
    quantity: int = Field(..., ge=1, le=20)


class WaitEstimateRequest(BaseModel):
    items: List[CartItemInput] = Field(..., min_length=1)
    order_hour: Optional[int] = Field(default=None, ge=8, le=16)
    dow: Optional[int] = Field(default=None, ge=0, le=6)


class PlaceOrderRequest(BaseModel):
    items: List[CartItemInput] = Field(..., min_length=1)
    pickup_slot: str = Field(..., min_length=3, max_length=40)
    payment_method: Literal["UPI"] = "UPI"
    upi_id: Optional[str] = Field(default=None, max_length=120)
    payment_reference: Optional[str] = Field(default=None, max_length=120)
    razorpay_order_id: Optional[str] = Field(default=None, max_length=120)
    razorpay_payment_id: Optional[str] = Field(default=None, max_length=120)
    razorpay_signature: Optional[str] = Field(default=None, max_length=256)
    order_hour: Optional[int] = Field(default=None, ge=8, le=16)
    dow: Optional[int] = Field(default=None, ge=0, le=6)


class RazorpayOrderCreateRequest(BaseModel):
    items: List[CartItemInput] = Field(..., min_length=1)
    order_hour: Optional[int] = Field(default=None, ge=8, le=16)
    dow: Optional[int] = Field(default=None, ge=0, le=6)


class UpdateOrderStatusRequest(BaseModel):
    status: Literal["Placed", "Preparing", "Ready for Pickup", "Collected", "Cancelled"]


class UpdateMenuItemRequest(BaseModel):
    available: Optional[int] = Field(default=None, ge=0, le=1)
    price: Optional[float] = Field(default=None, gt=0, le=5000)
    prep_time: Optional[int] = Field(default=None, ge=1, le=120)

