#!/usr/bin/env python3
"""Tests of tools/svd2traits.py. Run: python3 tests/test_svd2traits.py"""

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import svd2traits  # noqa: E402


def svd(*irqs, cpu="CM4", extra="", name="DEV"):
    interrupts = "".join(f"<interrupt><name>{n}</name><value>{v}</value></interrupt>" for n, v in irqs)
    return (f"<device><name>{name}</name><cpu><name>{cpu}</name>{extra}</cpu><peripherals><peripheral>"
            f"<name>P</name>{interrupts}</peripheral></peripherals></device>")


def irqs_of(header):
    return {name: int(number) for name, number in re.findall(r"^ +(\w+) = (\d+),", header, re.MULTILINE)}


class Converter(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = Path(directory.name)
        self.input = self.dir / "in.svd"
        self.out = self.dir / "out"

    def run_tool(self, text, *args):
        self.input.write_text(text, encoding="utf-8")
        stdout, self.stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(self.stderr):
            return svd2traits.main([str(self.input), str(self.out), *args])

    def convert(self, text, *args, name="DEV"):
        self.assertEqual(self.run_tool(text, *args), 0, self.stderr.getvalue())
        return (self.out / f"{name}Traits.h").read_text(encoding="utf-8")

    def rejects(self, message, text, *args):
        self.assertEqual(self.run_tool(text, *args), 1)
        self.assertIn(message, self.stderr.getvalue())
        self.assertFalse(self.out.exists() and list(self.out.iterdir()))

    def test_sorts_and_merges_duplicates_and_keeps_aliases(self):
        header = self.convert(svd(("B", "0x5"), ("A", 1), ("B", 5), ("C", "#101")))
        self.assertEqual(list(irqs_of(header).items()), [("A", 1), ("B", 5), ("C", 5)])
        self.assertIn("DeviceTraits<DEVIRQn, 6>;", header)

    def test_reserved_slots_are_counted_but_not_named(self):
        header = self.convert(svd(("A", 0), ("Reserved25", 9)))
        self.assertEqual(irqs_of(header), {"A": 0})
        self.assertIn("DeviceTraits<DEVIRQn, 10>;", header)

    def test_slot_count_sources(self):
        text = svd(("A", 0), extra="<deviceNumInterrupts>20</deviceNumInterrupts>")
        self.assertIn("DEVIRQn, 20>", self.convert(text))
        self.assertIn("DEVIRQn, 30>", self.convert(text, "--irq-count", "30", "--force"))

    def test_irq_count_too_small(self):
        self.rejects("too small", svd(("A", 4)), "--irq-count", "4")

    def test_names_become_identifiers(self):
        header = self.convert(svd(("USART1 / LIN", 0), ("2D", 1), ("default", 2)))
        self.assertEqual(irqs_of(header), {"USART1_LIN": 0, "IRQ_2D": 1, "default_": 2})
        self.assertIn("is renamed to", self.stderr.getvalue())

    def test_name_and_secure_fault_options(self):
        header = self.convert(svd(("A", 0), cpu="CM33"), "--name", "Mine", "--secure-fault", name="Mine")
        self.assertIn("struct MineIRQn : CM33Traits::Irqs", header)
        self.assertIn("MineIRQn, 1, {.SecureFault = true}>", header)

    def test_rejects_bad_options(self):
        self.rejects("--name", svd(("A", 0)), "--name", "../x")
        self.rejects("no SecureFault", svd(("A", 0)), "--secure-fault")

    def test_rejects_bad_irqs(self):
        self.rejects("two different numbers", svd(("A", 0), ("A", 1)))
        self.rejects("core exception catalog", svd(("SysTick", 0)))
        self.rejects("out of range", svd(("A", 32), cpu="CM0"))
        self.rejects("non-negative", svd(("A", -1)))
        self.rejects("<name> is missing", svd(("", 1)))
        self.rejects("no interrupts", svd())

    def test_rejects_bad_files(self):
        self.rejects("not a valid XML", "<device>")
        self.rejects("not an SVD", "<html/>")
        self.rejects("<cpu> is missing", "<device><name>X</name></device>")
        self.rejects("not supported", svd(("A", 0), cpu="CA53"))
        self.rejects("DOCTYPE", '<!DOCTYPE device [<!ENTITY a "b">]>' + svd(("A", 0)))
        self.input.unlink()
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(svd2traits.main([str(self.input), str(self.out)]), 1)
        self.assertIn("no such file", stderr.getvalue())

    def test_existing_header_needs_force(self):
        self.convert(svd(("A", 0)))
        self.assertEqual(self.run_tool(svd(("B", 0))), 1)
        self.assertIn("--force", self.stderr.getvalue())
        self.assertEqual(irqs_of((self.out / "DEVTraits.h").read_text()), {"A": 0})
        self.assertEqual(irqs_of(self.convert(svd(("B", 0)), "--force")), {"B": 0})
        self.assertEqual([p.name for p in self.out.iterdir()], ["DEVTraits.h"])


    def test_header_created_in_the_meantime_is_kept(self):
        path = self.out / "DEVTraits.h"
        real_chmod = os.chmod

        def another_generator(*args):
            real_chmod(*args)
            path.write_text("other", encoding="utf-8")

        with mock.patch.object(svd2traits.os, "chmod", another_generator):
            self.assertEqual(self.run_tool(svd(("A", 0))), 1)
        self.assertIn("already exists", self.stderr.getvalue())
        self.assertEqual(path.read_text(encoding="utf-8"), "other")
        self.assertEqual([p.name for p in self.out.iterdir()], ["DEVTraits.h"])

    def test_file_system_without_hard_links(self):
        with mock.patch.object(svd2traits.os, "link", side_effect=PermissionError(1, "Operation not permitted")):
            self.rejects("no hard links", svd(("A", 0)))
            self.convert(svd(("A", 0)), "--force")

    def test_rejects_names_of_core_types(self):
        self.rejects("--name CM4Device", svd(("A", 0)), "--name", "CM4")
        self.rejects("--name CM33Device", svd(("A", 0), name="CM33"))

    def test_rejects_name_of_library_header(self):
        self.rejects("--name CortexMDevice", svd(("A", 0)), "--name", "CortexM")
        self.rejects("--name CortexMDevice", svd(("A", 0), name="CortexM"))
        self.rejects("--name cortexmDevice", svd(("A", 0)), "--name", "cortexm")

    def test_ignores_vendor_extensions(self):
        extension = "<vendorExtensions><interrupt><name>Extra</name><value>102</value></interrupt></vendorExtensions>"
        header = self.convert(svd(("A", 0)).replace("</device>", extension + "</device>"))
        self.assertEqual(irqs_of(header), {"A": 0})
        self.assertIn("DEVIRQn, 1>", header)

    def test_irq_option(self):
        header = self.convert(svd(("Reserved16", 0), ("A", 1)), "--irq", "COMBINED=0", "--irq", "LAST=0x5")
        self.assertEqual(irqs_of(header), {"COMBINED": 0, "A": 1, "LAST": 5})
        self.assertIn("// Added with --irq, not in the SVD file: COMBINED = 0\n", header)
        self.assertIn("DEVIRQn, 6>", header)

    def test_rejects_bad_irq_option(self):
        self.rejects("two different numbers", svd(("A", 1)), "--irq", "A=2")
        for value in ("A", "A=", "A=-1", "A B=1", "=1"):
            with self.subTest(value), self.assertRaises(SystemExit):
                self.run_tool(svd(("A", 1)), "--irq", value)

    def test_supports_all_cores_of_the_library(self):
        library = re.findall(r"^using (CM\w+Traits) =", (ROOT / "soc/arm/CortexMTraits.h").read_text(), re.MULTILINE)
        self.assertIn("CM42Traits", library)
        self.assertEqual({core[0] for core in svd2traits.CORES.values()}, set(library))

    @unittest.skipUnless(shutil.which(os.environ.get("CXX", "c++")), "no C++ compiler")
    def test_headers_of_all_cores_compile(self):
        for index, cpu in enumerate(svd2traits.CORES):
            self.convert(svd(("A", 0), ("B", 7), cpu=cpu), "--name", f"Dev{index}", name=f"Dev{index}")
        source = "".join(f'#include "Dev{i}Traits.h"\nstatic_assert(Dev{i}Traits::VectorTableSize == 24);\n'
                         for i in range(len(svd2traits.CORES)))
        result = subprocess.run(
            [os.environ.get("CXX", "c++"), "-std=c++20", "-Wall", "-Wextra", "-pedantic-errors", "-fsyntax-only",
             f"-I{ROOT / 'core'}", f"-I{ROOT / 'soc/arm'}", f"-I{self.out}", "-x", "c++", "-"],
            input=source, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class ExampleFiles(unittest.TestCase):
    """The stripped SVD files in examples/svd against the trait headers in examples/soc."""

    def compare(self, svd_file, header, missing_in_svd):
        _, text = svd2traits.generate(ROOT / "examples/svd" / svd_file)
        generated = irqs_of(text)
        manual = irqs_of((ROOT / "examples/soc" / header).read_text(encoding="utf-8"))
        self.assertEqual(set(manual.items()) - set(generated.items()), missing_in_svd)
        return set(generated.items()) - set(manual.items())

    def test_stm32f411(self):
        extra = self.compare("STM32F411.svd", "ST/STM32F411/STM32F4xxTraits.h", {
            ("EXTI16", 1), ("EXTI21", 2), ("EXTI22", 3), ("EXTI17", 41), ("RTC_ALARM", 41), ("EXTI18", 42),
            ("FPU", 81)})
        self.assertEqual(extra, {("RTC_Alarm", 41)})

    def test_nrf54l15(self):
        extra = self.compare("nrf54l15_application.svd", "Nordic/nRF54L/nrf54L15Traits.h", {
            ("AAR00", 70), ("CCM00", 70), ("CM33SS", 84), ("RTC10", 134), ("AAR10_CCM10", 136), ("AAR10", 136),
            ("CCM10", 136), ("ECB10", 137), ("CLOCK_POWER", 261)})
        self.assertEqual(extra, set())

    def test_generated_headers_are_up_to_date(self):
        name, text = svd2traits.generate(ROOT / "examples/svd/MCXA156.xml",
                                         extra_irqs=[("OR_IRQ1_TO_IRQ88", "0")])
        self.assertEqual((ROOT / "examples/soc/NXP/MCXA156" / name).read_text(encoding="utf-8"), text)


if __name__ == "__main__":
    unittest.main()
