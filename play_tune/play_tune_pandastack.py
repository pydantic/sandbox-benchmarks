"""The same tune as play_tune.py, run in a PandaStack sandbox. Needs PANDASTACK_API_KEY.

Follows the interactive input of https://docs.pandastack.ai/docs/sandboxes/run-commands#interactive-input-stdin
"""

import json
import sys

from pandastack import Client

from play_tune import code, play, speakers

# there is no built-in way for code in the sandbox to call a function on this machine, so this goes at the
# top of the code: each call is written to stdout as a line of JSON, and the result is read from stdin
stub = """
import json, sys

def call(name, *args):
    print(json.dumps({"call": name, "args": args}), flush=True)
    reply = json.loads(sys.stdin.readline())
    if "error" in reply:
        raise RuntimeError(reply["error"])
    return reply["result"]

def play(note, seconds):
    return call("play", note, seconds)
"""

# the functions the sandbox may call
functions = {'play': play}


def run_call(line: str) -> str:
    request = json.loads(line)
    try:
        reply = {'result': functions[request['call']](*request['args'])}
    except Exception as e:
        reply = {'error': repr(e)}
    return json.dumps(reply) + '\n'


def main() -> None:
    sandbox = Client().sandboxes.create(template='code-interpreter', ttl_seconds=600)
    try:
        with speakers, sandbox.spawn(['python3', '-u', '-c', stub + code]) as process:
            # every line the code prints has to be a call, anything else breaks the protocol
            for line in process.stdout:
                process.write(run_call(line))
            print(process.stderr.read(), end='', file=sys.stderr)
            process.wait()
    finally:
        sandbox.kill()


if __name__ == '__main__':
    main()
