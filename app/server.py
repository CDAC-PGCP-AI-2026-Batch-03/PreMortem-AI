"""Configuration-driven Uvicorn server launcher."""

import uvicorn

from app.core.config import get_settings


def main() -> None:
    """Start the API server using application settings."""

    settings = get_settings()

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        reload=settings.environment == "development",
    )


if __name__ == "__main__":
    main()
