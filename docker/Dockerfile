ARG RESOURCE_DEPENDENCY_IMAGE=capacity-planner-dependencies:20261209
FROM python:3.13-slim AS base
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH=/app/application:/app/backend:/app/ml-service:/app/workload-generator
RUN useradd --create-home --uid 10001 demo

FROM base AS dependencies
# CPU wheels avoid downloading the multi-GB CUDA runtime for this small demo.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0
RUN pip install --no-cache-dir numpy==2.5.5 scikit-learn==1.9.1 joblib==1.6.0

FROM base AS runtime
COPY application/application_service /app/application/application_service
COPY backend/backend_service /app/backend/backend_service
COPY workload-generator/workload_generator /app/workload-generator/workload_generator
USER demo

FROM dependencies AS inference
COPY ml-service/ml_service /app/ml-service/ml_service
USER demo

# Optional local path for an already installed, version-matched project image.
# The default inference target above remains a clean, registry-based build.
FROM ${RESOURCE_DEPENDENCY_IMAGE} AS inference-cached
WORKDIR /app
ENV PYTHONPATH=/app/ml-service
COPY ml-service/ml_service /app/ml-service/ml_service
RUN python -c "import torch,numpy,sklearn,joblib; assert torch.__version__.split('+')[0]=='2.15.0'; assert numpy.__version__=='2.5.5'; assert sklearn.__version__=='1.9.1'; assert joblib.__version__=='1.6.0'"
USER demo
