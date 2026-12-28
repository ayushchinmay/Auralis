"""Force one synthetic CPU load in a private Windows server. No application actions."""
from contextlib import closing, contextmanager
from pathlib import Path
import json
import os
from unittest.mock import patch

from benchmarks.linux_lab import check
from skyfall import local
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.session import Session


def main():
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    cfg = load_config(Path("config.yaml"))
    settings = cfg["ollama"]
    check(settings["url"] == "http://127.0.0.1:11434" and not settings["auto_pull"]
          and local.offline(11434), "private server required")
    run = Run()
    original = local.private_server
    lifecycle = []
    prompts = []
    libraries = []

    @contextmanager
    def server(*args, **kwargs):
        retry = kwargs.get("retry_after") is not None
        resumed = len(lifecycle) == 4
        if resumed:
            check(not retry and kwargs.get("preferred") == libraries[-1], "lost verified preference")
        else:
            check(lifecycle == (["start", "closed"] if retry else []), "overlap or extra server")
        with original(*args, **kwargs) as client:
            check(client.private_cuda, "auto-selected CUDA required")
            libraries.append(client.private_cuda)
            lifecycle.append("resume" if resumed else "restart" if retry else "start")
            call = client.call

            def generate(endpoint, body=None):
                if endpoint == "generate" and body["keep_alive"] != 0:
                    prompts.append(body["prompt"])
                    if not retry and not resumed:
                        check(len(prompts) == 1 and body["prompt"] == 'Return exactly {"ok":true} as JSON.',
                              "unexpected first request")
                        body = dict(body, options=dict(body["options"], num_gpu=0))
                return call(endpoint, body)

            client.call = generate
            yield client
            check(not client.models("ps"), "server not empty")
        lifecycle.append("closed")

    prompt = "Return the target next as JSON."
    def choose(router):
        check(router.choose(prompt, ["next"])[0] == "next", "router unavailable")

    with patch.object(local, "private_server", server), closing(Session(cfg, run)) as session:
        session._infer(choose)
        session.release_model()
        failed, selected = [event for event in run.events if event["event"] == "probe" and event["cold_ms"]]
        check(failed["status"] == "spill" and failed["evicted"] and failed["vram_bytes"] == 0 and
              selected["cuda_restart"] and selected["selected_model"] == failed["candidate"] and
              selected["vram_bytes"] == selected["resident_bytes"] > 0, "admission")
        check(local.offline(11434), "daemon appeared")
        session._infer(choose)
        session.release_model()
        resumed = [event for event in run.events if event["event"] == "probe" and event["cold_ms"]][-1]
        check(resumed["selected_model"] == selected["selected_model"] and not resumed.get("cuda_restart")
              and resumed["vram_bytes"] == resumed["resident_bytes"] > 0, "unverified second load")
    check(lifecycle == ["start", "closed", "restart", "closed", "resume", "closed"] and
          libraries[-1] == libraries[-2] and prompts == [prompts[0]]*3 + [prompt] + [prompts[0]]*2 + [prompt],
          "unexpected requests")
    run.finish(False)
    print(json.dumps(dict(lifecycle=lifecycle, libraries=libraries, requests=len(prompts), model=selected["selected_model"],
                          context=selected["num_ctx"], vram_bytes=selected["vram_bytes"],
                          probe_ms=selected["probe_ms"], empty_servers=3,
                          load_ms=[row["load_ms"] for row in (failed, selected, resumed)],
                          resumed_probe_ms=resumed["probe_ms"])))


if __name__ == "__main__":
    main()
