from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "INSUFFICIENT_EVIDENCE"]
DocumentType = Literal["requirements", "api_specs", "test_cases", "defects", "release_notes", "other"]


class ChangeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    release_id: str = Field(min_length=1, max_length=100)
    change_description: str = Field(min_length=10, max_length=2000)
    service_name: str | None = Field(default=None, max_length=100)
    change_severity: Literal["low", "medium", "high", "critical"] = "medium"
    limit: int = Field(default=15, ge=1, le=30)


class QuestionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=3, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)


class Evidence(BaseModel):
    citation: str
    point_id: str
    document_id: str
    version: int
    source: str
    record_id: str | None = None
    chunk_index: int
    category: DocumentType
    text: str
    similarity: float
    retrieval_score: float
    metadata: dict = Field(default_factory=dict)


class Factor(BaseModel):
    factor: str
    points: float
    max_points: float
    explanation: str
    citations: list[str] = Field(default_factory=list)


class Impact(BaseModel):
    entity_id: str
    title: str
    category: str
    reason: str
    citations: list[str]


class Recommendation(BaseModel):
    text: str
    citations: list[str]
    kind: Literal["evidence_based", "inferred"] = "inferred"


class AnalysisReport(BaseModel):
    id: str
    release_id: str
    created_at: str
    change_description: str
    change_severity: str
    risk_score: int | None
    risk_level: RiskLevel
    score_breakdown: list[Factor]
    scoring_policy: dict
    evidence: list[Evidence]
    impacted_requirements: list[Impact]
    impacted_apis: list[Impact]
    impacted_test_cases: list[Impact]
    related_defects: list[Impact]
    recommendations: list[Recommendation]
    limitations: list[str]


class Answer(BaseModel):
    answer: str
    sources: list[Evidence]
    retrieved_evidence: list[Evidence] = Field(default_factory=list)
    status: Literal["ANSWERED", "INSUFFICIENT_EVIDENCE"]


class DocumentInfo(BaseModel):
    id: str
    filename: str
    document_type: DocumentType
    version: int
    status: str
    chunks: int
    checksum: str
    created_at: str


class DocumentPage(BaseModel):
    items: list[DocumentInfo]
    total: int
    offset: int
    limit: int


class AnalysisPage(BaseModel):
    items: list[AnalysisReport]
    total: int
    offset: int
    limit: int


class Dashboard(BaseModel):
    total_analyses: int
    high: int
    medium: int
    low: int
    insufficient_evidence: int
    documents_indexed: int
    recent_analyses: list[AnalysisReport]
