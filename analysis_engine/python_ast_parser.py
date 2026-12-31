"""Python source-code parser based on Python's built-in AST module."""

import ast
from pathlib import PurePosixPath

from app.schemas.code_analysis import (
    AnalysisDiagnostic,
    ClassStructure,
    DiagnosticSeverity,
    FunctionCall,
    FunctionSignature,
    FunctionStructure,
    ImportedName,
    ImportStatement,
    ModuleStructure,
    Parameter,
    ParameterKind,
    SourceFile,
    SourceLocation,
    SupportedLanguage,
)


class PythonASTParser:
    """Parse Python source code into the common code-analysis representation."""

    STAGE = "python_ast_parser"

    def parse(
        self,
        source_file: SourceFile,
    ) -> tuple[ModuleStructure | None, list[AnalysisDiagnostic]]:
        """Parse a Python source file and return its structure and diagnostics."""

        diagnostics: list[AnalysisDiagnostic] = []

        if source_file.language != SupportedLanguage.PYTHON:
            diagnostics.append(
                AnalysisDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    message=(
                        f"Unsupported language: {source_file.language}. "
                        "Python source code is required."
                    ),
                    stage=self.STAGE,
                    file_path=source_file.file_path,
                )
            )
            return None, diagnostics

        if source_file.content is None:
            diagnostics.append(
                AnalysisDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    message="Source content is unavailable for parsing.",
                    stage=self.STAGE,
                    file_path=source_file.file_path,
                )
            )
            return None, diagnostics

        try:
            tree = ast.parse(
                source=source_file.content,
                filename=source_file.file_path,
                mode="exec",
                type_comments=True,
            )
            if not tree.body:
                diagnostics.append(
                    AnalysisDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        message=(
                            "Source file contains no Python statements. "
                            "It may be empty or contain only comments."
                        ),
                        stage=self.STAGE,
                        file_path=source_file.file_path,
                    )
                )
        except SyntaxError as error:
            location = self._create_error_location(
                source_file,
                error,
            )

            message = f"Python syntax error: {error.msg}"

            if error.lineno is not None:
                message += f" (line {error.lineno}"

                if error.offset is not None:
                    message += f", column {error.offset}"

                message += ")"

            diagnostics.append(
                AnalysisDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    message=message,
                    stage=self.STAGE,
                    file_path=source_file.file_path,
                    location=location,
                )
            )

            return None, diagnostics

        module = self._create_module_structure(source_file, tree)

        return module, diagnostics

    # ------------------------------------------------------------------
    # Function-call extraction
    # ------------------------------------------------------------------

    def _extract_module_calls(
        self,
        tree: ast.Module,
        file_path: str,
        source_lines: list[str],
    ) -> list[FunctionCall]:
        """Extract calls made directly at module level."""

        return self._extract_calls(
            nodes=tree.body,
            file_path=file_path,
            enclosing_function=None,
            source_lines=source_lines,
        )

    def _extract_calls(
        self,
        nodes: list[ast.stmt],
        file_path: str,
        enclosing_function: str | None,
        source_lines: list[str],
    ) -> list[FunctionCall]:
        """Extract function and method calls without crossing scope boundaries."""

        calls: list[FunctionCall] = []

        class CallVisitor(ast.NodeVisitor):
            """Visit calls while excluding nested function and class scopes."""

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                return

            def visit_AsyncFunctionDef(
                self,
                node: ast.AsyncFunctionDef,
            ) -> None:
                return

            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                return

            def visit_Call(self, node: ast.Call) -> None:
                calls.append(
                    FunctionCall(
                        callee_name=ast.unparse(node.func),
                        call_expression=ast.unparse(node),
                        argument_count=len(node.args) + len(node.keywords),
                        enclosing_function=enclosing_function,
                        location=parser._create_node_location(
                            node,
                            file_path,
                            source_lines,
                        ),
                    )
                )

                self.generic_visit(node)

        parser = self

        visitor = CallVisitor()

        for node in nodes:
            visitor.visit(node)

        return calls

    # ------------------------------------------------------------------
    # Module extraction
    # ------------------------------------------------------------------

    def _create_module_structure(
        self,
        source_file: SourceFile,
        tree: ast.Module,
    ) -> ModuleStructure:
        """Create the module representation from an AST."""

        source_lines = source_file.content.splitlines() if source_file.content else []
        end_line = max(1, len(source_lines))

        module_path = PurePosixPath(source_file.file_path)
        module_name = module_path.stem

        if module_name == "__init__":
            module_name = module_path.parent.name or "__init__"

        return ModuleStructure(
            name=module_name,
            file_path=source_file.file_path,
            commit_sha=source_file.commit_sha,
            language=SupportedLanguage.PYTHON,
            docstring=ast.get_docstring(tree),
            imports=self._extract_imports(tree, source_file.file_path, source_lines),
            classes=self._extract_classes(tree, source_file.file_path, source_lines),
            functions=self._extract_functions(tree, source_file.file_path, source_lines),
            calls=self._extract_module_calls(tree, source_file.file_path, source_lines),
            location=SourceLocation(
                file_path=source_file.file_path,
                start_line=1,
                end_line=end_line,
            ),
        )

    # ------------------------------------------------------------------
    # Import extraction
    # ------------------------------------------------------------------

    def _extract_imports(
        self,
        tree: ast.Module,
        file_path: str,
        source_lines: list[str],
    ) -> list[ImportStatement]:
        """Extract module-level import statements from the AST."""

        imports: list[ImportStatement] = []

        for node in tree.body:
            if isinstance(node, ast.Import):
                imports.append(self._parse_import(node, file_path, source_lines))

            elif isinstance(node, ast.ImportFrom):
                imports.append(self._parse_import_from(node, file_path, source_lines))

        return imports

    def _parse_import(
        self,
        node: ast.Import,
        file_path: str,
        source_lines: list[str],
    ) -> ImportStatement:
        """Convert an ast.Import node into the common import contract."""

        imported_names = [
            ImportedName(
                name=alias.name,
                alias=alias.asname,
            )
            for alias in node.names
        ]

        return ImportStatement(
            names=imported_names,
            is_from_import=False,
            relative_level=0,
            location=self._create_node_location(node, file_path, source_lines),
        )

    def _parse_import_from(
        self,
        node: ast.ImportFrom,
        file_path: str,
        source_lines: list[str],
    ) -> ImportStatement:
        """Convert an ast.ImportFrom node into the common import contract."""

        imported_names = [
            ImportedName(
                name=alias.name,
                alias=alias.asname,
            )
            for alias in node.names
        ]

        return ImportStatement(
            module=node.module or "",
            names=imported_names,
            is_from_import=True,
            relative_level=node.level,
            location=self._create_node_location(node, file_path, source_lines),
        )

    # ------------------------------------------------------------------
    # Function extraction
    # ------------------------------------------------------------------

    def _extract_functions(
        self,
        tree: ast.Module,
        file_path: str,
        source_lines: list[str],
    ) -> list[FunctionStructure]:
        """Extract top-level functions from a Python module."""

        functions: list[FunctionStructure] = []

        definitions = self._collect_scope_definitions(tree.body)

        for node in definitions:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(
                    self._parse_function(
                        node=node,
                        file_path=file_path,
                        source_lines=source_lines,
                    )
                )

        return functions

    def _parse_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        file_path: str,
        source_lines: list[str],
        parent_name: str | None = None,
        is_method: bool = False,
    ) -> FunctionStructure:
        """Convert a function AST node into the common function contract."""

        qualified_name = f"{parent_name}.{node.name}" if parent_name else node.name

        definitions = self._collect_scope_definitions(node.body)

        nested_functions = [
            self._parse_function(
                node=child,
                file_path=file_path,
                parent_name=qualified_name,
                source_lines=source_lines,
            )
            for child in definitions
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        nested_classes = [
            self._parse_class(
                node=child,
                file_path=file_path,
                parent_name=qualified_name,
                source_lines=source_lines,
            )
            for child in definitions
            if isinstance(child, ast.ClassDef)
        ]

        return FunctionStructure(
            name=node.name,
            qualified_name=qualified_name,
            nested_classes=nested_classes,
            signature=FunctionSignature(
                parameters=self._extract_parameters(node.args),
                return_type=(ast.unparse(node.returns) if node.returns is not None else None),
                is_async=isinstance(node, ast.AsyncFunctionDef),
            ),
            decorators=[ast.unparse(decorator) for decorator in node.decorator_list],
            docstring=ast.get_docstring(node),
            calls=self._extract_calls(
                nodes=node.body,
                file_path=file_path,
                enclosing_function=qualified_name,
                source_lines=source_lines,
            ),
            nested_functions=nested_functions,
            is_method=is_method,
            location=self._create_node_location(node, file_path, source_lines),
        )

    def _extract_parameters(
        self,
        arguments: ast.arguments,
    ) -> list[Parameter]:
        """Extract all function parameters with their kinds and defaults."""

        parameters: list[Parameter] = []

        positional_arguments = arguments.posonlyargs + arguments.args
        default_offset = len(positional_arguments) - len(arguments.defaults)

        for index, argument in enumerate(positional_arguments):
            if index < len(arguments.posonlyargs):
                kind = ParameterKind.POSITIONAL_ONLY
            else:
                kind = ParameterKind.POSITIONAL_OR_KEYWORD

            default_index = index - default_offset

            default_value = (
                ast.unparse(arguments.defaults[default_index]) if default_index >= 0 else None
            )

            parameters.append(
                self._create_parameter(
                    argument=argument,
                    kind=kind,
                    default_value=default_value,
                )
            )

        if arguments.vararg is not None:
            parameters.append(
                self._create_parameter(
                    argument=arguments.vararg,
                    kind=ParameterKind.VAR_POSITIONAL,
                )
            )

        for argument, default in zip(
            arguments.kwonlyargs,
            arguments.kw_defaults,
            strict=True,
        ):
            parameters.append(
                self._create_parameter(
                    argument=argument,
                    kind=ParameterKind.KEYWORD_ONLY,
                    default_value=(ast.unparse(default) if default is not None else None),
                )
            )

        if arguments.kwarg is not None:
            parameters.append(
                self._create_parameter(
                    argument=arguments.kwarg,
                    kind=ParameterKind.VAR_KEYWORD,
                )
            )

        return parameters

    def _create_parameter(
        self,
        argument: ast.arg,
        kind: ParameterKind,
        default_value: str | None = None,
    ) -> Parameter:
        """Convert an AST argument into the common parameter contract."""

        return Parameter(
            name=argument.arg,
            kind=kind,
            type_annotation=(
                ast.unparse(argument.annotation) if argument.annotation is not None else None
            ),
            default_value=default_value,
        )

    # ------------------------------------------------------------------
    # Class extraction
    # ------------------------------------------------------------------

    def _extract_classes(
        self,
        tree: ast.Module,
        file_path: str,
        source_lines: list[str],
    ) -> list[ClassStructure]:
        """Extract top-level classes from a Python module."""

        classes: list[ClassStructure] = []

        definitions = self._collect_scope_definitions(tree.body)

        for node in definitions:
            if isinstance(node, ast.ClassDef):
                classes.append(
                    self._parse_class(
                        node=node,
                        file_path=file_path,
                        source_lines=source_lines,
                    )
                )

        return classes

    def _parse_class(
        self,
        node: ast.ClassDef,
        file_path: str,
        source_lines: list[str],
        parent_name: str | None = None,
    ) -> ClassStructure:
        """Convert a class AST node into the common class contract."""

        qualified_name = f"{parent_name}.{node.name}" if parent_name else node.name

        definitions = self._collect_scope_definitions(node.body)

        methods = [
            self._parse_function(
                node=child,
                file_path=file_path,
                parent_name=qualified_name,
                is_method=True,
                source_lines=source_lines,
            )
            for child in definitions
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        nested_classes = [
            self._parse_class(
                node=child,
                file_path=file_path,
                parent_name=qualified_name,
                source_lines=source_lines,
            )
            for child in definitions
            if isinstance(child, ast.ClassDef)
        ]

        return ClassStructure(
            name=node.name,
            qualified_name=qualified_name,
            base_classes=[ast.unparse(base) for base in node.bases],
            decorators=[ast.unparse(decorator) for decorator in node.decorator_list],
            methods=methods,
            nested_classes=nested_classes,
            docstring=ast.get_docstring(node),
            location=self._create_node_location(node, file_path, source_lines),
            extra={
                "keywords": {
                    keyword.arg: ast.unparse(keyword.value)
                    for keyword in node.keywords
                    if keyword.arg is not None
                }
            },
        )

    @staticmethod
    def _convert_utf8_offset(line: str, byte_offset: int) -> int:
        """Convert a UTF-8 byte offset into a Unicode character offset."""
        encoded_line = line.encode("utf-8")
        prefix = encoded_line[:byte_offset]

        return len(prefix.decode("utf-8"))

    # ------------------------------------------------------------------
    # Source location helpers
    # ------------------------------------------------------------------

    def _create_node_location(
        self,
        node: ast.AST,
        file_path: str,
        source_lines: list[str],
    ) -> SourceLocation:
        """Create a source location using zero-based character offsets."""

        start_line = node.lineno
        end_line = node.end_lineno or node.lineno

        start_column = node.col_offset
        end_column = node.end_col_offset

        if start_column is not None:
            start_column = self._convert_utf8_offset(
                source_lines[start_line - 1],
                start_column,
            )

        if end_column is not None:
            end_column = self._convert_utf8_offset(
                source_lines[end_line - 1],
                end_column,
            )

        return SourceLocation(
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
            start_column=start_column,
            end_column=end_column,
        )

    def _create_error_location(
        self,
        source_file: SourceFile,
        error: SyntaxError,
    ) -> SourceLocation | None:
        """Convert a syntax error into a character-based source location."""

        if error.lineno is None:
            return None

        line = max(1, error.lineno)
        end_line = max(line, error.end_lineno or line)

        column = max(0, (error.offset or 1) - 1)

        end_column = max(0, error.end_offset - 1) if error.end_offset is not None else None

        if end_line == line and end_column is not None:
            end_column = max(column, end_column)

        return SourceLocation(
            file_path=source_file.file_path,
            start_line=line,
            end_line=end_line,
            start_column=column,
            end_column=end_column,
        )

    def _collect_scope_definitions(
        self,
        nodes: list[ast.stmt],
    ) -> list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
        """Collect definitions within a scope without crossing nested scopes."""

        definitions: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef] = []

        class DefinitionVisitor(ast.NodeVisitor):
            """Find definitions while preserving their enclosing scope."""

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                definitions.append(node)

            def visit_AsyncFunctionDef(
                self,
                node: ast.AsyncFunctionDef,
            ) -> None:
                definitions.append(node)

            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                definitions.append(node)

        visitor = DefinitionVisitor()

        for node in nodes:
            visitor.visit(node)

        return definitions
