import os

# Prevent FastAPI/OpenTelemetry auto-instrumentation incompatibilities in test environments.
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
