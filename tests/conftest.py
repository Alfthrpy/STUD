import os

# Harus sebelum crewai di-import
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("OPENROUTER_API_KEY", "test")
