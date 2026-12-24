from pydantic import BaseModel


class Page[T](BaseModel):
    items: list[T]
    total: int
    skip: int
    limit: int


class ErrorDetail(BaseModel):
    """One problem with one field, e.g. {"field": "email", "issue": "value is not a valid email address"}."""

    field: str
    issue: str


class ErrorBody(BaseModel):
    code: str  # stable, machine-readable: clients branch on this, never on `message`
    message: str  # human-readable, may change wording at any time
    details: list[ErrorDetail] = []
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """The shape of every error this API returns, whatever the status code."""

    error: ErrorBody
