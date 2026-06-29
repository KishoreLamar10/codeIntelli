from neo4j import AsyncGraphDatabase

from app.config import get_settings

_driver = None


def get_neo4j_driver():
    global _driver
    if _driver is None:
        settings = get_settings()
        _driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )
    return _driver
