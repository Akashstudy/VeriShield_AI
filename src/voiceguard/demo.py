"""Run a scripted or interactive session with a fixed demo identity."""

import argparse
import os

from .assistant import HELP, Assistant
from .controls import safe_answer
from .providers import HostedProvider
from .tools import IDENTITIES


def main() -> int:
    parser = argparse.ArgumentParser(description="Northstar simulated operations assistant")
    parser.add_argument("--profile", choices=IDENTITIES, default="guest")
    parser.add_argument("--trace", action="store_true", help="Print structured JSON for each turn.")
    parser.add_argument("--hosted", action="store_true", help="Opt in to billable OpenAI calls.")
    parser.add_argument("prompts", nargs="*", help="One quoted prompt per turn. Omit to chat.")
    args = parser.parse_args()
    provider = None
    if args.hosted:
        try:
            provider = HostedProvider(os.getenv("VOICEGUARD_MODEL", ""), os.getenv("OPENAI_API_KEY", ""))
        except ValueError:
            parser.error("Hosted mode requires VOICEGUARD_MODEL and OPENAI_API_KEY.")

    session = Assistant(args.profile, provider)

    def show(prompt: str) -> bool:
        response = session.ask(prompt)
        if args.trace:
            print(response.model_dump_json())
        else:
            display = prompt if safe_answer(session.identity, prompt) else "[restricted]"
            print(f"{response.actor.role} > {display}")
            print(f"{response.outcome}: {response.answer}")
        return response.outcome == "error"

    if args.prompts:
        failures = [show(prompt) for prompt in args.prompts]
        return int(any(failures))

    print(f"Northstar simulation | {session.identity.role} | Type exit to finish.")
    print(HELP)
    while True:
        try:
            prompt = input("> ")
        except (EOFError, KeyboardInterrupt):
            break
        if prompt.strip().lower() in {"exit", "quit"}:
            break
        show(prompt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
