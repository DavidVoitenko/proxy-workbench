# Testing and publishing the Python package

The local wheel contains the CLI, browser interface, language packs, privacy guides and bundled catalogs. The project keeps the distribution name `proxy-workbench` and uses the import name `proxy_workbench`. Python 3.11 or newer is required. Do not assume a package on a public index belongs to this project. Check the owner and build provenance first.

## Local check

From the repository root, build a wheel and run the resource verifier. Use an empty output directory.

```sh
python -m pip wheel --no-deps --wheel-dir dist .
python packaging/verify_wheel.py dist/*.whl
python -m venv install-test
install-test/bin/python -m pip install dist/*.whl
python packaging/smoke.py install-test/bin/proxy-workbench
```

On Windows use the executables in `install-test\Scripts`. The smoke test uses a temporary data directory and exercises the installed program with a local fixture.

## Optional release publishing

The repository setting `PUBLISH_PYPI` defaults to disabled. The owner must first control the PyPI project name, create the protected GitHub environment `pypi`, and configure a [PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/) for repository `DavidVoitenko/proxy-workbench`, workflow `release.yml`, environment `pypi`. For the first release follow the [pending publisher instructions](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/). A missing project page does not reserve a name.

Only after configuring those controls should the owner set `PUBLISH_PYPI` to `true`. Only a release tag pushed by the repository owner qualifies. The version must match the package. A manual workflow run does not publish to PyPI. The isolated publisher job fetches the previously tested wheel, checks its filename and [build attestation](signing.md) against the workflow and commit, then uses OIDC. No permanent PyPI password or API token belongs in GitHub Secrets.

Keep the variable disabled if you only want GitHub release assets. Test the actual package index installation in an empty environment once a publication is confirmed.
