#!/usr/bin/env python3
"""Tests of tools/find_vector_section.py. Run: python3 tests/test_find_vector_section.py"""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import find_vector_section  # noqa: E402


def script(content, header=".text :"):
    return f"SECTIONS\n{{\n  {header}\n  {{\n    {content}\n  }} >FLASH\n}}\n"


class Finder(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = Path(directory.name)
        self.input = self.dir / "in.ld"

    def run_tool(self, *args):
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
            return find_vector_section.main([str(arg) for arg in args])

    def finds(self, name, text, *args):
        self.input.write_text(text, encoding="utf-8")
        self.assertEqual(self.run_tool(self.input, *args), 0, self.stderr.getvalue())
        self.assertEqual(self.stdout.getvalue(), name + "\n")

    def rejects(self, message, text, *args):
        self.input.write_text(text, encoding="utf-8")
        self.assertEqual(self.run_tool(self.input, *args), 1, self.stdout.getvalue())
        self.assertEqual(self.stdout.getvalue(), "")
        self.assertIn(message, self.stderr.getvalue())

    def test_example_scripts(self):
        scripts = sorted((ROOT / "examples" / "bsp").glob("*/*.ld"))
        self.assertGreaterEqual(len(scripts), 5)
        for path in scripts:
            with self.subTest(path.name):
                self.assertEqual(self.run_tool(path), 0, self.stderr.getvalue())
                self.assertEqual(self.stdout.getvalue(), ".isr_vector\n")
                self.assertEqual(self.stderr.getvalue(), "")

    def test_input_section_name_is_used(self):
        self.finds(".isr_vector", script("KEEP(*(.isr_vector))", ".interrupts :"))
        self.finds(".my_vectors", script("KEEP(*(.my_vectors))", ".isr_vector :"))

    def test_spelling(self):
        for content in ("KEEP(*(.vectors))", "KEEP (* ( .vectors ) )", 'KEEP(*(".vectors"))', "KEEP(*(.vectors));",
                        "KEEP(*(SORT_BY_NAME(.vectors)))", "KEEP(*(EXCLUDE_FILE(*a.o *b.o) .vectors))",
                        "KEEP(*(.other, .vectors))", ". = ALIGN(4); KEEP(*(.vectors))",
                        "ASSERT(. == 0, \"} not a brace {\") KEEP(*(.vectors))", "KEEP(*startup.cpp.o*(.vectors))"):
            with self.subTest(content):
                self.finds(".vectors", script(content))
        self.finds(".vectors", "SECTIONS{.text:{KEEP(*(.vectors))}>FLASH}")

    def test_comments(self):
        self.finds(".vectors", script("/* KEEP(*(.isr_vector)) \n { */ KEEP(*(/**/.vectors/* */))"))
        self.rejects("comment is not closed", script("KEEP(*(.vectors)) /*"))

    def test_line_comments(self):
        self.finds(".vectors", "# it's the \"memory map /* {\n" + script("KEEP(*(.vectors)) # KEEP(*(.isr_vector))"))
        self.finds(".vectors", "x = 1; # if the board has {\n" + script("KEEP(*(.vectors# .isr_vector\n))"))
        self.finds(".vectors", '# 1 "board.ld.S"\n' + script("KEEP(*(.vectors))"))
        for directive in ('#include "a.h"', '# include "a.h"', "#define A 1", "#ifdef A", "#endif"):
            with self.subTest(directive):
                self.rejects("C preprocessor", directive + "\n" + script("KEEP(*(.vectors))"))

    def test_directive_in_a_trailing_comment(self):
        self.finds(".vectors", script("KEEP(*(.vectors)) #define BOOT_VTOR in board.h"))
        self.finds(".vectors", script("KEEP(*(.vectors)) /* the table */ #include it"))
        self.rejects("C preprocessor", script("KEEP(*(.vectors))\n  \t#define BOOT_VTOR"))

    def test_wildcards(self):
        self.finds(".vectors", script("KEEP(*(.vectors*))"))
        self.finds(".vectors", script("KEEP(*(.vectors .vectors.*))"))
        self.finds(".vectors.vector_table", script("KEEP(*(.vectors.*))"))
        self.rejects("cannot be used: '.vectors?'", script("KEEP(*(.vectors?))"))

    def test_kept_section_is_preferred(self):
        self.finds(".isr_vector", script("KEEP(*(.isr_vector)) *(.text.interrupt_handlers)"))
        self.finds(".boot_vectors", script("KEEP(*(.boot_vectors)) *(.text.interrupt_handlers)"))

    def test_common_name_does_not_win(self):
        self.rejects(".boot_vectors, .vectors", script("KEEP(*(.boot_vectors)) *(.text*) KEEP(*(.vectors))"))
        self.rejects(".boot_vectors, .vectors", script("KEEP(*(.boot_vectors)) *(.vectors)"))
        self.rejects(".vectors, .boot_vectors?", script("KEEP(*(.boot_vectors?)) KEEP(*(.vectors))"))

    def test_excluded_startup(self):
        for exclusion in ("*startup.cpp.o*", "*startup.cpp.obj", "*startup.cpp.o", "*", "*a.o *startup*", "*blink.dir*"):
            with self.subTest(exclusion):
                self.rejects("no vector table", script(f"KEEP(*(EXCLUDE_FILE ({exclusion}) .vectors))"))
                self.rejects("no vector table", script(f"KEEP(*(SORT(EXCLUDE_FILE({exclusion}) .vectors)))"))
                self.rejects("no vector table", script(f"KEEP(EXCLUDE_FILE({exclusion}) *(.other .vectors))"))
        # Not certain: the directories depend on the build
        for exclusion in ("*app.dir*", "*startup.cpp/startup/startup.cpp.obj", "*external*/startup.cpp.o"):
            with self.subTest(exclusion):
                self.rejects("no vector table", script(f"KEEP(*(EXCLUDE_FILE({exclusion}) .boot_vectors))"))
                self.rejects(".vectors, .boot_vectors", script(
                    f"KEEP(*(EXCLUDE_FILE({exclusion}) .boot_vectors)) *(.text*) KEEP(*(.vectors))"))
        # Inside of the list only the next name is affected, outside the whole list, but not the next one
        self.finds(".vectors", script("KEEP(*(EXCLUDE_FILE(*startup*) .boot_vectors .vectors))"))
        self.finds(".vectors", script("KEEP(EXCLUDE_FILE(*startup*) *(.boot_vectors)) KEEP(*(.vectors))"))
        self.finds(".vectors", script("KEEP(EXCLUDE_FILE(*crt0.o *libc.a:*) *(.vectors))"))

    def test_file_pattern_is_matched_with_the_path(self):
        for pattern in ("*startup.cpp.o*", "*/startup.cpp.o*", "*startup/startup.cpp*"):
            with self.subTest(pattern):
                self.finds(".vectors", script(f"KEEP({pattern}(.vectors))"))

    def test_file_pattern_that_depends_on_the_build(self):
        # The linker sees a path: without a leading wildcard the last ones do not match in the usual builds
        for pattern in ("*startup.cpp.obj", "*.o", "*blink.dir*", "*app.dir*", "*CMakeFiles*", "startup*",
                        "startup.cpp.obj"):
            with self.subTest(pattern):
                self.rejects("cannot be used: '.vectors'", script(f"KEEP({pattern}(.vectors))"))
                self.rejects("several sections", script(f"KEEP({pattern}(.boot_vectors)) KEEP(*(.vectors))"))
                self.finds(".vectors", script(f"KEEP({pattern}(.vectors)) KEEP(*(.vectors))"))

    def test_sections_that_are_not_the_table(self):
        self.finds(".vectors", script("KEEP(*(.vectors)) *(.ram_vectors) *(.m_interrupts_ram) *(.vectors_ram)"))
        self.rejects("no vector table", script("*(.vectors)", ".copy (NOLOAD) :"))
        self.rejects("no vector table", script("*(.vectors)", "/DISCARD/ :"))
        self.rejects("no vector table", script("x = SIZEOF(.vectors); y = 4 *(.vectors);"))
        self.rejects("no vector table", script("KEEP(*crt0.o(.vectors))"))
        self.rejects("no vector table", script("*(.text*)", ".isr_vector :"))

    def test_table_in_ram_image(self):
        self.finds(".isr_vector", script("KEEP(*(.isr_vector))").replace("FLASH", "RAM"))

    def test_ambiguous(self):
        self.rejects(".fixed_vectors, .application_vectors",
                     script("KEEP(*(.fixed_vectors*)) KEEP(*(.application_vectors*))"))
        self.rejects(".isr_vector, .vectors", script("KEEP(*(.isr_vector .vectors))"))

    def test_missing_keep_is_reported(self):
        self.finds(".vectors", script("*(.vectors)"))
        self.assertIn("not inside of KEEP()", self.stderr.getvalue())

    def test_startup_object(self):
        for expected, patterns in {
            True: ("*", "*startup.cpp.o*", "*/startup/startup.cpp.o*", "*s?artup.cpp.*"),
            False: ("*crt0.o", "crt0.o", "*xstartup.cpp.c", "*libc.a:*", "*startup.cpp", "*startup.c.o"),
            None: ("*.o", "*dir/startup/startup.cpp.o*", "?/startup/startup.cpp.o*", "CMakeFiles/*", "*crt*",
                   "*/a/b/startup/startup.cpp.obj", "*xstartup.cpp.o", "*startup[.]cpp.o*", "*startup[^x]cpp.o*"),
        }.items():
            for pattern in patterns:
                with self.subTest(pattern):
                    self.assertIs(find_vector_section.is_startup_object(pattern), expected)

    def test_include(self):
        (self.dir / "sub").mkdir()
        (self.dir / "sub" / "common.ld").write_text(script("KEEP(*(.vectors))"), encoding="utf-8")
        self.finds(".vectors", 'INCLUDE "sub/common.ld"')
        self.finds(".vectors", "INCLUDE common.ld", "-L", self.dir / "sub")
        self.rejects("add its directory with -L", "INCLUDE common.ld")
        self.rejects("without a file name", "INCLUDE")

    def test_include_with_an_unknown_directory(self):
        for name in ("first", "second"):
            (self.dir / name).mkdir()
            (self.dir / name / "common.ld").write_text(script(f"KEEP(*(.{name}_vectors))"), encoding="utf-8")
        first, second = ("-L", self.dir / "first"), ("-L", self.dir / "second")
        self.finds(".first_vectors", "INCLUDE common.ld", *first, "--unknown-library-dir", *second)
        self.rejects("is not known", "INCLUDE common.ld", "--unknown-library-dir", *first)
        self.rejects("is not known", "INCLUDE common.ld", "--unknown-library-dir")
        self.finds(".vectors", script("KEEP(*(.vectors))"), "--unknown-library-dir")

    def test_include_inside_of_a_section(self):
        (self.dir / "part.ld").write_text("KEEP(*(.vectors))", encoding="utf-8")
        self.finds(".vectors", script("INCLUDE part.ld"))

    def test_include_loop(self):
        self.rejects("includes itself", "INCLUDE in.ld")

    def test_include_bomb(self):
        for level in range(20):
            (self.dir / f"{level}.ld").write_text(f"INCLUDE {level + 1}.ld\n" * 2, encoding="utf-8")
        (self.dir / "20.ld").write_text("", encoding="utf-8")
        self.rejects("INCLUDE commands", "INCLUDE 0.ld")

    def test_several_scripts(self):
        memory = self.dir / "memory.ld"
        memory.write_text("MEMORY { FLASH (rx) : ORIGIN = 0, LENGTH = 1K }", encoding="utf-8")
        self.finds(".vectors", script("KEEP(*(.vectors))"), memory)

    def test_dependencies(self):
        (self.dir / "common.ld").write_text(script("KEEP(*(.vectors))"), encoding="utf-8")
        output = self.dir / "files.txt"
        self.finds(".vectors", "INCLUDE common.ld", "--dependencies", output)
        self.assertEqual([Path(line).name for line in output.read_text(encoding="utf-8").splitlines()],
                         ["in.ld", "common.ld"])

    def test_unsafe_names(self):
        for name in ('.vectors$(id)', ".vectors`id`", ".vectors\\", ".vectors'", ".vectors&id", ".vectors|id",
                     ".vectors\N{CYRILLIC SMALL LETTER A}", "-vectors", ".vectors" + "a" * 200):
            with self.subTest(name):
                self.rejects("no vector table section", script(f"KEEP(*({name}))"))

    def test_bad_input(self):
        self.assertEqual(self.run_tool(self.dir / "missing.ld"), 1)
        self.assertIn("no such file", self.stderr.getvalue())
        self.assertEqual(self.run_tool(self.dir), 1)
        self.assertIn("not a regular file", self.stderr.getvalue())
        self.rejects("not a text file", "\0")
        self.rejects("too big", " " * (find_vector_section.MAX_FILE_SIZE + 1))
        self.rejects("C preprocessor", '#include "a.h"\n' + script("KEEP(*(.vectors))"))
        self.rejects("parenthesis is not closed", "SECTIONS { .text : { KEEP(*(.vectors) } }")
        self.rejects("brace is not closed", "SECTIONS { .text : { KEEP(*(.vectors))")
        self.rejects("unexpected '}'", "}")
        self.rejects("no vector table", "")

    def test_command_line(self):
        path = ROOT / "examples" / "bsp" / "nRF54L15DK" / "nrf54_xxaa.ld"
        result = subprocess.run([sys.executable, ROOT / "tools" / "find_vector_section.py", path],
                                capture_output=True, text=True, check=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, ".isr_vector\n", ""))


if __name__ == "__main__":
    unittest.main()
