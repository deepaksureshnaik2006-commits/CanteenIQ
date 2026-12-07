"""FastAPI service exposing trained ML prediction models for Smart Canteen."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from schemas import (
    CrowdBatchRequest,
    CrowdRequest,
    CrowdResponse,
    FoodDemandBatchRequest,
    FoodDemandRequest,
    FoodDemandResponse,
    WaitTimeRequest,
    WaitTimeResponse,
)

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR.parent / "ml" / "models"

MODEL_FILES = {
    "wait_time": MODELS_DIR / "best_wait_time_model.pkl",
    "food_demand": MODELS_DIR / "best_food_demand_model.pkl",
    "crowd": MODELS_DIR / "best_crowd_prediction_model.pkl",
}

loaded_models: Dict[str, object] = {}


def _load_models() -> None:
    """Load all persisted scikit-learn pipelines into memory."""
    for key, path in MODEL_FILES.items():
        if not path.exists():
            raise FileNotFoundError(f"Required model file not found: {path}")
        loaded_models[key] = joblib.load(path)


def _model_label(pipeline) -> str:
    """Extract the estimator class name from a scikit-learn Pipeline."""
    if hasattr(pipeline, "named_steps") and "model" in pipeline.named_steps:
        return type(pipeline.named_steps["model"]).__name__
    return type(pipeline).__name__


@asynccontextmanager
async def lifespan(app: FastAPI):
    _load_models()
    yield
    loaded_models.clear()


app = FastAPI(
    title="Smart Canteen ML Prediction API",
    description="Dedicated FastAPI microservice serving Waiting-Time, Food Demand, and Crowd Prediction models.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    """Verify service availability and confirm which models are loaded."""
    if len(loaded_models) != len(MODEL_FILES):
        _load_models()
    return {
        "status": "ok",
        "models_loaded": {k: _model_label(v) for k, v in loaded_models.items()},
    }


@app.post("/predict/wait-time", response_model=WaitTimeResponse)
def predict_wait_time(payload: WaitTimeRequest):
    """Predict order waiting time in minutes using the trained pipeline."""
    model = loaded_models.get("wait_time")
    if model is None:
        raise HTTPException(status_code=503, detail="Waiting-time model is not loaded.")

    try:
        features_df = pd.DataFrame([{
            "orders_ahead": payload.orders_ahead,
            "items_count": payload.items_count,
            "total_qty": payload.total_qty,
            "max_prep_min": payload.max_prep_min,
            "hour": payload.hour,
            "dow": payload.dow,
        }])
        pred = max(1.0, float(model.predict(features_df)[0]))
        pred_rounded = round(pred, 2)
        if pred_rounded < 10:
            queue_level = "Low"
        elif pred_rounded < 20:
            queue_level = "Moderate"
        else:
            queue_level = "High"
        return WaitTimeResponse(
            predicted_wait_minutes=pred_rounded,
            queue_level=queue_level,
            model_used=_model_label(model),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Wait-time prediction failed: {exc}") from exc


@app.post("/predict/food-demand", response_model=FoodDemandResponse)
def predict_food_demand(payload: FoodDemandRequest):
    """Predict expected daily quantity sold for a specific menu item."""
    model = loaded_models.get("food_demand")
    if model is None:
        raise HTTPException(status_code=503, detail="Food demand model is not loaded.")

    try:
        features_df = pd.DataFrame([{
            "item_name": payload.item_name,
            "category_slug": payload.category_slug,
            "dow": payload.dow,
            "price": payload.price,
            "is_veg": payload.is_veg,
            "prep_time": payload.prep_time,
            "is_holiday": payload.is_holiday,
            "is_exam": payload.is_exam,
            "rain": payload.rain,
            "temp_c": payload.temp_c,
            "month": payload.month,
        }])
        pred = max(0.0, float(model.predict(features_df)[0]))
        return FoodDemandResponse(
            item_name=payload.item_name,
            predicted_quantity=round(pred, 2),
            model_used=_model_label(model),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Food demand prediction failed: {exc}") from exc


@app.post("/predict/crowd", response_model=CrowdResponse)
def predict_crowd(payload: CrowdRequest):
    """Predict expected hourly order volume for canteen staffing and queue management."""
    model = loaded_models.get("crowd")
    if model is None:
        raise HTTPException(status_code=503, detail="Crowd prediction model is not loaded.")

    try:
        features_df = pd.DataFrame([{
            "hour": payload.hour,
            "dow": payload.dow,
            "is_weekend": payload.is_weekend,
            "is_holiday": payload.is_holiday,
            "is_exam": payload.is_exam,
            "rain": payload.rain,
            "month": payload.month,
        }])
        pred = max(0.0, float(model.predict(features_df)[0]))
        pred_rounded = round(pred, 2)
        if pred_rounded < 15:
            crowd_level = "Low"
        elif pred_rounded < 30:
            crowd_level = "Moderate"
        else:
            crowd_level = "Peak"
        return CrowdResponse(
            hour=payload.hour,
            predicted_orders=pred_rounded,
            crowd_level=crowd_level,
            model_used=_model_label(model),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Crowd prediction failed: {exc}") from exc


@app.post("/predict/food-demand/batch")
def predict_food_demand_batch(payload: FoodDemandBatchRequest):
    """Batch predict daily item demand for all menu items in one model call."""
    model = loaded_models.get("food_demand")
    if model is None:
        raise HTTPException(status_code=503, detail="Food demand model is not loaded.")
    try:
        rows = [item.model_dump() for item in payload.items]
        features_df = pd.DataFrame(rows)
        preds = model.predict(features_df)
        label = _model_label(model)
        return {
            "predictions": [
                FoodDemandResponse(
                    item_name=row["item_name"],
                    predicted_quantity=round(max(0.0, float(p)), 2),
                    model_used=label,
                ).model_dump()
                for row, p in zip(rows, preds)
            ]
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Batch food demand prediction failed: {exc}") from exc


@app.post("/predict/crowd/batch")
def predict_crowd_batch(payload: CrowdBatchRequest):
    """Batch predict hourly order volume across operating hours in one model call."""
    model = loaded_models.get("crowd")
    if model is None:
        raise HTTPException(status_code=503, detail="Crowd prediction model is not loaded.")
    try:
        rows = [hr.model_dump() for hr in payload.hours]
        features_df = pd.DataFrame(rows)
        preds = model.predict(features_df)
        label = _model_label(model)
        results = []
        for row, p in zip(rows, preds):
            pred_rounded = round(max(0.0, float(p)), 2)
            crowd_level = "Low" if pred_rounded < 15 else "Moderate" if pred_rounded < 30 else "Peak"
            results.append(
                CrowdResponse(
                    hour=row["hour"],
                    predicted_orders=pred_rounded,
                    crowd_level=crowd_level,
                    model_used=label,
                ).model_dump()
            )
        return {"predictions": results}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Batch crowd prediction failed: {exc}") from exc

