import os

# Prevent FastAPI/OpenTelemetry auto-instrumentation incompatibilities in test environments.
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("OTEL_TRACES_EXPORTER", "none")
os.environ.setdefault("OTEL_METRICS_EXPORTER", "none")
os.environ.setdefault("OTEL_LOGS_EXPORTER", "none")
os.environ.setdefault("FASTAPI_TELEMETRY_ENABLED", "false")
