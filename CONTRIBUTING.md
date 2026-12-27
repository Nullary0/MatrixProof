# Contributing

Open a pull request against `dev`. The maintainer uses `beta` for reviewed candidates and `main` for stable versions.

## Run the tests

From the repository root, use Python 3.12 or 3.13. There are no packages to install.

```sh
git clone --branch dev https://github.com/Nullary0/MatrixProof.git
cd MatrixProof
python -m unittest discover -s tests -v
python matrixproof.py examples/required.json examples/passing.json
python matrixproof.py examples/with-macos.json examples/cancelled.json --json
```

The last command should exit 1 and report a cancelled job. Check how many tests ran before reporting a pass.

For a bug fix, include a regression test with synthetic data. If a change affects the CLI, exercise the command itself and check the output and exit code. Keep the required job list independent of the export. Explain any changes to the report format or accepted inputs in the README.

Share only the files needed to reproduce a problem. Keep private exports and credentials out of commits. See the [security policy](SECURITY.md) for private reports and the [code of conduct](CODE_OF_CONDUCT.md) for project discussions.
