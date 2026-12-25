"""Decides whether an invocation is the resident server or a click on it.

Standard library only: this is all a click runs, and importing gi alone costs
about 220 ms.
"""
import fcntl
import os
import signal

_lock = None   # held for as long as this process is the server


def pidfile(name):
    return os.path.join(
        os.environ.get("XDG_RUNTIME_DIR") or "/tmp/%d" % os.getuid(),
        name + ".pid")


def claim_server(name):
    """Take the server lock. False if another process already holds it.

    The lock decides who the server is. The pid in the file only says whom to
    signal, so a stale file is harmless and nothing ever removes it.
    """
    global _lock
    try:
        _lock = open(pidfile(name), "ab", buffering=0)
        fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # SIGUSR1 kills by default, and a click can land before main() has
        # installed the handler.
        signal.signal(signal.SIGUSR1, signal.SIG_IGN)
        _lock.truncate(0)
        _lock.write(str(os.getpid()).encode())
    except BlockingIOError:
        return False
    except OSError:
        # No toggle, but the panel still works. Holding the lock without a pid
        # would leave clicks with nobody to signal, so let it go.
        _lock = None
    return True


def signal_server(name):
    """Toggle the panel in the process that holds the lock."""
    try:
        with open(pidfile(name)) as f:
            os.kill(int(f.read()), signal.SIGUSR1)
    except (OSError, ValueError):
        pass  # it is still starting and has not written its pid


def client_fast_path(name, usage, argv):
    """Exit code if this invocation needs no GTK at all, else None."""
    if any(a in ("-h", "--help") for a in argv):
        print(usage.strip())
        return 0
    if claim_server(name):
        return None  # no server running: become one
    # Declining to become a second server is also why the autostart needs no
    # pgrep guard, and it could not use one anyway, since
    # `pgrep -f sway-controlcenter` matches the shell that launched it.
    if "--server" not in argv:
        signal_server(name)
    return 0
