# PresentAI backend — production image, works on any Docker host
# (Render, Cloud Run, Koyeb, a bare VM, etc).
#
# No torch/ML dependencies: toxicity filtering is a regex blocklist
# (app/services/filter.py), so this image is pure-Python and small.
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Most PaaS hosts inject $PORT at runtime; default to 8000 for
# `docker run` without one set (e.g. local testing).
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
