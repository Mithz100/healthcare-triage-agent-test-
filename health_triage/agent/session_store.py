from __future__ import annotations

from abc import ABC, abstractmethod
from functools import lru_cache
from typing import TYPE_CHECKING

from health_triage.config import get_settings

if TYPE_CHECKING:
    from health_triage.agent.state import ConversationState


class SessionStore(ABC):
    @abstractmethod
    def get_or_create(self, session_id: str) -> ConversationState: ...

    @abstractmethod
    def save(self, state: ConversationState) -> None: ...


class MemorySessionStore(SessionStore):
    def __init__(self) -> None:
        self._data: dict[str, ConversationState] = {}

    def get_or_create(self, session_id: str) -> ConversationState:
        from health_triage.agent.state import ConversationState

        if session_id not in self._data:
            self._data[session_id] = ConversationState(session_id=session_id)
        return self._data[session_id]

    def save(self, state: ConversationState) -> None:
        self._data[state.session_id] = state


class DynamoSessionStore(SessionStore):
    def __init__(self, table_name: str, region: str | None = None) -> None:
        import os

        import boto3

        r = region or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-east-1"
        self._table = boto3.resource("dynamodb", region_name=r).Table(table_name)

    def get_or_create(self, session_id: str) -> ConversationState:
        from health_triage.agent.state import ConversationState

        r = self._table.get_item(Key={"session_id": session_id})
        item = r.get("Item")
        if item and "payload" in item:
            return ConversationState.model_validate_json(item["payload"])
        return ConversationState(session_id=session_id)

    def save(self, state: ConversationState) -> None:
        self._table.put_item(
            Item={
                "session_id": state.session_id,
                "payload": state.model_dump_json(),
            }
        )


@lru_cache
def get_session_store() -> SessionStore:
    s = get_settings()
    if s.session_table_name:
        return DynamoSessionStore(s.session_table_name, region=s.aws_region)
    return MemorySessionStore()
