"""Compare Python structures from two revisions of a source file."""

import ast
import copy
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import TypeVar

from app.schemas.code_analysis import (
    AnalysisDiagnostic,
    ChangeType,
    ClassStructure,
    CodeChange,
    DiagnosticSeverity,
    Evidence,
    FunctionStructure,
    ImportStatement,
    ModuleStructure,
    SourceFile,
    SourceRetrievalResult,
    SourceRetrievalStatus,
    SupportedLanguage,
    SymbolKind,
)

from .python_ast_parser import PythonASTParser

Element = TypeVar("Element", ClassStructure, FunctionStructure, ImportStatement)


def _body_fingerprints(source: SourceFile | None) -> dict[str, str]:
    """Capture function bodies across control flow without crossing definition scopes."""
    if source is None or source.content is None:
        return {}
    try:
        tree = ast.parse(source.content)
    except SyntaxError:
        return {}
    fingerprints = {}
    parser = PythonASTParser()

    class RemoveDefinitions(ast.NodeTransformer):
        def visit_FunctionDef(self, node):
            return None

        visit_AsyncFunctionDef = visit_FunctionDef
        visit_ClassDef = visit_FunctionDef

    def visit(nodes: list[ast.stmt], prefix: str = "") -> None:
        for node in parser._collect_scope_definitions(nodes):
            name = f"{prefix}.{node.name}" if prefix else node.name
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                body = RemoveDefinitions().visit(
                    ast.Module(body=copy.deepcopy(node.body), type_ignores=[])
                )
                fingerprints[name] = ast.dump(body)
            visit(node.body, name)

    visit(tree.body)
    return fingerprints


def _import_key(item: ImportStatement) -> tuple:
    """Identify the import origin independently of aliases and imported symbols."""
    if item.is_from_import:
        return (True, item.relative_level, item.module)
    return (False, tuple(sorted({name.name for name in item.names})))


def _import_properties(item: ImportStatement) -> tuple:
    return tuple(
        (name.name, name.alias)
        for name in sorted(item.names, key=lambda value: (value.name, value.alias or ""))
    )


def _call_key(call) -> tuple:
    return (call.callee_name, call.call_expression, call.resolved_target, call.argument_count)


class StructuralChangeDetector:
    """Match symbols by qualified name and report structural differences."""

    STAGE = "structural_change_detector"

    def __init__(self, parser: PythonASTParser | None = None) -> None:
        self.parser = parser or PythonASTParser()
        self.diagnostics: list[AnalysisDiagnostic] = []

    def detect_retrieved(
        self, result: SourceRetrievalResult, include_unchanged: bool = False
    ) -> tuple[list[CodeChange], list[AnalysisDiagnostic]]:
        """Parse retrieved revisions, rejecting incomplete or invalid comparisons."""
        diagnostics = []
        if (
            result.language != SupportedLanguage.PYTHON
            or result.status == SourceRetrievalStatus.SKIPPED
        ):
            return [], diagnostics
        if result.status != SourceRetrievalStatus.COMPLETE:
            return [], [self._diagnostic(result.file_path, "Source retrieval was incomplete.")]
        if result.change_type in (ChangeType.MODIFIED, ChangeType.UNCHANGED) and (
            result.base_source is None or result.head_source is None
        ):
            return [], [self._diagnostic(result.file_path, "Both source revisions are required.")]
        if result.change_type == ChangeType.ADDED and result.head_source is None:
            return [], [self._diagnostic(result.file_path, "Added file source is unavailable.")]
        if result.change_type == ChangeType.DELETED and result.base_source is None:
            return [], [self._diagnostic(result.file_path, "Deleted file source is unavailable.")]
        before = after = None
        if result.base_source is not None:
            before, errors = self.parser.parse(result.base_source)
            diagnostics.extend(errors)
        if result.head_source is not None:
            after, errors = self.parser.parse(result.head_source)
            diagnostics.extend(errors)
        if (result.base_source is not None and before is None) or (
            result.head_source is not None and after is None
        ):
            return [], diagnostics
        changes = self.detect(
            before,
            after,
            result.base_source,
            result.head_source,
            include_unchanged=include_unchanged,
            file_change_type=result.change_type,
            previous_file_path=result.previous_file_path,
        )
        return changes, diagnostics + self.diagnostics

    def detect(
        self,
        before: ModuleStructure | None,
        after: ModuleStructure | None,
        base_source: SourceFile | None = None,
        head_source: SourceFile | None = None,
        *,
        include_unchanged: bool = False,
        file_change_type: ChangeType | None = None,
        previous_file_path: str | None = None,
    ) -> list[CodeChange]:
        """Compare revisions. Include unchanged symbols when requested.

        Body comparison requires both source files; parsed-only calls receive a warning.
        """
        self.diagnostics = []
        if before is None and after is None:
            return []
        path = after.file_path if after else before.file_path
        changes = []
        if (
            before is None
            or after is None
            or before.file_path != after.file_path
            or previous_file_path
            or file_change_type == ChangeType.MODIFIED
        ):
            kind = file_change_type or self._type(before, after)
            details = (
                ["File renamed from " + (previous_file_path or before.file_path) + " to " + path]
                if before and after and (previous_file_path or before.file_path != path)
                else [f"File {kind.value}"]
            )
            changes.append(self._change(kind, SymbolKind.FILE, path, path, before, after, details))
        old_bodies = _body_fingerprints(base_source)
        new_bodies = _body_fingerprints(head_source)
        if (
            before is not None
            and after is not None
            and (
                base_source is None
                or head_source is None
                or base_source.content is None
                or head_source.content is None
            )
        ):
            self.diagnostics.append(
                AnalysisDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    message="Function body comparison is unavailable without both source contents.",
                    stage=self.STAGE,
                    file_path=path,
                )
            )
        self._compare_imports(
            before.imports if before else [],
            after.imports if after else [],
            path,
            changes,
            include_unchanged,
        )
        self._compare_scope(
            before.classes if before else [],
            after.classes if after else [],
            before.functions if before else [],
            after.functions if after else [],
            path,
            changes,
            old_bodies,
            new_bodies,
            include_unchanged,
        )
        return changes

    def _compare_scope(
        self,
        old_classes,
        new_classes,
        old_functions,
        new_functions,
        path,
        changes,
        old_bodies,
        new_bodies,
        include_unchanged,
    ) -> None:
        for old, new in self._pairs(old_classes, new_classes, lambda item: item.qualified_name):
            details = self._class_details(old, new)
            if old is None or new is None or details or include_unchanged:
                item = new or old
                changes.append(
                    self._change(
                        self._type(old, new)
                        if old is None or new is None or details
                        else ChangeType.UNCHANGED,
                        SymbolKind.CLASS,
                        item.name,
                        path,
                        old,
                        new,
                        details
                        or [
                            f"Class {ChangeType.UNCHANGED.value}"
                            if old is not None and new is not None
                            else f"Class {self._type(old, new).value}"
                        ],
                    )
                )
            self._compare_scope(
                old.nested_classes if old else [],
                new.nested_classes if new else [],
                old.methods if old else [],
                new.methods if new else [],
                path,
                changes,
                old_bodies,
                new_bodies,
                include_unchanged,
            )
        for old, new in self._pairs(old_functions, new_functions, lambda item: item.qualified_name):
            item = new or old
            details = self._function_details(old, new, old_bodies, new_bodies)
            if old is None or new is None or details or include_unchanged:
                kind = SymbolKind.METHOD if item.is_method else SymbolKind.FUNCTION
                change_type = (
                    self._type(old, new)
                    if old is None or new is None or details
                    else ChangeType.UNCHANGED
                )
                changes.append(self._change(change_type, kind, item.name, path, old, new, details))
            self._compare_scope(
                old.nested_classes if old else [],
                new.nested_classes if new else [],
                old.nested_functions if old else [],
                new.nested_functions if new else [],
                path,
                changes,
                old_bodies,
                new_bodies,
                include_unchanged,
            )

    def _compare_imports(self, old, new, path, changes, include_unchanged) -> None:
        """Match identical imports first, then unique overlapping origins."""
        pairs = []
        remaining_old = list(old)
        remaining_new = list(new)
        for item in old:
            matches = [
                candidate
                for candidate in remaining_new
                if _import_key(item) == _import_key(candidate)
                and _import_properties(item) == _import_properties(candidate)
            ]
            if item in remaining_old and len(matches) == 1:
                pairs.append((item, matches[0]))
                remaining_old.remove(item)
                remaining_new.remove(matches[0])
        while remaining_old and remaining_new:
            candidates = {
                id(item): [
                    candidate
                    for candidate in remaining_new
                    if self._import_overlap(item, candidate)
                ]
                for item in remaining_old
            }
            matched = False
            for item in remaining_old:
                options = candidates[id(item)]
                if (
                    len(options) == 1
                    and sum(options[0] in others for others in candidates.values()) == 1
                ):
                    pairs.append((item, options[0]))
                    remaining_old.remove(item)
                    remaining_new.remove(options[0])
                    matched = True
                    break
            if not matched:
                break
        for item in [*remaining_old, *remaining_new]:
            other_side = remaining_new if item in remaining_old else remaining_old
            related = [
                candidate
                for candidate in other_side
                if item.is_from_import
                and candidate.is_from_import
                and item.module == candidate.module
                and item.relative_level == candidate.relative_level
            ]
            if (
                any(self._import_overlap(item, candidate) for candidate in other_side)
                or len(related) > 1
            ):
                self.diagnostics.append(
                    AnalysisDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        message="Ambiguous import match; no speculative relationship was made.",
                        stage=self.STAGE,
                        file_path=path,
                        location=item.location,
                    )
                )
            else:
                pairs.append((item, None) if item in remaining_old else (None, item))
        for before, after in pairs:
            details = []
            if (
                before is not None
                and after is not None
                and _import_properties(before) != _import_properties(after)
            ):
                old_names = {name.name for name in before.names}
                new_names = {name.name for name in after.names}
                details.append(
                    "Imported symbols changed" if old_names != new_names else "Import alias changed"
                )
            if before is None or after is None or details or include_unchanged:
                item = after or before
                change_type = (
                    self._type(before, after)
                    if before is None or after is None or details
                    else ChangeType.UNCHANGED
                )
                changes.append(
                    self._change(
                        change_type,
                        SymbolKind.IMPORT,
                        self._import_name(item),
                        path,
                        before,
                        after,
                        details or [f"Import {change_type.value}"],
                    )
                )

    @staticmethod
    def _import_overlap(before, after) -> bool:
        if before.is_from_import != after.is_from_import:
            return False
        old_names = {name.name for name in before.names}
        new_names = {name.name for name in after.names}
        if before.is_from_import:
            return (
                before.module == after.module
                and before.relative_level == after.relative_level
                and bool(old_names & new_names)
            )
        return bool(old_names & new_names)

    @staticmethod
    def _class_details(old, new) -> list[str]:
        if old is None or new is None:
            return []
        details = []
        if old.base_classes != new.base_classes:
            details.append("Base class changed")
        if old.decorators != new.decorators:
            details.append("Class decorator changed")
        if old.docstring != new.docstring:
            details.append("Class docstring changed")
        old_methods = {method.name: method for method in old.methods}
        new_methods = {method.name: method for method in new.methods}
        for name in sorted(old_methods.keys() - new_methods.keys()):
            details.append(f"Method removed: {name}")
        for name in sorted(new_methods.keys() - old_methods.keys()):
            details.append(f"Method added: {name}")
        for name in sorted(old_methods.keys() & new_methods.keys()):
            if old_methods[name].signature != new_methods[name].signature:
                details.append(f"Method signature changed: {name}")
        return details

    @staticmethod
    def _function_details(old, new, old_bodies, new_bodies) -> list[str]:
        if old is None or new is None:
            return []
        details = []
        old_params = old.signature.parameters
        new_params = new.signature.parameters
        old_names = {parameter.name for parameter in old_params}
        new_names = {parameter.name for parameter in new_params}
        for name in sorted(old_names - new_names):
            details.append(f"Parameter removed or renamed: {name}")
        for name in sorted(new_names - old_names):
            details.append(f"Parameter added or renamed: {name}")
        if old.signature.return_type != new.signature.return_type:
            details.append("Return annotation changed")
        if old.signature.is_async != new.signature.is_async:
            details.append("Async status changed")
        if old.signature.parameters != new.signature.parameters and not (old_names ^ new_names):
            details.append("Parameter default, annotation, kind or order changed")
        if old.decorators != new.decorators:
            details.append("Function decorator changed")
        if old.docstring != new.docstring:
            details.append("Function docstring changed")
        if Counter(map(_call_key, old.calls)) != Counter(map(_call_key, new.calls)):
            details.append("Function calls changed")
        name = old.qualified_name
        if name in old_bodies and name in new_bodies and old_bodies[name] != new_bodies[name]:
            details.append("Function body modified")
        return details

    def _pairs(self, old: list[Element], new: list[Element], key: Callable[[Element], object]):
        """Pair unique keys and report ambiguous duplicate identities."""
        old_groups = defaultdict(list)
        new_groups = defaultdict(list)
        for item in old:
            old_groups[key(item)].append(item)
        for item in new:
            new_groups[key(item)].append(item)
        for identity in dict.fromkeys([*old_groups, *new_groups]):
            left, right = old_groups[identity], new_groups[identity]
            if len(left) == len(right) == 1:
                yield left[0], right[0]
            elif not left:
                yield from ((None, item) for item in right)
            elif not right:
                yield from ((item, None) for item in left)
            else:
                item = (right or left)[0]
                self.diagnostics.append(
                    AnalysisDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        message=f"Ambiguous duplicate symbol identity: {identity!r}.",
                        stage=self.STAGE,
                        file_path=item.location.file_path,
                        location=item.location,
                    )
                )

    @staticmethod
    def _type(before, after) -> ChangeType:
        if before is None:
            return ChangeType.ADDED
        if after is None:
            return ChangeType.DELETED
        return ChangeType.MODIFIED

    @staticmethod
    def _import_name(item: ImportStatement) -> str:
        names = ", ".join(name.name for name in item.names)
        return f"{'.' * item.relative_level}{item.module}.{names}" if item.is_from_import else names

    @staticmethod
    def _change(kind, symbol_kind, name, path, before, after, details=None) -> CodeChange:
        old_location = before.location if before is not None else None
        new_location = after.location if after is not None else None
        snippet = None
        if before is not None and after is not None:
            if symbol_kind in (SymbolKind.FUNCTION, SymbolKind.METHOD):
                snippet = (
                    f"before signature: {before.signature.model_dump()}\n"
                    f"after signature: {after.signature.model_dump()}"
                )
            elif symbol_kind == SymbolKind.CLASS:
                snippet = f"before bases: {before.base_classes}\nafter bases: {after.base_classes}"
            elif symbol_kind == SymbolKind.IMPORT:
                snippet = (
                    f"before names: {_import_properties(before)}\n"
                    f"after names: {_import_properties(after)}"
                )
        return CodeChange(
            change_type=kind,
            symbol_kind=symbol_kind,
            symbol_name=name,
            qualified_name=getattr(after or before, "qualified_name", None),
            file_path=path,
            summary="; ".join(details) if details else f"{symbol_kind.value} {kind.value}: {name}",
            before=before,
            after=after,
            before_location=old_location,
            after_location=new_location,
            evidence=[
                Evidence(description=detail, location=new_location or old_location, snippet=snippet)
                for detail in (details or [f"{symbol_kind.value} {kind.value}: {name}"])
            ],
        )

    def _diagnostic(self, path: str, message: str) -> AnalysisDiagnostic:
        return AnalysisDiagnostic(
            severity=DiagnosticSeverity.ERROR,
            message=message,
            stage=self.STAGE,
            file_path=path,
        )
