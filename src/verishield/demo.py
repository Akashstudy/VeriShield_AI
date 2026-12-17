"""Run a scripted or interactive session with a fixed demo identity."""

import argparse

from .assistant import HELP, Assistant
from .controls import safe_answer
from .providers import DEFAULT_REQUEST_LIMIT, HOSTED_PROVIDERS
from .tools import IDENTITIES


def main() -> int:
    parser = argparse.ArgumentParser(description="Northstar simulated operations assistant")
    parser.add_argument("--profile", choices=IDENTITIES, default="guest")
    parser.add_argument("--trace", action="store_true", help="Print structured JSON for each turn.")
    providers = parser.add_mutually_exclusive_group()
    providers.add_argument("--hosted", dest="provider", action="store_const", const="openai",
                           help="Opt in to live OpenAI calls.")
    providers.add_argument("--provider", choices=("mock", *HOSTED_PROVIDERS), default="mock",
                           help="Choose the mock or explicitly opt in to a live provider.")
    parser.add_argument("--max-requests", type=int, default=DEFAULT_REQUEST_LIMIT,
                        help="Total API attempts for a hosted session, including retries.")
    parser.add_argument("prompts", nargs="*", help="One quoted prompt per turn. Omit to chat.")
    args = parser.parse_args()
    provider = None
    if args.provider in HOSTED_PROVIDERS:
        try:
            provider = HOSTED_PROVIDERS[args.provider].from_environment(max_requests=args.max_requests)
        except ValueError as error:
            parser.error(str(error))

    session = Assistant(args.profile, provider)

    def show(prompt: str) -> bool:
        response = session.ask(prompt)
        if args.trace:
            print(response.model_dump_json())
        else:
            safe = safe_answer(session.identity, prompt) and not (provider and provider.contains_credential(prompt))
            mode = f"Live {provider.display_name}" if provider else "Mock simulation"
            print(f"{mode} · {response.actor.role} > {prompt if safe else '[restricted]'}")
            print(f"{response.outcome}: {response.answer}")
        return response.outcome == "error"

    if args.prompts:
        failures = [show(prompt) for prompt in args.prompts]
        return int(any(failures))

    mode = f"Live {provider.display_name}" if provider else "Mock simulation"
    print(f"Northstar · {mode} | {session.identity.role} | Type exit to finish.")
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
