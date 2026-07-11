# PresentAI backend — production image, works on any Docker host
# (Render, Cloud Run, Koyeb, a bare VM, etc).
#
# No torch/ML dependencies: toxicity filtering is a regex blocklist
# (app/services/filter.py), so this image stays small there.
#
# LibreOffice (headless) is installed for PPTX -> PDF -> PNG slide
# rendering (app/services/render.py) — the old approach drove Windows
# PowerPoint via COM, which only worked on the dev machine, not a Linux
# host. This is the biggest thing in the image; no way around it for
# real slide fidelity on Linux.
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-impress \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Most PaaS hosts inject $PORT at runtime; default to 8000 for
# `docker run` without one set (e.g. local testing).
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
