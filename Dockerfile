FROM python:3.12-slim

# ffmpeg repackages mkv and ts videos so a browser can play them
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# the NAS has no GPU, so the much smaller CPU build of torch
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# bake the search model into the image so it starts without downloading anything
ENV HF_HOME=/models
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-large-en-v1.5')"
ENV HF_HUB_OFFLINE=1

COPY app app
COPY web web

# 568 is the apps user on TrueNAS
RUN useradd -u 568 -M -s /usr/sbin/nologin apps && mkdir /state && chown 568 /state
USER 568

ENV BJJ_DATA=/data BJJ_VIDEOS=/videos BJJ_STATE=/state BJJ_TRUST_PROXY=1 PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s --start-period=120s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
