"""Multi-language AST extraction via tree-sitter — no regex-based extraction.

parse_repository(repo_path) walks a cloned repo, parses every source file with
tree-sitter, and runs a two-pass algorithm: pass 1 collects a global FQN map,
pass 2 resolves raw call targets into (caller_fqn, callee_fqn) edges. Output
contract consumed by graph_writer.write_repository_graph and
embedding_writer.embed_and_store:

    parsed_files: list[ParsedFile]
    fqn_map: dict[str, SymbolInfo]
    edges: list[tuple[str, str]]  # (caller_fqn, callee_fqn)
"""

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

import tree_sitter_java as tsjava
import tree_sitter_javascript as tsjs
import tree_sitter_python as tspy
import tree_sitter_typescript as tsts
from tree_sitter import Language, Node, Parser

logger = logging.getLogger(__name__)

LANGUAGES: dict[str, Language] = {
    ".py": Language(tspy.language()),
    ".js": Language(tsjs.language()),
    ".jsx": Language(tsjs.language()),
    ".ts": Language(tsts.language_typescript()),
    ".tsx": Language(tsts.language_tsx()),
    ".java": Language(tsjava.language()),
}

SKIP_DIRS = {".git", "node_modules", "dist", "build", "__pycache__", ".venv", "venv"}
MAX_FILE_BYTES = 1024 * 1024

FUNC_TYPES: dict[str, set[str]] = {
    ".py": {"function_definition"},
    ".js": {"function_declaration", "method_definition"},
    ".jsx": {"function_declaration", "method_definition"},
    ".ts": {"function_declaration", "method_definition"},
    ".tsx": {"function_declaration", "method_definition"},
    ".java": {"method_declaration"},
}
CLASS_TYPES: dict[str, set[str]] = {
    ".py": {"class_definition"},
    ".js": {"class_declaration"},
    ".jsx": {"class_declaration"},
    ".ts": {"class_declaration"},
    ".tsx": {"class_declaration"},
    ".java": {"class_declaration"},
}
CALL_TYPES: dict[str, set[str]] = {
    ".py": {"call"},
    ".js": {"call_expression"},
    ".jsx": {"call_expression"},
    ".ts": {"call_expression"},
    ".tsx": {"call_expression"},
    ".java": {"method_invocation"},
}
IMPORT_TYPES: dict[str, set[str]] = {
    ".py": {"import_statement", "import_from_statement"},
    ".js": {"import_statement"},
    ".jsx": {"import_statement"},
    ".ts": {"import_statement"},
    ".tsx": {"import_statement"},
    ".java": {"import_declaration"},
}


@dataclass
class SymbolInfo:
    fqn: str
    file_path: str
    node_type: Literal["function", "class", "method"]
    start_line: int
    parent_fqn: Optional[str] = None
    source_snippet: str = ""
    call_targets: list[str] = field(default_factory=list)


@dataclass
class ParsedFile:
    path: str
    language: str
    module_fqn: str
    symbols: list[SymbolInfo] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    has_error: bool = False
    line_count: int = 0


def _text(node: Node) -> str:
    return node.text.decode("utf-8", errors="replace")


def _node_name(node: Node) -> Optional[str]:
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return None
    return _text(name_node)


def _call_target_name(node: Node) -> Optional[str]:
    # Java method_invocation uses field "name" directly; Python/JS/TS call
    # nodes use field "function" (either a bare identifier or a member access).
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return _text(name_node)

    func_node = node.child_by_field_name("function")
    if func_node is None:
        return None
    if func_node.type in ("identifier", "type_identifier"):
        return _text(func_node)
    prop = func_node.child_by_field_name("property") or func_node.child_by_field_name("attribute")
    if prop is not None:
        return _text(prop)
    return None


def _find_java_package(root: Node) -> Optional[str]:
    for child in root.children:
        if child.type == "package_declaration":
            for grandchild in child.children:
                if grandchild.type in ("scoped_identifier", "identifier"):
                    return _text(grandchild)
    return None


def _module_fqn(path: Path, repo_root: Path, ext: str, root: Node) -> str:
    rel = path.relative_to(repo_root)
    if ext == ".py":
        parts = list(rel.parts)
        if parts[-1] == "__init__.py":
            parts = parts[:-1]
        else:
            parts[-1] = parts[-1][: -len(ext)]
        return ".".join(parts) if parts else rel.stem
    if ext == ".java":
        package = _find_java_package(root)
        return package if package else rel.stem
    rel_no_ext = str(rel)[: -len(ext)]
    return rel_no_ext.replace("\\", "/")


def _extract(root: Node, ext: str, module_fqn: str, file_path: str) -> tuple[list[SymbolInfo], list[str]]:
    symbols: list[SymbolInfo] = []
    imports: list[str] = []
    func_types = FUNC_TYPES.get(ext, set())
    class_types = CLASS_TYPES.get(ext, set())
    call_types = CALL_TYPES.get(ext, set())
    import_types = IMPORT_TYPES.get(ext, set())

    def visit(node: Node, class_stack: list[SymbolInfo], func_stack: list[SymbolInfo]) -> None:
        ntype = node.type

        if ntype in import_types:
            imports.append(_text(node).strip())
            return

        if ntype in class_types:
            name = _node_name(node)
            if name:
                parent = class_stack[-1] if class_stack else None
                fqn = f"{parent.fqn}.{name}" if parent else f"{module_fqn}.{name}"
                sym = SymbolInfo(
                    fqn=fqn,
                    file_path=file_path,
                    node_type="class",
                    start_line=node.start_point[0] + 1,
                    parent_fqn=parent.fqn if parent else None,
                    source_snippet=_text(node)[:512],
                )
                symbols.append(sym)
                for child in node.children:
                    visit(child, class_stack + [sym], func_stack)
                return

        if ntype in func_types:
            name = _node_name(node)
            if name:
                parent_class = class_stack[-1] if class_stack else None
                node_type: Literal["function", "method"] = "method" if parent_class else "function"
                fqn = f"{parent_class.fqn}.{name}" if parent_class else f"{module_fqn}.{name}"
                sym = SymbolInfo(
                    fqn=fqn,
                    file_path=file_path,
                    node_type=node_type,
                    start_line=node.start_point[0] + 1,
                    parent_fqn=parent_class.fqn if parent_class else None,
                    source_snippet=_text(node)[:512],
                )
                symbols.append(sym)
                for child in node.children:
                    visit(child, class_stack, func_stack + [sym])
                return

        if ntype in call_types and func_stack:
            target = _call_target_name(node)
            if target:
                func_stack[-1].call_targets.append(target)

        for child in node.children:
            visit(child, class_stack, func_stack)

    visit(root, [], [])
    return symbols, imports


class ASTParser:
    def __init__(self) -> None:
        self.parsers: dict[str, Parser] = {ext: Parser(lang) for ext, lang in LANGUAGES.items()}

    def parse_file(self, path: Path, repo_root: Path, source: bytes) -> Optional[ParsedFile]:
        ext = path.suffix
        if ext not in self.parsers or len(source) > MAX_FILE_BYTES:
            return None

        parser = self.parsers[ext]
        tree = parser.parse(source)
        has_error = tree.root_node.has_error
        rel_path = str(path.relative_to(repo_root)).replace("\\", "/")
        module_fqn = _module_fqn(path, repo_root, ext, tree.root_node)

        try:
            symbols, imports = _extract(tree.root_node, ext, module_fqn, rel_path)
        except Exception:
            logger.debug("extraction failed on %s", rel_path, exc_info=True)
            symbols, imports = [], []

        return ParsedFile(
            path=rel_path,
            language=ext.lstrip("."),
            module_fqn=module_fqn,
            symbols=symbols,
            imports=imports,
            has_error=has_error,
            line_count=source.count(b"\n") + 1,
        )


def collect_fqns(parsed_files: list[ParsedFile]) -> dict[str, SymbolInfo]:
    fqn_map: dict[str, SymbolInfo] = {}
    for pf in parsed_files:
        for sym in pf.symbols:
            fqn_map[sym.fqn] = sym
    return fqn_map


def resolve_call(
    raw: str, caller: SymbolInfo, file: ParsedFile, fqn_map: dict[str, SymbolInfo]
) -> Optional[str]:
    local_fqn = f"{file.module_fqn}.{raw}"
    if local_fqn in fqn_map:
        return local_fqn

    if caller.parent_fqn:
        method_fqn = f"{caller.parent_fqn}.{raw}"
        if method_fqn in fqn_map:
            return method_fqn

    candidates = [fqn for fqn in fqn_map if fqn.rsplit(".", 1)[-1] == raw or fqn.rsplit("/", 1)[-1] == raw]
    if not candidates:
        return None

    for imp in file.imports:
        if raw in imp:
            for cand in candidates:
                if fqn_map[cand].file_path != file.path:
                    return cand
    return None


def resolve_calls(parsed_files: list[ParsedFile], fqn_map: dict[str, SymbolInfo]) -> list[tuple[str, str]]:
    edges: list[tuple[str, str]] = []
    for pf in parsed_files:
        for sym in pf.symbols:
            if sym.node_type == "class":
                continue
            for raw in sym.call_targets:
                target = resolve_call(raw, sym, pf, fqn_map)
                if target and target != sym.fqn:
                    edges.append((sym.fqn, target))
                else:
                    logger.debug("unresolvable call raw=%s caller=%s reason=unresolvable", raw, sym.fqn)
    return edges


async def parse_repository(
    repo_path: Path,
) -> tuple[list[ParsedFile], dict[str, SymbolInfo], list[tuple[str, str]]]:
    parser = ASTParser()
    candidates: list[Path] = []
    for p in repo_path.rglob("*"):
        if not p.is_file() or p.suffix not in LANGUAGES:
            continue
        rel_parts = p.relative_to(repo_path).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        candidates.append(p)

    loop = asyncio.get_running_loop()
    parsed_files: list[ParsedFile] = []
    for p in candidates:
        try:
            source = p.read_bytes()
        except OSError:
            continue
        result = await loop.run_in_executor(None, parser.parse_file, p, repo_path, source)
        if result is not None:
            parsed_files.append(result)

    fqn_map = collect_fqns(parsed_files)
    edges = resolve_calls(parsed_files, fqn_map)
    return parsed_files, fqn_map, edges
