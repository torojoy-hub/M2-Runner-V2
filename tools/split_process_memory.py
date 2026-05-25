#!/usr/bin/env python3
"""Split runner_v2/memory.py into runner_v2/process_memory/ package."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runner_v2" / "memory.py"
OUT = ROOT / "runner_v2" / "process_memory"

lines = SRC.read_text(encoding="utf-8").splitlines(keepends=True)
dll_i = next(i for i, l in enumerate(lines) if "# ---- DLL Injection" in l)
scan_i = next(i for i, l in enumerate(lines) if l.strip() == "def iter_regions(self, start: int, end: int):")
class_i = next(i for i, l in enumerate(lines) if l.startswith("class ProcessMemory:"))
open_i = next(i for i, l in enumerate(lines) if l.strip().startswith("def open(self"))

header = "".join(lines[:class_i])
types_tail = "".join(lines[class_i + 1 : open_i])  # __init__ + _bind
io_body = "".join(lines[open_i:dll_i])
dll_body = "".join(lines[dll_i:scan_i])
scan_body = "".join(lines[scan_i:])

OUT.mkdir(parents=True, exist_ok=True)

(OUT / "types.py").write_text(
    header
    + "\n\n"
    + "class ProcessMemoryBase:\n"
    + types_tail,
    encoding="utf-8",
)

IO_IMPORTS = '''# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import math
import struct
import time

from ..log_util import log_exception, log_exception_throttled
from ..win_process import (
    MEM_RELEASE,
    PROCESS_ACCESS_INJECT,
    PROCESS_ACCESS_SCAN,
    alloc_remote_executable,
)
from .types import M2_OFFSETS, MonsterRow, ProcessMemoryBase, psutil


class ProcessMemoryIO(ProcessMemoryBase):
'''

(OUT / "io.py").write_text(
    IO_IMPORTS + io_body,
    encoding="utf-8",
)

(OUT / "dll.py").write_text(
    "# -*- coding: utf-8 -*-\n"
    "from __future__ import annotations\n\n"
    "import time\n"
    "from typing import Any, Callable\n\n"
    "from ..log_util import log_exception\n"
    "from .types import MonsterRow\n\n"
    "class ProcessMemoryDLL:\n"
    + dll_body.replace("from .m2_", "from ..m2_").replace("from .config", "from ..config"),
    encoding="utf-8",
)

SCAN_IMPORTS = '''# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import struct
import time

from ..log_util import log_exception
from .types import (
    MEMORY_BASIC_INFORMATION,
    MEM_COMMIT,
    PAGE_GUARD,
    PAGE_NOACCESS,
    MonsterRow,
)


class ProcessMemoryScan:
'''

(OUT / "scan.py").write_text(
    SCAN_IMPORTS + scan_body.replace("from .core.", "from ..core."),
    encoding="utf-8",
)

(OUT / "__init__.py").write_text(
    '''# -*- coding: utf-8 -*-
"""Process memory facade — split from legacy memory.py (io / dll / scan)."""
from __future__ import annotations

from .dll import ProcessMemoryDLL
from .io import ProcessMemoryIO
from .scan import ProcessMemoryScan
from .types import (
    M2_OFFSETS,
    MEMORY_BASIC_INFORMATION,
    MEM_COMMIT,
    MEM_RELEASE,
    MEM_RESERVE,
    MonsterRow,
    PAGE_GUARD,
    PAGE_NOACCESS,
    PROCESS_ACCESS_INJECT,
    PROCESS_ACCESS_SCAN,
    PROCESS_CREATE_THREAD,
    PROCESS_QUERY_INFORMATION,
    PROCESS_VM_OPERATION,
    PROCESS_VM_READ,
    PROCESS_VM_WRITE,
    SYNCHRONIZE,
    WAIT_OBJECT_0,
    alloc_remote_executable,
)


class ProcessMemory(ProcessMemoryIO, ProcessMemoryDLL, ProcessMemoryScan):
    """RPM read/write, DLL pipe channel, monster tree scan."""


__all__ = [
    "ProcessMemory",
    "MonsterRow",
    "MEMORY_BASIC_INFORMATION",
    "M2_OFFSETS",
    "MEM_COMMIT",
    "MEM_RELEASE",
    "MEM_RESERVE",
    "PAGE_GUARD",
    "PAGE_NOACCESS",
    "PROCESS_ACCESS_INJECT",
    "PROCESS_ACCESS_SCAN",
    "PROCESS_CREATE_THREAD",
    "PROCESS_QUERY_INFORMATION",
    "PROCESS_VM_OPERATION",
    "PROCESS_VM_READ",
    "PROCESS_VM_WRITE",
    "SYNCHRONIZE",
    "WAIT_OBJECT_0",
    "alloc_remote_executable",
]
''',
    encoding="utf-8",
)

print(f"Wrote {OUT}")
