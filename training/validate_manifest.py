#!/usr/bin/env python3
"""Validate one speaker's private voice-data manifest without uploading audio."""

import argparse
import csv
import sys
import wave
from pathlib import Path

REQUIRED = {
    "audio_path", "transcript", "language", "dialect",
    "speaker_id", "consent_confirmed", "split",
}
ALLOWED_EXTENSIONS = {".wav", ".flac", ".mp3", ".m4a", ".ogg", ".webm"}
ALLOWED_SPLITS = {"train", "validation", "test"}


def validate_audio(path: Path, line: int, errors: list[str]) -> None:
    if not path.is_file():
        errors.append(f"Line {line}: audio file not found: {path.name}")
        return
    if path.stat().st_size == 0:
        errors.append(f"Line {line}: audio file is empty: {path.name}")
        return
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as audio:
                if audio.getnframes() <= 0:
                    errors.append(f"Line {line}: WAV contains no audio frames: {path.name}")
                if audio.getnchannels() not in (1, 2):
                    errors.append(f"Line {line}: WAV must be mono or stereo: {path.name}")
                if not 8000 <= audio.getframerate() <= 96000:
                    errors.append(f"Line {line}: WAV sample rate must be 8–96 kHz: {path.name}")
        except (wave.Error, EOFError) as exc:
            errors.append(f"Line {line}: invalid or unreadable WAV file: {exc}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("speaker_dir", type=Path)
    parser.add_argument("expected_speaker", choices=("speaker_self", "speaker_mother"))
    args = parser.parse_args()

    root = args.speaker_dir.resolve()
    manifest = root / "manifest.csv"
    if not manifest.is_file():
        print(f"ERROR: missing {manifest}")
        return 1

    errors = []
    seen = set()
    try:
        with manifest.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = set(reader.fieldnames or [])
            missing = REQUIRED - fields
            if missing:
                errors.append("Missing columns: " + ", ".join(sorted(missing)))
            for line, row in enumerate(reader, start=2):
                audio_value = (row.get("audio_path") or "").strip()
                transcript = (row.get("transcript") or "").strip()
                speaker = (row.get("speaker_id") or "").strip()
                consent = (row.get("consent_confirmed") or "").strip().lower()
                split = (row.get("split") or "").strip().lower()

                if not audio_value:
                    errors.append(f"Line {line}: audio_path is empty")
                    continue
                audio = (root / audio_value).resolve()
                if root not in audio.parents:
                    errors.append(f"Line {line}: audio_path escapes the speaker directory")
                if audio_value in seen:
                    errors.append(f"Line {line}: duplicate audio_path {audio_value}")
                seen.add(audio_value)
                if audio.suffix.lower() not in ALLOWED_EXTENSIONS:
                    errors.append(f"Line {line}: unsupported audio extension: {audio.suffix}")
                else:
                    validate_audio(audio, line, errors)
                if not transcript:
                    errors.append(f"Line {line}: transcript is empty")
                if speaker != args.expected_speaker:
                    errors.append(
                        f"Line {line}: speaker_id must be {args.expected_speaker}, not {speaker!r}"
                    )
                if consent != "true":
                    errors.append(f"Line {line}: consent_confirmed must be true")
                if split not in ALLOWED_SPLITS:
                    errors.append(f"Line {line}: split must be train, validation, or test")
                if (row.get("language") or "").strip().lower() != "yo":
                    errors.append(f"Line {line}: language must be yo")
    except (OSError, UnicodeError, csv.Error) as exc:
        print(f"ERROR: cannot read manifest: {exc}")
        return 1

    if not seen:
        errors.append("Manifest contains no audio rows")

    if errors:
        print("Manifest validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"OK: {len(seen)} entries validated for {args.expected_speaker}.")
    print("Audio files exist and WAV headers/frames passed basic checks.")
    print("No audio was uploaded, played, or used for training.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
