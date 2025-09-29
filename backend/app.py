import os
from pathlib import Path
from cerebras.cloud.sdk import Cerebras


def load_dotenv_if_present():
    """Load environment variables from a .env file if it exists."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def get_api_key() -> str:
    """Retrieve the Cerebras API key from environment variables."""
    api_key = os.environ.get("CEREBRAS_API_KEY")
    if not api_key:
        raise RuntimeError(
            "CEREBRAS_API_KEY is not set. Add it to your environment or to a .env file.\n"
            "Example .env line: CEREBRAS_API_KEY=csk_XXXXXXXXXXXXXXXX\n"
            "Or set in shell (PowerShell): $env:CEREBRAS_API_KEY='csk_...'\n"
            "Or bash: export CEREBRAS_API_KEY='csk_...'"
        )
    return api_key


def main():
    load_dotenv_if_present()

    try:
        client = Cerebras(api_key=get_api_key())
    except Exception as e:
        print(f"Failed to initialize Cerebras client: {e}")
        return

    try:
        stream = client.chat.completions.create(
            messages=[{"role": "system", "content": "You are a helpful assistant."}],
            model="llama-4-scout-17b-16e-instruct",
            stream=True,
            max_completion_tokens=2048,
            temperature=0.2,
            top_p=1
        )

        # Stream output
        for chunk in stream:
            content = getattr(chunk.choices[0].delta, "content", None)
            if content:
                print(content, end="", flush=True)
        print()  # Ensure newline at the end

    except Exception as e:
        print(f"Error during streaming: {e}")


if __name__ == "__main__":
    main()
