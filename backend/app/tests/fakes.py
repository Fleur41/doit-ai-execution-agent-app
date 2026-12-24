"""A scripted Sarvam server. The real SDK runs against it, so request and response shapes are tested too."""

import json

import httpx

from app.core.config import get_settings
from app.services.sarvam.client import SarvamService


def text(content: str, finish: str = "stop") -> dict:
    return _completion({"role": "assistant", "content": content}, finish)


def tool(name: str, args: dict | str, call_id: str = "call-1") -> dict:
    raw = args if isinstance(args, str) else json.dumps(args)
    call = {"id": call_id, "type": "function", "function": {"name": name, "arguments": raw}}
    return _completion({"role": "assistant", "content": None, "tool_calls": [call]}, "tool_calls")


def plan(*tasks: dict) -> dict:
    base = {
        "description": "", "category": "Career", "priority": "medium", "estimated_minutes": 30, "deadline": None,
        "steps": [], "depends_on": [],
    }
    return text(json.dumps({"tasks": [base | t for t in tasks]}))


def _completion(message: dict, finish: str) -> dict:
    return {
        "id": "x", "object": "chat.completion", "created": 1, "model": "sarvam-105b",
        "choices": [{"index": 0, "finish_reason": finish, "message": message}],
    }


class FakeSarvam:
    def __init__(self):
        self.replies: list = []
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies.pop(0) if self.replies else text("Done.")
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)

    def body(self, index: int = -1) -> dict:
        return json.loads(self.requests[index].content)

    def service(self) -> SarvamService:
        settings = get_settings().model_copy(update={"sarvam_api_key": "test-key", "sarvam_max_retries": 0})
        return SarvamService(httpx.Client(transport=httpx.MockTransport(self.handler)), settings)
