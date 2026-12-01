from datetime import date, timedelta
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from Azure.azurite_crud import upload_blob
from ingestion import ingest_csv


WEEKDAY_FACTORS = (0.92, 0.96, 1.0, 1.04, 1.12, 1.18, 0.9)

app = FastAPI(
    title="Sierra Academy Day 1 API",
    description=(
        "A small API used to learn Docker foundations. The forecast endpoint "
        "is an illustrative weekday calculation, not a trained-model prediction."
    ),
    version="1.0.0",
)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: Literal["sierra-day1-api"]


class MessageResponse(BaseModel):
    message: str


class ForecastRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=32, examples=["P004"])
    baseline_daily_demand: float = Field(
        gt=0,
        le=1_000_000,
        allow_inf_nan=False,
        examples=[85.0],
        description="Starting demand used by this illustrative demo calculation.",
    )
    days: int = Field(default=7, ge=1, le=30)
    start_date: date = Field(default_factory=date.today)


class DailyForecast(BaseModel):
    date: date
    predicted_demand: float


class ForecastResponse(BaseModel):
    product_id: str
    forecast_type: Literal["illustrative_weekday_adjustment"]
    uses_trained_model: Literal[False]
    forecasts: list[DailyForecast]


@app.get("/", response_model=MessageResponse, summary="Welcome")
def root() -> MessageResponse:
    return MessageResponse(
        message="The Day 1 API is running inside a container."
    )


@app.get("/health", response_model=HealthResponse, summary="Check API health")
def health() -> HealthResponse:
    return HealthResponse(status="ok", service="sierra-day1-api")


@app.post("/add", summary="Add two integers")
def add(a: int, b: int) -> dict[str, int]:
    return {"a": a, "b": b, "sum": a + b}


@app.post(
    "/forecast",
    response_model=ForecastResponse,
    summary="Create an illustrative demand forecast",
)
def forecast(payload: ForecastRequest) -> ForecastResponse:
    forecasts = []
    for offset in range(payload.days):
        forecast_date = payload.start_date + timedelta(days=offset)
        factor = WEEKDAY_FACTORS[forecast_date.weekday()]
        forecasts.append(
            DailyForecast(
                date=forecast_date,
                predicted_demand=round(
                    payload.baseline_daily_demand * factor,
                    1,
                ),
            )
        )

    return ForecastResponse(
        product_id=payload.product_id,
        forecast_type="illustrative_weekday_adjustment",
        uses_trained_model=False,
        forecasts=forecasts,
    )


@app.post("/upload", summary="Upload and ingest a CSV")
def upload_csv(file: UploadFile = File(...)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Upload a file with a .csv extension")
    filename = file.filename.replace("\\", "/").split("/")[-1]
    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded CSV is empty")
    try:
        bronze_blob = f"bronze/{filename}"
        upload_blob("day2-demo", bronze_blob, content)
        result = ingest_csv(filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Blob storage or ingestion failed: {exc}") from exc
    return {"message": "CSV uploaded and ingested", **result}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
