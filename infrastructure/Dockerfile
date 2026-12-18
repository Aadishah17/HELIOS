# Python 3.12 Lambda runtime, linux/amd64 only. Refresh deliberately with
# docker buildx imagetools inspect public.ecr.aws/lambda/python:3.12
FROM public.ecr.aws/lambda/python:3.12@sha256:4fea44bfb73033f4defd874df2e5dace97c4e45a9ccb100577cd824b8c00a30c

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    PROJ_NETWORK=OFF
COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN python -m pip install --disable-pip-version-check --no-cache-dir --no-compile \
        --require-hashes --only-binary=:all: -r requirements.txt --target "${LAMBDA_TASK_ROOT}" \
    && python -c "import cv2, shapely, numpy, pyproj, networkx, astral, fastapi, mangum, boto3"

# Pin the signed Amazon Linux security updates separately from the Lambda base.
RUN dnf --releasever=2023.12.20261217 --setopt=install_weak_deps=0 -y upgrade \
    && dnf clean all \
    && python -c "import cv2, shapely, numpy, pyproj, networkx, astral, fastapi, mangum, boto3"

COPY helios/ ${LAMBDA_TASK_ROOT}/helios/
COPY data/ ${LAMBDA_TASK_ROOT}/data/
CMD ["helios.main.handler"]
