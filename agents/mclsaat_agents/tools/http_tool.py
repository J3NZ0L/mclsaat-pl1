"""Generic HTTP tool: catalog REST, activation REST and (ops only) the ops console."""
from __future__ import annotations

from typing import Any

import httpx
from langchain_core.tools import BaseTool
from langchain.tools import tool

from ._text import truncate
from ..config import Settings
from ..personas import Persona


def make_http_tool(persona: Persona, settings: Settings) -> BaseTool:
    # A factory, because the tool must remember which persona it guards. The docstring below is
    # what the model reads to decide how to call the tool: keep it accurate and short.

    @tool
    def http_request(
        service: str,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> str:
        """Send one HTTP request to a REST service and return the raw status code and response body.

        Args:
            service: which service to call: "catalog", "activation" or "ops_console".
            method: "GET" or "POST".
            path: URL path starting with "/", with no query string, e.g. "/api/v1/plans".
            query: optional query-string parameters, e.g. {"serviceKind": "M"}.
            json_body: optional JSON request body, for POST.
        """
        base_url = settings.base_urls.get(service)
        if base_url is None:
            return f"ERROR: unknown service {service!r}; use one of {sorted(settings.base_urls)}"
        if not persona.allows_http(service, method, path):
            return f"ERROR: {method.upper()} {path} on {service} is not available to you."

        try:
            with httpx.Client(trust_env=False, timeout=settings.http_timeout_s) as client:
                response = client.request(method.upper(), base_url + path, params=query, json=json_body)
        # InvalidURL (e.g. a newline in the path) is not a subclass of HTTPError.
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            return f"ERROR: {type(e).__name__}: {e}"

        # 4xx and 5xx bodies go back too: they tell the model what it got wrong.
        return truncate(f"HTTP {response.status_code}\n{response.text}", settings.max_result_chars)

    return http_request
