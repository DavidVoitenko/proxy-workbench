# Testing and publishing the Python package

The local wheel contains the CLI, browser interface, language packs, privacy guides and bundled catalogs. The project keeps the distribution name `proxy-workbench` and uses the import name `proxy_workbench`. Python 3.11 or newer is required. Do not assume a package on a public index belongs to this project. Check the owner and build provenance first.

## Local check

Start from a clean checkout with no previous build directory. Use an empty output directory. Setuptools includes only the named package data in `pyproject.toml`. When adding a runtime resource, update that list and `packaging/verify_wheel.py` together. The verifier rejects unexpected package data left over from earlier builds.

```sh
python -m pip wheel --no-deps --wheel-dir dist .
python packaging/verify_wheel.py dist/*.whl
python -m venv install-test
install-test/bin/python -m pip install dist/*.whl
python packaging/smoke.py install-test/bin/proxy-workbench
```

On Windows use the executables in `install-test\Scripts`. The smoke test uses a temporary data directory and exercises the installed program with a local fixture.

## Offline check

Use an environment with setuptools 69 or newer and wheel installed. Prepare a separate disposable virtual environment with the pinned runtime dependencies and their dependencies already available. Point `VENV` to its absolute path. Run from a clean checkout and keep the installation check outside the checkout so local imports cannot mask missing files.

```sh
python -m pip wheel --no-build-isolation --no-index --no-deps --wheel-dir dist .
python packaging/verify_wheel.py dist/*.whl
"$VENV/bin/python" -m pip install --no-index --no-deps dist/*.whl
(
  unset PYTHONPATH
  cd "$VENV" || exit 1
  bin/proxy-workbench --version && bin/proxy-workbench --help &&
    bin/proxy-workbench profile-gallery check --json
)
```

## Optional release publishing

The repository setting `PUBLISH_PYPI` defaults to disabled. The owner must first control the PyPI project name, create the protected GitHub environment `pypi`, and configure a [PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/) for repository `DavidVoitenko/proxy-workbench`, workflow `release.yml`, environment `pypi`. For the first release follow the [pending publisher instructions](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/). A missing project page does not reserve a name.

Only after configuring those controls should the owner set `PUBLISH_PYPI` to `true`. Only a release tag pushed by the repository owner qualifies. The version must match the package. A manual workflow run does not publish to PyPI. The isolated publisher job fetches the previously tested wheel, checks its filename and [build attestation](signing.md) against the workflow and commit, then uses OIDC. No permanent PyPI password or API token belongs in GitHub Secrets.

Keep the variable disabled if you only want GitHub release assets. Test the actual package index installation in an empty environment once a publication is confirmed.
