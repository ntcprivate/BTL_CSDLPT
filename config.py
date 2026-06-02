import logging
import os
from typing import Any, Dict, Iterable, List, Optional, Union


logger = logging.getLogger(__name__)


def _load_local_dotenv(path: str = ".env") -> None:
    if not os.path.exists(path):
        return

    with open(path, "r", encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


_load_local_dotenv()


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        logger.warning("%s is not set; using default %s", name, default)
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("%s=%r is invalid; using default %s", name, raw, default)
        return default


def _env_value(names: Iterable[str], default: Any) -> Any:
    for name in names:
        raw = os.getenv(name)
        if raw is not None and raw != "":
            return raw

    names_list = list(names)
    if names_list:
        logger.warning("%s is not set; using default %r", names_list[0], default)
    return default


def _build_db_config(
    prefix: str,
    default_host: str,
    default_db: str,
    default_user: str = "root",
    default_password: str = "password",
    default_pool_min_size: int = 1,
    default_pool_max_size: int = 5,
    host_aliases: Optional[List[str]] = None,
    user_aliases: Optional[List[str]] = None,
    password_aliases: Optional[List[str]] = None,
    db_aliases: Optional[List[str]] = None,
) -> Dict[str, Any]:
    host_names = [f"{prefix}_HOST"]
    user_names = [f"{prefix}_USER"]
    password_names = [f"{prefix}_PASSWORD"]
    db_names = [f"{prefix}_DB_NAME"]

    if host_aliases:
        host_names.extend(host_aliases)
    if user_aliases:
        user_names.extend(user_aliases)
    if password_aliases:
        password_names.extend(password_aliases)
    if db_aliases:
        db_names.extend(db_aliases)

    pool_min_size = _env_int(f"{prefix}_POOL_MIN_SIZE", default_pool_min_size)
    pool_max_size = _env_int(f"{prefix}_POOL_MAX_SIZE", default_pool_max_size)
    legacy_pool_size = os.getenv(f"{prefix}_POOL_SIZE")

    if legacy_pool_size is not None and os.getenv(f"{prefix}_POOL_MAX_SIZE") is None:
        pool_max_size = _env_int(f"{prefix}_POOL_SIZE", default_pool_max_size)

    if pool_min_size > pool_max_size:
        logger.warning(
            "%s_POOL_MIN_SIZE=%s is greater than max=%s; using max as min",
            prefix,
            pool_min_size,
            pool_max_size,
        )
        pool_min_size = pool_max_size

    return {
        "host": _env_value(host_names, default_host),
        "port": _env_int(f"{prefix}_PORT", 3306),
        "user": _env_value(user_names + ["DB_USER"], default_user),
        "password": _env_value(password_names + ["DB_PASSWORD"], default_password),
        "database": _env_value(db_names + ["DB_NAME"], default_db),
        "pool_min_size": pool_min_size,
        "pool_max_size": pool_max_size,
        "pool_size": pool_max_size,
        "connection_timeout": _env_int(f"{prefix}_CONNECTION_TIMEOUT", 30),
    }


# Generic fallback values for backward compatibility.
DB_HOST = _env_value(["DB_HOST", "HUB_HOST"], "hub-mysql")
DB_PORT = _env_int("DB_PORT", 3306)
DB_USER = _env_value(["DB_USER", "HUB_USER"], "root")
DB_PASSWORD = _env_value(["DB_PASSWORD", "HUB_PASSWORD"], "password")
DB_NAME = _env_value(["DB_NAME", "HUB_DB_NAME"], "hub_db")


# Hub database.
HUB_CONFIG = _build_db_config(
    prefix="HUB",
    default_host="hub-mysql",
    default_db="hub_db",
    default_pool_min_size=2,
    default_pool_max_size=10,
    host_aliases=["DB_HOST"],
    user_aliases=["DB_USER"],
    password_aliases=["DB_PASSWORD"],
    db_aliases=["DB_NAME"],
)


# Spoke databases: canonical keys are spoke IDs from the init scripts.
SPOKE_CONFIGS: Dict[int, Dict[str, Any]] = {
    1: _build_db_config(
        prefix="SPOKE_1",
        default_host="spoke1-mysql",
        default_db="shard_db",
        host_aliases=["SPOKE_HN_HOST"],
        user_aliases=["SPOKE_HN_USER"],
        password_aliases=["SPOKE_HN_PASSWORD"],
        db_aliases=["SPOKE_HN_DB_NAME"],
    ),
    2: _build_db_config(
        prefix="SPOKE_2",
        default_host="spoke2-mysql",
        default_db="shard_db",
        host_aliases=["SPOKE_DN_HOST"],
        user_aliases=["SPOKE_DN_USER"],
        password_aliases=["SPOKE_DN_PASSWORD"],
        db_aliases=["SPOKE_DN_DB_NAME"],
    ),
    3: _build_db_config(
        prefix="SPOKE_3",
        default_host="spoke3-mysql",
        default_db="shard_db",
        host_aliases=["SPOKE_HCM_HOST"],
        user_aliases=["SPOKE_HCM_USER"],
        password_aliases=["SPOKE_HCM_PASSWORD"],
        db_aliases=["SPOKE_HCM_DB_NAME"],
    ),
}


# Aliases for business regions and legacy names.
REGION_TO_SPOKE = {
    "HN": 1,
    "DN": 2,
    "HCM": 3,
}

SPOKE_NAME_TO_ID = {
    "spoke1": 1,
    "spoke2": 2,
    "spoke3": 3,
}


def _resolve_spoke_id(region: Optional[Union[str, int]]) -> int:
    if region is None:
        raise ValueError("region is required when db_type='spoke'")

    if isinstance(region, int):
        if region in SPOKE_CONFIGS:
            return region
        raise ValueError(f"Unknown spoke id: {region}")

    region_key = str(region).strip()
    if region_key in REGION_TO_SPOKE:
        return REGION_TO_SPOKE[region_key]

    normalized = region_key.lower()
    if normalized in SPOKE_NAME_TO_ID:
        return SPOKE_NAME_TO_ID[normalized]

    if region_key in {"1", "2", "3"}:
        return int(region_key)

    raise ValueError(f"Unknown spoke identifier: {region}")


QUERY_TIMEOUT = _env_int("QUERY_TIMEOUT", 30)
MAX_RETRIES = _env_int("MAX_RETRIES", 3)
RETRY_BASE_DELAY = float(os.getenv("RETRY_BASE_DELAY", "0.5"))


def get_connection_config(db_type: str = "hub", region: Optional[Union[str, int]] = None) -> Dict[str, Any]:
    if db_type == "hub":
        return HUB_CONFIG
    if db_type == "spoke":
        spoke_id = _resolve_spoke_id(region)
        return SPOKE_CONFIGS[spoke_id]
    raise ValueError("db_type must be 'hub' or 'spoke'")


def get_all_spoke_configs() -> List[Dict[str, Any]]:
    return [SPOKE_CONFIGS[1], SPOKE_CONFIGS[2], SPOKE_CONFIGS[3]]


def get_spoke_id_by_region(region: str) -> int:
    return _resolve_spoke_id(region)


def get_region_by_spoke_id(spoke_id: int) -> str:
    reverse_map = {1: "HN", 2: "DN", 3: "HCM"}
    if spoke_id not in reverse_map:
        raise ValueError(f"Unknown spoke id: {spoke_id}")
    return reverse_map[spoke_id]
