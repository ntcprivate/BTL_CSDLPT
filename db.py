import logging
import time
from threading import Lock
from typing import Dict, Optional, Tuple, Union

from mysql.connector import Error
from mysql.connector.connection import MySQLConnection
from mysql.connector.pooling import MySQLConnectionPool

from config import (
    HUB_CONFIG,
    MAX_RETRIES,
    RETRY_BASE_DELAY,
    SPOKE_CONFIGS,
    get_connection_config,
    get_spoke_id_by_region,
)


logger = logging.getLogger(__name__)

_POOL_LOCK = Lock()
_POOLS: Dict[Tuple[str, Optional[int]], MySQLConnectionPool] = {}


def _pool_key(db_type: str, region: Optional[Union[str, int]] = None) -> Tuple[str, Optional[int]]:
    if db_type == "hub":
        return ("hub", None)
    if db_type == "spoke":
        if region is None:
            return ("spoke", None)
        try:
            spoke_id = get_spoke_id_by_region(region)
            return ("spoke", spoke_id)
        except ValueError:
            return ("spoke", None)
    raise ValueError("db_type must be 'hub' or 'spoke'")


def _create_pool(db_type: str, region: Optional[Union[str, int]] = None) -> MySQLConnectionPool:
    config = get_connection_config(db_type=db_type, region=region)
    key = _pool_key(db_type, region)
    pool_name = f"{key[0]}_{key[1] if key[1] is not None else 'default'}"
    logger.info(
        "Creating connection pool %s -> %s:%s/%s min=%s max=%s",
        pool_name,
        config["host"],
        config["port"],
        config["database"],
        config["pool_min_size"],
        config["pool_max_size"],
    )
    pool = MySQLConnectionPool(
        pool_name=pool_name,
        pool_size=config["pool_max_size"],
        pool_reset_session=True,
        host=config["host"],
        port=config["port"],
        user=config["user"],
        password=config["password"],
        database=config["database"],
        connection_timeout=config["connection_timeout"],
    )
    _warm_pool(pool, config["pool_min_size"])
    return pool


def _warm_pool(pool: MySQLConnectionPool, min_size: int) -> None:
    connections = []
    try:
        for _ in range(min_size):
            connection = pool.get_connection()
            connection.ping(reconnect=True, attempts=1)
            connections.append(connection)
    finally:
        for connection in connections:
            connection.close()


def _get_pool_no_lock(db_type: str, region: Optional[Union[str, int]] = None) -> Optional[MySQLConnectionPool]:
    return _POOLS.get(_pool_key(db_type, region))


def _store_pool(db_type: str, region: Optional[Union[str, int]], pool: MySQLConnectionPool) -> None:
    _POOLS[_pool_key(db_type, region)] = pool


def _discard_pool(db_type: str, region: Optional[Union[str, int]] = None) -> None:
    _POOLS.pop(_pool_key(db_type, region), None)


def get_pool(db_type: str = "hub", region: Optional[Union[str, int]] = None) -> MySQLConnectionPool:
    key = _pool_key(db_type, region)
    pool = _POOLS.get(key)
    if pool is not None:
        return pool

    with _POOL_LOCK:
        pool = _POOLS.get(key)
        if pool is not None:
            return pool

        last_error: Optional[Exception] = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                pool = _create_pool(db_type=db_type, region=region)
                _POOLS[key] = pool
                return pool
            except Error as exc:
                last_error = exc
                logger.warning(
                    "Failed to create pool for %s (attempt %s): %s",
                    key,
                    attempt,
                    exc,
                )
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_BASE_DELAY * attempt)

        if last_error is not None:
            raise last_error

        raise RuntimeError(f"Failed to create pool for {key}")


def _sleep_before_retry(attempt: int) -> None:
    time.sleep(RETRY_BASE_DELAY * (2 ** (attempt - 1)))


def get_connection(db_type: str = "hub", region: Optional[Union[str, int]] = None) -> MySQLConnection:
    last_error: Optional[Exception] = None
    key = _pool_key(db_type, region)
    retries = max(1, MAX_RETRIES)

    for attempt in range(1, retries + 1):
        try:
            pool = get_pool(db_type=db_type, region=region)
            connection = pool.get_connection()
            connection.ping(reconnect=True, attempts=1)
            return connection
        except Error as exc:
            last_error = exc
            logger.warning(
                "Failed to get connection from %s (attempt %s/%s): %s",
                key,
                attempt,
                retries,
                exc,
            )
            _discard_pool(db_type, region)
            if attempt < retries:
                _sleep_before_retry(attempt)

    if last_error is not None:
        raise last_error

    raise RuntimeError(f"Failed to get connection for {key}")


def get_hub_connection() -> MySQLConnection:
    return get_connection(db_type="hub")


def get_spoke_connection(region: Union[str, int]) -> MySQLConnection:
    return get_connection(db_type="spoke", region=region)


def close_connection(connection: Optional[MySQLConnection]) -> None:
    if connection is None:
        return
    try:
        connection.close()
    except Error as exc:
        logger.debug("Error while closing connection: %s", exc)


def ping_connection(connection: MySQLConnection, reconnect: bool = True, attempts: int = 1) -> bool:
    try:
        connection.ping(reconnect=reconnect, attempts=attempts)
        return True
    except Error as exc:
        logger.debug("Ping failed: %s", exc)
        return False


def test_connection(db_type: str = "hub", region: Optional[Union[str, int]] = None) -> bool:
    connection = None
    try:
        connection = get_connection(db_type=db_type, region=region)
        return ping_connection(connection)
    except Error as exc:
        logger.error("Connection test failed for db_type=%s region=%s: %s", db_type, region, exc)
        return False
    finally:
        close_connection(connection)


def clear_pools() -> None:
    with _POOL_LOCK:
        _POOLS.clear()


def get_config_snapshot() -> Dict[str, object]:
    return {
        "hub": HUB_CONFIG,
        "spokes": SPOKE_CONFIGS,
    }
