#!/usr/bin/env python3
"""Generate a startup.cpp MCU traits header from a CMSIS-SVD file.

The header <Name>Traits.h contains the IRQ catalog of the device (<Name>IRQn) and
the vector table traits (<Name>Traits), ready to be included from board.h.
Only the Python standard library is used.
"""

import argparse
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ARMV6M = ("NMI", "HardFault", "SVCall", "PendSV", "SysTick")
ARMV7M = ARMV6M + ("MemFault", "BusFault", "UsageFault", "DebugMon")
ARMV8M_BASE = ARMV6M  # the same exceptions, but a different architecture
ARMV8M_MAIN = ARMV7M + ("SecureFault",)

# <cpu><name> -> traits in soc/arm/CortexMTraits.h, exception names, max number of external IRQs.
# Keep in step with CortexMTraits.h. "CM0+" is not in the CMSIS-SVD schema, but some vendors use it.
CORES = {
    "CM0": ("CM0Traits", ARMV6M, 32),
    "CM0PLUS": ("CM0PlusTraits", ARMV6M, 32),
    "CM0+": ("CM0PlusTraits", ARMV6M, 32),
    "CM1": ("CM1Traits", ARMV6M, 32),
    "CM3": ("CM3Traits", ARMV7M, 240),
    "CM4": ("CM4Traits", ARMV7M, 240),
    "CM7": ("CM7Traits", ARMV7M, 240),
    "CM23": ("CM23Traits", ARMV8M_BASE, 240),
    "CM33": ("CM33Traits", ARMV8M_MAIN, 480),
    "CM35P": ("CM35PTraits", ARMV8M_MAIN, 480),
    "CM42": ("CM42Traits", ARMV8M_MAIN, 480),
    "CM52": ("CM52Traits", ARMV8M_MAIN, 480),
    "CM55": ("CM55Traits", ARMV8M_MAIN, 480),
    "CM85": ("CM85Traits", ARMV8M_MAIN, 480),
}

# Names that are already taken inside the generated struct by the inherited exception catalog.
CATALOG_NAMES = {"Exception", "ArchitectureIrqs", "Peripheral"}

CPP_KEYWORDS = set("""
alignas alignof and and_eq asm auto bitand bitor bool break case catch char char8_t char16_t char32_t
class co_await co_return co_yield compl concept const const_cast consteval constexpr constinit continue
decltype default delete do double dynamic_cast else enum explicit export extern false float for friend
goto if inline int long mutable namespace new noexcept not not_eq nullptr operator or or_eq private
protected public register reinterpret_cast requires return short signed sizeof static static_assert
static_cast struct switch template this thread_local throw true try typedef typeid typename union
unsigned using virtual void volatile wchar_t while xor xor_eq
""".split())

RESERVED_IRQ = re.compile(r"reserved_?\d*", re.IGNORECASE)


class SvdError(Exception):
    """The SVD file or the arguments cannot be converted."""


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


def to_identifier(text):
    """Turn a name into a valid C++ identifier that is not reserved for the implementation."""
    name = re.sub(r"[^A-Za-z0-9_]+", "_", text.strip())
    name = re.sub(r"__+", "_", name).strip("_")
    if not name:
        raise SvdError(f"cannot make a C++ identifier from {text!r}")
    if name[0].isdigit():
        name = "IRQ_" + name
    if name in CPP_KEYWORDS:
        name += "_"
    return name


def parse_int(text, what):
    """Parse an SVD scaledNonNegativeInteger: decimal, 0x hexadecimal, # or 0b binary."""
    value = (text or "").strip().lower().removeprefix("+")
    if re.fullmatch(r"[0-9]{1,20}", value):
        return int(value, 10)
    if re.fullmatch(r"0x[0-9a-f]{1,16}", value):
        return int(value, 16)
    if re.fullmatch(r"(#|0b)[01]{1,64}", value):
        return int(value.removeprefix("#").removeprefix("0b"), 2)
    raise SvdError(f"{what}: {text!r} is not a non-negative integer")


def child_text(element, tag, what):
    text = (element.findtext(tag) or "").strip()
    if not text:
        raise SvdError(f"{what}: <{tag}> is missing or empty")
    return text


class NoDtdBuilder(ET.TreeBuilder):
    """SVD files have no use for a DTD, and entities are a way to exhaust memory."""

    def doctype(self, name, pubid, system):
        raise SvdError("DOCTYPE declarations are not allowed")


def load_svd(path):
    if not path.is_file():
        raise SvdError(f"{path}: no such file")
    try:
        root = ET.parse(path, ET.XMLParser(target=NoDtdBuilder())).getroot()
    except (ET.ParseError, LookupError, ValueError) as error:
        raise SvdError(f"{path}: not a valid XML file: {error}") from error
    except OSError as error:
        raise SvdError(f"cannot read {path}: {error.strerror}") from error
    if root.tag != "device":
        raise SvdError(f"{path}: not an SVD file, the root element is <{root.tag}>, expected <device>")
    return root


def collect_irqs(root, core_exceptions, max_irqs, extra_irqs=()):
    """Return a sorted list of unique (number, name) and the highest number, reserved slots included.

    extra_irqs are (name, number) pairs from the command line, they are never skipped as reserved."""
    # Only the interrupts of peripherals: <vendorExtensions> can have any elements, also named <interrupt>.
    found = [(child_text(interrupt, "name", "interrupt"), interrupt.findtext("value"), False)
             for interrupt in root.findall("./peripherals/peripheral/interrupt")]
    found += [(name, number, True) for name, number in extra_irqs]

    irqs = {}  # name -> number
    highest = -1
    for raw_name, raw_number, is_extra in found:
        number = parse_int(raw_number, f"interrupt {raw_name}")
        if number >= max_irqs:
            raise SvdError(f"interrupt {raw_name}: number {number} is out of range, the core has {max_irqs} at most")
        highest = max(highest, number)
        if RESERVED_IRQ.fullmatch(raw_name) and not is_extra:
            continue

        name = to_identifier(raw_name)
        if name != raw_name:
            warn(f"interrupt {raw_name!r} is renamed to {name}")
        if name in core_exceptions or name in CATALOG_NAMES:
            raise SvdError(f"interrupt {name}: the name is already used by the core exception catalog")
        if irqs.setdefault(name, number) != number:
            raise SvdError(f"interrupt {name}: two different numbers, {irqs[name]} and {number}")

    if not irqs:
        raise SvdError("no interrupts found")
    return sorted((number, name) for name, number in irqs.items()), highest


def render(source, name, core_traits, irqs, irq_count, secure_fault, extra_irqs=()):
    entries = "\n".join(f"        {irq} = {number}," for number, irq in irqs)
    added = "".join(f"// Added with --irq, not in the SVD file: {irq} = {number}\n" for irq, number in extra_irqs)
    features = ", {.SecureFault = true}" if secure_fault else ""
    return f"""\
// Generated by tools/svd2traits.py from {source}. Do not edit.
// An SVD file can miss interrupts: compare the list with the vendor device header.
{added}
#pragma once

#include "CortexMTraits.h"

struct {name}IRQn : {core_traits}::Irqs
{{
    enum class Peripheral : int
    {{
{entries}
    }};
    using enum Peripheral;
}};

using {name}Traits = startup::arm::DeviceTraits<{name}IRQn, {irq_count}{features}>;
"""


def generate(svd_path, name=None, irq_count=None, secure_fault=False, extra_irqs=()):
    """Return (header file name, header text)."""
    root = load_svd(svd_path)

    cpu = root.find("cpu")
    if cpu is None:
        raise SvdError("<cpu> is missing, the core is unknown")
    cpu_name = child_text(cpu, "name", "cpu")
    if cpu_name.upper() not in CORES:
        raise SvdError(f"core {cpu_name!r} is not supported, expected one of: {', '.join(CORES)}")
    core_traits, exceptions, max_irqs = CORES[cpu_name.upper()]
    if secure_fault and "SecureFault" not in exceptions:
        raise SvdError(f"--secure-fault: core {cpu_name} has no SecureFault exception")

    if name is None:
        name = to_identifier(child_text(root, "name", "device"))
    elif to_identifier(name) != name:
        raise SvdError(f"--name: {name!r} is not a usable C++ identifier")
    if f"{name}Traits" in {core[0] for core in CORES.values()}:
        raise SvdError(f"{name}Traits is already a core type in CortexMTraits.h, "
                       f"choose another name, for example --name {name}Device")
    # The header would include itself. File names can be case-insensitive.
    if name.lower() == "cortexm":
        raise SvdError(f"{name}Traits.h is the name of the library header that the traits include, "
                       f"choose another name, for example --name {name}Device")

    irqs, highest = collect_irqs(root, exceptions, max_irqs, extra_irqs)
    count = highest + 1
    declared = cpu.findtext("deviceNumInterrupts")
    if declared is not None:
        count = max(count, parse_int(declared, "deviceNumInterrupts"))
    if irq_count is not None:
        if irq_count < count:
            raise SvdError(f"--irq-count: {irq_count} is too small, the device needs {count}")
        count = irq_count
    if count > max_irqs:
        raise SvdError(f"{count} interrupts do not fit, the core has {max_irqs} at most")

    source = re.sub(r"[^\w.+ -]", "_", svd_path.name, flags=re.ASCII)
    return f"{name}Traits.h", render(source, name, core_traits, irqs, count, secure_fault, extra_irqs)


def write_header(path, text, force):
    """Write through a temporary file, so that a failure never leaves a partial header."""
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent,
                                         prefix=f".{path.name}.", delete=False) as file:
            temporary = file.name
            file.write(text)
        umask = os.umask(0)
        os.umask(umask)
        os.chmod(temporary, 0o666 & ~umask)
        if force:
            os.replace(temporary, path)
            temporary = None
        else:
            # Unlike a check before os.replace, a hard link can't overwrite a header written in the meantime.
            try:
                os.link(temporary, path)
            except FileExistsError:
                raise
            except OSError as error:
                raise SvdError(f"cannot create {path}: {error.strerror}. If the file system has no hard links, "
                               "use --force, it overwrites an existing header") from error
    except FileExistsError as error:
        if not path.exists() or temporary is None:
            raise SvdError(f"cannot write {path}: {error.strerror}") from error
        raise SvdError(f"{path} already exists, use --force to overwrite it") from error
    except OSError as error:
        raise SvdError(f"cannot write {path}: {error.strerror}") from error
    finally:
        if temporary is not None:
            os.unlink(temporary)


def irq_option(text):
    name, separator, number = text.partition("=")
    try:
        if not separator or to_identifier(name) != name:
            raise SvdError("")
        return name, str(parse_int(number, name))
    except SvdError:
        raise argparse.ArgumentTypeError(f"{text!r} is not NAME=NUMBER with a usable C++ identifier") from None


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Generate <Name>Traits.h, a startup.cpp MCU traits header, from a CMSIS-SVD file.",
        epilog="example: %(prog)s STM32F411.svd soc/ST --name STM32F411")
    parser.add_argument("svd", type=Path, help="input CMSIS-SVD file (.svd or .xml)")
    parser.add_argument("output_dir", type=Path, help="output folder, created if it does not exist")
    parser.add_argument("--name", help="prefix of the generated types and of the file (default: device name in the SVD)")
    parser.add_argument("--irq", type=irq_option, action="append", default=[], metavar="NAME=N", dest="irqs",
                        help="add an interrupt that the SVD misses or marks as reserved, can be repeated")
    parser.add_argument("--irq-count", type=int, metavar="N",
                        help="number of external IRQ slots, if the SVD misses the last ones")
    parser.add_argument("--secure-fault", action="store_true",
                        help="enable SecureFault: the image boots in Secure state on a core with TrustZone")
    parser.add_argument("--force", action="store_true", help="overwrite an existing header")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        file_name, text = generate(args.svd, args.name, args.irq_count, args.secure_fault, args.irqs)
        path = args.output_dir / file_name
        write_header(path, text, args.force)
    except SvdError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
