"""What every route needs: whose kitchen it is, and how to call one of our own tools."""

from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from fastmcp import Client
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver

from backend.agent.model import ModelSetupError, get_backup_model, get_model
from backend.mcp_servers.common import Kitchen


# Login comes in Phase 10. These three are the only places that will need to change.
def the_kitchen(request: Request) -> Kitchen:
    return request.app.state.kitchen


def the_checkpointer(request: Request) -> BaseCheckpointSaver:
    return request.app.state.checkpointer


def the_models() -> tuple[BaseChatModel, BaseChatModel | None]:
    try:
        return get_model(), get_backup_model()
    except ModelSetupError as problem:
        raise HTTPException(503, str(problem)) from None


TheKitchen = Annotated[Kitchen, Depends(the_kitchen)]
TheCheckpointer = Annotated[BaseCheckpointSaver, Depends(the_checkpointer)]
TheModels = Annotated[tuple[BaseChatModel, BaseChatModel | None], Depends(the_models)]


async def call_tool(server: Any, tool: str, **arguments: Any) -> dict[str, Any]:
    async with Client(server) as client:
        return (await client.call_tool(tool, arguments)).structured_content
