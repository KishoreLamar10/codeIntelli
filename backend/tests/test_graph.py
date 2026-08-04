from app.services.ast_parser import ParsedFile, SymbolInfo
from app.services.graph_writer import (
    BATCH_SIZE,
    GraphWriter,
    repo_fqn_from_url,
    write_repository_graph,
)

REPO_URL = "https://github.com/testorg/testrepo"


async def _clean(neo4j_driver):
    async with neo4j_driver.session(database="neo4j") as session:
        await session.run("MATCH (n) DETACH DELETE n")


def _fixture_files() -> tuple[list[ParsedFile], list[tuple[str, str]]]:
    repo_fqn = repo_fqn_from_url(REPO_URL)
    helper_fqn = "pkg.helpers.helper"
    run_fqn = "main.run"

    helper_file = ParsedFile(
        path="pkg/helpers.py",
        language="py",
        module_fqn="pkg.helpers",
        symbols=[
            SymbolInfo(fqn=helper_fqn, file_path="pkg/helpers.py", node_type="function", start_line=1)
        ],
        imports=[],
        line_count=2,
    )
    main_file = ParsedFile(
        path="main.py",
        language="py",
        module_fqn="main",
        symbols=[
            SymbolInfo(fqn=run_fqn, file_path="main.py", node_type="function", start_line=1)
        ],
        imports=["from pkg.helpers import helper"],
        line_count=3,
    )
    edges = [(run_fqn, helper_fqn)]
    return [helper_file, main_file], edges


async def test_constraints_created(neo4j_driver):
    await _clean(neo4j_driver)
    writer = GraphWriter(neo4j_driver)
    await writer.setup_constraints()

    async with neo4j_driver.session(database="neo4j") as session:
        result = await session.run("SHOW CONSTRAINTS YIELD labelsOrTypes RETURN labelsOrTypes")
        records = [r["labelsOrTypes"] for r in await result.data()]
        labels = {label for row in records for label in row}

    for expected in ("Repository", "File", "Class", "Function", "Import"):
        assert expected in labels


async def test_nodes_merged(neo4j_driver):
    await _clean(neo4j_driver)
    parsed_files, edges = _fixture_files()
    await write_repository_graph(neo4j_driver, REPO_URL, parsed_files, edges)

    async with neo4j_driver.session(database="neo4j") as session:
        result = await session.run("MATCH (n:Function) RETURN n.fqn AS fqn ORDER BY fqn")
        fqns = {r["fqn"] async for r in result}

    assert "pkg.helpers.helper" in fqns
    assert "main.run" in fqns


async def test_relationships_present(neo4j_driver):
    await _clean(neo4j_driver)
    parsed_files, edges = _fixture_files()
    await write_repository_graph(neo4j_driver, REPO_URL, parsed_files, edges)

    async with neo4j_driver.session(database="neo4j") as session:
        calls = await (
            await session.run(
                "MATCH (a:Function {fqn: 'main.run'})-[:CALLS]->(b:Function {fqn: 'pkg.helpers.helper'}) RETURN count(*) AS c"
            )
        ).single()
        contains = await (
            await session.run("MATCH (:Repository)-[:CONTAINS]->(:File) RETURN count(*) AS c")
        ).single()
        defines = await (
            await session.run("MATCH (:File)-[:DEFINES]->(:Function) RETURN count(*) AS c")
        ).single()

    assert calls["c"] == 1
    assert contains["c"] == 2
    assert defines["c"] == 2


async def test_idempotent_reingest(neo4j_driver):
    await _clean(neo4j_driver)
    parsed_files, edges = _fixture_files()
    await write_repository_graph(neo4j_driver, REPO_URL, parsed_files, edges)

    async with neo4j_driver.session(database="neo4j") as session:
        result = await (await session.run("MATCH (n) RETURN count(n) AS c")).single()
        first_count = result["c"]

    await write_repository_graph(neo4j_driver, REPO_URL, parsed_files, edges)

    async with neo4j_driver.session(database="neo4j") as session:
        result = await (await session.run("MATCH (n) RETURN count(n) AS c")).single()
        second_count = result["c"]

    assert first_count == second_count


def test_batch_size_constant():
    assert BATCH_SIZE == 500
