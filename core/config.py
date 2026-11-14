from pydantic_settings import BaseSettings, SettingsConfigDict



class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env')

    version: str = 'dev v0.1'
    openapi_path: str = 'openapi.json'
    base_url: str = 'http://localhost:8000'
    host: str = '127.0.0.1'
    port: int = 8080



settings = Settings()