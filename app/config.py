from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Neo4j (Aura names the user NEO4J_USERNAME in its credentials file)
    # No default address: a missing setting must never point the daily reset at some other database.
    neo4j_uri: str = ""
    neo4j_user: str = Field(default="neo4j", validation_alias=AliasChoices("NEO4J_USER", "NEO4J_USERNAME"))
    neo4j_password: str = ""
    neo4j_database: str | None = None

    # Gemini: voice for the demo call, text for reading the transcript
    gemini_api_key: str = ""
    gemini_voice_model: str = "gemini-4-live"
    gemini_text_model: str = "gemini-3.5-flash-lite"
    demo_voice: str = "Kore"

    # Demo call limits
    demo_call_seconds: int = 240
    demo_calls_per_visitor: int = 5  # per day
    demo_calls_per_day: int = 100  # across all visitors

    # Vercel sends this with the daily reset. It also signs demo-call tickets.
    cron_secret: str = ""

    # Set by Vercel
    vercel: str = ""
    vercel_env: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore",
                                      populate_by_name=True)

    @property
    def on_vercel(self) -> bool:
        return bool(self.vercel)


settings = Settings()
