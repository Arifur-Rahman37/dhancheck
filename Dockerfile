# DhanCheck: FastAPI backend + React frontend in one container (Hugging Face Spaces, Docker SDK).
# Repo-root Dockerfile: the frontend is built here, so frontend/dist does not need to be committed.

# ---- 1) build the React app ----
FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- 2) python runtime ----
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH
WORKDIR /home/user/app

# CPU-only PyTorch (default wheel is ~2 GB with CUDA)
RUN pip install --user torch torchvision --index-url https://download.pytorch.org/whl/cpu
# runtime packages only (requirements-api.txt also pulls pytest etc.)
RUN pip install --user fastapi sqlalchemy pyjwt uvicorn python-multipart httpx matplotlib scipy numpy pandas \
    pillow scikit-learn opencv-python-headless tabulate

COPY --chown=user backend ./backend
COPY --chown=user ml ./ml
COPY --chown=user configs ./configs
COPY --chown=user models ./models
COPY --chown=user --from=web /web/dist ./frontend/dist
RUN mkdir -p data && chown user data

# Demo mode = simulated payment + demo accounts (password Demo@12345). For real use: DHAN_DEMO=0 DHAN_DEMO_SEED=0.
ENV DHAN_DEMO=1 DHAN_DEMO_SEED=1
EXPOSE 7860
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "7860"]
