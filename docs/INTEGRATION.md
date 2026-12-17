# Backend & model integration guide

This repository contains a static frontend and a FastAPI backend. Supabase Auth, PostgreSQL metadata, private S3-compatible voice storage, speaker profiles, sample listing/deletion, and short-lived signed audio playback are implemented. The current service does **not** perform neural training, full linguistic parsing, forced alignment, or neural TTS until external model providers are configured.

## Architecture recommendation

- **Frontend:** static HTML/CSS/JavaScript (this repository); deploy on GitHub Pages or a static host.
- **API:** Python FastAPI service, containerised and deployed separately.
- **Database:** PostgreSQL for users, projects, transcripts, annotations, model versions and jobs.
- **Object storage:** private S3-compatible bucket (or Supabase/GCS/Azure Blob) for original audio and generated speech.
- **Workers:** Redis + Celery/RQ or equivalent for long-running audio analysis, alignment and training jobs.
- **ML runtime:** PyTorch on GPU-capable infrastructure where required. Do not assume GitHub Pages or a static server can run GPU workloads.

## Configure the frontend

Open **Cloud & Model Connections** in the app and enter:
- API base URL, e.g. `https://api.example.com`
- Health endpoint, default `/health`
- Voice sample endpoint, default `/v1/voice/samples`
- Linguistic analysis endpoint, default `/v1/linguistics/analyse`
- Speech synthesis endpoint, default `/v1/speech/generate`

The UI stores preview settings in localStorage. Do not use this as production secret storage. In production, use short-lived user tokens and keep provider credentials on the server. Configure CORS for the deployed frontend origin and HTTPS everywhere.

## API contracts expected by the UI

### Health
`GET /health`
```json
{"status":"ok","service":"yoruba-native-speaker","models":{"linguistics":"not_loaded","tts":"not_loaded"}}
```

### Upload a speaker sample
`POST /v1/voice/samples` — multipart/form-data:
- `audio`: audio file
- `transcript`: exact Yorùbá transcript
- `category`: sample category
- `label`: human-readable label
- `speaker_id`: an existing speaker profile owned by the signed-in account (optional for the default personal profile)

The API validates the audio signature and size, stores the file privately, and returns a sample ID, transcript status and `stored_not_trained` processing status. Listing checks object existence and removes stale metadata when an object was manually deleted. Deletion removes the object before the database row. `GET /v1/voice/samples/{sample_id}/audio` returns a five-minute signed URL for authenticated playback. Uploading does not start training.

### Linguistic analysis
`POST /v1/linguistics/analyse`
```json
{"text":"Ọmọ náà ń lọ sí ilé ìwé.","include_phonetics":true,"include_tones":true,"include_prosody":true}
```
Return orthographic tokens, syllables, tone-bearing units, lexical/contextual tone candidates, vowel/consonant features, phonetic transcription, confidence and uncertainty notes. The engine must distinguish high, mid and low tones; e/ẹ and o/ọ; ṣ; nasalisation; syllabic nasals; contextual tone processes and dialect variation. Do not label unmarked vowels as errors by default.

### Neural speech generation
`POST /v1/speech/generate`
```json
{"text":"Ẹ kú iṣẹ́!","speaker_id":"speaker_profile_id","model":"yoruba-speaker-tts","style":"natural","format":"wav","speed":1.0}
```
Return either `audio_url` (short-lived signed URL) or `audio_base64`, plus model/version, duration, sample rate and warnings. The frontend can play `audio_url` or `audio_base64`. Prefer signed URLs for production.

## Speaker profiles

- `GET /v1/speakers` lists the signed-in account's profiles and creates its default personal profile when needed.
- `POST /v1/speakers` creates a separate profile. Required JSON: `display_name`, `speaker_type` (`mother` or `other`), and `consent_confirmed: true`.
- Sample upload, speech generation and training-job requests must use a speaker ID owned by the signed-in account. Existing samples remain assigned to their original default profile; creating a new profile does not move them.

## Suggested additional endpoints

- `POST /v1/auth/register`, `POST /v1/auth/login`, `POST /v1/auth/refresh`, `POST /v1/auth/logout`
- `GET/PATCH/DELETE /v1/speakers/{speaker_id}`
- `GET /v1/voice/samples`, `GET /v1/voice/samples/{sample_id}`, `DELETE /v1/voice/samples/{sample_id}`
- `POST /v1/voice/training-jobs`, `GET /v1/jobs/{job_id}`, `POST /v1/jobs/{job_id}/cancel`
- `POST /v1/voice/alignments/{sample_id}/approve`
- `GET/POST /v1/projects`, `GET/PATCH/DELETE /v1/projects/{project_id}`
- `GET /v1/models`, `GET /v1/models/{model_id}/versions`
- `POST /v1/speech/generate`, `GET /v1/speech/{generation_id}`

## Data and model lifecycle

1. Obtain explicit consent and verify rights to the speaker recordings.
2. Upload original, unmodified audio to private storage; calculate checksums and metadata.
3. Validate audio format, sample rate, clipping, noise and duration.
4. Pair each clip with a speaker-verified transcript preserving Yorùbá Unicode and tone marks.
5. Run forced alignment and allow manual correction.
6. Extract speaker embeddings and acoustic/phonetic features.
7. Build versioned training/evaluation splits; prevent leakage between train and evaluation.
8. Fine-tune/adapt a licensed TTS model and track dataset, code and model versions.
9. Evaluate intelligibility, tone accuracy, vowel contrasts, naturalness, speaker similarity and long-form stability with multiple native Yorùbá listeners.
10. Promote a model only after evaluation and keep rollback capability.

## Linguistic requirements

Represent tone separately from plain character counts. A real engine needs a lexicon and contextual disambiguation, tone-bearing-unit alignment, syllabification, phonological rules and acoustic evidence. Preserve speaker dialect/variety and flag uncertainty. A grapheme counter is not a tone parser.

## Security and privacy

- Keep cloud/provider API keys in backend environment variables or a secrets manager, never in frontend JavaScript.
- Use authentication, authorisation, rate limits, file size/type validation, malware scanning and audit logs.
- Encrypt audio in transit and at rest; use private buckets and expiring signed URLs.
- Provide export and deletion of original audio, derived embeddings and model data as technically applicable.
- Do not train on user recordings or redistribute a voice without explicit permission.
- Set retention and backup deletion policies.

## Deployment split

GitHub Pages serves only the frontend. The FastAPI API runs separately on Render; Supabase provides authentication and PostgreSQL, and its S3-compatible private storage holds audio. GPU training, forced alignment, and inference still need a compatible external worker/provider. The Pages workflow is configured to publish from `backend/live-api`; Render should also track that branch.
