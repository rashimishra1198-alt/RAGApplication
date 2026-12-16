import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.persistence import AuditEvent, Database


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="Isolated PostgreSQL service not configured")
def test_postgresql_json_roundtrip_after_migration():
    database = Database(os.environ["TEST_POSTGRES_URL"])
    identifier = str(uuid4())
    try:
        with database.sessions() as session:
            session.add(AuditEvent(id=identifier, action="test.roundtrip", entity_id="synthetic",
                                   details={"score": 75, "citations": ["S1"]}))
            session.commit()
        with database.sessions() as session:
            event = session.scalar(select(AuditEvent).where(AuditEvent.id == identifier))
            assert event.details == {"score": 75, "citations": ["S1"]}
            session.delete(event)
            session.commit()
    finally:
        database.engine.dispose()
