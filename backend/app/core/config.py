from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "SignSure"
    base_dir: Path = BASE_DIR
    repo_root: Path = BASE_DIR.parent
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'signsure.db'}"
    upload_dir: Path = BASE_DIR / "data" / "uploads"
    clip_dir: Path = BASE_DIR / "data" / "clips"
    transition_dir: Path = BASE_DIR / "data" / "transitions"
    video_plan_dir: Path = BASE_DIR / "data" / "video-plans"
    analysis_dir: Path = BASE_DIR / "data" / "analyses"
    analysis_pose_model: Path = BASE_DIR.parent / "study" / "models" / "pose_landmarker_full.task"
    analysis_hand_model: Path = BASE_DIR.parent / "study" / "models" / "hand_landmarker.task"
    speech_model_dir: Path = BASE_DIR / "data" / "speech-model"
    speech_threads: int = 2
    # Transcript equivalence (SRT vs audio): offline ASR and pretrained sentence models.
    transcript_dir: Path = BASE_DIR / "data" / "transcript-equivalence"
    transcript_asr_model: str = "small.en"
    transcript_embed_model: str = "sentence-transformers/all-mpnet-base-v2"
    transcript_nli_model: str = "cross-encoder/nli-deberta-v3-base"
    transcript_threads: int = 4
    groq_api_key: SecretStr = Field(default=SecretStr(""), validation_alias=AliasChoices(
        "GROQ_API_KEY", "SIGNSURE_GROQ_API_KEY"))
    # Optional extra keys. Requests rotate across all keys and move to another key when one
    # hits its per-minute limit. Keys in the same Groq organization share one limit.
    groq_api_key_2: SecretStr = Field(default=SecretStr(""), validation_alias=AliasChoices(
        "GROQ_API_KEY_2", "SIGNSURE_GROQ_API_KEY_2"))
    groq_api_key_3: SecretStr = Field(default=SecretStr(""), validation_alias=AliasChoices(
        "GROQ_API_KEY_3", "SIGNSURE_GROQ_API_KEY_3"))
    groq_model: str = "openai/gpt-oss-120b"
    translation_max_tokens: int = Field(default=4096, ge=256, le=32768)
    # gpt-oss writes hidden reasoning before the JSON; "low" cut most of the output tokens.
    translation_reasoning_effort: Literal["low", "medium", "high"] = "low"
    translation_cache_ttl_seconds: int = Field(default=86400, ge=0)
    translation_timeout: int = 180
    translation_cache_dir: Path = BASE_DIR / "data" / "translation-cache"
    # Keypoint caches shared by all Analysis-page jobs: file names carry the video's content hash,
    # so a re-upload of the same video skips the hour of RTMW and SynthPose extraction.
    pose_cache_dir: Path = BASE_DIR / "data" / "pose-cache"
    # Vite dev server; tighten for deployment.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    model_config = SettingsConfigDict(env_prefix="SIGNSURE_", extra="ignore",
                                     env_file=(BASE_DIR.parent / ".env", BASE_DIR / ".env"),
                                     env_file_encoding="utf-8")


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.clip_dir.mkdir(parents=True, exist_ok=True)
settings.transition_dir.mkdir(parents=True, exist_ok=True)
settings.video_plan_dir.mkdir(parents=True, exist_ok=True)
