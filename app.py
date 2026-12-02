from fastapi import FastAPI

app = FastAPI(title="Live AI Agent Testing Framework")

@app.get("/")
async def root():
    return {
        "service": "live-ai-agent-testing-framework",
        "status": "ok",
        "docs": "/docs",
    }

@app.get("/health")
async def health():
    return {"status": "healthy"}
