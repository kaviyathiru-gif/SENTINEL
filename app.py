from __future__ import annotations

from typing import List, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.sentinel_nids import SentinelDetector
from backend.verifiers import scan_url, verify_email

app = FastAPI(
    title="SENTINEL NIDS API",
    version="1.0.0",
    description="PyTorch CNN-BiLSTM-Attention NIDS + Email & URL Security Verifier",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

detector = SentinelDetector(
    checkpoint_path="checkpoints/sentinel_best.pt",
    scaler_path="checkpoints/scaler.pkl",
    num_features=12,
)


class FlowRequest(BaseModel):
    features: List[float] = Field(..., min_length=1)
    threshold: float = Field(default=0.70, ge=0.0, le=1.0)


class EmailRequest(BaseModel):
    email: str


class BatchEmailRequest(BaseModel):
    emails: List[str]


class UrlScanRequest(BaseModel):
    url: str
    owned_domains: Optional[List[str]] = None


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "SENTINEL NIDS"}


@app.post("/api/predict-flow")
def predict_flow(req: FlowRequest) -> dict:
    return detector.predict_flow(req.features, threshold=req.threshold)


@app.post("/api/verify-email")
def api_verify_email(req: EmailRequest) -> dict:
    return verify_email(req.email)


@app.post("/api/verify-emails/batch")
def api_verify_emails_batch(req: BatchEmailRequest) -> dict:
    results = [verify_email(e) for e in req.emails]
    return {"count": len(results), "results": results}


@app.post("/api/scan-url")
def api_scan_url(req: UrlScanRequest) -> dict:
    return scan_url(req.url, owned_domains=req.owned_domains)
