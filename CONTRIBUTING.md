# Contributing

Thank you for helping with the OpenRoIS adapter for MMDAgent-EX. This repository follows
the [contributing guide of the OpenRoIS monorepo](https://github.com/openrois/openrois/blob/main/CONTRIBUTING.md)
for commits, branches, reviews and the changelog. This page adds what is particular to
the adapter: the license of contributions, the checks, and where code goes.

## License of Contributions

The adapter is licensed under the [Apache License, Version 2.0](LICENSE). By sending a
contribution, you license it under the same terms, as section 5 of the license says.
You keep the copyright in your contribution: there is no contributor license agreement
and no copyright assignment.

If you contribute as part of your job, make sure your employer allows you to contribute
under these terms: in many countries, Japan included, the employer owns code written at
work.

## Workflow

- Base your branch on `main` and open the pull request against it.
- Name the branch and write the commits as the monorepo's guide says:
  `feat/reaction-loop`, `fix(speech): keep the quotes in the text`.
- Add an entry under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) for any change
  a user would notice.
- Fill in the pull request description with the monorepo's template (What, Why, How,
  Testing).

## Checks

Run these before you open a pull request. CI runs the same on every pull request:

```bash
uv pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest
```

The unit tests run every component against a scripted Plugin_Remote server on a free
local port, with no MMDAgent-EX and no gateway. The server only sends back each line, as
MMDAgent-EX does, and the lines each test scripts, recorded from a real MMDAgent-EX. It
does not imitate MMDAgent-EX.

### Tests Against a Real MMDAgent-EX

When a change depends on how MMDAgent-EX behaves, run `tests/integration` too, and say in
the pull request which version and content you tried it with. These tests launch
MMDAgent-EX for each test, so they need a display and take a few minutes. They are
skipped unless two variables name the executable and the content:

```bash
OPENROIS_TEST_MMDAGENT_EX=~/repos/mmdagent-ex/MMDAgent-EX/Release/MMDAgent-EX \
OPENROIS_TEST_MMDAGENT_EX_CONTENT=~/repos/mmdagent-ex/MMDAgent-EX/example/main.mdf \
pytest tests/integration
```

> [!CAUTION]
> On Linux, MMDAgent-EX exits when a Plugin_Remote client disconnects. Restart
> MMDAgent-EX after each run of the adapter, and never probe its port with `nc`.

## Where Code Goes

The components live in `openrois_adapter_mmdagent_ex.components`, which imports without
starting the adapter process, so an application can host them in an engine of its own.
`cli.py` holds the process: the settings, the engine and the gateway connection.

Code specific to MMDAgent-EX stays in this repository. A helper that a second adapter
also needs moves to `openrois-components-common`. A fix to the engine, the gateway or the
SDK goes to the [monorepo](https://github.com/openrois/openrois) as its own pull request.
