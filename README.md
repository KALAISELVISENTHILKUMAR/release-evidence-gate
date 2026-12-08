# Reproducible Release Evidence Gate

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
