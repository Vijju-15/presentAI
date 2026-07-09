# PresentAI backend — production image for Railway (or any Docker host).
#
# torch is installed from the CPU-only wheel index before the rest of
# requirements.txt: pip's default resolver would otherwise pull the CUDA
# build (multi-GB, and useless on Railway's CPU-only containers). This
# mirrors backend/environment.yml, the known-working local dev setup.
FROM python:3.11-slim

WORKDIR /app

# Detoxify/torch need a C++ runtime; python-pptx/PyMuPDF need none extra,
# but keep the image minimal otherwise.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# Pre-download the Detoxify BERT checkpoint at build time so the first
# request after a deploy doesn't pay the ~3s model-load cost.
RUN python -c "from detoxify import Detoxify; Detoxify('original')"

COPY . .

# Railway (and most PaaS hosts) inject $PORT at runtime; default to 8000
# for `docker run` without one set (e.g. local testing).
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
