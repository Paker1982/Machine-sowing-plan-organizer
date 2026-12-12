# Build from the repository root, e.g. docker build -f 05_开发工程/packaging/container/Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUTF8=1 \
    PYTHONSAFEPATH=1 \
    PYTHONPATH=/opt/machine-sow/src

COPY 05_开发工程/packaging/container/requirements.txt /opt/machine-sow/requirements.txt
RUN python -m pip install --disable-pip-version-check --no-cache-dir --no-compile \
        --only-binary=:all: --no-deps -r /opt/machine-sow/requirements.txt \
    && python -m pip check

# Preserve the source layout used to read the version. Exclude desktop and GIS code.
COPY 05_开发工程/pyproject.toml /opt/machine-sow/
COPY 05_开发工程/src/machine_sow/__init__.py \
     05_开发工程/src/machine_sow/__main__.py \
     05_开发工程/src/machine_sow/cli.py \
     05_开发工程/src/machine_sow/core.py \
     05_开发工程/src/machine_sow/excel_io.py \
     05_开发工程/src/machine_sow/layout.py \
     05_开发工程/src/machine_sow/materials.py \
     05_开发工程/src/machine_sow/models.py \
     05_开发工程/src/machine_sow/plan.py \
     /opt/machine-sow/src/machine_sow/
COPY 05_开发工程/src/machine_sow/planning/__init__.py \
     05_开发工程/src/machine_sow/planning/_assets.py \
     05_开发工程/src/machine_sow/planning/material_matching.py \
     05_开发工程/src/machine_sow/planning/materials.py \
     05_开发工程/src/machine_sow/planning/models.py \
     05_开发工程/src/machine_sow/planning/output.py \
     05_开发工程/src/machine_sow/planning/store.py \
     /opt/machine-sow/src/machine_sow/planning/

RUN printf '%s\n' '#!/usr/local/bin/python' 'from machine_sow.cli import main' 'main()' \
        > /usr/local/bin/machine-sow \
    && chmod 755 /usr/local/bin/machine-sow \
    && mkdir /data && chown 10001:10001 /data
WORKDIR /data
USER 10001:10001
ENTRYPOINT ["machine-sow"]
CMD ["--help"]
