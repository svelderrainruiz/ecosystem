"""The partner procedure forms are generated from their test files (ecosystem#216): every step of filing/VM-TEST.md,
of installer/VM-TEST.md and of concentrator/PARTNER-TEST.md is one task-list item of its form under its step ID, and a
Spanish sibling is checked by its stamps. The tests work on copies in a temporary folder; the tests of the committed forms travel with the forms."""
import contextlib
import hashlib
import importlib.util
import io
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("partner_forms", ROOT / "tools" / "partner_forms.py")
forms = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(forms)

TEST = """# Testing the filing kit on Windows

An introduction.

## Before you start

1. **FK-0.1** Build the kit:

   ```
   python -m filing.kit build
   ```

2. **FK-0.2** Verify the kit.  Two   spaces.

## 1. Windows Sandbox: the refusal path

Windows Sandbox has no NI software.

1. **FK-1.1** Start Windows Sandbox with networking on. Map the kit folder read-only.
2. **FK-1.2** Check:
   - the exit code is 0;
   - the log says `git: installed`.

## 2. A machine with VIPM Pro

1. **FK-2.1** Run the kit cold first.
"""


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def english(text):
    return forms.steps(forms.parse(text, forms.TEST))


def spanish(text):
    """A matching Spanish sibling: each English step in Spanish, with its stamp of the English text."""
    lines = ["# La prueba del kit", ""]
    for section in forms.parse(text, forms.TEST):
        lines += [f"## {section['title']}", ""]
        for st in section["steps"]:
            lines += [f"{st['id'].split('.')[1]}. **{st['id']}** ES {st['text']}",
                      f"   <!-- en-sha256: {sha(st['text'])} -->"]
    return "\n".join(lines) + "\n"


class Forms(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for rel in ("tools/partner_forms.py",):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, self.root / rel)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def form(self):
        return (self.root / forms.FORM).read_bytes().decode("utf-8")

    def run_forms(self, *args):
        """Runs the script in the temporary folder, on the filing procedure unless the arguments name one."""
        if "--procedure" not in args:
            args = args + ("--procedure", "filing")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = forms.main(list(args), self.root)
        return rc, out.getvalue(), err.getvalue()

    def test_parsing_gives_the_ids_and_the_canonical_text(self):
        steps = english(TEST)
        self.assertEqual([st["id"] for st in steps], ["FK-0.1", "FK-0.2", "FK-1.1", "FK-1.2", "FK-2.1"])
        self.assertEqual(steps[0]["text"], "Build the kit: `python -m filing.kit build`")
        self.assertEqual(steps[1]["text"], "Verify the kit. Two spaces.")
        self.assertEqual(steps[3]["text"], "Check: - the exit code is 0; - the log says `git: installed`.")
        self.assertEqual([s["title"] for s in forms.parse(TEST, forms.TEST)],
                         ["Before you start", "1. Windows Sandbox: the refusal path", "2. A machine with VIPM Pro"])

    def test_a_file_with_crlf_line_endings_gives_the_text_and_the_hash_of_the_lf_file(self):
        self.write(forms.TEST, TEST.replace("\n", "\r\n"))
        rc, out, _ = self.run_forms()
        self.assertEqual((rc, out), (0, f"partner forms: written {forms.FORM}\n"))
        self.assertIn(f"procedure {forms.TEST} sha256 {sha(TEST)} ", self.form())
        self.assertIn("Build the kit: `python -m filing.kit build`", self.form())

    def test_an_error_in_the_english_file_names_the_line_and_writes_nothing(self):
        closing = "   ```\n\n2. **FK-0.2**"
        cases = {
            "the section of the ID": (TEST.replace("2. **FK-1.2**", "2. **FK-2.2**"), "FK-2.2"),
            "the step number of the ID": (TEST.replace("2. **FK-1.2**", "3. **FK-1.2**"), "FK-1.2"),
            "a bold ID on a line that is not a step": (TEST.replace("## 2. A machine", "**FK-1.9** loose\n\n## 2. A machine"), "FK-1.9"),
            "two steps with one ID": (TEST.replace("2. **FK-1.2**", "1. **FK-1.1**"), "FK-1.1"),
            "a numbered item that is not a step": (TEST.replace("## 2. A machine", "3. A loose item.\n\n## 2. A machine"), "numbered item"),
            "a code block without a closing fence": (TEST.replace(closing, "\n2. **FK-0.2**"), "no closing fence"),
            "a heading that is not a section": (TEST.replace("## 1. Windows Sandbox: the refusal path", "## Notes"), "not a section"),
        }
        for name, (text, expected) in cases.items():
            with self.subTest(name):
                self.write(forms.TEST, text)
                rc, out, err = self.run_forms()
                self.assertEqual(rc, 2)
                self.assertIn(expected, err)
                self.assertIn(forms.TEST, err)
                self.assertFalse((self.root / forms.FORM).exists())

    def test_an_error_in_the_spanish_file_names_the_step(self):
        def drop_step(text, step_id):
            lines = text.split("\n")
            at = next(i for i, l in enumerate(lines) if f"**{step_id}**" in l)
            del lines[at:at + 2]
            return "\n".join(lines)

        good = spanish(TEST)
        stamp_11 = f"   <!-- en-sha256: {sha(english(TEST)[2]['text'])} -->"
        lines = good.split("\n")
        at_02 = next(i for i, l in enumerate(lines) if "**FK-0.2**" in l)
        at_11 = next(i for i, l in enumerate(lines) if "**FK-1.1**" in l)
        swapped = lines[:]
        swapped[at_02:at_02 + 2], swapped[at_11:at_11 + 2] = swapped[at_11:at_11 + 2], swapped[at_02:at_02 + 2]
        cases = {
            "an English step with no Spanish step": (drop_step(good, "FK-1.2"), "FK-1.2"),
            "a Spanish step without its stamp": (good.replace(stamp_11 + "\n", ""), "FK-1.1"),
            "a stamp that is not the English text's hash": (good.replace(stamp_11, f"   <!-- en-sha256: {sha('other')} -->"), "FK-1.1"),
            "a Spanish step out of order": ("\n".join(swapped), "FK-1.1"),
            "a Spanish step with no English step": (good + f"9. **FK-2.9** ES suelta\n   <!-- en-sha256: {sha('x')} -->\n", "FK-2.9"),
        }
        for name, (text, expected) in cases.items():
            with self.subTest(name):
                self.write(forms.TEST, TEST)
                self.write(forms.SPANISH, text)
                rc, _, err = self.run_forms()
                self.assertEqual(rc, 2)
                self.assertIn(expected, err)
                self.assertIn(forms.SPANISH, err)
                self.assertFalse((self.root / forms.FORM).exists())

    def test_with_a_matching_spanish_file_the_form_holds_each_spanish_step_under_its_english_one(self):
        self.write(forms.TEST, TEST)
        self.write(forms.SPANISH, spanish(TEST))
        rc, out, _ = self.run_forms()
        self.assertEqual((rc, out), (0, f"partner forms: written {forms.FORM}\n"))
        lines = self.form().split("\n")
        at = next(i for i, l in enumerate(lines) if l.strip().startswith("- [ ] **FK-1.1**"))
        self.assertEqual(lines[at + 1], "          ES Start Windows Sandbox with networking on. Map the kit folder read-only.")
        self.assertTrue(lines[at + 2].strip().startswith("- [ ] **FK-1.2**"))
        self.assertIn(f"spanish sha256 {sha(spanish(TEST))} ", self.form())
        self.write(forms.SPANISH, spanish(TEST).replace("\n", "\r\n"))
        self.assertIn(f"spanish sha256 {sha(spanish(TEST))} ", forms.build(self.root))

    def test_without_a_spanish_file_the_stamp_says_none(self):
        self.write(forms.TEST, TEST)
        self.run_forms()
        self.assertIn("spanish sha256 none ", self.form())

    def test_check_fails_on_drift_and_a_run_rewrites_the_form(self):
        self.write(forms.TEST, TEST)
        rc, out, _ = self.run_forms("--check")
        self.assertEqual((rc, out), (1, f"partner forms: {forms.FORM} is missing; run: python3 {forms.SELF} --procedure filing\n"))
        rc, out, _ = self.run_forms()
        self.assertEqual(rc, 0)
        rc, out, _ = self.run_forms("--check")
        self.assertEqual((rc, out), (0, "partner forms: up to date\n"))
        self.write(forms.TEST, TEST.replace("cold first", "cold first."))
        rc, out, _ = self.run_forms("--check")
        self.assertEqual(rc, 1)
        self.assertEqual(out, f"partner forms: {forms.FORM} differs from what this script generates; run: python3 "
                              f"{forms.SELF} --procedure filing\n")
        before = self.form()
        rc, out, _ = self.run_forms()
        self.assertEqual((rc, out), (0, f"partner forms: written {forms.FORM}\n"))
        self.assertNotEqual(self.form(), before)
        rc, out, _ = self.run_forms("--check")
        self.assertEqual((rc, out), (0, "partner forms: up to date\n"))

    def test_a_file_that_cannot_be_read_is_an_error_that_names_the_file(self):
        rc, _, err = self.run_forms()
        self.assertEqual((rc, err.startswith(f"partner forms: error: {forms.TEST}: ")), (2, True))

    def test_ids_print_the_ids_in_the_order_of_the_file(self):
        self.write(forms.TEST, TEST)
        rc, out, _ = self.run_forms("--ids")
        self.assertEqual((rc, out.split()), (0, ["FK-0.1", "FK-0.2", "FK-1.1", "FK-1.2", "FK-2.1"]))

    def test_the_runner_test_gives_its_24_steps_in_order_and_the_part_without_steps_its_own_text(self):
        """The temporary folder holds only the filing files, so the Runner installer's test is parsed from the repository."""
        sections = forms.parse(forms.read(ROOT / forms.RUNNER.test), forms.RUNNER.test, proc=forms.RUNNER)
        self.assertEqual([st["id"] for st in forms.steps(sections)], [f"RI-T{n}" for n in range(1, 25)])
        self.assertEqual([s["title"] for s in sections][:3], ["Part A: install, local only", "Part B: repair, Apps & Features, uninstall",
                                                             "Part C: the ten command lines"])
        part_c = sections[2]
        self.assertEqual((part_c["steps"], part_c["blocks"]), ([], 1))
        self.assertTrue(part_c["intro"] and part_c["intro"][0].startswith("These are the ten lines of the README table"))

    def test_a_spanish_part_heading_opens_the_same_part(self):
        text = forms.read(ROOT / forms.RUNNER.test)
        spanish = text.replace("## Part A: install, local only", "## Parte A: instalar, solo local", 1)
        self.assertNotEqual(spanish, text)
        self.assertEqual([s["key"] for s in forms.parse(spanish, forms.RUNNER.test, proc=forms.RUNNER)],
                         [s["key"] for s in forms.parse(text, forms.RUNNER.test, proc=forms.RUNNER)])

    def test_a_runner_step_out_of_order_a_loose_bullet_and_a_step_after_the_last_part_are_the_named_errors(self):
        text = forms.read(ROOT / forms.RUNNER.test)
        cases = {
            "a step number that does not rise by one": (text.replace("- **RI-T5** ", "- **RI-T6** ", 1), "the step RI-T6 is not step 5 of the kit"),
            "a bullet that is not a step line": (text.replace("## Part A: install, local only\n\n", "## Part A: install, local only\n\n- a loose bullet\n", 1),
                                                 "a bullet that is not a step line"),
            "a step after the last part": (text + "- **RI-T25** A late step.\n", "the step RI-T25 stands after the last section of the procedure"),
        }
        for name, (changed, expected) in cases.items():
            with self.subTest(name):
                self.assertNotEqual(changed, text)
                self.write(forms.RUNNER.test, changed)
                rc, out, err = self.run_forms("--procedure", "runner")
                self.assertEqual(rc, 2)
                self.assertTrue(err.startswith(f"partner forms: error: {forms.RUNNER.test}:"), err)
                self.assertIn(expected, err)
                self.assertEqual(out, "")
                self.assertFalse((self.root / forms.RUNNER.form).exists())


class CommittedForm(unittest.TestCase):
    """The form committed in the repository, checked against the committed files it is generated from."""

    def setUp(self):
        self.form = (ROOT / forms.FORM).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_the_committed_form_is_what_the_script_writes_from_the_committed_files(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = forms.main(["--check"], ROOT)
        self.assertEqual((rc, out.getvalue()), (0, "partner forms: up to date\n"))

    def test_the_committed_form_holds_every_step_once_in_order_and_the_test_file_s_hash(self):
        ids = [st["id"] for st in forms.steps(forms.parse(forms.read(ROOT / forms.TEST), forms.TEST))]
        items = [line.strip() for line in self.form.split("\n") if line.startswith("        - [ ] **")]
        self.assertTrue(ids and items)
        self.assertEqual([item.split("**")[1] for item in items], ids)
        self.assertEqual(len(set(items)), len(items))
        test_sha = hashlib.sha256((ROOT / forms.TEST).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(self.form.count(f"procedure {forms.TEST} sha256 "), 1)
        self.assertIn(f"procedure {forms.TEST} sha256 {test_sha} ·", self.form)

    def test_the_committed_runner_form_is_what_the_script_writes_lists_the_24_steps_and_ends_with_the_privacy_block(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = forms.main(["--check"], ROOT)
        self.assertEqual((rc, out.getvalue()), (0, "partner forms: up to date\n"))
        form = (ROOT / forms.RUNNER.form).read_bytes().decode("utf-8").replace("\r\n", "\n")
        items = [line.strip() for line in form.split("\n") if line.startswith("        - [ ] **")]
        self.assertEqual([item.split("**")[1] for item in items], [f"RI-T{n}" for n in range(1, 25)])
        self.assertIn(f"procedure {forms.RUNNER.test} sha256 ", form)
        self.assertIn('labels: ["partner-run", "procedure:runner"]', form)
        self.assertEqual(form.split("\n")[-len(forms.PRIVACY) - 1:-1], forms.PRIVACY)
        for n, line in enumerate(forms.PRIVACY):
            if line.startswith("        - label:"):
                self.assertEqual(forms.PRIVACY[n + 1], "          required: true")

    def test_the_committed_spanish_sibling_gives_each_step_its_spanish_line_and_its_own_hash_in_the_stamp(self):
        english_steps = forms.steps(forms.parse(forms.read(ROOT / forms.TEST), forms.TEST))
        spanish_file = (ROOT / forms.SPANISH).read_bytes().replace(b"\r\n", b"\n")
        texts = forms.pair(english_steps, forms.parse(spanish_file.decode("utf-8"), forms.SPANISH, spanish=True))
        lines = self.form.split("\n")
        for n, line in enumerate(lines):
            if line.startswith("        - [ ] **"):
                step_id = line.split("**")[1].strip()
                self.assertEqual(lines[n + 1], "          " + texts[step_id], step_id)
        self.assertNotIn("spanish sha256 none ", self.form)
        self.assertIn(f"spanish sha256 {hashlib.sha256(spanish_file).hexdigest()} ·", self.form)

    def test_the_committed_spanish_sibling_of_the_runner_test_gives_each_step_its_spanish_line_and_its_own_hash_in_the_stamp(self):
        english_steps = forms.steps(forms.parse(forms.read(ROOT / forms.RUNNER.test), forms.RUNNER.test, proc=forms.RUNNER))
        spanish_file = (ROOT / forms.RUNNER.spanish).read_bytes().replace(b"\r\n", b"\n")
        texts = forms.pair(english_steps, forms.parse(spanish_file.decode("utf-8"), forms.RUNNER.spanish, spanish=True,
                                                      proc=forms.RUNNER), forms.RUNNER.spanish)
        form = (ROOT / forms.RUNNER.form).read_bytes().decode("utf-8").replace("\r\n", "\n")
        lines = form.split("\n")
        items = [n for n, line in enumerate(lines) if line.startswith("        - [ ] **")]
        self.assertEqual(len(items), 24)
        for n in items:
            step_id = lines[n].split("**")[1].strip()
            self.assertEqual(lines[n + 1], "          " + texts[step_id], step_id)
            self.assertNotEqual(texts[step_id], next(st["text"] for st in english_steps if st["id"] == step_id), step_id)
        self.assertNotIn("spanish sha256 none ", form)
        self.assertIn(f"spanish sha256 {hashlib.sha256(spanish_file).hexdigest()} ·", form)

    def test_the_partner_choice_test_gives_its_18_steps_in_three_parts_without_text_of_their_own(self):
        sections = forms.parse(forms.read(ROOT / forms.CHOICE.test), forms.CHOICE.test, proc=forms.CHOICE)
        self.assertEqual([st["id"] for st in forms.steps(sections)], [f"LC-T{n}" for n in range(1, 19)])
        self.assertEqual([s["title"] for s in sections],
                         ["Part A: before the installer", "Part B: the partner choice", "Part C: what the run left"])
        self.assertEqual([(len(s["steps"]), s["intro"], s["blocks"]) for s in sections], [(4, [], 0), (11, [], 0), (3, [], 0)])

    def test_the_committed_partner_choice_form_is_what_the_script_writes_lists_the_18_steps_and_ends_with_its_privacy_block(self):
        form = (ROOT / forms.CHOICE.form).read_bytes().decode("utf-8").replace("\r\n", "\n")
        items = [line.strip() for line in form.split("\n") if line.startswith("        - [ ] **")]
        self.assertEqual([item.split("**")[1] for item in items], [f"LC-T{n}" for n in range(1, 19)])
        self.assertIn(f"procedure {forms.CHOICE.test} sha256 ", form)
        self.assertIn('labels: ["partner-run", "procedure:choice"]', form)
        self.assertEqual(form.split("\n")[-len(forms.CHOICE.privacy) - 1:-1], forms.CHOICE.privacy)
        self.assertEqual(forms.CHOICE.privacy[5], forms.CHOICE_PRIVACY[5])
        self.assertEqual(forms.CHOICE.privacy[:5] + forms.CHOICE.privacy[6:], forms.PRIVACY[:5] + forms.PRIVACY[6:])

    def test_the_committed_spanish_sibling_of_the_partner_choice_test_gives_each_step_its_spanish_line_in_the_form(self):
        english_steps = forms.steps(forms.parse(forms.read(ROOT / forms.CHOICE.test), forms.CHOICE.test, proc=forms.CHOICE))
        spanish_file = (ROOT / forms.CHOICE.spanish).read_bytes().replace(b"\r\n", b"\n")
        texts = forms.pair(english_steps, forms.parse(spanish_file.decode("utf-8"), forms.CHOICE.spanish, spanish=True,
                                                      proc=forms.CHOICE), forms.CHOICE.spanish)
        form = (ROOT / forms.CHOICE.form).read_bytes().decode("utf-8").replace("\r\n", "\n")
        lines = form.split("\n")
        items = [n for n, line in enumerate(lines) if line.startswith("        - [ ] **")]
        self.assertEqual(len(items), 18)
        for n in items:
            step_id = lines[n].split("**")[1].strip()
            self.assertEqual(lines[n + 1], "          " + texts[step_id], step_id)
        self.assertNotIn("spanish sha256 none ", form)
        self.assertIn(f"spanish sha256 {hashlib.sha256(spanish_file).hexdigest()} ·", form)


if __name__ == "__main__":
    unittest.main()
