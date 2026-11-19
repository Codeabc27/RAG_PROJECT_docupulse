from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Schema for the service health and readiness check response."""

    status: str
    app_name: str
    environment: str
    configured_model: str
    database: str = "not_checked"
