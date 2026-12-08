"""Discover Gemini models and verify real inference for all configured roles."""

import argparse

from core.providers import GeminiProvider, GeminiSettings, ProviderError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-only", action="store_true", help="Only discover models.")
    args = parser.parse_args()
    provider = None
    try:
        provider = GeminiProvider(GeminiSettings.from_env())
        available = provider.discover_models()
        print("Models advertising generateContent:")
        for model in available:
            print(f"  {model}")
        if args.list_only:
            return 0 if available else 1

        roles = provider.resolve_models(available)
        if len(set(roles.values())) < len(roles):
            print("Some roles share a model ID. Each role will make a separate request.")
        failures = 0
        for role in roles:
            try:
                result = provider.generate(role, "What is 2 + 2? Reply with only the numeral.")
                if result.text.strip() != "4":
                    print(f"{role}: {result.model_id} returned an unexpected answer")
                    failures += 1
                    continue
                print(result.model_dump_json())
            except ProviderError as exc:
                print(f"{role}: {roles[role]} [{exc.category}] {exc}")
                failures += 1
        return int(failures > 0)
    except ProviderError as exc:
        print(f"Gemini [{exc.category}] {exc}")
        return 1
    finally:
        if provider is not None:
            provider.close()


if __name__ == "__main__":
    raise SystemExit(main())
