"""Sample Azure OpenAI client routed through the Azure API Management AI Gateway."""

import argparse
import os
import sys
from dotenv import load_dotenv
from openai import AzureOpenAI, APIStatusError


def create_client() -> tuple[AzureOpenAI, str]:
    """Load configuration from environment and return an AzureOpenAI client and deployment name."""
    load_dotenv()

    gateway_url = os.getenv("APIM_GATEWAY_URL", "").rstrip("/")
    subscription_key = os.getenv("APIM_SUBSCRIPTION_KEY", "")
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4o")
    api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")

    if not gateway_url or not subscription_key:
        raise ValueError(
            "Missing APIM_GATEWAY_URL or APIM_SUBSCRIPTION_KEY. "
            "Run ./scripts/get-env.ps1 or copy .env.example to .env."
        )

    client = AzureOpenAI(
        azure_endpoint=gateway_url,
        api_key=subscription_key,
        api_version=api_version,
        max_retries=0,  # Let APIM handle retries and failover
    )
    return client, deployment


def send_chat(client: AzureOpenAI, deployment: str, prompt: str, max_tokens: int = 150) -> None:
    """Send a chat completion request and print the response alongside AI Gateway headers."""
    try:
        raw = client.chat.completions.with_raw_response.create(
            model=deployment,
            messages=[
                {"role": "system", "content": "You are a concise, helpful AI assistant."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=max_tokens,
        )
        completion = raw.parse()
        headers = raw.headers

        print("\n--- Assistant Response ---")
        print(completion.choices[0].message.content)
        print("\n--- AI Gateway Telemetry ---")
        print(f"Remaining Tokens (TPM): {headers.get('x-ratelimit-remaining-tokens', 'n/a')}")
        print(f"Tokens Consumed:        {headers.get('x-tokens-consumed', 'n/a')}")
        print(f"Gateway Attempts:       {headers.get('x-gateway-attempts', 'n/a')}")
        if completion.usage:
            print(
                f"Usage (prompt/comp/tot): "
                f"{completion.usage.prompt_tokens}/"
                f"{completion.usage.completion_tokens}/"
                f"{completion.usage.total_tokens}"
            )
    except APIStatusError as exc:
        print(f"\n[Gateway Blocked / Error] HTTP {exc.status_code}: {exc.message}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Azure AI Gateway PoC Python Client")
    parser.add_argument(
        "prompt",
        nargs="?",
        default="Explain what an Azure AI Gateway does in 2 sentences.",
        help="Prompt to send to Azure OpenAI via APIM",
    )
    parser.add_argument("--max-tokens", type=int, default=150, help="Maximum completion tokens")
    args = parser.parse_args()

    client, deployment = create_client()
    send_chat(client, deployment, args.prompt, max_tokens=args.max_tokens)


if __name__ == "__main__":
    main()
