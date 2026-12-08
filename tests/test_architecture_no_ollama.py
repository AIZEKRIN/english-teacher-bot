"""Architecture guard: Ollama must never be used by the bot (it is a PC-only tool)."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
ENV_EXAMPLE = ROOT / ".env.example"


def test_no_ollama_references_in_src():
    offenders = [
        p.as_posix()
        for p in SRC.rglob("*.py")
        if "ollama" in p.read_text(encoding="utf-8-sig").lower()
    ]
    assert not offenders, f"Ollama references found in bot code: {offenders}"


def test_env_example_has_no_dead_provider_keys():
    text = ENV_EXAMPLE.read_text(encoding="utf-8-sig")
    bad = [
        ln for ln in text.splitlines()
        if ln.strip().startswith(("OLLAMA", "OPENAI_", "GEMINI_"))
    ]
    assert not bad, f"dead provider keys in .env.example: {bad}"


def test_env_example_keeps_routerai():
    text = ENV_EXAMPLE.read_text(encoding="utf-8-sig")
    assert "ROUTERAI_API_KEY" in text
