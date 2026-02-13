#!/usr/bin/env bash
# Render build script — installs ffmpeg + Python deps
set -e

apt-get update && apt-get install -y ffmpeg
pip install -r requirements.txt
