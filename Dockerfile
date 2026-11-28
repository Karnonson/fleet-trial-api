# The sales tax service. The pipeline builds it with --build-arg COMMIT=<the commit>; it listens on 8080.
# The key for the count (STATS_KEY) is given by Cloud Run from Secret Manager when the copy starts: never here.
FROM python:3.12-slim
ARG COMMIT=unknown
ENV COMMIT=$COMMIT PORT=8080 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY salestax.py server.py ./
USER nobody
EXPOSE 8080
CMD ["python3", "server.py"]
