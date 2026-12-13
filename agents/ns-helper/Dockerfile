# The base image already holds every Python package, so this build only adds the agent code.
ARG BASE_IMAGE=ghcr.io/avnish80/agent-base:0.1
FROM ${BASE_IMAGE}

# The Tekton task passes the commit id; /healthz reports it.
ARG GIT_SHA=dev
ENV GIT_SHA=${GIT_SHA}

COPY app.py /app/app.py
CMD ["uvicorn", "app:api", "--host", "0.0.0.0", "--port", "8080"]
