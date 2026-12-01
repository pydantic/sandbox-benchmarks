"""The same tune as play_tune.py, run in a VM from Archil's serverless exec. Needs ARCHIL_API_KEY.

Follows the streamed exec (`exec(..., stream=True)`, `send_input`, `output`) of https://pypi.org/project/archil/
"""

import json
import shlex
import sys

from archil import Archil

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
    client = Archil(region='aws-us-east-1')
    with speakers:
        # the VM ends when the tune's process does
        process = client.exec(
            command=shlex.join(['python3', '-u', '-c', stub + code]), stream=True, collect_output=False
        )
        buffer = b''
        # every line the code prints has to be a call, anything else breaks the protocol
        for output in process.output():
            if output.stream == 'stderr':
                sys.stderr.buffer.write(output.data)
                continue
            buffer += output.data
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n', 1)
                process.send_input(run_call(line.decode()))


if __name__ == '__main__':
    main()
