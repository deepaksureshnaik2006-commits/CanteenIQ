"""HTTP client connecting the canteen backend to the separate FastAPI ML Prediction Service."""

import json
import os
import urllib.error
import urllib.request
from typing import Dict

from fastapi import HTTPException

ML_API_URL = os.environ.get("ML_API_URL", "http://127.0.0.1:8001").rstrip("/")


def _request_json(method: str, path: str, payload: Dict = None, timeout: float = 5.0) -> Dict:
    url = f"{ML_API_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise HTTPException(status_code=502, detail=f"ML API returned HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"ML Prediction Service unavailable at {ML_API_URL}. Start ml_api first ({exc}).",
        ) from exc


def check_ml_health() -> Dict:
    return _request_json("GET", "/health", timeout=3.0)


def predict_wait_time(payload: Dict) -> Dict:
    return _request_json("POST", "/predict/wait-time", payload=payload)


def predict_food_demand(payload: Dict) -> Dict:
    return _request_json("POST", "/predict/food-demand", payload=payload)


def predict_crowd(payload: Dict) -> Dict:
    return _request_json("POST", "/predict/crowd", payload=payload)


def predict_food_demand_batch(items: list) -> Dict:
    return _request_json("POST", "/predict/food-demand/batch", payload={"items": items}, timeout=10.0)


def predict_crowd_batch(hours: list) -> Dict:
    return _request_json("POST", "/predict/crowd/batch", payload={"hours": hours}, timeout=10.0)
