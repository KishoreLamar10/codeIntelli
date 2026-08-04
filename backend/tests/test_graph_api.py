from app.services.ast_parser import ParsedFile, SymbolInfo
from app.services.graph_writer import repo_fqn_from_url, write_repository_graph

REPO_URL = "https://github.com/testorg/graphapi"


async def _clean(neo4j_driver):
    async with neo4j_driver.session(database="neo4j") as session:
        await session.run("MATCH (n) DETACH DELETE n")


async def _seed(neo4j_driver):
    await _clean(neo4j_driver)
    helper_fqn = "pkg.helpers.helper"
    run_fqn = "main.run"
    helper_file = ParsedFile(
        path="pkg/helpers.py",
        language="py",
        module_fqn="pkg.helpers",
        symbols=[SymbolInfo(fqn=helper_fqn, file_path="pkg/helpers.py", node_type="function", start_line=1)],
        imports=[],
    )
    main_file = ParsedFile(
        path="main.py",
        language="py",
        module_fqn="main",
        symbols=[SymbolInfo(fqn=run_fqn, file_path="main.py", node_type="function", start_line=3)],
        imports=["from pkg.helpers import helper"],
    )
    edges = [(run_fqn, helper_fqn)]
    await write_repository_graph(neo4j_driver, REPO_URL, [helper_file, main_file], edges)
    return helper_fqn, run_fqn


async def test_dependencies_returns_real_query_time(authed_client, neo4j_driver):
    await _seed(neo4j_driver)
    resp = await authed_client.get("/api/graph/dependencies", params={"file": "main.py"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["file"] == "main.py"
    assert "pkg/helpers.py" in body["depends_on_files"]
    assert body["query_time_ms"] >= 0


async def test_callers_returns_expected_caller(authed_client, neo4j_driver):
    helper_fqn, run_fqn = await _seed(neo4j_driver)
    resp = await authed_client.get("/api/graph/callers", params={"function": helper_fqn})
    assert resp.status_code == 200
    body = resp.json()
    assert any(c["fqn"] == run_fqn for c in body["callers"])


async def test_hotspots_returns_ranked_nodes(authed_client, neo4j_driver):
    await _seed(neo4j_driver)
    resp = await authed_client.get("/api/graph/hotspots")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["hotspots"]) > 0
    degrees = [h["degree"] for h in body["hotspots"]]
    assert degrees == sorted(degrees, reverse=True)


async def test_orphans_excludes_called_functions_file(authed_client, neo4j_driver):
    await _seed(neo4j_driver)
    resp = await authed_client.get("/api/graph/orphans")
    assert resp.status_code == 200
    body = resp.json()
    files = {o["file"] for o in body["orphans"]}
    # main.py defines "run", which nothing calls -> orphan; pkg/helpers.py defines
    # "helper", which main.py's "run" calls -> not an orphan.
    assert "main.py" in files
    assert "pkg/helpers.py" not in files


async def test_cache_hit_is_not_slower(authed_client, neo4j_driver):
    await _seed(neo4j_driver)
    first = await authed_client.get("/api/graph/hotspots")
    second = await authed_client.get("/api/graph/hotspots")
    assert first.status_code == 200 and second.status_code == 200
    assert second.json()["query_time_ms"] <= first.json()["query_time_ms"] + 5


async def test_graph_routes_require_auth(app_client):
    resp = await app_client.get("/api/graph/orphans")
    assert resp.status_code == 401


async def test_repos_lists_ingested_repo(authed_client, neo4j_driver):
    await _seed(neo4j_driver)
    resp = await authed_client.get("/api/graph/repos")
    assert resp.status_code == 200
    fqns = {r["fqn"] for r in resp.json()["repos"]}
    assert repo_fqn_from_url(REPO_URL) in fqns


async def test_full_graph_returns_real_nodes_and_edges(authed_client, neo4j_driver):
    helper_fqn, run_fqn = await _seed(neo4j_driver)
    repo_fqn = repo_fqn_from_url(REPO_URL)
    resp = await authed_client.get("/api/graph/full", params={"repo": repo_fqn})
    assert resp.status_code == 200
    body = resp.json()

    node_ids = {n["id"] for n in body["nodes"]}
    assert repo_fqn in node_ids
    assert helper_fqn in node_ids
    assert run_fqn in node_ids

    node_types = {n["id"]: n["type"] for n in body["nodes"]}
    assert node_types[helper_fqn] == "Function"

    calls_edges = [e for e in body["edges"] if e["type"] == "CALLS"]
    assert {"type": "CALLS", "source": run_fqn, "target": helper_fqn} in calls_edges
