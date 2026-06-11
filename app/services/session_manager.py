import logging
from dataclasses import dataclass

from anthropic import Anthropic

from app.core.agent import AGENT_ID, execute_custom_tool

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AgentMessage:
    role: str
    text: str
    tool_name: str | None = None


def create_session(
    client: Anthropic,
    environment_id: str,
    agent_id: str | None = None,
    vault_ids: list[str] | None = None,
) -> str:
    kwargs = {
        "agent": agent_id or AGENT_ID,
        "environment_id": environment_id,
        "title": "Analytics Session",
    }
    if vault_ids:
        kwargs["vault_ids"] = vault_ids
    session = client.beta.sessions.create(**kwargs)
    logger.info("Created session: %s (agent=%s)", session.id, kwargs["agent"])
    return session.id


def send_message_and_collect(
    client: Anthropic,
    session_id: str,
    user_message: str,
    user_id: str = "default",
) -> list[AgentMessage]:
    messages: list[AgentMessage] = []

    with client.beta.sessions.events.stream(session_id) as stream:
        client.beta.sessions.events.send(
            session_id,
            events=[
                {
                    "type": "user.message",
                    "content": [{"type": "text", "text": user_message}],
                },
            ],
        )

        messages = _process_stream(client, session_id, stream, messages, user_id)

    return messages


def _process_stream(
    client: Anthropic,
    session_id: str,
    stream,
    messages: list[AgentMessage],
    user_id: str = "default",
) -> list[AgentMessage]:
    events_by_id: dict[str, object] = {}

    for event in stream:
        match event.type:
            case "agent.message":
                text = "".join(
                    block.text for block in event.content
                    if hasattr(block, "text")
                )
                if text.strip():
                    messages.append(AgentMessage(role="assistant", text=text))

            case "agent.tool_use":
                messages.append(AgentMessage(
                    role="tool_use",
                    text=str(getattr(event, "input", {})),
                    tool_name=event.name,
                ))

            case "agent.tool_result":
                content = getattr(event, "content", "")
                if hasattr(content, "__iter__") and not isinstance(content, str):
                    text = "".join(
                        block.text for block in content
                        if hasattr(block, "text")
                    )
                else:
                    text = str(content)
                if text.strip():
                    messages.append(AgentMessage(
                        role="tool_result",
                        text=text[:2000],
                        tool_name=None,
                    ))

            case "agent.custom_tool_use":
                events_by_id[event.id] = event
                messages.append(AgentMessage(
                    role="tool_use",
                    text=str(event.input),
                    tool_name=event.name,
                ))

            case "session.status_idle":
                stop_reason = getattr(event, "stop_reason", None)
                if not stop_reason:
                    break

                match getattr(stop_reason, "type", None):
                    case "requires_action":
                        event_ids = getattr(stop_reason, "event_ids", [])
                        for event_id in event_ids:
                            tool_event = events_by_id.get(event_id)
                            if not tool_event:
                                continue
                            messages = _execute_and_respond(
                                client, session_id, event_id, tool_event, messages, user_id,
                            )
                        return _continue_stream(client, session_id, messages, user_id)
                    case _:
                        break

    return messages


def _execute_and_respond(
    client: Anthropic,
    session_id: str,
    event_id: str,
    tool_event: object,
    messages: list[AgentMessage],
    user_id: str = "default",
) -> list[AgentMessage]:
    tool_name = tool_event.name
    tool_input = tool_event.input
    logger.info("Executing custom tool %s: %s", tool_name, tool_input)

    try:
        result = execute_custom_tool(tool_name, tool_input, user_id=user_id)
    except Exception as exc:
        logger.exception("Tool execution failed: %s", tool_name)
        result = f'{{"error": "{exc!s}"}}'

    messages.append(AgentMessage(
        role="tool_result",
        text=result[:2000],
        tool_name=tool_name,
    ))

    client.beta.sessions.events.send(
        session_id,
        events=[
            {
                "type": "user.custom_tool_result",
                "custom_tool_use_id": event_id,
                "content": [{"type": "text", "text": result}],
            },
        ],
    )

    return messages


def _continue_stream(
    client: Anthropic,
    session_id: str,
    messages: list[AgentMessage],
    user_id: str = "default",
) -> list[AgentMessage]:
    with client.beta.sessions.events.stream(session_id) as stream:
        messages = _process_stream(client, session_id, stream, messages, user_id)
    return messages


# --- Streaming (SSE) variants ---

def stream_message(
    client: Anthropic,
    session_id: str,
    user_message: str,
    user_id: str = "default",
):
    """Yield AgentMessage objects as they arrive (for SSE)."""
    with client.beta.sessions.events.stream(session_id) as stream:
        client.beta.sessions.events.send(
            session_id,
            events=[{"type": "user.message", "content": [{"type": "text", "text": user_message}]}],
        )
        yield from _process_stream_gen(client, session_id, stream, user_id)


def _process_stream_gen(client, session_id, stream, user_id="default"):
    events_by_id = {}

    for event in stream:
        match event.type:
            case "agent.message":
                text = "".join(b.text for b in event.content if hasattr(b, "text"))
                if text.strip():
                    yield AgentMessage(role="assistant", text=text)

            case "agent.tool_use":
                yield AgentMessage(role="tool_use", text=str(getattr(event, "input", {})), tool_name=event.name)

            case "agent.tool_result":
                content = getattr(event, "content", "")
                if hasattr(content, "__iter__") and not isinstance(content, str):
                    text = "".join(b.text for b in content if hasattr(b, "text"))
                else:
                    text = str(content)
                if text.strip():
                    yield AgentMessage(role="tool_result", text=text[:2000], tool_name=None)

            case "agent.thinking":
                yield AgentMessage(role="status", text="Thinking...")

            case "agent.custom_tool_use":
                events_by_id[event.id] = event
                yield AgentMessage(role="tool_use", text=str(event.input), tool_name=event.name)

            case "session.status_idle":
                stop_reason = getattr(event, "stop_reason", None)
                if not stop_reason:
                    break
                match getattr(stop_reason, "type", None):
                    case "requires_action":
                        event_ids = getattr(stop_reason, "event_ids", [])
                        for event_id in event_ids:
                            tool_event = events_by_id.get(event_id)
                            if not tool_event:
                                continue
                            yield AgentMessage(role="status", text=f"Running {tool_event.name}...")
                            result = _execute_tool_for_stream(client, session_id, event_id, tool_event, user_id)
                            yield AgentMessage(role="tool_result", text=result[:2000], tool_name=tool_event.name)
                        yield from _continue_stream_gen(client, session_id, user_id)
                        return
                    case _:
                        break


def _execute_tool_for_stream(client, session_id, event_id, tool_event, user_id):
    try:
        result = execute_custom_tool(tool_event.name, tool_event.input, user_id=user_id)
    except Exception as exc:
        logger.exception("Tool execution failed: %s", tool_event.name)
        result = f'{{"error": "{exc!s}"}}'

    client.beta.sessions.events.send(
        session_id,
        events=[{"type": "user.custom_tool_result", "custom_tool_use_id": event_id, "content": [{"type": "text", "text": result}]}],
    )
    return result


def _continue_stream_gen(client, session_id, user_id="default"):
    with client.beta.sessions.events.stream(session_id) as stream:
        yield from _process_stream_gen(client, session_id, stream, user_id)
