# Curated base image for code-first agents.
# Built by GitHub Actions and pulled by lab builds, so agent builds never run "pip install".
FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/avnish80/agent-platform-lab"
LABEL org.opencontainers.image.description="Base image for code-first agents: LangChain/LangGraph, FastAPI, Kubernetes client"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY requirements.txt /opt/requirements.txt
RUN pip install -r /opt/requirements.txt \
 && pip freeze > /opt/requirements.lock \
 && python -c "from langchain.agents import create_agent; from langchain.tools import tool; from langchain_openai import ChatOpenAI; import fastapi, uvicorn, kubernetes"

# Agents run as a fixed non-root user so they pass the 'restricted' pod security level.
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin agent
WORKDIR /app
USER 10001
EXPOSE 8080
