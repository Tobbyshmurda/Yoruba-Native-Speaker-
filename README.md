# Tobbyshmurda's Yorùbá Native Speaker

**Your Voice. Your Tones. Your Yorùbá.**

A browser-based Yorùbá reading, text review, and audio-learning workspace. The current release is a functional frontend foundation: recordings and projects are stored locally in the browser; speech playback uses available browser voices and is not yet a trained voice clone.

## Run locally

Open `index.html` in a modern browser, or serve this directory with any static HTTP server.

## Deploy

The included GitHub Actions workflow builds and publishes the static app to GitHub Pages when Pages is configured to use GitHub Actions in repository Settings → Pages.

## Current capabilities

- Yorùbá text reader with playback controls and adjustable speed.
- Text review workspace with diacritic checks and editable suggestions.
- Microphone recording and audio-file import with transcript pairing.
- Local project library and speaker-profile notes.
- Responsive layout and Unicode Yorùbá support.

## Important limitations

This release does not claim native-quality synthesis, automatic linguistic correctness, cloud sync, or speaker cloning. Those require a trained/selected speech model, backend processing, secure storage, and native-speaker evaluation. Browser speech availability varies by device and operating system.

## Privacy

Recordings and projects remain in the current browser unless the user exports them. Clearing browser site data may remove locally stored projects.
