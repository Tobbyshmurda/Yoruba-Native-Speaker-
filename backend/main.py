import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

APP_NAME = "yoruba-native-speaker"
logger = logging.getLogger("yoruba-native-speaker")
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
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    label: Mapped[str] = mapped_column(String(200))
    transcript: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String(80))
    storage_key: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class SpeakerProfile(Base):
    __tablename__ = "speaker_profiles"
    speaker_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    speaker_type: Mapped[str] = mapped_column(String(20))
    consent_confirmed: Mapped[bool] = mapped_column(default=False)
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

async def require_user(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Sign in to your Yorùbá Native Speaker account first.")
    project_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    publishable_key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    if not project_url or not publishable_key:
        raise HTTPException(503, "Supabase authentication is not configured on the backend.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(f"{project_url}/auth/v1/user", headers={"apikey": publishable_key, "Authorization": f"Bearer {token}"})
    except httpx.HTTPError:
        raise HTTPException(503, "Supabase authentication could not be reached.")
    if response.status_code in (401, 403):
        raise HTTPException(401, "Your session is invalid or expired. Please sign in again.")
    if response.status_code != 200:
        raise HTTPException(502, "Supabase could not verify this account.")
    user_id = response.json().get("id")
    if not user_id:
        raise HTTPException(401, "Supabase did not return a verified account.")
    return str(user_id)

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
    database_status = "not_configured"
    if engine:
        try:
            with engine.connect() as connection:
                connection.exec_driver_sql("SELECT 1")
            database_status = "healthy"
        except Exception:
            logger.exception("Database health check failed")
            database_status = "unavailable"
    storage_status = "not_configured"
    storage_vars = ["OBJECT_STORAGE_ENDPOINT", "OBJECT_STORAGE_BUCKET", "OBJECT_STORAGE_ACCESS_KEY", "OBJECT_STORAGE_SECRET_KEY"]
    if all(os.getenv(k) for k in storage_vars):
        try:
            storage_client().head_bucket(Bucket=os.environ["OBJECT_STORAGE_BUCKET"])
            storage_status = "healthy"
        except Exception:
            logger.exception("Object storage health check failed")
            storage_status = "unavailable"
    models = {
        "linguistics": "configured" if os.getenv("LINGUISTICS_ENGINE_URL") else "not_connected",
        "tts": "configured" if os.getenv("TTS_INFERENCE_URL") else "not_connected",
        "training": "configured" if os.getenv("TRAINING_WORKER_URL") else "not_connected",
    }
    ready = database_status == "healthy" and storage_status == "healthy"
    return {"status": "ok" if ready else "degraded", "service": APP_NAME,
            "database": database_status, "storage": storage_status, "models": models}

@app.post("/v1/voice/samples")
async def upload_sample(
    audio: UploadFile = File(...),
    transcript: str = Form(...),
    category: str = Form("training"),
    label: str = Form("Voice sample"),
    speaker_id: Optional[str] = Form(default=None),
    authorization: Optional[str] = Header(default=None),
):
    owner_id = await require_user(authorization)
    speaker_id = speaker_id or f"speaker_{owner_id}"
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    if not transcript.strip() or not speaker_id.strip():
        raise HTTPException(422, "An exact transcript and speaker ID are required.")
    with SessionLocal() as db:
        profile = db.query(SpeakerProfile).filter(
            SpeakerProfile.speaker_id == speaker_id, SpeakerProfile.owner_id == owner_id
        ).first()
        if not profile and speaker_id == f"speaker_{owner_id}":
            profile = SpeakerProfile(
                speaker_id=speaker_id, owner_id=owner_id, display_name="My voice",
                speaker_type="self", consent_confirmed=True, created_at=datetime.now(timezone.utc)
            )
            db.add(profile)
            db.commit()
        if not profile:
            raise HTTPException(404, "Speaker profile not found for this account.")
    # Browsers may append codec parameters (for example, audio/webm;codecs=opus)
    # or report vendor-specific aliases for otherwise supported audio formats.
    raw_type = (audio.content_type or "").lower().split(";", 1)[0].strip()
    filename = audio.filename or "voice-sample"
    extension_type = {
        ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
        ".mp4": "audio/mp4", ".flac": "audio/flac", ".ogg": "audio/ogg",
        ".opus": "audio/ogg", ".webm": "audio/webm",
    }
    suffix = os.path.splitext(filename.lower())[1]
    aliases = {
        "audio/x-wav": "audio/wav", "audio/wave": "audio/wav",
        "audio/x-m4a": "audio/mp4", "audio/m4a": "audio/mp4",
        "audio/x-flac": "audio/flac", "audio/x-ogg": "audio/ogg",
        "audio/mp3": "audio/mpeg",
    }
    normalized_type = aliases.get(raw_type, raw_type)
    if normalized_type not in {"audio/wav", "audio/mpeg", "audio/mp4", "audio/flac", "audio/ogg", "audio/webm"}:
        normalized_type = extension_type.get(suffix, "")
    if not normalized_type:
        raise HTTPException(415, "Unsupported audio type. Please choose WAV, MP3, M4A, FLAC, OGG or WebM.")
    max_bytes = int(os.getenv("MAX_AUDIO_BYTES", "52428800"))
    data = await audio.read(max_bytes + 1)
    if not data:
        raise HTTPException(422, "The selected audio file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(413, "Audio exceeds the upload size limit.")
    signatures = {
        "audio/wav": data.startswith(b"RIFF") and data[8:12] == b"WAVE",
        "audio/mpeg": data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0),
        "audio/mp4": len(data) > 12 and data[4:8] == b"ftyp",
        "audio/flac": data.startswith(b"fLaC"),
        "audio/ogg": data.startswith(b"OggS"),
        "audio/webm": data.startswith(b"\\x1aE\\xdf\\xa3"),
    }
    if not signatures.get(normalized_type, False):
        raise HTTPException(415, "The uploaded file content does not match its declared audio format.")
    sample_id = str(uuid.uuid4())
    if not suffix:
        suffix = {
            "audio/wav": ".wav", "audio/mpeg": ".mp3", "audio/mp4": ".m4a",
            "audio/flac": ".flac", "audio/ogg": ".ogg", "audio/webm": ".webm",
        }[normalized_type]
    safe_suffix = suffix if suffix in {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".webm"} else ".webm"
    key = f"speakers/{speaker_id}/samples/{sample_id}/audio{safe_suffix}"
    try:
        storage_client().put_object(
            Bucket=os.environ["OBJECT_STORAGE_BUCKET"], Key=key, Body=data,
            ContentType=normalized_type,
        )
    except HTTPException:
        raise
    except Exception as exc:
        # Keep credentials out of the response; record the provider error in Render logs.
        logger.exception(
            "Private audio storage upload failed: error_type=%s content_type=%s bucket_configured=%s endpoint_configured=%s",
            type(exc).__name__, normalized_type,
            bool(os.getenv("OBJECT_STORAGE_BUCKET")),
            bool(os.getenv("OBJECT_STORAGE_ENDPOINT")),
        )
        raise HTTPException(502, "Private audio storage upload failed. Check the backend logs for the storage provider error.")
    try:
        with SessionLocal() as db:
            db.add(VoiceSample(
                id=sample_id, speaker_id=speaker_id, owner_id=owner_id, label=label[:200],
                transcript=transcript, category=category[:80], storage_key=key,
                created_at=datetime.now(timezone.utc),
            ))
            db.commit()
    except Exception:
        logger.exception("Voice sample metadata insert failed; removing uploaded object")
        try:
            storage_client().delete_object(Bucket=os.environ["OBJECT_STORAGE_BUCKET"], Key=key)
        except Exception:
            logger.exception("Could not roll back orphaned audio object for sample_id=%s", sample_id)
        raise HTTPException(500, "The audio was uploaded but its record could not be saved. Please retry.")
    return {"sample_id": sample_id, "storage_key": key, "transcript_status": "awaiting_human_verification", "processing_status": "stored_not_trained"}

@app.get("/v1/voice/samples")
async def list_voice_samples(speaker_id: Optional[str] = None, authorization: Optional[str] = Header(default=None)):
    owner_id = await require_user(authorization)
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    with SessionLocal() as db:
        query = db.query(VoiceSample).filter(VoiceSample.owner_id == owner_id)
        if speaker_id:
            query = query.filter(VoiceSample.speaker_id == speaker_id)
        rows = query.order_by(VoiceSample.created_at.desc()).all()
        samples = []
        for row in rows:
            try:
                storage_client().head_object(Bucket=os.environ["OBJECT_STORAGE_BUCKET"], Key=row.storage_key)
            except ClientError as exc:
                code = str(exc.response.get("Error", {}).get("Code", ""))
                status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                if code in {"404", "NoSuchKey", "NotFound"} or status == 404:
                    # The object was removed directly from the storage dashboard.
                    db.delete(row)
                    continue
                logger.exception("Could not verify private audio object for sample_id=%s", row.id)
                raise HTTPException(502, "Could not verify private voice storage. Please try again.")
            samples.append(
                {"sample_id": row.id, "label": row.label, "transcript": row.transcript,
                 "category": row.category, "created_at": row.created_at.isoformat()}
            )
        db.commit()
        return {"samples": samples}

@app.get("/v1/voice/samples/{sample_id}/audio")
async def get_voice_sample_audio(sample_id: str, authorization: Optional[str] = Header(default=None)):
    owner_id = await require_user(authorization)
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    with SessionLocal() as db:
        row = db.query(VoiceSample).filter(
            VoiceSample.id == sample_id, VoiceSample.owner_id == owner_id
        ).first()
        if not row:
            raise HTTPException(404, "Voice sample was not found.")
        try:
            url = storage_client().generate_presigned_url(
                "get_object",
                Params={"Bucket": os.environ["OBJECT_STORAGE_BUCKET"], "Key": row.storage_key},
                ExpiresIn=300,
            )
        except Exception:
            logger.exception("Could not create private audio URL for sample_id=%s", sample_id)
            raise HTTPException(502, "Could not prepare private audio playback.")
        return {"audio_url": url, "expires_in": 300}

@app.delete("/v1/voice/samples/{sample_id}")
async def delete_voice_sample(sample_id: str, authorization: Optional[str] = Header(default=None)):
    owner_id = await require_user(authorization)
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    with SessionLocal() as db:
        row = db.query(VoiceSample).filter(
            VoiceSample.id == sample_id, VoiceSample.owner_id == owner_id
        ).first()
        if not row:
            raise HTTPException(404, "Voice sample was not found.")
        try:
            storage_client().delete_object(Bucket=os.environ["OBJECT_STORAGE_BUCKET"], Key=row.storage_key)
        except Exception:
            logger.exception("Private audio storage deletion failed for sample_id=%s", sample_id)
            raise HTTPException(502, "Could not delete the private audio file. The sample record was not removed.")
        db.delete(row)
        db.commit()
    return {"status": "deleted", "sample_id": sample_id}

class SpeakerCreateRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    speaker_type: str = Field(pattern="^(self|mother|other)$")
    consent_confirmed: bool

@app.get("/v1/speakers")
async def list_speakers(authorization: Optional[str] = Header(default=None)):
    owner_id = await require_user(authorization)
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    with SessionLocal() as db:
        default_id = f"speaker_{owner_id}"
        default_profile = db.query(SpeakerProfile).filter(
            SpeakerProfile.speaker_id == default_id, SpeakerProfile.owner_id == owner_id
        ).first()
        if not default_profile:
            db.add(SpeakerProfile(
                speaker_id=default_id, owner_id=owner_id, display_name="My voice",
                speaker_type="self", consent_confirmed=True, created_at=datetime.now(timezone.utc)
            ))
            db.commit()
        profiles = db.query(SpeakerProfile).filter(
            SpeakerProfile.owner_id == owner_id
        ).order_by(SpeakerProfile.created_at.asc()).all()
        return {"speakers": [
            {"speaker_id": p.speaker_id, "display_name": p.display_name,
             "speaker_type": p.speaker_type, "consent_confirmed": p.consent_confirmed}
            for p in profiles
        ]}

@app.post("/v1/speakers")
async def create_speaker(payload: SpeakerCreateRequest, authorization: Optional[str] = Header(default=None)):
    owner_id = await require_user(authorization)
    if not payload.consent_confirmed:
        raise HTTPException(422, "Confirm that the speaker has expressly consented before creating this profile.")
    if payload.speaker_type == "self" and payload.display_name.strip().lower() not in {"my voice", "my own voice"}:
        raise HTTPException(422, "Use the existing personal voice profile for your own voice.")
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    speaker_id = f"speaker_{uuid.uuid4()}"
    with SessionLocal() as db:
        db.add(SpeakerProfile(
            speaker_id=speaker_id, owner_id=owner_id, display_name=payload.display_name.strip(),
            speaker_type=payload.speaker_type, consent_confirmed=True, created_at=datetime.now(timezone.utc)
        ))
        db.commit()
    return {"speaker_id": speaker_id, "display_name": payload.display_name.strip(),
            "speaker_type": payload.speaker_type, "consent_confirmed": True}

class AnalysisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    include_phonetics: bool = True
    include_tones: bool = True
    include_prosody: bool = True

@app.post("/v1/linguistics/analyse")
async def analyse(payload: AnalysisRequest, authorization: Optional[str] = Header(default=None)):
    await require_user(authorization)
    endpoint = os.getenv("LINGUISTICS_ENGINE_URL")
    if not endpoint:
        raise HTTPException(503, "Yorùbá linguistic analysis engine is not connected.")
    try:
        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(endpoint, json=payload.model_dump())
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException:
        raise HTTPException(504, "Yorùbá linguistic engine timed out.")
    except httpx.HTTPStatusError as exc:
        logger.error("Linguistic provider returned HTTP %s", exc.response.status_code)
        raise HTTPException(502, "Yorùbá linguistic engine rejected the request.")
    except httpx.HTTPError:
        logger.exception("Yorùbá linguistic engine is unreachable")
        raise HTTPException(502, "Yorùbá linguistic engine is unavailable.")

class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    speaker_id: Optional[str] = None
    model: str = "yoruba-speaker-tts"
    style: str = "natural"
    format: str = "wav"
    speed: float = Field(default=1.0, ge=0.7, le=1.3)

@app.post("/v1/speech/generate")
async def generate(payload: SpeechRequest, authorization: Optional[str] = Header(default=None)):
    owner_id = await require_user(authorization)
    endpoint = os.getenv("TTS_INFERENCE_URL")
    if not endpoint:
        raise HTTPException(503, "No trained Yorùbá speaker model is connected yet.")
    selected_speaker = payload.speaker_id or f"speaker_{owner_id}"
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    with SessionLocal() as db:
        profile = db.query(SpeakerProfile).filter(
            SpeakerProfile.speaker_id == selected_speaker, SpeakerProfile.owner_id == owner_id
        ).first()
        if not profile:
            raise HTTPException(404, "Speaker profile not found for this account.")
    try:
        async with httpx.AsyncClient(timeout=300) as client:
            request_data = payload.model_dump()
            request_data["speaker_id"] = selected_speaker
            response = await client.post(endpoint, json=request_data, headers={"Authorization": f"Bearer {os.getenv('TTS_INFERENCE_TOKEN', '')}"})
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException:
        raise HTTPException(504, "Speech synthesis provider timed out.")
    except httpx.HTTPStatusError as exc:
        logger.error("Speech provider returned HTTP %s", exc.response.status_code)
        raise HTTPException(502, "Speech synthesis provider rejected the request.")
    except httpx.HTTPError:
        logger.exception("Speech synthesis provider is unreachable")
        raise HTTPException(502, "Speech synthesis provider is unavailable.")

@app.post("/v1/voice/training-jobs")
async def create_training_job(payload: dict, authorization: Optional[str] = Header(default=None)):
    owner_id = await require_user(authorization)
    payload = dict(payload)
    selected_speaker = payload.get("speaker_id") or f"speaker_{owner_id}"
    if not SessionLocal:
        raise HTTPException(503, "Database is not configured.")
    with SessionLocal() as db:
        profile = db.query(SpeakerProfile).filter(
            SpeakerProfile.speaker_id == selected_speaker, SpeakerProfile.owner_id == owner_id
        ).first()
        if not profile:
            raise HTTPException(404, "Speaker profile not found for this account.")
    payload["speaker_id"] = selected_speaker
    payload["owner_id"] = owner_id
    endpoint = os.getenv("TRAINING_WORKER_URL")
    if not endpoint:
        raise HTTPException(503, "GPU training worker is not connected. No training has been started.")
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(endpoint, json=payload, headers={"Authorization": f"Bearer {os.getenv('TRAINING_WORKER_TOKEN', '')}"})
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException:
        raise HTTPException(504, "The training worker timed out.")
    except httpx.HTTPStatusError as exc:
        logger.error("Training worker returned HTTP %s", exc.response.status_code)
        raise HTTPException(502, "The training worker rejected the job.")
    except httpx.HTTPError:
        logger.exception("Training worker is unreachable")
        raise HTTPException(502, "The training worker is unavailable.")
