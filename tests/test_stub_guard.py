"""ecosystem#111: a test that starts pwsh with a /bin/sh stand-in runs only on a POSIX host. On Windows, pwsh hands an extensionless
stand-in to ShellExecute, which opens the "Pick an app" dialog (OpenWith.exe) once per call, and cmd.exe runs a .cmd stand-in's sh text
as batch commands. The check reads the test modules with ast and runs nothing, so it runs on every host."""
import ast
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def _shebang(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("#!/")


def _posix_guard(decorator):
    """unittest.skipUnless(<condition>, ...) whose condition is os.name == "posix" or has it as one of its `and` parts."""
    if not (isinstance(decorator, ast.Call) and ast.unparse(decorator.func) == "unittest.skipUnless" and decorator.args):
        return False
    condition = decorator.args[0]
    parts = condition.values if isinstance(condition, ast.BoolOp) and isinstance(condition.op, ast.And) else [condition]
    return any(ast.unparse(part) == "os.name == 'posix'" for part in parts)


def _stub_names(body):
    """The names assigned a value that holds a #!/ text, directly or through another such name (STUBS = {"gh": STUB_HEAD + ...})."""
    names, assigns = set(), [node for node in body if isinstance(node, ast.Assign)]
    while True:
        more = {t.id for node in assigns for t in node.targets if isinstance(t, ast.Name)
                and any(_shebang(n) or (isinstance(n, ast.Name) and n.id in names) for n in ast.walk(node.value))} - names
        if not more:
            return names
        names |= more


def stand_in_tests(source):
    """Each test, as (Class.test, guarded), that reaches both a #!/ stand-in and pwsh, through its own body, setUp, the self.
    methods and module functions it calls, the module's or its class's constants; guarded when it or its class has a POSIX guard."""
    tree = ast.parse(source)
    module_stubs, functions = _stub_names(tree.body), {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    found = []
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        methods, class_stubs = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}, _stub_names(cls.body)

        def reach(fn, seen):
            kinds = set()
            for node in (n for statement in fn.body for n in ast.walk(statement)):
                if _shebang(node) or (isinstance(node, ast.Name) and node.id in module_stubs):
                    kinds.add("stub")
                if (isinstance(node, ast.Constant) and node.value == "pwsh") or (isinstance(node, ast.Name) and node.id == "PWSH"):
                    kinds.add("pwsh")
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
                    if node.attr in class_stubs:
                        kinds.add("stub")
                    callee = methods.get(node.attr)
                elif isinstance(node, ast.Name):
                    callee = functions.get(node.id)
                else:
                    continue
                if callee is not None and callee not in seen:
                    seen.add(callee)
                    kinds |= reach(callee, seen)
            return kinds

        class_guarded = any(map(_posix_guard, cls.decorator_list))
        for name, fn in methods.items():
            if name.startswith("test"):
                kinds = reach(fn, {fn}) | (reach(methods["setUp"], {methods["setUp"]}) if "setUp" in methods else set())
                if {"stub", "pwsh"} <= kinds:
                    found.append((f"{cls.name}.{name}", class_guarded or any(map(_posix_guard, fn.decorator_list))))
    return found


class StubGuardTests(unittest.TestCase):
    def test_every_test_that_starts_pwsh_with_a_stand_in_runs_only_on_a_posix_host(self):
        found = {path.name: stand_in_tests(path.read_text(encoding="utf-8")) for path in sorted(TESTS.glob("test_*.py"))
                 if path.name != Path(__file__).name}  # this module names the stand-in and pwsh only to look for them
        self.assertEqual({module: [t for t, guarded in tests if not guarded] for module, tests in found.items()
                          if not all(guarded for _, guarded in tests)}, {})
        classes = {(module, test.split(".")[0]) for module, tests in found.items() for test, _ in tests}
        self.assertEqual(classes, {("test_build_windows_task.py", "BuildScriptTests"), ("test_concentrator_partner.py", "TestPartnerScript"),
                                   ("test_installer_vmtest.py", "PartCTests")})

    def test_the_check_follows_helpers_and_constants_and_accepts_only_a_posix_guard(self):
        source = '''
import os, unittest
STUB = "#!/bin/sh\\nexit 0\\n"
HEAD = "#!/bin/sh\\n"
STUBS = {"git": HEAD + "exit 0\\n"}
def start(args):
    return ["pwsh", *args]
def parse(path):
    return ["pwsh", "-Command", path]
@unittest.skipUnless(PWSH, "pwsh absent")
class Unguarded(unittest.TestCase):
    STAND_IN = "#!/bin/sh\\n"
    def write(self):
        return STUB
    def test_through_helpers(self):
        self.write(); start([])
    def test_through_a_class_constant(self):
        return self.STAND_IN, PWSH
    def test_through_a_derived_constant(self):
        return STUBS["git"], start([])
    def test_pwsh_only(self):
        parse("x")
    def test_stub_only(self):
        return ["bash", STUB]
    @unittest.skipUnless(PWSH and os.name == "posix", "needs pwsh on a POSIX host")
    def test_guarded_itself(self):
        start([STUB])
    @unittest.skipUnless(os.name != "nt", "not on Windows")
    def test_another_condition(self):
        start([STUB])
@unittest.skipUnless(shutil.which("pwsh") and os.name == "posix", "needs pwsh on a POSIX host")
class Guarded(unittest.TestCase):
    def setUp(self):
        self.args = start([STUB])
    def test_through_set_up(self):
        pass
'''
        self.assertEqual(stand_in_tests(source), [
            ("Unguarded.test_through_helpers", False), ("Unguarded.test_through_a_class_constant", False),
            ("Unguarded.test_through_a_derived_constant", False),
            ("Unguarded.test_guarded_itself", True), ("Unguarded.test_another_condition", False), ("Guarded.test_through_set_up", True)])


if __name__ == "__main__":
    unittest.main()
