"""The tool loop for services that answer text only: the program runs the tool and sends the result back."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from ..errors import KitchenError
from ..i18n import tr_core
from ..process import Stop, check
from .base import Answer

ROUNDS = 60  # Of one question. After that the model has to answer with what it knows.


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema of the arguments.
    run: Callable[[dict[str, Any]], str] = field(compare=False)


@dataclass(frozen=True)
class Call:
    id: str
    name: str
    arguments: Any  # A dict, or the text that wasn't valid JSON.


@dataclass(frozen=True)
class Turn:
    """One answer of the model: text, tool calls or both."""
    text: str
    messages: Sequence[Any] = ()  # The same in the format of the service; it is sent back with the results.
    calls: Sequence[Call] = ()
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    cut: bool = False


def _run(call: Call, tools: dict[str, Tool], longest: int) -> str:
    tool = tools.get(call.name)
    if not tool:
        return tr_core("There is no tool called {0}.", call.name)
    if not isinstance(call.arguments, dict):
        return tr_core("The arguments are not valid JSON.")
    try:
        result = tool.run(call.arguments)
    except (KitchenError, OSError, ValueError, TypeError, KeyError) as error:
        return tr_core("The tool failed: {0}", error)
    return result if len(result) <= longest else result[:longest] + tr_core("\n(cut here, {0} characters in total)", len(result))


def converse(send: Callable[[list, Sequence[Tool]], Turn], messages: list, results: Callable[[list[tuple[Call, str]]], list],
             tools: Sequence[Tool], stop: Stop, longest: int = 30_000) -> Answer:
    """send: one request to the service. results: tool results as messages of the service."""
    by_name = {tool.name: tool for tool in tools}
    tokens_in = tokens_out = 0
    cost, seen = 0.0, {}
    for number in range(ROUNDS + 1):
        check(stop)
        turn = send(messages, tools if number < ROUNDS else ())
        tokens_in, tokens_out, cost = tokens_in + turn.tokens_in, tokens_out + turn.tokens_out, cost + turn.cost
        if not turn.calls or number == ROUNDS:
            break
        outputs = []
        for call in turn.calls:
            check(stop)
            mark = call.name + json.dumps(call.arguments, sort_keys=True)
            seen[mark] = seen.get(mark, 0) + 1
            outputs.append((call, _run(call, by_name, longest) if seen[mark] < 4 else
                            tr_core("You already have this result. Answer with what you know.")))
        messages = [*messages, *turn.messages, *results(outputs)]
    return Answer(turn.text, tokens_in, tokens_out, cost, turn.cut)
