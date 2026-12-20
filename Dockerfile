FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        fonts-dejavu-core \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY examples ./examples
COPY docs ./docs
COPY SKILL.md ./

RUN pip install --no-cache-dir .

EXPOSE 8765
WORKDIR /work
ENTRYPOINT ["previs-studio"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8765", "--project", "/work/project.yaml"]
