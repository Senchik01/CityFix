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


class CommentIn(VoterIn):
    body: str = Field(min_length=1, max_length=500)