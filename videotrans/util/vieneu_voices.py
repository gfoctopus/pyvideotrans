from functools import lru_cache
from time import monotonic

import requests

from videotrans.configure.constants import VIENEU_API


@lru_cache(maxsize=1)
def _fetch_catalogue(cache_window: int) -> dict[str, str]:
    try:
        response = requests.get(
            f"{VIENEU_API}/voices", params={"engine": "v4"}, timeout=(3, 5)
        )
        response.raise_for_status()
        entries = response.json()["voices"]
        voices = {entry["id"]: entry["name"] for entry in entries}
        if not voices:
            raise ValueError("Empty voice catalogue")
        return voices
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("Could not load the VieNeu Cloud voice catalogue.") from exc


def get_vieneu_voices(*, refresh: bool = False) -> dict[str, str]:
    if refresh:
        _fetch_catalogue.cache_clear()
    return _fetch_catalogue(int(monotonic() // 300))
