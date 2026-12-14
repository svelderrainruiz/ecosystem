"""ecosystem#111: a test that starts pwsh with a /bin/sh stand-in runs only on a POSIX host. On Windows, pwsh hands an extensionless
stand-in to ShellExecute, which opens the "Pick an app" dialog (OpenWith.exe) once per call, and cmd.exe runs a .cmd stand-in's sh text
as batch commands. The check reads the test modules with ast and runs nothing, so it runs on every host.

The one guard form it accepts is unittest.skipUnless(os.name == "posix", ...), alone or as an `and` part of the condition, on the
test or its class. What it does not see (ecosystem#148): pwsh started by an imported helper such as tests.guest_pwsh.run_functions,
or written otherwise ("pwsh.exe", another name); a stand-in or pwsh that reaches a test through a base class, a mixin, a base class's
setUp, setUpClass or a default argument, or through getattr(self, "S"), type(self).S or ClassName.S; a shebang that is not a str
constant starting "#!/" (a dedent text, "#!" + "/bin/sh", bytes, an f-string, "#! /bin/sh", a copied binary); a constant under if
or try, one from tuple unpacking, a class under if or a nested class. A class that reaches both must be added to the set in
StubGuardTests.test_every_test_that_starts_pwsh_with_a_stand_in_runs_only_on_a_posix_host, or that test fails."""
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


def _mark(node, names):
    """What one node carries: "stub" for a #!/ text, "pwsh" for pwsh, and what a name in names that it reads carries."""
    kinds = {"stub"} if _shebang(node) else set()
    if (isinstance(node, ast.Constant) and node.value == "pwsh") or (isinstance(node, ast.Name) and node.id == "PWSH"):
        kinds.add("pwsh")
    if isinstance(node, ast.Name):
        kinds |= names.get(node.id, set())
    return kinds


def _constants(body, outer=None):
    """Each name assigned in body with what its value carries, directly or through another such name or, in a class body, a module
    constant: STUBS = {"gh": STUB_HEAD + ...}, ARGS = [*PWSH_ARGS, "-File"], and STAND_IN = HEAD + ... in a class."""
    assigns = [n for n in body if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value is not None]
    names = {}
    while True:
        changed = False
        for node in assigns:
            known = {**(outer or {}), **names}
            kinds = set().union(*(_mark(n, known) for n in ast.walk(node.value)))
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name) and not kinds <= names.get(target.id, set()):
                    names[target.id] = names.get(target.id, set()) | kinds
                    changed = True
        if not changed:
            return names


def stand_in_tests(source):
    """Each test, as (Class.test, guarded), that reaches both a #!/ stand-in and pwsh, through its own body, setUp, the self.
    methods and module functions it calls, the module's or its class's constants; guarded when it or its class has a POSIX guard."""
    tree = ast.parse(source)
    module_constants, functions = _constants(tree.body), {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    found = []
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
        class_constants = _constants(cls.body, module_constants)

        def reach(fn, seen):
            kinds = set()
            for node in (n for statement in fn.body for n in ast.walk(statement)):
                kinds |= _mark(node, module_constants)
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
                    kinds |= class_constants.get(node.attr, set())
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
ARGS = ["pwsh", "-NoProfile"]
RUN = [*ARGS, "-File"]
# Deliberately unguarded, like every test of Unguarded below: the detector must report this constant's test as unguarded.
# ANNOTATED is a line of this synthetic module, a string that stand_in_tests parses, not a test or a class of this file: no
# skip decorator can or may be written on a constant, and the class Unguarded's own guard names PWSH, not POSIX.
ANNOTATED: list = RUN
def start(args):
    return ["pwsh", *args]
def parse(path):
    return ["pwsh", "-Command", path]
@unittest.skipUnless(PWSH, "pwsh absent")
class Unguarded(unittest.TestCase):
    STAND_IN = "#!/bin/sh\\n"
    DERIVED = HEAD + "exit 0\\n"
    COMMAND = RUN + ["-Command"]
    def write(self):
        return STUB
    def test_through_helpers(self):
        self.write(); start([])
    def test_through_a_class_constant(self):
        return self.STAND_IN, PWSH
    def test_through_a_derived_constant(self):
        return STUBS["git"], start([])
    def test_through_a_pwsh_constant(self):
        return RUN, STUB
    def test_through_a_class_stand_in_from_a_module_constant(self):
        return self.DERIVED, start([])
    def test_through_a_class_pwsh_from_a_module_constant(self):
        return self.COMMAND, STUB
    def test_pwsh_only(self):
        parse("x")
    def test_stub_only(self):
        return ["bash", STUB]
    def test_through_an_annotated_constant(self):
        return ANNOTATED, STUB
    @unittest.skipUnless(os.name == "posix", "POSIX only")
    def test_guarded_by_a_bare_posix_condition(self):
        start([STUB])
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
            ("Unguarded.test_through_a_derived_constant", False), ("Unguarded.test_through_a_pwsh_constant", False),
            ("Unguarded.test_through_a_class_stand_in_from_a_module_constant", False),
            ("Unguarded.test_through_a_class_pwsh_from_a_module_constant", False),
            ("Unguarded.test_through_an_annotated_constant", False),  # the detector reports it: ANNOTATED carries RUN to the test
            ("Unguarded.test_guarded_by_a_bare_posix_condition", True), ("Unguarded.test_guarded_itself", True),
            ("Unguarded.test_another_condition", False), ("Guarded.test_through_set_up", True)])


if __name__ == "__main__":
    unittest.main()
