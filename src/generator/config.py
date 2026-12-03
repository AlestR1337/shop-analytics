"""Конфигурация генератора.

Настройки читаются из переменных окружения (префиксы ``GENERATOR_*`` для самого
генератора и ``CLICKHOUSE_*`` для подключения к БД) и из файла ``.env``.

Конфигурация — единственная точка правды обо всех «ручках» системы. Разделение
на два объекта (генератор / БД) держит независимые группы настроек отдельно.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ClickHouseSettings(BaseSettings):
    """Подключение к ClickHouse (префикс ``CLICKHOUSE_*``)."""

    model_config = SettingsConfigDict(
        env_prefix="CLICKHOUSE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )
    host: str = Field(default="localhost")
    port: int = Field(default=8123, ge=1, le=65535)
    database: str = Field(default="shop")
    user: str = Field(default="default")
    password: str = Field(default="")


class GeneratorSettings(BaseSettings):
    """Настройки генератора (префикс ``GENERATOR_*``)."""

    model_config = SettingsConfigDict(
        env_prefix="GENERATOR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Генерация: бэкфилл + realtime -----------------------------------------
    batch_size: int = Field(
        default=1000, ge=1, description="Записей в одном батче вставки (бэкфилл)"
    )
    backfill_start: str = Field(
        default="2023-01-01T00:00:00",
        description="Начало бэкфилла (ISO-строка, UTC)",
    )
    backfill_step_seconds: float = Field(
        default=120.0, ge=0.1, description="Базовый шаг таймстемпа между заказами при бэкфилле"
    )
    realtime_step_seconds: float = Field(
        default=120.0, ge=0.1, description="Базовый шаг таймстемпа между заказами в realtime-фазе"
    )
    realtime_batch_size: int = Field(
        default=10, ge=1, description="Максимальное количество заказов в realtime-батче"
    )
    realtime_flush_seconds: float = Field(
        default=90.0, ge=0.1, description="Максимальное время накопления realtime-батча"
    )
    seed: int = Field(default=42, description="Seed для воспроизводимости генерации")
    annual_growth_rate: float = Field(
        default=0.12, ge=0.0, le=1.0, description="Годовой темп роста спроса"
    )
    anomaly_probability: float = Field(
        default=0.02, ge=0.0, le=1.0, description="Вероятность аномалии на запись"
    )
    anomaly_strength: float = Field(
        default=1.5, ge=0.0, description="Множитель силы аномалии"
    )

    # --- Справочники интернет-магазина ----------------------------------------
    cities: str = Field(
        default="Vladivostok,Moscow,Kazan,Sochi,Irkutsk,"
        "Saint Petersburg,Novosibirsk,Yekaterinburg,"
        "Krasnodar,Rostov-on-Don,Nizhny Novgorod,"
        "Samara,Ufa,Perm,Chelyabinsk,Omsk,"
        "Krasnoyarsk,Tyumen,Khabarovsk,Voronezh",
        description="Города покупателей через запятую",
    )
    user_count: int = Field(
        default=5712, ge=1, description="Количество пользователей интернет-магазина"
    )

    # --- Логирование ---------------------------------------------------------
    log_level: str = Field(default="INFO", description="Уровень логирования")

    # --- Retry: устойчивость к отказам БД --------------------------------------
    retry_max_attempts: int = Field(default=5, ge=1)
    retry_base_delay_seconds: float = Field(default=0.5, ge=0.0)
    retry_max_delay_seconds: float = Field(default=30.0, ge=0.0)
    retry_backoff_factor: float = Field(default=2.0, ge=1.0)

    @property
    def city_list(self) -> list[str]:
        """Города как список (env хранит их строкой через запятую)."""
        return [c.strip() for c in self.cities.split(",") if c.strip()]

    @property
    def backfill_start_dt(self) -> datetime:
        """Начало бэкфилла как datetime (env хранит ISO-строку)."""
        parsed = datetime.fromisoformat(self.backfill_start)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed


@dataclass(frozen=True, slots=True)
class Settings:
    """Единая точка доступа к конфигурации всего генератора."""

    generator: GeneratorSettings
    clickhouse: ClickHouseSettings


@lru_cache
def get_settings() -> Settings:
    """Возвращает синглтон настроек (кэшируется в рамках процесса)."""
    return Settings(generator=GeneratorSettings(), clickhouse=ClickHouseSettings())