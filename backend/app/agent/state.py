"""Per-conversation memory. Persisted as JSON on the conversation row."""

from pydantic import BaseModel, Field


class MatchSnap(BaseModel):
    script_id: str
    family_id: str = ""
    title: str = ""
    confidence: float = 0
    step_index: int = 0
    step_intent: str = ""
    branch_kind: str = "none"


class AgentState(BaseModel):
    persona_slug: str
    channel: str = "web"
    external_source: str = ""
    turn_index: int = 0
    memory: list[str] = Field(default_factory=list)
    goals_used: list[str] = Field(default_factory=list)
    extracted_facts: list[str] = Field(default_factory=list)
    match_history: list[MatchSnap] = Field(default_factory=list)
    branch_events: list[dict] = Field(default_factory=list)
    fake_otp: str
    otp_reads: int = 0
    otp_prompts: int = 0
    wrap_recommended: bool = False
    wrap_reason: str = ""
    suspicion: float = 0
    suspicion_streak: int = 0
    stale_turns: int = 0
    stable_family: str = ""
    pending_family: str = ""
    pending_family_hits: int = 0
    stable_branch: str = "none"
    stable_variant: str = ""
    pending_branch: str = ""
    pending_branch_hits: int = 0
    stage: str = "mo_dau"
    checklist: list[dict] = Field(default_factory=list)
    indicators: dict = Field(default_factory=dict)
    aggressiveness: str = "normal"
    provider: str = ""
    demo_lines: list[str] = Field(default_factory=list)
    demo_id: str = ""
    known_numbers: list[str] = Field(default_factory=list)
    address_term: str = ""
    timeline: list[dict] = Field(default_factory=list)
    risk_factors: list[dict] = Field(default_factory=list)
    playbook_category: str = ""
    asked_keys: list[str] = Field(default_factory=list)
    # Raw library hit per turn, before any stickiness. Used to tell a new scam from a known one.
    retrieval_log: list[dict] = Field(default_factory=list)
    unmatched: bool = False
    # One row per payment destination the scammer gave (bank account, e-wallet,
    # crypto wallet). A destination counts as confirmed once the scammer repeats it
    # in a later turn or affirms it after the persona read it back.
    account_checks: list[dict] = Field(default_factory=list)
    alt_asked: bool = False
