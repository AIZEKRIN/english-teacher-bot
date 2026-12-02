# Windows start

cd C:\english-bot-v2

.venv\Scripts\activate

python -m pip install -r requirements.txt

python -m src.main

Check:
curl http://127.0.0.1:8080/health

Ollama:
curl http://127.0.0.1:11434/api/tags
