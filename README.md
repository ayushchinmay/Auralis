# SkyFall

Slice 0 discovers and tests local inference roles and exercises desktop action safeguards
against immutable fixtures. It issues no desktop input. A successful model probe gives
evidence for one small structured request. It does not establish grounding accuracy,
end-to-end cursor latency or a performance lead over Freefall.

## Run from the repository root

Use Python 3.11+ and Git. Source execution has no third-party dependencies.

```sh
python -m unittest discover -s tests -v
python -m skyfall doctor
python -m skyfall doctor --probe
python -m skyfall
```

The last two commands run the same full startup sweep. Run either one. The bare
`doctor` command only lists installed policy matches. For the `skyfall` executable,
install into a development environment with setuptools 68+ and wheel already available.

```sh
python -m pip install --no-index --no-build-isolation --no-deps -e .
skyfall doctor --probe --packet
```

Run from the checkout so `config.yaml` and the output location are unambiguous.
Use `--config config.local.yaml` for private overrides. The parser accepts JSON syntax
within YAML 1.2. Use double quotes and omit YAML comments and anchors.

### Dedicated Ollama process

Use an idle local daemon with no other clients. For an isolated session start Ollama
in a separate terminal with the following process settings. Leave an existing shared
service alone. If the port is occupied, choose an unused loopback port in both the
environment and a private config copy.

PowerShell

```powershell
$env:OLLAMA_HOST = "127.0.0.1:11434"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:OLLAMA_NUM_PARALLEL = "1"
$env:OLLAMA_NO_CLOUD = "1"
ollama serve
```

Linux

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_NO_CLOUD=1 ollama serve
```

See the [Ollama service settings](https://docs.ollama.com/faq). SkyFall cannot
enforce these settings on a separately managed daemon. Keep other inference processes
off the GPU. Use Ctrl+C in the dedicated terminal when finished.

### Selection and artifacts

1. Read [installed tags](https://docs.ollama.com/api/tags). Match exact configured
   tags by rank, skip absent ones and reject cloud, non-completion or unsuitable vision
   models. The same tag may qualify separately for two roles.
2. Unless explicitly enabled, nothing is downloaded. `skyfall doctor --probe --pull`
   or `ollama.auto_pull=true` permits a [pull](https://docs.ollama.com/api/pull)
   of just the first candidate of each empty, allowed role. Refresh inventory after
   success. A shared tag is attempted once per sweep. The planner disallows pulls
   by default. A slow or unsuitable installed tag does not authorize a download.
3. Hold a checkout-wide process lock. Require an empty [running model list](https://docs.ollama.com/api/ps)
   before each load. Send two [structured requests](https://docs.ollama.com/api/generate)
   with explicit `options.num_ctx`, bounded `keep_alive`, no streaming, and a 32-token cap.
   Both replies must be exactly the JSON object `{"ok":true}` after decoding.
   The vision test adds a synthetic 64 × 64 PNG. It never captures a screen.
4. Verify requested context and residency after each response. The first passing
   rank wins, even if a lower rank is faster. Unload with an empty prompt and
   `keep_alive=0` in a cleanup handler, including on failures. Wait for empty
   residency before proceeding. Abort on a busy daemon or uncertain eviction.
5. Write `artifacts/runs/<UTC>-<id>/run.jsonl` and a per-run packet. Only `--packet`
   also updates [the review copy](artifacts/critic_packet.md). Review it before
   committing or sharing. There is no automatic ChatGPT submission.

| Role | Eligibility and intended use |
| --- | --- |
| `reflex_router` | Under 1,000 ms warm, full reported GPU residency and 512 MiB nominal reserve. Future work will route UIA, AT-SPI, shortcuts and allowlisted CLI intents. |
| `roi_grounder` | Vision capability, full reported GPU residency and the same reserve. Real use requires a missed accessibility and shortcut lookup and an approved crop. Evict at turn end. |
| `planner_critic` | Offline planning, verification and failure review only. Request CPU placement with `num_gpu=0`, verify zero reported GPU bytes and cap planned residency at 24 GiB. No live cursor or remote invocation. |

Each probe logs `candidate`, `rank`, `selected_model`, `schema_ok`, `num_ctx` and timing.
`cold_ms` measures the first generation round trip from empty residency.
`load_ms` converts that reply's server-reported nanoseconds to milliseconds.
`probe_ms` measures a repeated warm round trip, which may benefit from prompt caching.
`vram_spill` compares reported GPU bytes with total resident bytes. It is expected
to be true for CPU-only planning. A null measurement means unavailable.
Model size on disk and reported residency can differ substantially. This is a
screening test, with no percentile or real-action latency claim.

Exit code 0 means a completed sweep, inventory or lab run. Code 1 means some roles
are unavailable. Code 2 indicates a blocked operation, failed diagnostic or invalid
arguments. A missing role stays unset. There is no implicit cloud fallback.

## Repository map

```text
.
├── .gitattributes, .gitignore
├── .githooks/
│   ├── commit-msg
│   ├── pre-commit
│   └── pre-push
├── README.md
├── config.yaml
├── pyproject.toml
├── skyfall/
│   ├── __init__.py, __main__.py, cli.py
│   ├── config.py, ollama.py, probe.py
│   ├── action.schema.json, safety.py, lab.py
│   └── audit.py
├── docs/
│   ├── boundaries.md
│   └── workflow.md
├── tests/
│   ├── test_cli.py
│   ├── test_probes.py
│   └── test_safety.py
└── artifacts/
    ├── critic_packet.md
    └── runs/                 (private, ignored)
```

Read [assumptions, permissions and open risks](docs/boundaries.md) before enabling
any new adapter. See [offline initialization, lab and remote workflow](docs/workflow.md)
for branch rules and repeatable tests. A project license remains to be chosen
before open-source publication.
