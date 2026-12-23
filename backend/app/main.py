from fastapi import FastAPI

app = FastAPI(
    title="Цифровой помощник 365 API",
    version="0.1.0",
    description="Backend API платформы автоматизации для малого бизнеса.",
)


@app.get("/health", tags=["service"])
def health():
    """Проверка, что API запущен. Не проверяет доступность БД и Redis."""
    return {"status": "ok", "service": "digital-helper-365-api", "version": "0.1.0"}


@app.get("/", include_in_schema=False)
def root():
    return {"message": "Цифровой помощник 365 API", "docs": "/docs"}
