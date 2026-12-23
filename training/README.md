# Yorùbá voice-training preparation

This directory contains **preparation and validation only**. It does not train a model, upload audio, call a voice-cloning service, or connect a training worker.

## Speaker separation

Keep two completely separate datasets:

- `speaker_self/`: recordings made by the app owner only.
- `speaker_mother/`: recordings made by the owner's mother only, with her express consent.

Never mix the directories, transcripts, manifests, checkpoints, or evaluation sets. Do not put recordings, transcripts containing private information, credentials, or model checkpoints in this Git repository or a public notebook.

## Recommended local layout in an approved private training environment

```text
private-dataset/
  speaker_self/
    audio/
    manifest.csv
  speaker_mother/
    audio/
    manifest.csv
```

Each `manifest.csv` must describe only the speaker whose directory contains it. Use exact, human-verified Yorùbá transcripts, preserving tone marks and underdots. Recordings should be reviewed for clipping, background noise, consistent microphone distance, and accurate transcript alignment before any training.

## Manifest columns

`audio_path,transcript,language,dialect,speaker_id,consent_confirmed,split`

- `audio_path`: path relative to that speaker's directory.
- `transcript`: exact spoken words, with Yorùbá diacritics.
- `language`: `yo`.
- `dialect`: `central_oyo_eko` only when that label accurately describes the recording.
- `speaker_id`: `speaker_self` or `speaker_mother`, matching the directory.
- `consent_confirmed`: `true` for each row; the mother's recordings require her explicit permission.
- `split`: `train`, `validation`, or `test`. Keep held-out evaluation clips out of training.

## Validation

Run the validator from this directory:

```bash
python validate_manifest.py ../private-dataset/speaker_self speaker_self
python validate_manifest.py ../private-dataset/speaker_mother speaker_mother
```

The validator checks manifest structure, file presence, speaker identity, consent flag, transcript presence, supported audio filename extensions, and split labels. It does not listen to or upload audio.

## Before actual training

1. Confirm the training provider's current terms permit consent-based voice replication and private datasets.
2. Confirm storage, retention, deletion, and access controls.
3. Keep each speaker's training and evaluation data separate.
4. Verify transcript accuracy with the speaker, especially Yorùbá tones and diacritics.
5. Select a model whose licence permits the intended use and deployment.
6. Train and evaluate one speaker at a time; do not enable public sharing or public inference by default.
7. Keep each trained model private and accessible only to its authorised speaker account unless separate, explicit permission is given for other uses.

No model architecture, training recipe, or compute budget is committed here. Those depend on a permitted provider, suitable licensed base model, dataset quality, and available GPU capacity.
