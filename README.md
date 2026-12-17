# Tobbyshmurda's Yorùbá Native Speaker

**Your Voice. Your Tones. Your Yorùbá.**

A Yorùbá reading and voice-data workspace with a static web frontend, FastAPI backend, Supabase authentication/PostgreSQL, and private S3-compatible audio storage. Voice samples are stored in the cloud under separate speaker profiles; they are not automatically used for training. Browser speech remains a fallback, and neural Yorùbá TTS and GPU training are not yet connected.

## Run locally

Open `index.html` in a modern browser, or serve this directory with any static HTTP server.

## Deploy

The included GitHub Actions workflow builds and publishes the static app to GitHub Pages when Pages is configured to use GitHub Actions in repository Settings → Pages.

## Current capabilities

- Yorùbá text reader with playback controls and adjustable speed.
- Text review workspace with diacritic checks and editable suggestions.
- Authenticated microphone recording and audio-file uploads to private cloud storage.
- Separate speaker profiles, including consent-confirmed profiles for additional speakers.
- Cloud voice-sample listing, signed playback URLs, and owner-scoped deletion.
- Local reading-project library.
- Responsive layout and Unicode Yorùbá support.

## Important limitations

The current release does not claim native-quality synthesis, automatic linguistic correctness, speaker cloning, or training. The backend currently supports secure voice sample storage and speaker-separated metadata. Full linguistic parsing, forced alignment, training workers, and neural TTS require external model services and native-speaker evaluation. Browser speech availability varies by device and operating system.

## Privacy

Voice recordings are stored in a private cloud bucket and require an authenticated session for listing, playback and deletion. Reading projects remain local to the browser; clearing browser site data may remove them.
