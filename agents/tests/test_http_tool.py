"""The HTTP pipe: fast, no network, no model."""
from mclsaat_agents.config import load_settings
from mclsaat_agents.personas import CUSTOMER
from mclsaat_agents.tools.http_tool import make_http_tool


def test_a_malformed_path_comes_back_as_an_error_not_an_exception():
    # httpx rejects this while parsing the URL, before any socket is opened. The exception it raises,
    # InvalidURL, is not an HTTPError.
    tool = make_http_tool(CUSTOMER, load_settings())

    result = tool.invoke({"service": "catalog", "method": "GET", "path": "/api/v1/plans/MOB\n"})

    assert result.startswith("ERROR: InvalidURL")
