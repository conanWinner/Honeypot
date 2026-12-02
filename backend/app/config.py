"""Runtime configuration. Keys come from the environment, never from the repo."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", protected_namespaces=())

    database_url: str = "postgresql+psycopg://gianan:gianan@localhost:5433/gianan"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    # Router key. OPENAI_API_KEY is accepted as an alias when this is empty.
    llm_api_key: str = ""
    # auto and openai-compatible: router first, Gemini fallback. gemini: the reverse. mock: tests.
    llm_provider: str = "auto"
    openai_base_url: str = "https://rm7g66d.abc-tunnel.us/v1"
    openai_model: str = "cx/gpt-6-luna"
    # Per-role router models. Empty falls back to OPENAI_MODEL. All on the codex (cx/)
    # route: in Nov 2026 the ag/ route was rate limited most of the time (403, reset
    # after 1-2 min) while every cx/ model answered JSON in 3-5 s.
    # Only the small luna tier: enough for these short structured calls.
    model_persona: str = "cx/gpt-6-luna"
    model_analyst: str = "cx/gpt-5.6-luna"
    model_planner: str = "cx/gpt-5.6-luna"
    model_guard: str = "cx/gpt-5.6-luna"
    model_extract: str = "cx/gpt-5.6-luna"
    model_sim: str = "cx/gpt-5.6-luna"
    # One failover on the router, then MODEL_LAST_RESORT, then the direct Gemini key if set. Same id as the primary is skipped.
    model_persona_fallback: str = "cx/gpt-5.6-luna"
    model_analyst_fallback: str = "cx/gpt-6-luna"
    model_planner_fallback: str = "cx/gpt-6-luna"
    model_guard_fallback: str = "cx/gpt-6-luna"
    model_extract_fallback: str = "cx/gpt-6-luna"
    model_sim_fallback: str = "cx/gpt-6-luna"
    # Tried after a role's primary and fallback both fail. Pick another upstream than
    # ag/ and cx/ so one rate limit cannot take out all three. Empty = no extra layer.
    model_last_resort: str = "gemini/gemini-3.5-flash-lite"
    timeout_last_resort: float = 8
    # Seconds. A hung router call used to sit for 40s, then retry the same model.
    timeout_persona: float = 12
    timeout_analyst: float = 18
    timeout_planner: float = 18
    timeout_guard: float = 9
    timeout_extract: float = 30
    timeout_sim: float = 7
    # Separate budget for the one failover call. It does not reuse the primary timer.
    timeout_persona_fallback: float = 10
    timeout_analyst_fallback: float = 12
    timeout_planner_fallback: float = 12
    timeout_guard_fallback: float = 7
    timeout_extract_fallback: float = 20
    timeout_sim_fallback: float = 5
    # Whole turn, including analyst, planner, persona, repair, and guard.
    turn_deadline: float = 25
    # Skip the guard model on a short line the rules found clean that touches no
    # money, code, app, link, paper or bot question. Saves 3 to 5 s on such turns.
    guard_skip_plain: bool = True
    # Seconds the analyst may run past the planner before the turn goes on without
    # it, steering on the library match. 0 waits the analyst's full budget.
    analyst_grace: float = 1.0
    # Reliable default. gemini-2.5-flash-lite returns 404 and is rejected in the provider.
    gemini_model: str = "gemini-2.5-flash"
    # Optional. Tried first; 503, timeout, or 404 falls through to gemini_model.
    gemini_model_preferred: str = ""
    gemini_model_fallback: str = "gemini-2.5-flash"
    gemini_embed_model: str = "gemini-embedding-001"
    embed_dim: int = 768
    # Embeddings: auto = 9router when a router key is set, else Gemini. 9router | gemini | none.
    embed_provider: str = "auto"
    # Small, fast, honors dimensions=768. qwen3-embedding-8b is the quality alternative (4 s/query).
    model_embed: str = "openrouter/openai/text-embedding-3-small"
    # Must share the vector space of MODEL_EMBED (same model on another route). Empty = keyword fallback.
    model_embed_fallback: str = ""
    timeout_embed: float = 6
    # Cosine is rescaled to 0..1 before the hybrid score: (cos - floor) / span. -1 = provider default.
    embed_cos_floor: float = -1
    embed_cos_span: float = -1
    # cautious | normal | persistent. Persistent pushes the planner toward the next open checklist item.
    agent_aggressiveness: str = "normal"
    admin_token: str = ""
    telegram_bot_token: str = ""
    telegram_allowed_user_ids: str = ""
    telegram_business_enabled: bool = False
    log_level: str = "INFO"
    # Agent B (docs/ke-hoach-agent-B.md).
    b_temperature: float = 0.6
    # Model for B's main call. Empty = MODEL_PERSONA with its fallback. On 02/12/2026 the faster
    # routes (trollllm/, ag/, openai/, nvidia/) were out of credits, rate limited or gone; see docs/danh-gia-agent-B.md.
    b_model: str = ""
    b_model_fallback: str = "cx/gpt-6-luna"
    # The reply is sent once ready; the parallel analysis (labels, facts, prediction) is awaited at most
    # this long at commit. Usually it finishes during the typing pause.
    b_analysis_wait_s: float = 15
    # False (default): one call returns analysis and reply; better probing (eval 02/12/2026: 62% vs 52% of
    # secrets recorded) but about 9 s. True: reply and analysis in parallel, about 6 s. The runner hides
    # model time inside the human-like typing pause either way.
    b_split_analysis: bool = False
    # Single-call mode: stream the answer and send the reply once `tra_loi` is complete. About 2.5 s faster,
    # but probed less in the eval of 02/12/2026 (about 55% vs 65% of secrets), so off by default.
    b_stream: bool = False
    b_timeout: float = 20
    # Gather consecutive A messages: wait for this much quiet, at most b_gather_max_s from the first one.
    b_quiet_s: float = 4
    b_gather_max_s: float = 12
    # From A's first message in a batch to B's send. Past it, B sends a short holding line.
    b_deadline_s: float = 40
    # 1 = human-like reading and typing pauses, 0 = none (tests, eval).
    b_typing_scale: float = 1.0
    # Collect a new script after A has been quiet this long.
    b_idle_collect_s: float = 600
    # Compare with pending drafts too, so two chats about one new scam make one row. The eval turns this off
    # so one run's draft cannot be the "known" script for the next run.
    b_collect_include_pending: bool = True
    # Model that judges B in the eval. Must differ from B's model.
    model_judge: str = "cx/gpt-5.6-luna"
    # Scammer simulator. Several models refuse to play a scammer; these two do (tested 01/12/2026).
    b_sim_model: str = "gemini/gemini-3.5-flash-lite"
    b_sim_fallback: str = "cx/gpt-6-luna"
    # Limits on POST /api/*. Requests carrying the right X-Admin-Token skip them. 0 = no limit.
    rate_limit_enabled: bool = True
    rate_llm_per_minute: int = 10
    rate_llm_per_day: int = 200
    rate_other_per_minute: int = 60
    # Cap on LLM-backed requests across all users per UTC day.
    llm_daily_requests: int = 3000
    # Read the client IP from X-Real-IP. Only safe when the API is reachable through nginx alone.
    trust_proxy: bool = False
    # Comma-separated origins allowed to call the API from another site. Empty = same origin only.
    cors_origins: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
