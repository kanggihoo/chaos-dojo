"""Open a remote chaos-lab Grafana dashboard over SSH in the local browser."""

import argparse
import shlex
import socket
import subprocess
import sys
import threading
import time
import webbrowser


def find_lgtm(host):
    """Return (run_id, host_port) for the running remote lgtm container, or None."""
    script = (
        'cid=$(docker ps --filter "label=chaos-lab.role=lgtm" --format "{{.ID}}" | head -n 1); '
        '[ -n "$cid" ] || exit 1; '
        'docker inspect --format "{{index .Config.Labels \\"chaos-lab.run-id\\"}} '
        '{{(index (index .NetworkSettings.Ports \\"3000/tcp\\") 0).HostPort}}" "$cid"'
    )
    res = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", host, script],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return None
    parts = res.stdout.strip().split()
    if len(parts) != 2 or not parts[1].isdigit():
        return None
    return parts[0], int(parts[1])


def wait_port(port, proc, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def open_tunnel(host, run_id, port):
    """Start SSH port forwarding and open the Grafana URL in the default browser."""
    url = f"http://127.0.0.1:{port}/d/chaos-lab/chaos-lab?var-run_id={run_id}&refresh=5s"
    proc = subprocess.Popen(["ssh", "-N", "-L", f"{port}:127.0.0.1:{port}", host])
    if not wait_port(port, proc):
        proc.terminate()
        raise RuntimeError(f"failed to open SSH tunnel on 127.0.0.1:{port}")
    print(f"Grafana: {url}", flush=True)
    webbrowser.open(url)
    return proc


def attach(host):
    info = find_lgtm(host)
    if info is None:
        print(f"error: no running chaos-lab lgtm container on {host}", file=sys.stderr)
        return 1
    run_id, port = info
    tunnel = open_tunnel(host, run_id, port)
    print("Press Ctrl+C to close the tunnel.", flush=True)
    try:
        return tunnel.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        tunnel.terminate()
        tunnel.wait()


def run_and_attach(host, repo, chaos_args):
    if not chaos_args:
        print("error: provide scenario and options after 'run'", file=sys.stderr)
        return 2
    stop = threading.Event()
    tunnel_holder = []

    def watch():
        while not stop.is_set():
            info = find_lgtm(host)
            if info is not None:
                try:
                    tunnel_holder.append(open_tunnel(host, *info))
                except RuntimeError as exc:
                    print(f"warning: {exc}", file=sys.stderr)
                return
            stop.wait(2.0)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    quoted = " ".join(shlex.quote(a) for a in chaos_args)
    remote_cmd = f'export PATH="$HOME/.local/bin:$PATH"; cd {repo} && uv run chaos run {quoted}'
    try:
        return subprocess.run(["ssh", "-tt", host, remote_cmd]).returncode
    except KeyboardInterrupt:
        return 130
    finally:
        stop.set()
        for t in tunnel_holder:
            t.terminate()
            t.wait()


def main():
    p = argparse.ArgumentParser(
        description="Connect local browser to remote chaos-lab Grafana over SSH.",
    )
    p.add_argument("--host", default="minipc", help="SSH host alias (default: minipc)")
    p.add_argument("--repo", default="~/chaos-dojo", help="Remote repo path (default: ~/chaos-dojo)")
    p.add_argument("args", nargs=argparse.REMAINDER, help="Optional: run <scenario> [chaos run options]")
    ns = p.parse_args()

    if not ns.args:
        return attach(ns.host)
    if ns.args[0] == "run":
        return run_and_attach(ns.host, ns.repo, ns.args[1:])
    p.error(f"unknown subcommand: {ns.args[0]} (expected 'run' or no arguments)")


if __name__ == "__main__":
    raise SystemExit(main())
