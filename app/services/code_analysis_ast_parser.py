from __future__ import annotations

import ast
from typing import Protocol

from app.schemas.code_analysis import ModuleStructure, SourceFile, SupportedLanguage
from app.schemas.code_analysis.source import SourceLocation
from app.schemas.code_analysis.structure import (
    ClassStructure,
    FunctionCall,
    FunctionSignature,
    FunctionStructure,
    ImportStatement,
    Parameter,
)


class LanguageAstParser(Protocol):
    def parse(self, source_file: SourceFile) -> ModuleStructure: ...


def _location(file_path: str, node: ast.AST) -> SourceLocation:
    start_line = getattr(node, "lineno", 1) or 1
    end_line = getattr(node, "end_lineno", start_line) or start_line
    return SourceLocation(file_path=file_path, start_line=start_line, end_line=end_line)


def _expr_name(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _expr_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    if isinstance(node, ast.Constant):
        return repr(node.value)
    return ast.unparse(node) if hasattr(ast, "unparse") else type(node).__name__


def _extract_calls(body: list[ast.stmt], file_path: str) -> list[FunctionCall]:
    calls: list[FunctionCall] = []
    for stmt in body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Call):
                callee = _expr_name(node.func) or "<call>"
                arg_count = len(node.args) + len(node.keywords)
                calls.append(
                    FunctionCall(
                        callee_name=callee,
                        argument_count=arg_count,
                        location=_location(file_path, node),
                    )
                )
    return calls


def _build_signature(
    args: ast.arguments, *, returns: ast.AST | None, is_async: bool
) -> FunctionSignature:
    params: list[Parameter] = []

    pos_args = list(args.posonlyargs) + list(args.args)
    defaults = list(args.defaults)
    default_offset = len(pos_args) - len(defaults)

    for idx, arg in enumerate(pos_args):
        default_expr = defaults[idx - default_offset] if idx >= default_offset else None
        params.append(
            Parameter(
                name=arg.arg,
                type_annotation=_expr_name(arg.annotation),
                default_value=_expr_name(default_expr),
            )
        )

    if args.vararg is not None:
        params.append(
            Parameter(
                name=args.vararg.arg,
                type_annotation=_expr_name(args.vararg.annotation),
                is_variadic=True,
            )
        )

    for arg, kw_default in zip(args.kwonlyargs, args.kw_defaults, strict=False):
        params.append(
            Parameter(
                name=arg.arg,
                type_annotation=_expr_name(arg.annotation),
                default_value=_expr_name(kw_default),
            )
        )

    if args.kwarg is not None:
        params.append(
            Parameter(
                name=args.kwarg.arg,
                type_annotation=_expr_name(args.kwarg.annotation),
                is_keyword_variadic=True,
            )
        )

    return FunctionSignature(
        parameters=params,
        return_type=_expr_name(returns),
        is_async=is_async,
    )


def _build_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    *,
    file_path: str,
    parent_qualname: str | None = None,
    is_method: bool = False,
) -> FunctionStructure:
    qualified_name = f"{parent_qualname}.{node.name}" if parent_qualname else node.name
    decorators = [d for d in (_expr_name(dec) for dec in node.decorator_list) if d]
    return FunctionStructure(
        name=node.name,
        qualified_name=qualified_name,
        signature=_build_signature(
            node.args, returns=node.returns, is_async=isinstance(node, ast.AsyncFunctionDef)
        ),
        decorators=decorators,
        docstring=ast.get_docstring(node),
        calls=_extract_calls(node.body, file_path),
        is_method=is_method,
        location=_location(file_path, node),
    )


class FallbackAstParser:
    def parse(self, source_file: SourceFile) -> ModuleStructure:
        return ModuleStructure(
            file_path=source_file.file_path,
            commit_sha=source_file.commit_sha,
            language=source_file.language,
        )


class PythonAstParser:
    def parse(self, source_file: SourceFile) -> ModuleStructure:
        if source_file.content is None:
            return FallbackAstParser().parse(source_file)

        try:
            tree = ast.parse(source_file.content, filename=source_file.file_path)
        except SyntaxError:
            return FallbackAstParser().parse(source_file)

        imports: list[ImportStatement] = []
        classes: list[ClassStructure] = []
        functions: list[FunctionStructure] = []

        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(
                        ImportStatement(
                            module=alias.name,
                            names=[alias.name],
                            alias=alias.asname,
                            is_relative=False,
                            location=_location(source_file.file_path, node),
                        )
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                imports.append(
                    ImportStatement(
                        module=module,
                        names=[alias.name for alias in node.names],
                        alias=node.names[0].asname if len(node.names) == 1 else None,
                        is_relative=node.level > 0,
                        location=_location(source_file.file_path, node),
                    )
                )
            elif isinstance(node, ast.ClassDef):
                bases = [b for b in (_expr_name(base) for base in node.bases) if b]
                decorators = [d for d in (_expr_name(dec) for dec in node.decorator_list) if d]
                methods: list[FunctionStructure] = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods.append(
                            _build_function(
                                item,
                                file_path=source_file.file_path,
                                parent_qualname=node.name,
                                is_method=True,
                            )
                        )
                classes.append(
                    ClassStructure(
                        name=node.name,
                        qualified_name=node.name,
                        base_classes=bases,
                        decorators=decorators,
                        methods=methods,
                        docstring=ast.get_docstring(node),
                        location=_location(source_file.file_path, node),
                    )
                )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(
                    _build_function(
                        node,
                        file_path=source_file.file_path,
                        is_method=False,
                    )
                )

        line_count = source_file.content.count("\n") + (1 if source_file.content else 0)
        module_loc = SourceLocation(
            file_path=source_file.file_path,
            start_line=1,
            end_line=max(1, line_count),
        )
        calls = _extract_calls(tree.body, source_file.file_path)

        return ModuleStructure(
            file_path=source_file.file_path,
            commit_sha=source_file.commit_sha,
            language=source_file.language,
            imports=imports,
            classes=classes,
            functions=functions,
            calls=calls,
            location=module_loc,
        )


class AstParserRegistry:
    def __init__(self, fallback: LanguageAstParser | None = None) -> None:
        self._parsers: dict[SupportedLanguage, LanguageAstParser] = {}
        self._fallback: LanguageAstParser = fallback or FallbackAstParser()

    def register(self, language: SupportedLanguage, parser: LanguageAstParser) -> None:
        self._parsers[language] = parser

    def parse(self, source_file: SourceFile) -> ModuleStructure:
        parser = self._parsers.get(source_file.language, self._fallback)
        return parser.parse(source_file)


def build_default_parser_registry() -> AstParserRegistry:
    registry = AstParserRegistry()
    registry.register(SupportedLanguage.PYTHON, PythonAstParser())
    return registry
