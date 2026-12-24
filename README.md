# Shorts Manager

Automated **LangGraph + Streamlit** chatbot that creates **9:16 stylized 3D animated Shorts** in **Levantine Arabic** (or English) with bold outlined hook banners, synced RTL captions, human-in-the-loop **Google Flow** prompts & clip uploads, and ready-to-post **local export bundles** for YouTube Shorts, Instagram Reels, Facebook Reels, and TikTok.

## Quick Start

1. **Install FFmpeg** (required for video rendering & subtitle burning):
   ```powershell
   winget install Gyan.FFmpeg
   ```
   Restart your terminal so `ffmpeg` is on `PATH`.

2. **Create & activate virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. **Configure `.env`:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Add your `GEMINI_API_KEY` (free tier from Google AI Studio).

4. **Run the Streamlit chatbot:**
   ```powershell
   streamlit run app.py
   ```

## Run with Docker
1. Copy `.env.example` to `.env` and add your `GEMINI_API_KEY`.
2. Start the container (includes FFmpeg + Arabic fonts):
   ```powershell
   docker compose up --build
   ```
3. Open `http://localhost:8501`.

`data/`, `projects/`, `exports/`, and `assets/` are mounted as volumes so your saved Shorts persist across restarts.

## Pull Prebuilt Image (GitHub Container Registry)
Every push to `main` automatically builds and publishes a ready-to-run image via GitHub Actions:
```powershell
docker run -p 8501:8501 -e GEMINI_API_KEY=your_key ghcr.io/<your-username>/<repo-name>:latest
```
Then open `http://localhost:8501`. *(Make sure the package visibility is set to **Public** under your GitHub Packages settings if you want anyone to pull it without logging in.)*

## Workflow (Approve in Chat)
1. **Chat your idea** (e.g., *"اعمل شورت مضحك 30 ثانية عن..."* or *"Make a funny Levantine short about..."*).
2. **Gate 1 — Script & Flow Prompts:** Review/revise the hook banner, Levantine voiceover script, per-short character design, optional Nano Banana character sheet prompt, and shot-by-shot Google Flow prompts.
3. **Gate 2 — Attach Scene Clips:** Generate clips in Google Flow using the prompts, upload them per scene right in chat — or click **Use Preview Placeholders** to render immediately with FFmpeg.
4. **Gate 3 — Preview & Export:** Watch the `1080×1920` MP4 in chat, tweak caption style if needed, and export a bundle to `exports/<date>_<slug>/` containing:
   - `final_short.mp4`
   - `cover_frame.jpg`
   - `captions.ass` & `captions.srt`
   - `flow_prompts.md`
   - `post_pack.md` & `metadata.json` (tailored titles/descriptions/hashtags for YouTube, Instagram, Facebook, TikTok)
