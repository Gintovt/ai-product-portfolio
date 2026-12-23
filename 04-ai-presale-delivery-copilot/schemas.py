"""Validated input and model output contracts for the local presale MVP."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class PresaleRequest(StrictModel):
    company: str = Field(min_length=2, max_length=120)
    request: str = Field(min_length=12, max_length=4000)
    packages_per_month: int = Field(ge=1, le=100000)
    manual_minutes: float = Field(ge=0, le=1440)
    assisted_minutes: float = Field(ge=0, le=1440)
    hourly_cost_rub: float = Field(gt=0, le=100000)
    subscription_rub: float = Field(ge=0, le=100000000)
    implementation_rub: float = Field(ge=0, le=100000000)
    mode: Literal["demo", "live"] = "demo"

class Requirement(StrictModel):
    title: str
    acceptance: str
    source_ids: list[str]

class Risk(StrictModel):
    title: str
    mitigation: str
    source_ids: list[str]

class DraftContent(StrictModel):
    summary: str
    requirements: list[Requirement]
    risks: list[Risk]
    discovery_questions: list[str]
    proposal_text: str

class Approval(StrictModel):
    proposal_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    approved: bool
    reviewer: str = Field(min_length=2, max_length=120)

