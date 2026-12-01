"""Archil: each session is a fresh VM from Archil's serverless exec, with the REPL on its stdin and stdout.

Run with `uv run -m benchmarks.archil [n] [--save LOCATION]`; see `main` in shared.py.

Design decisions
----------------

Archil's serverless exec runs a command in a fresh VM and removes the VM when the command ends, with no sandbox to
create or delete (https://pypi.org/project/archil/). A session is one such VM: `run` is a one-shot `exec` of
`python3 -c`, and the REPL is a streamed exec (`exec(..., stream=True)`), which returns the process with its stdin
and stdout on one WebSocket: `send_input` writes to its stdin and `output()` yields its output as it arrives.
Disconnecting ends the process and its VM, which is how a session ends. The VMs run Archil's default exec image,
whose `python3` is 3.10, in `aws-us-east-1`, the nearest region to GCP us-east4.

The protocol is JSON lines over the program's stdin and stdout, and the docstring of shared.py has what that
costs on every provider that uses it. Archil's docs have nothing on calling functions on the host: the SDK only
documents writing to the stdin of a running process, which is what we send those JSON lines over.
"""

import shlex
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Self

import archil

from .shared import STDIO_REPL, Pool, StdioSession, main


class ArchilSession(StdioSession):
    def __init__(self, client: Any):
        self.client = client
        self.process: Any = None
        self.lines: Any = None

    async def run(self, code: str) -> str:
        return (await self.client.exec.aio(command=shlex.join(['python3', '-c', code]))).stdout

    async def start(self) -> None:
        self.process = await self.client.exec.aio(
            command=shlex.join(['python3', '-u', '-c', STDIO_REPL]), stream=True, collect_output=False
        )
        self.lines = self.read_lines()

    async def read_lines(self) -> AsyncIterator[str]:
        buffer = b''
        # stderr carries what the feeds print, so only stdout is the protocol
        async for output in self.process.output.aio():
            if output.stream == 'stdout':
                buffer += output.data
                while b'\n' in buffer:
                    line, buffer = buffer.split(b'\n', 1)
                    yield line.decode()

    async def write(self, line: str) -> None:
        await self.process.send_input.aio(line)

    async def readline(self) -> str:
        return await anext(self.lines)


class ArchilPool(Pool):
    """Reads `ARCHIL_API_KEY`; the key decides the account the execs run in."""

    def __init__(self) -> None:
        self.client: Any = None

    async def __aenter__(self) -> Self:
        self.client = archil.Archil(region='aws-us-east-1')
        return self

    @asynccontextmanager
    async def checkout(self) -> AsyncIterator[ArchilSession]:
        session = ArchilSession(self.client)
        try:
            yield session
        finally:
            # a reader left suspended on the output gives 'asynchronous generator is already running' at exit
            if session.lines is not None:
                await session.lines.aclose()
            if session.process is not None:
                await session.process.disconnect.aio()


if __name__ == '__main__':
    main('archil', 'Archil', 'https://archil.com', ArchilPool())
