from unittest.mock import Mock

from rortsnort.sources import grants_browser


def test_indexing_varies_the_user_agent_on_each_grantconnect_request(monkeypatch):
    ids = iter(("a123", "b456"))
    monkeypatch.setattr(grants_browser, "token_hex", lambda size: next(ids))
    browser = grants_browser.GrantsBrowser(vary_user_agent=True)
    user_agent = "Chrome/131.0" + grants_browser.UA_SUFFIX

    for path, request_id in (("/Ga/ListResult?GaId=GA1", "a123"), ("/Ga/Show/uuid", "b456")):
        route = Mock()
        route.request.url = grants_browser.SITE + path
        route.request.resource_type = "document"
        route.request.all_headers.return_value = {"user-agent": user_agent, "accept": "text/html"}
        browser._route(route, user_agent)
        route.continue_.assert_called_once_with(headers={
            "user-agent": f"{user_agent} (request-id={request_id})",
            "accept": "text/html",
        })

    route.request.url = "https://example.com/script.js"
    route.request.resource_type = "script"
    route.reset_mock()
    browser._route(route, user_agent)
    route.continue_.assert_called_once_with()
    route.request.all_headers.assert_not_called()

    route.request.url = grants_browser.SITE + "/logo.png"
    route.request.resource_type = "image"
    route.reset_mock()
    browser._route(route, user_agent)
    route.abort.assert_called_once_with()
    route.continue_.assert_not_called()


def test_index_grants_sets_a_shared_page_rate_from_the_grant_target(monkeypatch):
    from typer.testing import CliRunner

    from rortsnort import cli
    from rortsnort.sources import grants

    monkeypatch.setattr(cli, "_con", lambda: None)
    index_details = Mock(return_value={})
    monkeypatch.setattr(grants, "index_details", index_details)
    runner = CliRunner()
    command = ["index-grants", "--chrome", "--threads", "5"]
    for options, expected in (
        ([], 0.5),
        (["--max-rate", "1"], 1),
        (["--grants-per-second", "4"], 8),
        (["--grants-per-second", "4", "--max-rate", "1"], 1),
    ):
        result = runner.invoke(cli.app, command + options)
        assert result.exit_code == 0, result.output
        assert index_details.call_args.kwargs["max_rate"] == expected
        assert index_details.call_args.kwargs["threads"] == 5

    for value in ("0", "-1", "inf", "nan"):
        index_details.reset_mock()
        result = runner.invoke(cli.app, command + ["--grants-per-second", value])
        assert result.exit_code == 2, result.output
        assert "--grants-per-second" in result.output
        index_details.assert_not_called()
