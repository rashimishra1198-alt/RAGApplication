
from pydantic import BaseModel, Field


class ReleaseAnalysisRequest(BaseModel):
    change_description: str = Field(
        min_length=10,
        max_length=2000,
        description="Description of the proposed release change"
    )

    limit: int = Field(
        default=10,
        ge=1,
        le=30
    )


class ImpactedAreaResponse(BaseModel):
    requirements: int
    api_specs: int
    test_cases: int
    defects: int
    other: int


class ReleaseAnalysisResponse(BaseModel):
    change_description: str
    risk_level: str
    risk_signals: list[str]
    evidence_count: int
    impacted_areas: ImpactedAreaResponse
    evidence: list[dict]


class RAGQuestionRequest(BaseModel):
    question: str = Field(
        min_length=3,
        max_length=2000
    )

    limit: int = Field(
        default=5,
        ge=1,
        le=20
    )


class RAGQuestionResponse(BaseModel):
    answer: str
    sources: list[dict]
