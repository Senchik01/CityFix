"""Validated request payloads used by the API."""
from pydantic import BaseModel, Field


class StatusUpdate(BaseModel):
    status: str


class LoginIn(BaseModel):
    password: str


class VoterIn(BaseModel):
    voter_id: str = Field(min_length=16, max_length=80)


class ConfirmationIn(VoterIn):
    pass


class SuggestIn(BaseModel):
    title: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=2000)


class SimilarIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    category: str
    title: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=2000)
    voter_id: str | None = Field(default=None, min_length=16, max_length=80)
    radius: int = Field(default=150, ge=10, le=500)


class UrgencyUpdate(BaseModel):
    urgent: bool


class CommentIn(VoterIn):
    body: str = Field(min_length=1, max_length=500)