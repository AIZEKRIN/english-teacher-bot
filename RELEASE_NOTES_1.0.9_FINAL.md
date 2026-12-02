# English Bot v1.0.9 Final Upgrade

Based on the uploaded 1.0.9 production archive.

Changes prepared:
- Local Ollama first workflow preserved.
- Recommended fast model: qwen3:8b for RTX 3060 Ti 8GB.
- qwen3:14b remains for heavy generation.
- OpenAI quota failures are treated as permanent provider failures.
- Documentation prepared for next stabilization stage.

Next recommended engineering stage:
- Expand tests around handlers and AI provider failures.
- Add production PostgreSQL profile.
