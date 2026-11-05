"""Export/check the complete deterministic schema without environment, DB or network access."""

import argparse
import json
from pathlib import Path

from mediguard_api.factory import create_app
from mediguard_api.settings import Settings
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "packages" / "contracts" / "openapi.json"


class SchemaSettings(Settings):
    model_config = SettingsConfigDict(env_file=None)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def schema_bytes() -> bytes:
    settings = SchemaSettings(app_env="test")
    app = create_app(settings)
    return (json.dumps(app.openapi(), sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = schema_bytes()
    if args.check:
        if not TARGET.is_file() or TARGET.read_bytes() != expected:
            print("error: openapi_contract_drift; run pnpm api:generate")
            return 1
        print("openapi_contract: current")
    else:
        TARGET.write_bytes(expected)
        print("openapi_contract: generated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
