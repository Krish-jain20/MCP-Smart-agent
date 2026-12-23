"""Prepare changes for the person to approve, and save the ones they approve.

This is the only place that switches the write tools on.
"""

import asyncio
from typing import Any
from uuid import UUID

from fastmcp import Client
from fastmcp.exceptions import ToolError
from pydantic import BaseModel
from sqlalchemy import select

from backend.agent.choose import Answer
from backend.db.models import ChangeHistory
from backend.mcp_servers import pantry, recipes, shopping
from backend.mcp_servers.common import Kitchen, standard_amount
from backend.mcp_servers.recipes import plan_recipe

_SERVERS = {
    "add_item": pantry,
    "use_item": pantry,
    "add_to_list": shopping,
    "log_cooked": recipes,
}
_TOOLS = {
    "add_to_kitchen": "add_item",
    "use_from_kitchen": "use_item",
    "add_to_shopping_list": "add_to_list",
}


class Proposal(BaseModel):
    """One change. `text` is written by code from what the tool would really do."""

    number: int
    tool: str
    arguments: dict[str, Any]
    text: str


class SaveError(Exception):
    """Nothing was saved. The message is for the person."""


def _shopping(name: str, qty: float, unit: str, recipe_id: int | None = None) -> dict[str, Any]:
    return {"items": [{"name": name, "qty": qty, "unit": unit}], "recipe_id": recipe_id}


def _wanted(
    answer: Answer, first_dish: int | None, kitchen: Kitchen
) -> list[tuple[str, dict[str, Any]]]:
    """The tool calls that the person may want. Amounts for a dish are worked out by code."""
    calls = []
    for change in answer.changes:
        amount = change.model_dump(include={"name", "qty", "unit"})
        tool = _TOOLS[change.action]
        calls.append((tool, _shopping(**amount) if tool == "add_to_list" else amount))
    if answer.cooked_recipe_id is not None:
        plan = plan_recipe(kitchen, answer.cooked_recipe_id)
        if plan:
            calls.append(
                ("log_cooked", {"recipe_id": answer.cooked_recipe_id, "servings": plan.servings})
            )
            calls += [("use_item", vars(amount)) for amount in plan.to_use]
    elif first_dish is not None:
        plan = plan_recipe(kitchen, first_dish)
        if plan:
            calls += [
                ("add_to_list", _shopping(**vars(amount), recipe_id=first_dish))
                for amount in plan.to_buy
            ]
    return calls


async def _call(kitchen: Kitchen, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    server = _SERVERS[tool].build(kitchen, allow_writes=True)
    async with Client(server) as client:
        return (await client.call_tool(tool, arguments)).structured_content


async def prepare(
    answer: Answer, first_dish: int | None, kitchen: Kitchen
) -> tuple[list[Proposal], list[str]]:
    """Try every change without keeping it, so that the person approves what will really happen."""
    calls = await asyncio.to_thread(_wanted, answer, first_dish, kitchen)
    proposals, problems = [], []
    if not calls:
        return proposals, problems
    with kitchen.together(keep=False) as rehearsal:
        for tool, arguments in calls:
            try:
                result = await _call(rehearsal, tool, arguments)
            except ToolError as problem:
                problems.append(f"I could not prepare one change. {problem}")
                continue
            proposals.append(
                Proposal(
                    number=len(proposals) + 1,
                    tool=tool,
                    arguments=arguments,
                    text=_describe(tool, arguments, result),
                )
            )
    return proposals, problems


async def save(approved: list[Proposal], batch: UUID, kitchen: Kitchen) -> None:
    """Save all of these, or none of them. Saving the same batch twice does nothing."""

    def already_saved() -> bool:
        with kitchen.begin() as connection:
            return bool(
                connection.scalar(
                    select(ChangeHistory.id)
                    .where(
                        ChangeHistory.batch_id == batch,
                        ChangeHistory.family_id == kitchen.family_id,
                    )
                    .limit(1)
                )
            )

    if await asyncio.to_thread(already_saved):
        return
    try:
        with kitchen.together(keep=True, batch=batch) as together:
            for proposal in approved:
                await _call(together, proposal.tool, proposal.arguments)
    except ToolError as problem:
        raise SaveError(f"Nothing was saved. {problem}") from None


def _describe(tool: str, arguments: dict[str, Any], result: dict[str, Any]) -> str:
    if tool == "log_cooked":
        return f"Record that you cooked {result['title']} for {result['servings']}"
    if tool == "add_item":
        item = result["item"]
        text = f"Add to the kitchen: {item['name']}, {item['qty']:g} {item['unit']}"
        text += {"room": ", at room temperature"}.get(item["place"], f", in the {item['place']}")
        if item["expires_on"]:
            text += f", use by about {item['expires_on']} (estimate)"
        return text if result["verified"] else f"{text}. Not verified for allergies"
    if tool == "use_item":
        text = f"Take from the kitchen: {result['name']}, {result['used_qty']:g} {result['unit']}"
        return (
            f"{text}. Some is past its estimated date" if "past its" in result["message"] else text
        )
    [wanted], [entry] = arguments["items"], result["items"]
    qty, unit = standard_amount(wanted["qty"], wanted["unit"])
    text = f"Add to the shopping list: {entry['name']}, {qty:g} {unit}"
    return text if entry["verified"] else f"{text}. Not verified for allergies"
