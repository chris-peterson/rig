"""Ask the running Codex launcher to show its picker using the system Python."""

import os
import select
import stat
import sys
from pathlib import Path
from uuid import UUID, uuid4


def main():
    request = os.environ.get("RIG_CODEX_PICKER_REQUEST")
    if not request:
        sys.exit("This session has no rig picker. Start Codex with uv run --script dev/codex-switch.py from the rig checkout.")
    try:
        thread = UUID(os.environ.get("CODEX_THREAD_ID", ""))
    except ValueError:
        sys.exit("Codex didn't supply the active thread ID.")
    try:
        fd = os.open(request, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "wb", buffering=0) as pipe:
            if not stat.S_ISFIFO(os.fstat(fd).st_mode):
                sys.exit("The launcher's picker channel isn't a pipe.")
            token = uuid4()
            message = thread.bytes + token.bytes
            if pipe.write(message) != len(message):
                sys.exit("The launcher is busy. Try the picker again.")
            reply = Path(request).with_name(token.hex)
            closed = select.poll()
            closed.register(fd, select.POLLERR | select.POLLHUP)
            while True:
                try:
                    result = reply.read_text()
                except FileNotFoundError:
                    if closed.poll(200):
                        return
                    continue
                if result:
                    print(result)
                return
    except OSError as error:
        sys.exit(f"Can't contact the launcher's picker: {error}")


if __name__ == "__main__":
    main()
