"""Tests for the Python AST parser foundation."""

from analysis_engine.python_ast_parser import PythonASTParser
from app.schemas.code_analysis import (
    DiagnosticSeverity,
    ParameterKind,
    SourceFile,
    SupportedLanguage,
)


def create_source_file(
    content: str | None,
    language: SupportedLanguage = SupportedLanguage.PYTHON,
) -> SourceFile:
    return SourceFile(
        repository_id="repo-123",
        pull_request_id="pr-456",
        commit_sha="abcdef1234567",
        file_path="src/services/user_service.py",
        language=language,
        content=content,
    )


def test_parse_valid_python_source():
    parser = PythonASTParser()
    source_file = create_source_file(
        '"""User service module."""\n\ndef get_user():\n    return None\n'
    )

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert module.name == "user_service"
    assert module.file_path == "src/services/user_service.py"
    assert module.commit_sha == "abcdef1234567"
    assert module.language == SupportedLanguage.PYTHON
    assert module.docstring == "User service module."
    assert diagnostics == []


def test_parse_empty_source():
    parser = PythonASTParser()
    source_file = create_source_file("")

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert module.name == "user_service"
    assert module.functions == []
    assert module.classes == []
    assert module.imports == []
    assert module.calls == []
    assert module.docstring is None
    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.WARNING
    assert "no Python statements" in diagnostics[0].message


def test_parse_invalid_python_syntax():
    parser = PythonASTParser()
    source_file = create_source_file("def calculate_total(\n    return 100\n")

    module, diagnostics = parser.parse(source_file)

    assert module is None
    assert len(diagnostics) == 1

    diagnostic = diagnostics[0]

    assert diagnostic.severity == DiagnosticSeverity.ERROR
    assert diagnostic.stage == "python_ast_parser"
    assert diagnostic.file_path == source_file.file_path
    assert diagnostic.location is not None


def test_parse_unsupported_language():
    parser = PythonASTParser()
    source_file = create_source_file(
        "print('hello')",
        language=SupportedLanguage.UNKNOWN,
    )

    module, diagnostics = parser.parse(source_file)

    assert module is None
    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.ERROR
    assert "Unsupported language" in diagnostics[0].message


def test_parse_unavailable_source_content():
    parser = PythonASTParser()

    source_file = SourceFile(
        repository_id="repo-123",
        pull_request_id="pr-456",
        commit_sha="abcdef1234567",
        file_path="src/services/user_service.py",
        language=SupportedLanguage.PYTHON,
        content_ref="storage://source/user_service.py",
    )

    module, diagnostics = parser.parse(source_file)

    assert module is None
    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.ERROR
    assert "unavailable" in diagnostics[0].message


def test_extract_standard_imports_and_aliases():
    parser = PythonASTParser()
    source_file = create_source_file("import os\nimport pandas as pd\nimport numpy as np\n")

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []
    assert len(module.imports) == 3

    first_import = module.imports[0]
    assert first_import.is_from_import is False
    assert first_import.names[0].name == "os"
    assert first_import.names[0].alias is None

    second_import = module.imports[1]
    assert second_import.names[0].name == "pandas"
    assert second_import.names[0].alias == "pd"

    third_import = module.imports[2]
    assert third_import.names[0].name == "numpy"
    assert third_import.names[0].alias == "np"


def test_extract_from_imports_and_symbol_aliases():
    parser = PythonASTParser()
    source_file = create_source_file("from typing import Optional, List as ListType\n")

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []
    assert len(module.imports) == 1

    import_statement = module.imports[0]

    assert import_statement.module == "typing"
    assert import_statement.is_from_import is True
    assert import_statement.relative_level == 0

    assert import_statement.names[0].name == "Optional"
    assert import_statement.names[0].alias is None

    assert import_statement.names[1].name == "List"
    assert import_statement.names[1].alias == "ListType"


def test_extract_relative_imports():
    parser = PythonASTParser()
    source_file = create_source_file(
        "from .database import Database\nfrom ..utils import helper as utility_helper\n"
    )

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []
    assert len(module.imports) == 2

    first_import = module.imports[0]

    assert first_import.module == "database"
    assert first_import.relative_level == 1
    assert first_import.is_from_import is True
    assert first_import.names[0].name == "Database"

    second_import = module.imports[1]

    assert second_import.module == "utils"
    assert second_import.relative_level == 2
    assert second_import.names[0].name == "helper"
    assert second_import.names[0].alias == "utility_helper"


def test_extract_import_source_locations():
    parser = PythonASTParser()
    source_file = create_source_file(
        "# Standard library\nimport os\n\nfrom typing import Optional\n"
    )

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []
    assert len(module.imports) == 2

    assert module.imports[0].location.start_line == 2
    assert module.imports[0].location.end_line == 2

    assert module.imports[1].location.start_line == 4
    assert module.imports[1].location.end_line == 4


def test_extract_multiple_imported_symbols():
    parser = PythonASTParser()
    source_file = create_source_file("from collections import defaultdict, Counter\n")

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []

    import_statement = module.imports[0]

    assert import_statement.module == "collections"
    assert len(import_statement.names) == 2

    assert import_statement.names[0].name == "defaultdict"
    assert import_statement.names[1].name == "Counter"


def test_extract_multiple_functions():
    parser = PythonASTParser()
    source_file = create_source_file("def get_user():\n    pass\n\ndef create_user():\n    pass\n")

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []
    assert len(module.functions) == 2

    assert module.functions[0].name == "get_user"
    assert module.functions[1].name == "create_user"


def test_extract_function_parameters_and_defaults():
    parser = PythonASTParser()
    source_file = create_source_file("def create_user(name, age=25, active=True):\n    pass\n")

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []

    function = module.functions[0]
    parameters = function.signature.parameters

    assert len(parameters) == 3

    assert parameters[0].name == "name"
    assert parameters[0].default_value is None

    assert parameters[1].name == "age"
    assert parameters[1].default_value == "25"

    assert parameters[2].name == "active"
    assert parameters[2].default_value == "True"


def test_extract_all_parameter_kinds():
    parser = PythonASTParser()
    source_file = create_source_file(
        "def process(a, /, b, *args, active=True, **kwargs):\n    pass\n"
    )

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []

    parameters = module.functions[0].signature.parameters

    assert parameters[0].kind == ParameterKind.POSITIONAL_ONLY
    assert parameters[1].kind == ParameterKind.POSITIONAL_OR_KEYWORD
    assert parameters[2].kind == ParameterKind.VAR_POSITIONAL
    assert parameters[3].kind == ParameterKind.KEYWORD_ONLY
    assert parameters[4].kind == ParameterKind.VAR_KEYWORD

    assert parameters[3].default_value == "True"


def test_extract_function_type_annotations():
    parser = PythonASTParser()
    source_file = create_source_file(
        "def calculate(price: float, quantity: int) -> float:\n    return price * quantity\n"
    )

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []

    function = module.functions[0]

    assert function.signature.parameters[0].type_annotation == "float"
    assert function.signature.parameters[1].type_annotation == "int"
    assert function.signature.return_type == "float"


def test_extract_function_decorators():
    parser = PythonASTParser()
    source_file = create_source_file(
        "@login_required\n@cache(timeout=30)\ndef get_user():\n    pass\n"
    )

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []

    function = module.functions[0]

    assert function.decorators == [
        "login_required",
        "cache(timeout=30)",
    ]


def test_extract_nested_functions():
    parser = PythonASTParser()
    source_file = create_source_file(
        "def outer():\n    def inner():\n        pass\n    return inner()\n"
    )

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []

    assert len(module.functions) == 1

    outer = module.functions[0]

    assert outer.name == "outer"
    assert len(outer.nested_functions) == 1

    inner = outer.nested_functions[0]

    assert inner.name == "inner"
    assert inner.qualified_name == "outer.inner"


def test_extract_async_functions():
    parser = PythonASTParser()
    source_file = create_source_file("async def fetch_user(user_id: int):\n    pass\n")

    module, diagnostics = parser.parse(source_file)

    assert module is not None
    assert diagnostics == []

    function = module.functions[0]

    assert function.name == "fetch_user"
    assert function.signature.is_async is True
    assert function.signature.parameters[0].name == "user_id"


def test_extract_top_level_class():
    source = """
class UserService:
    pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert len(module.classes) == 1
    assert module.classes[0].name == "UserService"
    assert module.classes[0].qualified_name == "UserService"


def test_extract_class_inheritance():
    source = """
class AdminService(BaseService, LoggingMixin):
    pass
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    admin = module.classes[0]

    assert admin.base_classes == ["BaseService", "LoggingMixin"]


def test_extract_class_decorators():
    source = """
@register
@dataclass
class User:
    pass
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    assert module.classes[0].decorators == ["register", "dataclass"]


def test_extract_class_docstring():
    source = '''
class UserService:
    """Handles user operations."""
'''
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    assert module.classes[0].docstring == "Handles user operations."


def test_extract_class_methods():
    source = """
class UserService:
    def create_user(self, name: str) -> bool:
        return True

    async def delete_user(self, user_id: int) -> None:
        pass
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    user_service = module.classes[0]

    assert len(user_service.methods) == 2

    create_user = user_service.methods[0]
    assert create_user.name == "create_user"
    assert create_user.qualified_name == "UserService.create_user"
    assert create_user.is_method is True
    assert create_user.signature.return_type == "bool"

    delete_user = user_service.methods[1]
    assert delete_user.name == "delete_user"
    assert delete_user.is_method is True
    assert delete_user.signature.is_async is True


def test_extract_nested_classes():
    source = """
class Outer:
    class Inner:
        def execute(self):
            pass
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    outer = module.classes[0]
    inner = outer.nested_classes[0]

    assert inner.name == "Inner"
    assert inner.qualified_name == "Outer.Inner"
    assert inner.methods[0].qualified_name == "Outer.Inner.execute"
    assert inner.methods[0].is_method is True


def test_class_and_method_source_locations():
    source = """
class UserService:
    def create_user(self):
        pass
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    user_service = module.classes[0]
    method = user_service.methods[0]

    assert user_service.location.start_line == 2
    assert method.location.start_line == 3


def test_extract_function_calls():
    source = """
def create_user(name):
    validate_user(name)
    save_user(name)
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    function = module.functions[0]

    assert len(function.calls) == 2
    assert function.calls[0].callee_name == "validate_user"
    assert function.calls[0].call_expression == "validate_user(name)"
    assert function.calls[0].argument_count == 1
    assert function.calls[0].enclosing_function == "create_user"

    assert function.calls[1].callee_name == "save_user"


def test_extract_method_calls():
    source = """
class UserService:
    def create_user(self, name):
        self.repository.save(name)
        self.logger.info("User created")
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    method = module.classes[0].methods[0]

    assert len(method.calls) == 2
    assert method.calls[0].callee_name == "self.repository.save"
    assert method.calls[0].call_expression == ("self.repository.save(name)")
    assert method.calls[0].enclosing_function == ("UserService.create_user")


def test_extract_nested_calls():
    source = """
def create_user(user_id):
    result = process(validate_user(user_id))
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    calls = module.functions[0].calls

    assert len(calls) == 2
    assert calls[0].callee_name == "process"
    assert calls[1].callee_name == "validate_user"


def test_extract_module_level_calls():
    source = """
initialize()
load_configuration()

def create_user():
    save_user()
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    assert len(module.calls) == 2
    assert module.calls[0].callee_name == "initialize"
    assert module.calls[1].callee_name == "load_configuration"

    assert len(module.functions[0].calls) == 1
    assert module.functions[0].calls[0].callee_name == "save_user"


def test_nested_function_calls_are_separated():
    source = """
def outer():
    outer_operation()

    def inner():
        inner_operation()
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    outer = module.functions[0]
    inner = outer.nested_functions[0]

    assert len(outer.calls) == 1
    assert outer.calls[0].callee_name == "outer_operation"

    assert len(inner.calls) == 1
    assert inner.calls[0].callee_name == "inner_operation"
    assert inner.calls[0].enclosing_function == "outer.inner"


def test_function_call_source_locations():
    source = """
def create_user():
    validate_user()
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    call = module.functions[0].calls[0]

    assert call.location.start_line == 3
    assert call.location.file_path == ("src/services/user_service.py")


def test_function_call_argument_count():
    source = """
def create_user():
    create_record(1, 2, active=True, name="John")
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    call = module.functions[0].calls[0]

    assert call.argument_count == 4


def test_extract_nested_function_inside_if():
    source = """
def process_order(order):
    if order.is_valid():
        def calculate_total():
            return order.calculate()

        calculate_total()
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    process_order = module.functions[0]

    assert len(process_order.nested_functions) == 1
    assert process_order.nested_functions[0].name == "calculate_total"
    assert process_order.nested_functions[0].qualified_name == "process_order.calculate_total"


def test_extract_nested_function_inside_try():
    source = """
def process_order():
    try:
        def validate_order():
            return True
    except ValueError:
        pass
"""
    parser = PythonASTParser()
    module, _ = parser.parse(create_source_file(source))

    process_order = module.functions[0]

    assert len(process_order.nested_functions) == 1
    assert process_order.nested_functions[0].name == "validate_order"


def test_extract_method_inside_class_conditional():
    source = """
class OrderService:
    if True:
        def process_order(self):
            return True
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    order_service = module.classes[0]

    assert len(order_service.methods) == 1
    assert order_service.methods[0].name == "process_order"
    assert order_service.methods[0].is_method is True


def test_nested_class_inside_function():
    source = """
def create_service():
    class InternalService:
        def execute(self):
            return True
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    create_service = module.functions[0]

    assert len(create_service.nested_classes) == 1

    internal_service = create_service.nested_classes[0]

    assert internal_service.name == "InternalService"
    assert internal_service.qualified_name == ("create_service.InternalService")
    assert internal_service.methods[0].is_method is True


def test_parse_whitespace_only_source():
    parser = PythonASTParser()

    module, diagnostics = parser.parse(create_source_file("   \n\n   "))

    assert module is not None
    assert len(module.functions) == 0
    assert len(module.classes) == 0

    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.WARNING
    assert "no Python statements" in diagnostics[0].message


def test_parse_comment_only_source():
    parser = PythonASTParser()

    module, diagnostics = parser.parse(create_source_file("# This file contains only comments\n"))

    assert module is not None
    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.WARNING


def test_parse_incomplete_function_definition():
    source = """
def create_user(
    name: str
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert module is None
    assert len(diagnostics) == 1

    diagnostic = diagnostics[0]

    assert diagnostic.severity == DiagnosticSeverity.ERROR
    assert "syntax error" in diagnostic.message.lower()
    assert diagnostic.file_path == "src/services/user_service.py"
    assert diagnostic.location is not None


def test_parse_invalid_source_preserves_file_path():
    parser = PythonASTParser()

    module, diagnostics = parser.parse(create_source_file("def invalid(:\n    pass"))

    assert module is None
    assert diagnostics[0].file_path == ("src/services/user_service.py")
    assert diagnostics[0].location is not None


def test_parser_can_process_files_independently():
    parser = PythonASTParser()

    source_files = [
        create_source_file("def valid_function():\n    pass"),
        create_source_file("def invalid(:\n    pass"),
        create_source_file("class ValidClass:\n    pass"),
    ]

    structures = []
    diagnostics = []

    for source_file in source_files:
        module, file_diagnostics = parser.parse(source_file)

        diagnostics.extend(file_diagnostics)

        if module is not None:
            structures.append(module)

    assert len(structures) == 2
    assert len(diagnostics) == 1
    assert diagnostics[0].severity == DiagnosticSeverity.ERROR


def test_extract_property_method():
    source = """
class User:
    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    user_class = module.classes[0]
    method = user_class.methods[0]

    assert method.name == "full_name"
    assert method.decorators == ["property"]
    assert method.signature.return_type == "str"
    assert method.is_method is True


def test_extract_static_method():
    source = """
class UserValidator:
    @staticmethod
    def validate_email(email: str) -> bool:
        return "@" in email
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    method = module.classes[0].methods[0]

    assert method.name == "validate_email"
    assert method.decorators == ["staticmethod"]
    assert method.is_method is True
    assert method.signature.parameters[0].name == "email"


def test_extract_class_method():
    source = """
class User:
    @classmethod
    def create_default(cls):
        return cls()
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    method = module.classes[0].methods[0]

    assert method.name == "create_default"
    assert method.decorators == ["classmethod"]
    assert method.is_method is True
    assert method.signature.parameters[0].name == "cls"


def test_extract_decorator_with_arguments():
    source = """
class UserService:
    @retry(max_attempts=3, delay=2)
    def create_user(self, name: str):
        pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    method = module.classes[0].methods[0]

    assert method.decorators == ["retry(max_attempts=3, delay=2)"]


def test_extract_multiple_method_decorators():
    source = """
class UserService:
    @classmethod
    @cache
    def get_user(cls, user_id: int):
        pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    method = module.classes[0].methods[0]

    assert method.decorators == ["classmethod", "cache"]


def test_extract_property_and_other_methods():
    source = """
class User:
    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):
        self._name = value

    @staticmethod
    def validate(value):
        return bool(value)

    @classmethod
    def create(cls):
        return cls()
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    methods = module.classes[0].methods

    assert len(methods) == 4

    assert methods[0].decorators == ["property"]
    assert methods[1].decorators == ["name.setter"]
    assert methods[2].decorators == ["staticmethod"]
    assert methods[3].decorators == ["classmethod"]

    assert all(method.is_method for method in methods)


def test_extract_complex_type_annotations():
    source = """
from typing import Optional, Union

def process_user(
    user_id: int,
    name: Optional[str] = None,
    metadata: dict[str, Union[str, int]] | None = None,
) -> list[dict[str, str]]:
    return []
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    function = module.functions[0]
    parameters = function.signature.parameters

    assert parameters[0].type_annotation == "int"
    assert parameters[1].type_annotation == "Optional[str]"
    assert parameters[2].type_annotation == ("dict[str, Union[str, int]] | None")
    assert function.signature.return_type == "list[dict[str, str]]"


def test_extract_lambda_invocation():
    source = """
def calculate():
    operation = lambda x, y: x + y
    return operation(10, 20)
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    calls = module.functions[0].calls

    assert len(calls) == 1
    assert calls[0].callee_name == "operation"
    assert calls[0].argument_count == 2


def test_extract_calls_inside_list_comprehension():
    source = """
def get_active_users(users):
    return [
        user.name
        for user in users
        if user.is_active()
    ]
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    calls = module.functions[0].calls

    assert len(calls) == 1
    assert calls[0].callee_name == "user.is_active"


def test_extract_calls_inside_generator_expression():
    source = """
def calculate_total(orders):
    return sum(
        order.amount
        for order in orders
        if order.is_valid()
    )
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    calls = module.functions[0].calls

    assert len(calls) == 2

    callee_names = {call.callee_name for call in calls}

    assert callee_names == {"sum", "order.is_valid"}


def test_extract_starred_call_arguments():
    source = """
def process(items, options):
    execute(*items, **options)
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    call = module.functions[0].calls[0]

    assert call.callee_name == "execute"
    assert call.argument_count == 2


def test_extract_nested_generic_annotations():
    source = """
def process(
    records: dict[str, list[tuple[int, str]]],
) -> tuple[bool, list[str]]:
    return True, []
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    function = module.functions[0]

    assert function.signature.parameters[0].type_annotation == ("dict[str, list[tuple[int, str]]]")
    assert function.signature.return_type == "tuple[bool, list[str]]"


def test_extract_positional_only_parameters():
    source = """
def create_user(user_id, /, name):
    pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    parameters = module.functions[0].signature.parameters

    assert parameters[0].name == "user_id"
    assert parameters[0].kind == ParameterKind.POSITIONAL_ONLY

    assert parameters[1].name == "name"
    assert parameters[1].kind == ParameterKind.POSITIONAL_OR_KEYWORD


def test_extract_keyword_only_parameters():
    source = """
def create_user(name, *, active=True, role="user"):
    pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    parameters = module.functions[0].signature.parameters

    assert parameters[1].name == "active"
    assert parameters[1].kind == ParameterKind.KEYWORD_ONLY
    assert parameters[1].default_value == "True"

    assert parameters[2].name == "role"
    assert parameters[2].kind == ParameterKind.KEYWORD_ONLY
    assert parameters[2].default_value == "'user'"


def test_extract_variadic_parameters():
    source = """
def process(first, *args, timeout=30, **kwargs):
    pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    parameters = module.functions[0].signature.parameters

    assert parameters[1].name == "args"
    assert parameters[1].kind == ParameterKind.VAR_POSITIONAL

    assert parameters[2].name == "timeout"
    assert parameters[2].kind == ParameterKind.KEYWORD_ONLY
    assert parameters[2].default_value == "30"

    assert parameters[3].name == "kwargs"
    assert parameters[3].kind == ParameterKind.VAR_KEYWORD


def test_extract_class_keyword_arguments():
    source = """
class UserService(BaseService, metaclass=ServiceMeta):
    pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    user_service = module.classes[0]

    assert user_service.base_classes == ["BaseService"]
    assert user_service.extra["keywords"] == {"metaclass": "ServiceMeta"}


def test_extract_multiple_inheritance():
    source = """
class AdminService(
    UserService,
    LoggingMixin,
    PermissionMixin,
):
    pass
"""
    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics

    admin_service = module.classes[0]

    assert admin_service.base_classes == [
        "UserService",
        "LoggingMixin",
        "PermissionMixin",
    ]


def test_function_source_location():
    source = """\
def create_user(name: str):
    user = User(name)
    return user
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    assert function.location.start_line == 1
    assert function.location.end_line == 3
    assert function.location.start_column == 0


def test_class_source_location():
    source = """\
class UserService:
    def create_user(self, name: str):
        user = User(name)
        return user
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    user_service = module.classes[0]

    assert user_service.location.start_line == 1
    assert user_service.location.end_line == 4
    assert user_service.location.start_column == 0

    method = user_service.methods[0]

    assert method.location.start_line == 2
    assert method.location.end_line == 4
    assert method.location.start_column == 4


def test_nested_function_source_locations():
    source = """\
def outer_function():
    value = 10

    def inner_function():
        return value

    return inner_function()
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    outer = module.functions[0]
    inner = outer.nested_functions[0]

    assert outer.location.start_line == 1
    assert outer.location.end_line == 7
    assert outer.location.start_column == 0

    assert inner.location.start_line == 4
    assert inner.location.end_line == 5
    assert inner.location.start_column == 4


def test_source_location_with_unicode_characters():
    source = """\
def create_user():
    café = process()
    return café
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]
    call = function.calls[0]

    assert function.location.start_column == 0
    assert function.location.end_column == 15

    # UTF-8 byte offset: 4 indentation + 5 bytes for "café" + 3 spaces/operators
    assert call.location.start_column == 11
    assert call.location.end_column == 20


def test_function_decorator_source_location():
    source = """\
@staticmethod
@cache(ttl=60)
def get_user(user_id: int):
    return user_id
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    assert function.location.start_line == 3
    assert function.location.end_line == 4
    assert function.location.start_column == 0

    assert function.decorators == [
        "staticmethod",
        "cache(ttl=60)",
    ]


def test_async_function_source_location():
    source = """\
async def fetch_user(user_id: int):
    user = await repository.get_user(user_id)
    return user
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    assert function.name == "fetch_user"
    assert function.signature.is_async is True

    assert function.location.start_line == 1
    assert function.location.end_line == 3
    assert function.location.start_column == 0

    assert len(function.calls) == 1
    assert function.calls[0].callee_name == "repository.get_user"


def test_multiline_function_call_source_location():
    source = """\
def create_user():
    user = repository.create_user(
        name="Rishabh",
        email="rishabh@example.com",
    )
    return user
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    assert len(function.calls) == 1

    call = function.calls[0]

    assert call.callee_name == "repository.create_user"
    assert call.location.start_line == 2
    assert call.location.end_line == 5
    assert call.location.start_column == 11
    assert call.location.end_column == 5


def test_nested_calls_inside_multiline_expression():
    source = """\
def create_user(raw_name, raw_email):
    user = repository.save(
        User(
            name=normalize_name(raw_name),
            email=validate_email(raw_email),
        )
    )
    return user
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    extracted_calls = {call.callee_name for call in function.calls}

    assert extracted_calls == {
        "repository.save",
        "User",
        "normalize_name",
        "validate_email",
    }

    assert len(function.calls) == 4


def test_parse_source_containing_null_byte():
    source = "def create_user():\n    return 'user'\x00"

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert module is None
    assert len(diagnostics) == 1

    diagnostic = diagnostics[0]

    assert diagnostic.severity == DiagnosticSeverity.ERROR
    assert diagnostic.stage == "python_ast_parser"
    assert "null byte" in diagnostic.message.lower()


def test_extract_deeply_nested_function_calls():
    source = """\
def process_user(user_id):
    return serialize(
        validate(
            normalize(
                repository.get_user(user_id)
            )
        )
    )
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    extracted_calls = {call.callee_name for call in function.calls}

    assert extracted_calls == {
        "serialize",
        "validate",
        "normalize",
        "repository.get_user",
    }

    assert len(function.calls) == 4


def test_extract_duplicate_function_calls():
    source = """\
def process_order(order_id):
    validate_order(order_id)
    validate_order(order_id)
    save_order(order_id)
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    call_names = [call.callee_name for call in function.calls]

    assert call_names == [
        "validate_order",
        "validate_order",
        "save_order",
    ]


def test_extract_function_calls_inside_conditional_branches():
    source = """\
def process_payment(payment):
    if payment.is_valid:
        charge_payment(payment)
    else:
        reject_payment(payment)
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    call_names = [call.callee_name for call in function.calls]

    assert call_names == [
        "charge_payment",
        "reject_payment",
    ]

    assert all(call.enclosing_function == "process_payment" for call in function.calls)


def test_extract_function_calls_inside_loops():
    source = """\
def process_orders(orders):
    for order in orders:
        validate_order(order)

    while has_pending_orders():
        process_next_order()
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    call_names = [call.callee_name for call in function.calls]

    assert call_names == [
        "validate_order",
        "has_pending_orders",
        "process_next_order",
    ]

    assert all(call.enclosing_function == "process_orders" for call in function.calls)


def test_extract_function_calls_inside_try_except_finally():
    source = """\
def process_payment(payment):
    try:
        charge_payment(payment)
    except PaymentError:
        handle_payment_error()
    finally:
        release_resources()
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    call_names = [call.callee_name for call in function.calls]

    assert call_names == [
        "charge_payment",
        "handle_payment_error",
        "release_resources",
    ]


def test_extract_function_calls_inside_with_statement():
    source = """\
def process_file(path):
    with open_file(path) as file:
        process_content(file)
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    call_names = [call.callee_name for call in function.calls]

    assert call_names == [
        "open_file",
        "process_content",
    ]


def test_extract_function_calls_inside_match_statement():
    source = """\
def process_status(status):
    match status:
        case "success":
            handle_success()
        case "failure":
            handle_failure()
        case _:
            handle_unknown()
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    call_names = [call.callee_name for call in function.calls]

    assert call_names == [
        "handle_success",
        "handle_failure",
        "handle_unknown",
    ]


def test_extract_function_calls_from_chained_expressions():
    source = """\
def send_notification(region, payload):
    clients[region].send(payload)
    factory().build().execute()
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    function = module.functions[0]

    call_names = {call.callee_name for call in function.calls}

    assert call_names == {
        "clients[region].send",
        "factory().build().execute",
        "factory",
        "factory().build",
    }

    assert len(function.calls) == 4


def test_unicode_source_location_uses_character_offsets():
    source = """\
def process():
    café = repository.fetch()
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    call = module.functions[0].calls[0]

    assert call.location.start_column == 11
    assert call.location.end_column == 29


def test_ascii_source_location_remains_unchanged():
    source = """\
def process():
    user = repository.fetch()
"""

    parser = PythonASTParser()
    module, diagnostics = parser.parse(create_source_file(source))

    assert not diagnostics
    assert module is not None

    call = module.functions[0].calls[0]

    assert call.location.start_column == 11
    assert call.location.end_column == 29
