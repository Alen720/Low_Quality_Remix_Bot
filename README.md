# Low_Quality_Remix_Bot

A Telegram bot for creating lo-fi / low-quality audio remixes powered by `ffmpeg` and Python.

## Telegram Bot

* **Name:** `LQ_bot`
* **Username:** `@LowQualityMusic_bot`

## Features

* Accepts audio files, voice messages, and forwarded tracks.
* Processes audio using `ffmpeg` (including presets such as `speedup + lq`, `slowed + lq`, and custom audio filters).
* Automatically cleans up temporary files after processing to save disk space.

## Tech Stack & Infrastructure

* **Language:** Python (`3.12` in Docker / `3.13` locally)
* **Audio Processing:** `ffmpeg`
* **Containerization:** Docker (`python:3.12-slim`)
* **Hosting:** Render (with a background HTTP health-check server and external uptime pinging to prevent sleep)

## Project Structure

* `main.py` — entry point, Telegram bot handlers, audio processing logic, and HTTP health-check server
* `Dockerfile` — Docker image setup with `ffmpeg` and Python dependencies
* `requirements.txt` — Python package dependencies
* `.dockerignore` — files excluded from the Docker build context (`temp/`, `venv/`, `.env`, etc.)
* `.gitignore` — files excluded from Git tracking
* `LICENSE` — MIT License

## Environment Variables

Create a local `.env` file (do not commit it to Git) or configure the variable in your Render dashboard:

```env
BOT_TOKEN=your_telegram_bot_token_here
```

## Local Setup

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
export BOT_TOKEN="your_telegram_bot_token_here"
python main.py
```

*(Make sure `ffmpeg` is installed on your machine and available in your `PATH`: `ffmpeg -version`.)*
