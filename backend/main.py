import os
import uuid
from datetime import datetime, timezone
from typing import Optional

import boto3
import httpx
from botocore.config import Config
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

APP_NAME = "yoruba-native-speaker"
DATABASE_URL = os.getenv("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
if DATABASE_URL.startswith("postgresql://") and "+psycopg" not in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

class Base(DeclarativeBase):
    pass

class VoiceSample(Base):
    __tablename__ = "voice_samples"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    speaker_id: Mapped[str] = mapped_column(String(100), index=True)
    label: Mapped[str] = mapped_column(String(200))
    transcript: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String(80))
    storage_key: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

engine = create_engine(DATABASE_URL, pool_pre_ping=True) if DATABASE_URL else None
SessionLocal = sessionmaker(bind=engine) if engine else None
if engine:
    Base.metadata.create_all(engine)

app = FastAPI(title="Yorùbá Native Speaker API", version="0.1.1")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware, allow_origins=origins or ["https://tobbyshmurda.github.io"],
    allow_credentials=True, allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

def require_token(authorization: Optional[str]):
    expected = os.getenv("API_ACCESS_TOKEN", "")
    if not expected:
        raise HTTPException(503, "API_ACCESS_TOKEN is not configured. Ask the operator to finish secure setup.")
    if authorization != f"Bearer {expected}":
        raise HTTPException(401, "A valid bearer token is required.")

def storage_client():
    required = ["OBJECT_STORAGE_ENDPOINT", "OBJECT_STORAGE_BUCKET", "OBJECT_STORAGE_ACCESS_KEY", "OBJECT_STORAGE_SECRET_KEY"]
    if not all(os.getenv(k) for k in required):
        raise HTTPException(503, "Private object storage is not configured yet.")
    return boto3.client(
        "s3", endpoint_url=os.environ["OBJECT_STORAGE_ENDPOINT"],
        aws_access_key_id=os.environ["OBJECT_STORAGE_ACCESS_KEY"],
        aws_secret_access_key=os.environ["OBJECT_STORAGE_SECRET_KEY"],
        region_name=os.getenv("AWS_DEFAULT_REGION") or "us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )

@app.get("/health")
def health():
    return {
        "status": "ok", "service": APP_NAME,
        "database": "configured" if engine else "not_configured",
        "storage": "configured" if all(os.getenv(k) for k in ["OBJECT_STORAGE_ENDPOINT", "OBJECT_STORAGE_BUCKET", "OBJECT_STORAGE_ACCESS_KEY", "OBJECT_STORAGE_SECRET_KEY"]) else "not_configured",
        "models": {
            "linguistics": "connected" if os.getenv("LINGUISTICS_ENGINE_URL") else "not_loaded",
            "tts": "connected" if os.getenv("TTS_INFERENCE_URL") else "not_loaded",
            "training": "connected" if os.getenv("TRAINING_WORKER_URL") else "not_loaded",
        },
    }

@app.post("/v1/voice/samples")
async def upload_sample(
    audio: UploadFile = File(...),
    transcript: str = Form(...),
    category: str = Form("training"),
    label: str = Form("Voice sample"),
    speaker_id: str = Form(...),
    authorization: Optional[str] = Header(default=None),
):
    require_token(authorization)
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    if not transcript.strip() or not speaker_id.strip():
        raise HTTPException(422, "An exact transcript and speaker ID are required.")
    if audio.content_type not in {"audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4", "audio/flac", "audio/ogg", "audio/webm"}:
        raise HTTPException(415, "Unsupported audio type. Upload WAV, MP3, M4A, FLAC, OGG or WebM.")
    data = await audio.read()
    max_bytes = int(os.getenv("MAX_AUDIO_BYTES", "52428800"))
    if not data or len(data) > max_bytes:
        raise HTTPException(413, "Audio is empty or exceeds the upload size limit.")
    sample_id = str(uuid.uuid4())
    key = f"speakers/{speaker_id}/samples/{sample_id}/{audio.filename or 'audio'}"
    try:
        storage_client().put_object(
            Bucket=os.environ["OBJECT_STORAGE_BUCKET"], Key=key, Body=data,
            ContentType=audio.content_type,
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Private audio storage upload failed.")
    with SessionLocal() as db:
        db.add(VoiceSample(
            id=sample_id, speaker_id=speaker_id, label=label[:200],
            transcript=transcript, category=category[:80], storage_key=key,
            created_at=datetime.now(timezone.utc),
        ))
        db.commit()
    return {"sample_id": sample_id, "storage_key": key, "transcript_status": "awaiting_human_verification", "processing_status": "stored_not_trained"}

class AnalysisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    include_phonetics: bool = True
    include_tones: bool = True
    include_prosody: bool = True

@app.post("/v1/linguistics/analyse")
async def analyse(payload: AnalysisRequest, authorization: Optional[str] = Header(default=None)):
    require_token(authorization)
    endpoint = os.getenv("LINGUISTICS_ENGINE_URL")
    if not endpoint:
        raise HTTPException(503, "Yorùbá linguistic analysis engine is not connected.")
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(endpoint, json=payload.model_dump())
        response.raise_for_status()
        return response.json()

class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    speaker_id: str
    model: str = "yoruba-speaker-tts"
    style: str = "natural"
    format: str = "wav"
    speed: float = Field(default=1.0, ge=0.7, le=1.3)

@app.post("/v1/speech/generate")
async def generate(payload: SpeechRequest, authorization: Optional[str] = Header(default=None)):
    require_token(authorization)
    endpoint = os.getenv("TTS_INFERENCE_URL")
    if not endpoint:
        raise HTTPException(503, "No trained Yorùbá speaker model is connected yet.")
    async with httpx.AsyncClient(timeout=300) as client:
        response = await client.post(endpoint, json=payload.model_dump(), headers={"Authorization": f"Bearer {os.getenv('TTS_INFERENCE_TOKEN', '')}"})
        response.raise_for_status()
        return response.json()

@app.post("/v1/voice/training-jobs")
async def create_training_job(payload: dict, authorization: Optional[str] = Header(default=None)):
    require_token(authorization)
    endpoint = os.getenv("TRAINING_WORKER_URL")
    if not endpoint:
        raise HTTPException(503, "GPU training worker is not connected. No training has been started.")
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(endpoint, json=payload, headers={"Authorization": f"Bearer {os.getenv('TRAINING_WORKER_TOKEN', '')}"})
        response.raise_for_status()
        return response.json()
