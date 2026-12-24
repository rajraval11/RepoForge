# Prebuilt, network-free execution image for UNTRUSTED generated code.
# Approved dependencies are fixed at build time; nothing is installed at run time.
#   docker build -t reproforge-sandbox:latest backend/sandbox
#   (optional) --build-arg INSTALL_TORCH=1   -> adds CPU PyTorch for differential tests
FROM python:3.11-slim

ARG INSTALL_TORCH=0
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin sandbox

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt \
    && if [ "$INSTALL_TORCH" = "1" ]; then \
         pip install torch --index-url https://download.pytorch.org/whl/cpu; \
       fi

COPY runner.py /opt/runner/runner.py
RUN mkdir -p /work/out && chown -R 10001:10001 /work \
    && chmod -R a-w /opt/runner

USER 10001
WORKDIR /work
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 HOME=/tmp PYTHONPATH=/work
ENTRYPOINT ["python", "/opt/runner/runner.py"]
