"""Store a Hex API token in the vault for MCP auth.

Usage:
    python -m scripts.add_hex_token YOUR_HEX_API_TOKEN
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.agent import get_anthropic_client
from app.config import settings


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.add_hex_token YOUR_HEX_API_TOKEN")
        print()
        print("Get your token from: Hex -> Settings -> API tokens")
        sys.exit(1)

    token = sys.argv[1]
    vault_id = settings.hex_vault_id

    if not vault_id:
        print("Error: HEX_VAULT_ID not set in .env")
        sys.exit(1)

    client = get_anthropic_client()

    credential = client.beta.vaults.credentials.create(
        vault_id=vault_id,
        display_name="Hex MCP Token",
        auth={
            "type": "static_bearer",
            "token": token,
            "mcp_server_url": "https://app.hex.tech/mcp",
        },
    )
    print(f"Credential stored: {credential.id}")
    print("Hex MCP auth is now configured. Restart the server and try the Hex Agent.")


if __name__ == "__main__":
    main()
