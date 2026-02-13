"""
Transcript MVP — Paste a video link, get readable text.
Uses yt-dlp to download audio, Groq Whisper API to transcribe.
"""

import os, uuid, subprocess, threading, tempfile, requests as req
from flask import Flask, request, jsonify, Response

app = Flask(__name__)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
TEMP_DIR = tempfile.mkdtemp()
jobs = {}


def transcribe_job(job_id, url):
    audio_path = os.path.join(TEMP_DIR, f"{job_id}.mp3")
    try:
        # --- Download audio ---
        jobs[job_id]["status"] = "downloading"
        result = subprocess.run(
            ["yt-dlp", "--no-playlist", "-x",
             "--audio-format", "mp3",
             "--postprocessor-args", "-ac 1 -ar 16000",
             "-o", audio_path, url],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            jobs[job_id].update(status="error",
                error=result.stderr.strip() or "Download failed. Is the URL correct?")
            return

        # yt-dlp may rename file
        if not os.path.exists(audio_path):
            for f in os.listdir(TEMP_DIR):
                if f.startswith(job_id):
                    audio_path = os.path.join(TEMP_DIR, f)
                    break

        # Check file size (Groq limit = 25MB)
        size_mb = os.path.getsize(audio_path) / (1024 * 1024)
        if size_mb > 25:
            jobs[job_id].update(status="error",
                error=f"Audio file too large ({size_mb:.1f}MB). Groq limit is 25MB. Try a shorter video.")
            return

        # --- Transcribe via Groq ---
        jobs[job_id]["status"] = "transcribing"
        with open(audio_path, "rb") as f:
            resp = req.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                files={"file": (f"{job_id}.mp3", f, "audio/mpeg")},
                data={"model": "whisper-large-v3-turbo", "response_format": "text"},
                timeout=60,
            )

        if resp.status_code != 200:
            error_msg = resp.json().get("error", {}).get("message", resp.text)
            jobs[job_id].update(status="error", error=f"Groq API error: {error_msg}")
            return

        jobs[job_id].update(status="done", transcript=resp.text.strip())

    except subprocess.TimeoutExpired:
        jobs[job_id].update(status="error", error="Download timed out (>2 min).")
    except Exception as e:
        jobs[job_id].update(status="error", error=str(e))
    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)


# ── API ────────────────────────────────────────────────────────

@app.post("/api/transcribe")
def api_transcribe():
    if not GROQ_API_KEY:
        return jsonify({"error": "GROQ_API_KEY not set. Add it to your environment."}), 500
    url = request.get_json(force=True).get("url", "").strip()
    if not url:
        return jsonify({"error": "No URL provided."}), 400
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {"status": "queued", "url": url}
    threading.Thread(target=transcribe_job, args=(job_id, url), daemon=True).start()
    return jsonify({"job_id": job_id})


@app.get("/api/status/<job_id>")
def api_status(job_id):
    return jsonify(jobs.get(job_id) or {"error": "Job not found."})


# ── Frontend ───────────────────────────────────────────────────

@app.get("/")
def index():
    return Response(PAGE, mimetype="text/html")


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Transcript</title>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Instrument+Serif&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0e0e0e;--sf:#161616;--bd:#262626;--tx:#e8e4df;--mt:#807b74;--ac:#e8c469;--ad:rgba(232,196,105,.12);--mn:"DM Mono",monospace;--sr:"Instrument Serif",Georgia,serif;--r:10px}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:var(--mn);background:var(--bg);color:var(--tx);min-height:100dvh;display:flex;flex-direction:column;align-items:center}
.c{width:100%;max-width:640px;padding:0 24px}
header{padding-top:clamp(60px,15vh,140px);text-align:center;margin-bottom:48px}
header h1{font-family:var(--sr);font-size:clamp(40px,8vw,64px);font-weight:400;letter-spacing:-.02em;line-height:1;margin-bottom:12px}
header h1 em{color:var(--ac);font-style:normal}
header p{color:var(--mt);font-size:13px}
.ig{display:flex;gap:10px;margin-bottom:12px}
.ig input{flex:1;background:var(--sf);border:1px solid var(--bd);border-radius:var(--r);padding:14px 16px;font-family:var(--mn);font-size:14px;color:var(--tx);outline:none;transition:border-color .2s}
.ig input::placeholder{color:var(--mt)}
.ig input:focus{border-color:var(--ac)}
.ig button{background:var(--ac);color:var(--bg);border:none;border-radius:var(--r);padding:14px 24px;font-family:var(--mn);font-size:14px;font-weight:500;cursor:pointer;white-space:nowrap;transition:opacity .2s}
.ig button:hover{opacity:.85}
.ig button:disabled{opacity:.4;cursor:not-allowed}
.sp-row{font-size:11px;color:var(--mt);margin-bottom:48px}
.sp-row b{background:var(--ad);color:var(--ac);padding:2px 7px;border-radius:4px;font-weight:400;margin-left:2px}
.bar{display:none;align-items:center;gap:10px;padding:14px 16px;background:var(--sf);border:1px solid var(--bd);border-radius:var(--r);margin-bottom:24px;font-size:13px}
.bar.on{display:flex}
.bar.err{border-color:#5c2b2b;color:#e88469}
.dot{width:16px;height:16px;border:2px solid var(--bd);border-top-color:var(--ac);border-radius:50%;animation:spin .7s linear infinite;flex-shrink:0}
@keyframes spin{to{transform:rotate(360deg)}}
.out{display:none;background:var(--sf);border:1px solid var(--bd);border-radius:var(--r);padding:24px;margin-bottom:24px}
.out.on{display:block}
.out .hd{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px}
.out .hd span{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--mt)}
.cpb{background:0 0;border:1px solid var(--bd);border-radius:6px;color:var(--mt);font-family:var(--mn);font-size:11px;padding:4px 10px;cursor:pointer;transition:all .2s}
.cpb:hover{border-color:var(--ac);color:var(--ac)}
.txt{font-family:var(--sr);font-size:18px;line-height:1.7;white-space:pre-wrap;max-height:50vh;overflow-y:auto}
.txt::-webkit-scrollbar{width:4px}
.txt::-webkit-scrollbar-thumb{background:var(--bd);border-radius:2px}
footer{margin-top:auto;padding:32px 0;text-align:center;font-size:11px;color:var(--mt)}
</style>
</head>
<body>
<div class="c">
  <header><h1>Trans<em>cript</em></h1><p>Paste a video link. Get readable text.</p></header>
  <div class="ig">
    <input id="u" type="url" placeholder="https://x.com/user/status/..." autofocus/>
    <button id="go" onclick="run()">Transcribe</button>
  </div>
  <div class="sp-row">Works with <b>YouTube</b> <b>Twitter / X</b> <b>+ 1000 sites</b></div>
  <div class="bar" id="bar"><div class="dot" id="dot"></div><span id="msg"></span></div>
  <div class="out" id="out">
    <div class="hd"><span>Transcript</span><button class="cpb" onclick="cp()">Copy</button></div>
    <div class="txt" id="txt"></div>
  </div>
</div>
<footer>Transcript MVP</footer>
<script>
const $=id=>document.getElementById(id);
$("u").onkeydown=e=>{if(e.key==="Enter")run()};
async function run(){
  const url=$("u").value.trim();if(!url)return;
  $("go").disabled=true;
  $("out").classList.remove("on");
  $("bar").classList.add("on");$("bar").classList.remove("err");
  $("dot").style.display="block";$("msg").textContent="Starting...";
  try{
    const r=await fetch("/api/transcribe",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})});
    const d=await r.json();if(d.error)throw new Error(d.error);
    poll(d.job_id);
  }catch(e){fail(e.message)}
}
function poll(id){
  const labels={queued:"Waiting...",downloading:"Downloading audio...",transcribing:"Transcribing..."};
  const tick=async()=>{
    try{
      const d=await(await fetch("/api/status/"+id)).json();
      if(d.status==="done"){$("bar").classList.remove("on");$("out").classList.add("on");$("txt").textContent=d.transcript;$("go").disabled=false;return}
      if(d.status==="error"){fail(d.error||"Something went wrong.");return}
      $("msg").textContent=labels[d.status]||d.status;setTimeout(tick,1500);
    }catch{fail("Lost connection to server.")}
  };tick();
}
function fail(m){$("dot").style.display="none";$("bar").classList.add("err");$("msg").textContent=m;$("go").disabled=false}
function cp(){navigator.clipboard.writeText($("txt").textContent).then(()=>{const b=document.querySelector(".cpb");b.textContent="Copied!";setTimeout(()=>b.textContent="Copy",1500)})}
</script>
</body>
</html>"""


if __name__ == "__main__":
    import webbrowser
    port = int(os.environ.get("PORT", 8080))
    print(f"\n🎙️  Transcript MVP — http://localhost:{port}\n")
    if port == 8080:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    app.run(debug=False, host="0.0.0.0", port=port)
