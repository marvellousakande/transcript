# Transcript MVP

Paste a video link (YouTube, Twitter/X, etc.) → get readable text.

## How it works

1. **yt-dlp** downloads the audio
2. **Groq Whisper API** transcribes it (free, fast)
3. **Flask** serves the web UI

## Run locally

```bash
export GROQ_API_KEY="your-key-here"
pip install flask yt-dlp requests
python transcript.py
```

Get a free API key at https://console.groq.com

## Deploy to Render (free)

1. Push this repo to GitHub
2. Go to https://render.com → New → Blueprint
3. Connect your GitHub repo
4. Add your `GROQ_API_KEY` in the environment variables
5. Deploy

Your app will be live at `https://transcript.onrender.com`
