#!/usr/bin/env python3
"""Validate one speaker's private voice-data manifest without uploading audio."""

import argparse
import csv
import sys
from pathlib import Path

REQUIRED = {
    "audio_path", "transcript", "language", "dialect",
    "speaker_id", "consent_confirmed", "split",
}
ALLOWED_EXTENSIONS = {".wav", ".flac", ".mp3", ".m4a", ".ogg", ".webm"}
ALLOWED_SPLITS = {"train", "validation", "test"}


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
                if not audio.is_file():
                    errors.append(f"Line {line}: audio file not found: {audio_value}")
                if audio.suffix.lower() not in ALLOWED_EXTENSIONS:
                    errors.append(f"Line {line}: unsupported audio extension: {audio.suffix}")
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
    print("No audio was uploaded, played, or used for training.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
