"""Interactive client supporting routing via Azure AI Gateway or directly to Azure OpenAI."""

import argparse
import os
import sys
import time
from dotenv import load_dotenv
from openai import AzureOpenAI, OpenAI, APIStatusError


def create_gateway_client() -> tuple[OpenAI, str, str]:
    """Return an OpenAI client configured for the Azure AI Gateway (ntmsaigw)."""
    base_url = os.getenv("AIGATEWAY_BASE_URL", "").rstrip("/")
    api_key = os.getenv("AIGATEWAY_API_KEY", "")
    model = os.getenv("AIGATEWAY_MODEL", "ntmsai/gpt-4o")

    if not base_url or not api_key:
        raise ValueError("Missing AIGATEWAY_BASE_URL or AIGATEWAY_API_KEY in .env.")

    client = OpenAI(base_url=base_url, api_key=api_key, max_retries=0)
    return client, model, f"AI Gateway ({base_url})"


def create_direct_client() -> tuple[AzureOpenAI, str, str]:
    """Return an AzureOpenAI client configured for direct calls to ntmsai."""
    endpoint = os.getenv("DIRECT_AZURE_OPENAI_ENDPOINT", "").rstrip("/")
    api_key = os.getenv("DIRECT_AZURE_OPENAI_API_KEY", "")
    deployment = os.getenv("DIRECT_AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
    api_version = os.getenv("DIRECT_AZURE_OPENAI_API_VERSION", "2024-10-21")

    if not endpoint or not api_key:
        raise ValueError("Missing DIRECT_AZURE_OPENAI_ENDPOINT or DIRECT_AZURE_OPENAI_API_KEY in .env.")

    client = AzureOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        api_version=api_version,
        max_retries=0,
    )
    return client, deployment, f"Direct Azure OpenAI ({endpoint})"


def prompt_mode() -> str:
    """Interactively ask the user whether to route via AI Gateway or Direct."""
    print("Select routing mode:")
    print("  1) AI Gateway (ntmsaigw)")
    print("  2) Direct (Azure OpenAI - ntmsai)")
    choice = input("Enter choice [1/2] (default: 1): ").strip().lower()
    if choice in ("2", "direct", "d"):
        return "direct"
    return "gateway"


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Azure AI Gateway / Direct OpenAI Client")
    parser.add_argument(
        "prompt",
        nargs="?",
        default="Explain what Azure AI Gateway does in 2 sentences.",
        help="Prompt to send",
    )
    parser.add_argument(
        "--mode",
        "-m",
        choices=["gateway", "direct"],
        default=None,
        help="Routing mode: 'gateway' (via AI Gateway) or 'direct' (direct to Azure OpenAI). Prompts if omitted.",
    )
    parser.add_argument("--max-tokens", type=int, default=150, help="Maximum completion tokens")
    args = parser.parse_args()

    mode = args.mode or prompt_mode()
    if mode == "gateway":
        client, model, route_label = create_gateway_client()
    else:
        client, model, route_label = create_direct_client()

    print(f"\nRouting via: {route_label}")
    print(f"Model:       {model}")

    try:
        start = time.perf_counter()
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a concise, helpful AI assistant."},
                {"role": "user", "content": args.prompt},
            ],
            max_tokens=args.max_tokens,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000

        print("\n--- Assistant Response ---")
        print(completion.choices[0].message.content)
        print("\n--- Telemetry ---")
        print(f"Latency: {elapsed_ms:.0f} ms")
        if completion.usage:
            print(
                f"Usage (prompt/comp/tot): "
                f"{completion.usage.prompt_tokens}/"
                f"{completion.usage.completion_tokens}/"
                f"{completion.usage.total_tokens}"
            )
    except APIStatusError as exc:
        print(f"\n[{mode} Error] HTTP {exc.status_code}: {exc.message}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
