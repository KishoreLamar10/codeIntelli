import asyncio
from pathlib import Path

import pytest

from app.services.ast_parser import ASTParser, parse_repository

PY_SOURCE = b"""
class Greeter:
    def greet(self, name):
        return build_message(name)

def build_message(name):
    return f"hi {name}"
"""

TS_SOURCE = b"""
function add(a: number, b: number): number {
    return a + b;
}

class Calculator {
    compute() {
        return add(1, 2);
    }
}
"""

TSX_SOURCE = b"""
function Widget() {
    return null;
}
"""

JAVA_SOURCE = b"""
package com.example;

public class Service {
    public void run() {
        helper();
    }
}
"""

MALFORMED_PY = b"def broken(:\n    pass\n"


def _parse(ext: str, source: bytes):
    parser = ASTParser()
    path = Path(f"/repo/src/mod{ext}")
    repo_root = Path("/repo")
    return parser.parse_file(path, repo_root, source)


def test_python_functions_and_classes():
    parsed = _parse(".py", PY_SOURCE)
    assert parsed is not None
    assert not parsed.has_error
    class_syms = [s for s in parsed.symbols if s.node_type == "class"]
    func_syms = [s for s in parsed.symbols if s.node_type == "function"]
    assert len(class_syms) == 1
    assert class_syms[0].fqn.endswith("Greeter")
    assert any(f.fqn.endswith("build_message") for f in func_syms)


def test_method_fqn_includes_class():
    parsed = _parse(".py", PY_SOURCE)
    method_syms = [s for s in parsed.symbols if s.node_type == "method"]
    assert len(method_syms) == 1
    assert "Greeter" in method_syms[0].fqn
    assert method_syms[0].parent_fqn is not None
    assert method_syms[0].parent_fqn.endswith("Greeter")


def test_typescript_variants_load():
    ts_parsed = _parse(".ts", TS_SOURCE)
    tsx_parsed = _parse(".tsx", TSX_SOURCE)
    assert ts_parsed is not None and not ts_parsed.has_error
    assert tsx_parsed is not None and not tsx_parsed.has_error
    assert any(s.node_type == "function" for s in ts_parsed.symbols)
    assert any(s.node_type == "class" for s in ts_parsed.symbols)


def test_java_method_declaration():
    parsed = _parse(".java", JAVA_SOURCE)
    assert parsed is not None
    assert not parsed.has_error
    method_syms = [s for s in parsed.symbols if s.node_type == "method"]
    assert len(method_syms) == 1
    assert method_syms[0].fqn == "com.example.Service.run"
    assert "helper" in method_syms[0].call_targets


def test_syntax_error_is_flagged_not_raised():
    parsed = _parse(".py", MALFORMED_PY)
    assert parsed is not None
    assert parsed.has_error is True


def test_every_symbol_has_fqn():
    for ext, source in ((".py", PY_SOURCE), (".ts", TS_SOURCE), (".java", JAVA_SOURCE)):
        parsed = _parse(ext, source)
        for sym in parsed.symbols:
            assert sym.fqn


def _write_two_file_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "helpers.py").write_text(
        "def helper():\n    return 42\n"
    )
    (repo / "main.py").write_text(
        "from pkg.helpers import helper\n\n"
        "def run():\n"
        "    return helper()\n"
    )
    return repo


def test_two_pass_collects_all_fqns(tmp_path):
    repo = _write_two_file_repo(tmp_path)
    parsed_files, fqn_map, edges = asyncio.run(parse_repository(repo))
    all_fqns = {sym.fqn for pf in parsed_files for sym in pf.symbols}
    assert all_fqns == set(fqn_map.keys())
    assert any(fqn.endswith("helper") for fqn in fqn_map)
    assert any(fqn.endswith("run") for fqn in fqn_map)


def test_cross_file_call_resolved(tmp_path):
    repo = _write_two_file_repo(tmp_path)
    parsed_files, fqn_map, edges = asyncio.run(parse_repository(repo))

    helper_fqn = next(fqn for fqn in fqn_map if fqn.endswith("helper"))
    run_fqn = next(fqn for fqn in fqn_map if fqn.endswith("run"))

    assert (run_fqn, helper_fqn) in edges
