from pydantic import BaseModel, ValidationError

from app.providers import ChatMessage, ProviderError, get_chat


async def complete_json[T: BaseModel](
    messages: list[ChatMessage], shape: type[T], max_tokens: int = 1500
) -> T:
    """Ask for JSON that matches `shape`. If the reply is not valid, show the error and retry once."""
    chat = get_chat()
    schema = shape.model_json_schema()
    reply = await chat.complete(messages, schema=schema, max_tokens=max_tokens)
    try:
        return shape.model_validate_json(reply)
    except ValidationError as error:
        problem = "; ".join(e["msg"] for e in error.errors()[:3])
    again: list[ChatMessage] = [
        *messages,
        {"role": "assistant", "content": reply[:2000]},
        {
            "role": "user",
            "content": f"That was not valid: {problem}. Reply again with JSON that matches the schema.",
        },
    ]
    reply = await chat.complete(again, schema=schema, max_tokens=max_tokens)
    try:
        return shape.model_validate_json(reply)
    except ValidationError as error:
        raise ProviderError("The model did not return usable data. Try again.") from error
