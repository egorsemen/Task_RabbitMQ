from pydantic import PostgresDsn, AmqpDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

class Setting(BaseSettings):
    DATABASE_URL: PostgresDsn
    RABBITMQ_URL: AmqpDsn

    model_config = SettingsConfigDict(env_file = '.env', extra='ignore')

settings = Setting()