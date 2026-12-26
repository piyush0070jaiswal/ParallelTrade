FROM python:3.13-slim-trixie AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PT_DATA=/data PT_WORK=/tmp
WORKDIR /app

FROM base AS build
RUN apt-get update && apt-get install -y --no-install-recommends g++ cmake make
COPY CMakeLists.txt ./
COPY tools/speed.cpp ./tools/
COPY src ./src
RUN cmake -S . -B build -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release && cmake --build build --target paralleltrade research --parallel 3

FROM base AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 postgresql-client-17 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN --mount=type=secret,id=build_ca if [ -s /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi && pip install --require-hashes --no-cache-dir -r requirements.txt
COPY --from=build /app/build/paralleltrade /app/build/research ./build/
COPY market ./market
COPY fixtures ./fixtures
COPY viewer ./viewer
COPY docs ./docs
COPY dashboard.py production.py ./
RUN chmod -R a+rX /app
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn","--no-control-socket","--workers=1","--threads=8","--bind=0.0.0.0:8000","--timeout=150","--graceful-timeout=130","--limit-request-line=2048","--limit-request-fields=48","--limit-request-field_size=8192","production:create_app()"]
