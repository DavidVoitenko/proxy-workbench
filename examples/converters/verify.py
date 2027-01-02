"""Check generated sample configs using real, version-pinned containers.

Only documentation-range addresses are used. Containers have no network and
are run in configuration-check mode, not as proxy servers.
"""
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid


@dataclass(frozen=True)
class Program:
    image: str
    entrypoint: str
    target: str
    arguments: tuple


# Each executable is the image's own binary. Override the normal image
# entrypoint so it does not launch or initialize a proxy server.
# nginx: https://hub.docker.com/_/nginx
# Squid: https://hub.docker.com/r/ubuntu/squid (Canonical)
# Xray: https://github.com/XTLS/Xray-core/pkgs/container/xray-core
PROGRAMS = {
    "nginx": Program(
        "nginx:1.30.9-trixie",
        "/usr/sbin/nginx",
        "/tmp/proxy-workbench-check.conf",
        ("-t", "-c", "/tmp/proxy-workbench-check.conf"),
    ),
    "squid": Program(
        "ubuntu/squid:7.2-26.04_stable",
        "/usr/sbin/squid",
        "/tmp/proxy-workbench-check.conf",
        ("-k", "parse", "-f", "/tmp/proxy-workbench-check.conf"),
    ),
    "xray": Program(
        "ghcr.io/xtls/xray-core:26.12.22",
        "/usr/local/bin/xray",
        "/tmp/proxy-workbench-check.json",
        ("run", "-test", "-config", "/tmp/proxy-workbench-check.json"),
    ),
}

SAMPLE = ("http://192.0.2.10:8080", "socks5://192.0.2.20:1080")
CHECK_TIMEOUT = 180


def generate_config(program, case, lines, directory):
    """Use the actual standalone converter CLI on a temporary list."""
    input_path = directory / f"{case}-proxies.txt"
    input_path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    script = Path(__file__).resolve().with_name(f"{program}.py")
    result = subprocess.run(
        [sys.executable, str(script), str(input_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or f"converter exited {result.returncode}")
    output = result.stdout
    if program == "nginx":
        # The standalone output is a main-context stream fragment.
        # Supply the mandatory events block, without editing the fragment.
        output = "events {}\n" + output
    target = directory / f"{program}-{case}{Path(PROGRAMS[program].target).suffix}"
    target.write_text(output, encoding="utf-8")
    # Xray's official image runs as a non-root user; the bind-mounted file
    # contains only our public documentation-range fixture and must be readable.
    target.chmod(0o644)
    return target


def docker_command(docker, program, config, name):
    spec = PROGRAMS[program]
    return [
        docker, "run", "--rm", "--network", "none", "--name", name,
        "--security-opt", "no-new-privileges",
        "--volume", f"{config.resolve()}:{spec.target}:ro",
        "--entrypoint", spec.entrypoint, spec.image, *spec.arguments,
    ]


def one_line(message):
    return " ".join(message.split())


def result_message(result):
    return one_line(result.stderr or result.stdout) or f"exit status {result.returncode}"


def docker_available(docker):
    """Return a diagnostic when the Docker server cannot be reached."""
    try:
        result = subprocess.run(
            [docker, "info", "--format", "{{.ServerVersion}}"], capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return one_line(str(error))
    if result.returncode:
        return result_message(result)
    return None


def remove_timed_out_container(docker, name):
    # The client may time out while the container is still running. Remove
    # only our uniquely named container, never other containers or images.
    try:
        subprocess.run(
            [docker, "rm", "-f", name], capture_output=True, timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def run_check(docker, program, config):
    name = f"proxy-workbench-check-{uuid.uuid4().hex}"
    try:
        result = subprocess.run(
            docker_command(docker, program, config, name),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHECK_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        remove_timed_out_container(docker, name)
        return False, f"config check timed out ({CHECK_TIMEOUT}s); container removal attempted"
    except KeyboardInterrupt:
        remove_timed_out_container(docker, name)
        raise
    except OSError as error:
        return False, str(error)
    # Squid can print FATAL diagnostics for missing auxiliary files and still
    # exit zero after parse. Do not report such a check as accepted.
    if result.returncode or (program == "squid" and "FATAL:" in result.stderr + result.stdout):
        return False, result_message(result)
    return True, ""


def main():
    docker = shutil.which("docker")
    if not docker:
        for program in PROGRAMS:
            print(f"{program}: skipped (Docker not found)")
        return 0
    diagnostic = docker_available(docker)
    if diagnostic:
        for program in PROGRAMS:
            print(f"{program}: skipped (Docker unavailable: {diagnostic})")
        return 0

    rejected = False
    with tempfile.TemporaryDirectory(prefix="proxy-workbench-verify-") as temp:
        directory = Path(temp)
        for program in PROGRAMS:
            errors = []
            for case, lines in (("sample", SAMPLE), ("empty", ())):
                try:
                    config = generate_config(program, case, lines, directory)
                    accepted, message = run_check(docker, program, config)
                except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                    accepted, message = False, str(error)
                if not accepted:
                    errors.append(f"{case}: {one_line(message)}")
            if errors:
                rejected = True
                print(f"{program}: rejected ({'; '.join(errors)})")
            else:
                print(f"{program}: accepted (sample, empty)")
    return int(rejected)


if __name__ == "__main__":
    raise SystemExit(main())
