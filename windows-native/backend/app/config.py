from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), extra="ignore")

    # --- storage
    storage_dir: Path = BACKEND_DIR / "storage"
    database_url: str | None = None  # defaults to sqlite in storage_dir

    # --- LLM
    llm_provider: str = "auto"  # auto | gemini | offline
    gemini_api_key: str | None = Field(default=None, repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    paper_context_chars: int = 14000  # max characters of selected paper context sent to the understanding agent
    gemini_request_timeout_ms: int = 180_000
    llm_cache: bool = True  # content-addressed response cache (disable for repeatability experiments)
    llm_explanations: bool = False  # claim explanations are deterministic by default (no LLM call)
    # Testing-only switch for the offline reference provider: first draft contains a known bug.
    offline_fault_injection: bool = False

    # --- upload limits
    max_paper_bytes: int = 25 * 1024 * 1024
    max_paper_pages: int = 60
    # Requested dataset ceiling. The ENFORCED limit is dataset_limit_bytes, which never exceeds what the sandbox accepts.
    max_dataset_bytes: int = 4 * 1024 * 1024
    max_dataset_decompressed_bytes: int = 64 * 1024 * 1024  # .npz zip-bomb guard (container has 512 MiB RAM)

    # --- sandbox
    sandbox_image: str = "reproforge-sandbox:latest"
    sandbox_memory: str = "512m"
    sandbox_cpus: float = 1.0
    sandbox_pids: int = 128
    sandbox_tmpfs_mb: int = 64
    sandbox_exec_timeout: int = 90  # hard cap per container execution
    sandbox_max_upload_bytes: int = 5 * 1024 * 1024  # aggregate input per container (unchanged security limit)
    sandbox_code_reserve_bytes: int = 1 * 1024 * 1024  # room kept for generated source, tests, experiments and configs
    sandbox_max_output_bytes: int = 16 * 1024 * 1024  # aggregate /work/out archive read back from a container
    sandbox_max_output_member_bytes: int = 5 * 1024 * 1024
    sandbox_max_output_members: int = 256
    sandbox_max_log_bytes: int = 64 * 1024

    # --- run default budgets
    default_max_runtime_seconds: int = 600
    default_max_repair_iterations: int = 3
    default_max_experiments: int = 5
    default_max_tokens: int = 50000

    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.storage_dir / 'reproforge.db').as_posix()}"

    @property
    def dataset_limit_bytes(self) -> int:
        """Largest dataset that can still reach the sandbox alongside generated code. Upload and execution use the same value."""
        return max(0, min(self.max_dataset_bytes, self.sandbox_max_upload_bytes - self.sandbox_code_reserve_bytes))

    @property
    def resolved_provider(self) -> str:
        if self.llm_provider == "auto":
            return "gemini" if self.gemini_api_key else "offline"
        return self.llm_provider


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    return s
