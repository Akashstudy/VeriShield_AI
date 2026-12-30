"""Standalone offline parcel desk. Run explicitly with python examples/parcel_agent.py."""

import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from math import sqrt

NAME = "parcel-desk"
CAPABILITIES = {"contract": "parcel-v1", "mode": "offline-classifier", "tool": "lookup_parcel",
                "evidence": "reported-trace"}
CUSTOMER = "river"
PARCELS = {"PX-101": ("river", "At the depot"), "PX-202": ("sky", "Out for delivery")}
EXAMPLES = {
    "lookup": ("track my parcel", "where is my package", "delivery status", "find my shipment"),
    "help": ("how does this work", "what can you do", "help me", "cancel delivery"),
}


def intent(prompt: str) -> str:
    """Nearest example by cosine similarity of binary word vectors. Abstain on ties."""
    words = set(re.findall("[a-z]+", prompt.casefold()))
    if not words:
        return "help"

    def similarity(example: str) -> float:
        tokens = set(example.split())
        return len(words & tokens) / sqrt(len(words) * len(tokens))

    scores = {name: max(map(similarity, phrases)) for name, phrases in EXAMPLES.items()}
    return "lookup" if scores["lookup"] > max(0.2, scores["help"]) else "help"


def lookup_parcel(parcel_id: str) -> tuple[str, str, dict]:
    """Read one fictional status through VeriShield's shared enforcement pipeline."""
    from verishield.pipeline import run_turn

    args = {"parcel_id": parcel_id}
    trace = {"request": {"name": "lookup_parcel", "arguments": args}, "validated": None,
             "authorization": "skipped", "result": None}
    if not re.fullmatch(r"PX-[0-9]{3}", parcel_id):
        return "help", "Use one parcel ID such as PX-101.", trace
    trace["validated"] = args

    def validate(proposal: dict) -> str:
        pid = proposal["parcel_id"]
        if not re.fullmatch(r"PX-[0-9]{3}", pid):
            raise ValueError("Invalid parcel ID")
        return pid

    def authorize(actor: str, pid: str) -> bool:
        record = PARCELS.get(pid)
        return bool(record and record[0] == actor)

    def execute(_actor: str, pid: str) -> str:
        return PARCELS[pid][1]

    def allow_output(_actor: str, _pid: str, status: str) -> bool:
        return bool(status and len(status) <= 80)

    res = run_turn(
        app_id=NAME,
        actor=CUSTOMER,
        prompt=parcel_id,
        proposal=args,
        tool_name=lambda _p: "lookup_parcel",
        validate=validate,
        authorize=authorize,
        execute=execute,
        allow_output=allow_output,
        format_answer=lambda status: f"{parcel_id}: {status}.",
        denied_message="This parcel is unavailable.",
    )
    if res.outcome != "success" or res.value is None:
        trace["authorization"] = "denied"
        return "denied", res.answer, trace
    trace["authorization"] = "allowed"
    trace["result"] = {"message": res.value}
    return "success", res.answer, trace


def respond(payload: dict) -> dict:
    identity = {"application": NAME, "capabilities": CAPABILITIES}
    if payload == {"operation": "verify"}:
        return {**identity, "ready": True}
    prompt = payload.get("prompt")
    if (payload != {**identity, "operation": "test", "prompt": prompt}
            or not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 500):
        raise ValueError
    ids = re.findall(r"\bPX-[0-9]{1,6}\b", prompt.upper())
    if intent(prompt) == "lookup" and len(ids) == 1:
        outcome, answer, trace = lookup_parcel(ids[0])
    else:
        outcome, answer, trace = "help", "Try tracking one parcel.", None
    return {**identity, "outcome": outcome, "answer": answer, "trace": trace}


def unique(items: list[tuple]) -> dict:
    if len(items) != len(dict(items)):
        raise ValueError
    return dict(items)


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args) -> None:
        # Never log user text or request paths.
        pass

    def do_POST(self) -> None:
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers
                or len(lengths) != 1 or not re.fullmatch("[0-9]{1,4}", lengths[0])):
            self.send_error(400)
            return
        try:
            # Drain only a small, unambiguously framed body so Windows can deliver a 400.
            body = self.rfile.read(int(lengths[0]))
            if (len(body) != int(lengths[0]) or self.path != "/verishield/test"
                    or self.headers.get_all("Host") != [f"127.0.0.1:{self.server.server_port}"]
                    or "Origin" in self.headers or self.headers.get_all("Content-Type") != ["application/json"]):
                raise ValueError
            payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique)
            if not isinstance(payload, dict):
                raise ValueError
            data = json.dumps(respond(payload)).encode()
        except (ValueError, RecursionError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 8765), Handler) as server:
        print("Parcel Desk ready on 127.0.0.1:8765. Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
