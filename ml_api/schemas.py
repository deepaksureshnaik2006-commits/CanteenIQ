"""Pydantic request and response schemas for the Smart Canteen ML Prediction API."""

from typing import List
from pydantic import BaseModel, Field


class WaitTimeRequest(BaseModel):
    orders_ahead: int = Field(..., ge=0, le=200, description="Number of active orders ahead in queue", examples=[4])
    items_count: int = Field(..., ge=1, le=50, description="Number of distinct menu items in the order", examples=[2])
    total_qty: int = Field(..., ge=1, le=200, description="Total quantity of items in the order", examples=[5])
    max_prep_min: int = Field(..., ge=1, le=120, description="Longest individual item preparation time in minutes", examples=[6])
    hour: int = Field(..., ge=0, le=23, description="Order placement hour (0-23, canteen operates 8-19)", examples=[13])
    dow: int = Field(..., ge=0, le=6, description="Day of week (0=Sunday .. 6=Saturday)", examples=[3])


class WaitTimeResponse(BaseModel):
    predicted_wait_minutes: float
    queue_level: str
    model_used: str


class FoodDemandRequest(BaseModel):
    item_name: str = Field(..., min_length=1, description="Exact menu item name", examples=["Masala Dosa"])
    category_slug: str = Field(..., min_length=1, description="Category slug (breakfast, lunch, snacks, beverages, ice-cream, night)", examples=["breakfast"])
    dow: int = Field(..., ge=0, le=6, description="Day of week (0=Sunday .. 6=Saturday)", examples=[2])
    price: float = Field(..., gt=0, description="Item unit price", examples=[35])
    is_veg: int = Field(..., ge=0, le=1, description="1 if vegetarian else 0", examples=[1])
    prep_time: int = Field(..., ge=1, le=120, description="Item preparation time in minutes", examples=[6])
    is_holiday: int = Field(..., ge=0, le=1, description="1 if campus holiday else 0", examples=[0])
    is_exam: int = Field(..., ge=0, le=1, description="1 if exam period else 0", examples=[0])
    rain: int = Field(..., ge=0, le=1, description="1 if rainy day else 0", examples=[0])
    temp_c: float = Field(..., ge=-10.0, le=60.0, description="Ambient temperature in Celsius", examples=[26.0])
    month: int = Field(..., ge=1, le=12, description="Calendar month (1-12)", examples=[10])


class FoodDemandResponse(BaseModel):
    item_name: str
    predicted_quantity: float
    model_used: str


class CrowdRequest(BaseModel):
    hour: int = Field(..., ge=0, le=23, description="Hour of day (0-23, canteen operates 8-19)", examples=[13])
    dow: int = Field(..., ge=0, le=6, description="Day of week (0=Sunday .. 6=Saturday)", examples=[3])
    is_weekend: int = Field(..., ge=0, le=1, description="1 if Saturday/Sunday else 0", examples=[0])
    is_holiday: int = Field(..., ge=0, le=1, description="1 if campus holiday else 0", examples=[0])
    is_exam: int = Field(..., ge=0, le=1, description="1 if exam period else 0", examples=[0])
    rain: int = Field(..., ge=0, le=1, description="1 if rainy day else 0", examples=[0])
    month: int = Field(..., ge=1, le=12, description="Calendar month (1-12)", examples=[10])


class CrowdResponse(BaseModel):
    hour: int
    predicted_orders: float
    crowd_level: str
    model_used: str


class FoodDemandBatchRequest(BaseModel):
    items: List[FoodDemandRequest] = Field(..., min_length=1, max_length=200)


class CrowdBatchRequest(BaseModel):
    hours: List[CrowdRequest] = Field(..., min_length=1, max_length=48)

