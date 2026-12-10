# Reproducible Release Evidence Gate

Checks artifact bytes against a trusted release-evidence pin on GitHub Actions.

## Run online

Open the [verified GitHub Actions run](https://github.com/KALAISELVISENTHILKUMAR/release-evidence-gate/actions/runs/48583248822) for the decision summary and 8 passing tests. This workflow runs on pushes to `main` or when started manually. It evaluates the committed example plan and artifact. The workflow recomputes the ledger and verifies a known-good sample, then checks that a changed disposable copy is rejected. It does not attest a production artifact.

This is event-driven CI, not an always-on service.

A release decision needs to refer to exact bytes and exact quality evidence. This CLI creates a deterministic three-event SHA-256 chain: an artifact inventory, a named policy-check snapshot, and the resulting gate decision. A withheld or failed required check blocks the release. Verification walks the chain, checks an external head pin, hashes artifacts again, and reproduces the decision.

## Run

Python 3.10+, standard library only. From the repository root:

```sh
python3 main.py build plan.json > generated-ledger.json
python3 main.py verify generated-ledger.json --trusted-head trusted-head.txt
python3 -m unittest discover -v
```

The same input produces the exact committed sample ledger. Edit a copied artifact or ledger and verification returns **2**. Exit **0** means approved, **1** means the gate blocked release, and **2** means the verification or input could not be trusted. Files use relative stable paths, SHA-256, and recorded byte lengths.

## Trust boundary

The chain is tamper-evident only when the pin was stored independently in a genuinely trusted, write-protected location. The bundled pin authenticates nothing outside this demo. This tool does not sign attestations, provide immutable storage, detect simultaneous untrusted edits to the pin, or independently run the supplied quality checks. Use on a stable local directory.

AI-assisted defensive portfolio project with local integration tests and synthetic inputs. No production deployment is claimed.

## Live local release rechecks

```sh
printf 'check\n' | python3 verify_on_request.py expected-ledger.json --trusted-head trusted-head.txt --root .
```

For a continuously open local process, keep stdin open and send a fresh check line after each authorized build staging change. The pinned baseline is loaded once at startup, but each check hashes current bytes and flushes a decision before EOF. The sample yields verified with approve. Replacing artifact bytes produces verified:false; restoring the exact bytes yields verified again. Check the full response: verified only proves correspondence to the pinned gate, whose decision can still be blocked. This mode responds per request rather than using its EOF status as a verdict. Use the original one-shot verify subcommand when a CI job needs an exit status for a single gate.

Rechecks cap the ledger at 64 KiB, pin at 80 bytes, artifact count at 64 and each file at 8 MiB. The process neither alters files nor rebases the trusted head. Point it only at an authorized stable directory; this is not an atomic read across multiple live files, a protection against concurrent symlink races, a signer, or proof that named external checks ran.
