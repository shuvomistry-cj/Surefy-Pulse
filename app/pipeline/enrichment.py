import re
from collections import defaultdict

import psycopg

from scripts.seed_pincodes import normalize_database_url


_PINCODE_CACHE: dict[str, dict[str, list[dict]]] = {}


def load_pincode_index(database_url: str) -> dict[str, list[dict]]:
    cache_key = normalize_database_url(database_url)
    if cache_key in _PINCODE_CACHE:
        return _PINCODE_CACHE[cache_key]
    index: dict[str, list[dict]] = defaultdict(list)
    with psycopg.connect(cache_key) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT pincode, locality, taluk, district, state FROM pincode_lookup ORDER BY id")
        for pincode, locality, taluk, district, state in cursor:
            index[pincode].append(
                {"locality": locality, "taluka": taluk, "district": district, "state": state}
            )
    result = dict(index)
    _PINCODE_CACHE[cache_key] = result
    return result


def enrich_address(address: str | None, postal_code: str | None, index: dict[str, list[dict]]) -> dict:
    candidates = index.get(postal_code or "", [])
    if not candidates:
        return {"locality": None, "taluka": None, "district": None, "city": None, "state": None}
    first = candidates[0]
    chosen = first
    haystack = (address or "").casefold()
    for candidate in candidates:
        locality = (candidate.get("locality") or "").strip()
        if not locality:
            continue
        pattern = rf"(?<!\w){re.escape(locality.casefold())}(?!\w)"
        if re.search(pattern, haystack):
            chosen = candidate
            break
    district = first.get("district")
    return {
        "locality": chosen.get("locality"),
        "taluka": first.get("taluka"),
        "district": district,
        "city": district,
        "state": first.get("state"),
    }
