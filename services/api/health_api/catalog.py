import json
from functools import lru_cache
from importlib import resources


@lru_cache
def load_catalog() -> dict:
    with resources.files("health_api").joinpath("data/catalog.json").open(encoding="utf-8") as f:
        return json.load(f)


@lru_cache
def types_by_id() -> dict[str, dict]:
    return {t["id"]: t for t in load_catalog()["types"]}
