"""Build the AppImage of a version that is broken on purpose: as a release does, without the launch that would refuse it."""
import hashlib
from pathlib import Path
import platform
import sys
import tempfile

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[1])]
import build_appimage_release as release
import build_linux_appimage as builder

from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.base.branding import PRODUCT_VERSION

if __name__ == '__main__':
    dist = Path(sys.argv[1]).absolute()
    dist.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=dist) as work:
        runtime = release.fetch_runtime(platform.machine(), work)
        target = dist / origin.appimage_name(PRODUCT_VERSION, release.RELEASE_ARCH[platform.machine()])
        builder.build_image(target, runtime, hashlib.sha256(runtime.read_bytes()).hexdigest())
        target.chmod(0o755)
