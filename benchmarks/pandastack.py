"""PandaStack: the REPL runs as a command with an open stdin, `sandbox.spawn`.

Run with `uv run -m benchmarks.pandastack [n] [--save LOCATION]`; see `main` in shared.py.

Design decisions
----------------

`run_code` gives running code no way to receive anything, so the REPL is started with `spawn`, which keeps a
command's stdin open (https://docs.pandastack.ai/docs/sandboxes/run-commands#interactive-input-stdin). The program
goes in the command itself, `python3 -c`, so there is no file to write first. We use PandaStack's blocking client,
which holds up the event loop while it waits.

Each session creates a sandbox from `code-interpreter`, the SDK's default template, with a 10 minute time to live
as a safety net, and deletes it at the end.

The protocol is JSON lines over the program's stdin and stdout, and the docstring of shared.py has what that
costs on every provider that uses it.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from pandastack import Client, ExecProcess, Sandbox

from .shared import STDIO_REPL, Pool, StdioSession, main


class PandaStackSession(StdioSession):
    process: ExecProcess

    def __init__(self, sandbox: Sandbox):
        self.sandbox = sandbox

    async def run(self, code: str) -> str:
        return self.sandbox.run_code(code).stdout

    async def start(self) -> None:
        self.process = self.sandbox.spawn(['python3', '-u', '-c', STDIO_REPL])

    async def write(self, line: str) -> None:
        self.process.write(line)

    async def readline(self) -> str:
        if line := self.process.stdout.readline():
            return line
        raise RuntimeError(f'the REPL exited with code {self.process.wait()}')


class PandaStackPool(Pool):
    def __init__(self) -> None:
        self.client = Client()

    @asynccontextmanager
    async def checkout(self) -> AsyncIterator[PandaStackSession]:
        sandbox = self.client.sandboxes.create(template='code-interpreter', ttl_seconds=600)
        try:
            yield PandaStackSession(sandbox)
        finally:
            sandbox.kill()


if __name__ == '__main__':
    main('pandastack', 'PandaStack', 'https://pandastack.ai', PandaStackPool())
