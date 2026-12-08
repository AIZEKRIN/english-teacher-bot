# Цены RouterAI — модели для VS Code (Kilo)

> Срез на **2026-12-07** из живого каталога `https://routerai.ru/api/v1/models` (620 моделей).
> Все цены — **₽ за 1 млн токенов**, формат `вход / выход`.
> Фильтр набора: **вход ≤ 120 ₽ И выход ≤ 120 ₽** + поддержка **tool-calling** (обязательна для агентного режима Kilo).

## Как этим пользоваться

- Вайбкодинг расходует много токенов на **выход**, поэтому ключевой показатель — цена `выхода`.
- Грубая прикидка на одну агентную задачу: ~30–80k входных + 5–20k выходных токенов.
- Ориентир по стоимости задачи (вход 50k + выход 10k):
  - `deepseek/deepseek-v4-flash` → ~0,3 ₽
  - `openai/gpt-oss-20b` → ~0,2 ₽
  - `openai/gpt-4o-mini` → ~1,5 ₽
  - `deepseek/deepseek-v4-pro` → ~2,7 ₽
  - `anthropic/claude-sonnet-5` (бывший дефолт) → ~21 ₽

## Рекомендуемый набор — что под какую задачу

### 🛠 Код и агентные задачи (основное)

| Модель (ID для Kilo) | вход / выход ₽ | контекст | Зачем |
|---|---|---:|---|
| `deepseek/deepseek-v4-flash` | 4,23 / 8,46 | 1M | Рабочая лошадка. Почти даром, огромный контекст, tool-calling. Правки, рефактор, рутина |
| `qwen/qwen3-coder-30b-a3b-instruct` | 7,59 / 30,35 | 262k | Кодовая модель Qwen. Генерация и правка кода |
| `qwen/qwen3-coder-flash` | 21,14 / 105,68 | 1M | Кодер + 1M контекста (большие репозитории) |
| `mistralai/codestral-2508` | 32,52 / 97,55 | 256k | Профессиональный кодер Mistral |
| `deepseek/deepseek-v4-pro` | 37,96 / 75,91 | 1M | **Максимум качества в бюджете**. Сложные задачи |
| `openai/gpt-oss-120b` | 3,25 / 16,26 | 131k | Сильный reasoning дёшево. Планирование, сложная логика |
| `openai/gpt-4o-mini` | 16,26 / 65,03 | 128k | Проверенный агентный минимум OpenAI |

### ⚡️ Быстрые и дешёвые

| Модель | вход / выход ₽ | контекст | Зачем |
|---|---|---:|---|
| `openai/gpt-oss-20b` | 1,84 / 9,21 | 131k | Самый дешёвый reasoner. Черновики, простые задачи |
| `z-ai/glm-5.3-flash` | 5,40 / 12,37 | 1M | Быстрый универсал, 1M контекста |
| `qwen/qwen3.7-flash` | 3,25 / 14,09 | 1M | Дешёвый быстрый универсал |

### 📚 Большой контекст / универсалы

| Модель | вход / выход ₽ | контекст | Зачем |
|---|---|---:|---|
| `google/gemini-2.5-flash-lite` | 10,84 / 43,36 | 1M | Быстрая Gemini, надёжный tool-calling |
| `meta-llama/llama-3.3-70b-instruct` | 10,84 / 34,69 | 131k | Проверенный универсал Llama 70B |
| `mistralai/mistral-small-3.2-24b-instruct` | 8,13 / 21,68 | 256k | Быстрый компакт, большой контекст |
| `sber/gigachat-4` | 9,10 / 9,10 | 1M | Русский язык, симметричная цена |

**Дефолтная модель в Kilo:** `deepseek/deepseek-v4-pro` (было `anthropic/claude-sonnet-5`).

## Что было в picker'е и что с этим стало

| Модель | вход / выход ₽ | ≤120 ₽? | Решение |
|---|---:|:--:|---|
| `anthropic/claude-opus-5` | 541,96 / 2709,79 | ❌ | убрана |
| `anthropic/claude-opus-4.7` | 541,96 / 2709,79 | ❌ | убрана |
| `anthropic/claude-sonnet-5.5` | 216,78 / 1083,92 | ❌ | убрана |
| `anthropic/claude-sonnet-5` | 216,78 / 1083,92 | ❌ | убрана |
| `anthropic/claude-haiku-4.5` | 108,39 / 541,96 | ❌ | убрана |
| `openai/gpt-5.2` | 189,69 / 1517,48 | ❌ | убрана |
| `openai/gpt-5.1` | 135,49 / 1083,92 | ❌ | убрана |
| `google/gemini-3.1-pro-preview-customtools` | 216,78 / 1300,70 | ❌ | убрана |
| `openai/gpt-5.4-nano` | 22,76 / 142,26 | ⚠️ выход | убрана |
| `google/gemini-3.8-flash` | 81,29 / 406,47 | ⚠️ выход | убрана |
| `deepseek/deepseek-r1-0528` | 54,20 / 233,04 | ⚠️ выход | убрана |
| `deepseek/deepseek-v4-pro` | 37,96 / 75,91 | ✅ | оставлена |
| `openai/gpt-4o-mini` | 16,26 / 65,03 | ✅ | оставлена |
| `google/gemini-2.5-flash-lite` | 10,84 / 43,36 | ✅ | оставлена |
| `deepseek/deepseek-v4-flash` | 4,23 / 8,46 | ✅ | оставлена |

Локальные (`ollama/*`, 0 ₽): Qwen3 8B / 14B, Qwen2.5 Coder 7B — оставлены.

## Полный список бюджетных моделей (автосбор из каталога)

Вход ≤ 120 ₽ и выход ≤ 120 ₽ за 1М, с tool-calling. Всего: 117. Сортировка по цене выхода.

| Модель | вход ₽/1М | выход ₽/1М | контекст | tools |
|---|---:|---:|---:|:--:|
| `mistralai/mistral-nemo` | 1.89 | 2.47 | 131072 | ✅ |
| `upstage/solar-mini-4-5` | 1.08 | 4.34 | 524288 | ✅ |
| `meta-llama/llama-3.1-8b-instruct` | 2.17 | 4.34 | 131072 | ✅ |
| `inclusionai/ling-3.0-flash` | 2.28 | 6.83 | 262144 | ✅ |
| `deepseek/deepseek-v4-flash` | 4.23 | 8.46 | 1048576 | ✅ |
| `sber/gigachat-4` | 9.1 | 9.1 | 1000000 | ✅ |
| `openai/gpt-oss-20b` | 1.84 | 9.21 | 131072 | ✅ |
| `nvidia/nemotron-3.5-lightning` | 2.17 | 10.41 | 262144 | ✅ |
| `thinkingmachines/inkling-2-mini` | 2.71 | 10.84 | 1048576 | ✅ |
| `reka/reka-edge` | 10.84 | 10.84 | 16384 | ✅ |
| `rekaai/reka-edge` | 10.84 | 10.84 | 16384 | ✅ |
| `mistralai/ministral-3b-2512` | 10.84 | 10.84 | 131072 | ✅ |
| `qwen/qwen3.5-9b` | 8.29 | 12.11 | 262144 | ✅ |
| `~z-ai/glm-flash-latest` | 5.4 | 12.37 | 1048576 | ✅ |
| `z-ai/glm-5.3-flash` | 5.4 | 12.37 | 1048576 | ✅ |
| `qwen/qwen3.7-flash` | 3.25 | 14.09 | 1000000 | ✅ |
| `prism-ml/ternary-bonsai-2-9b` | 8.67 | 14.09 | 262144 | ✅ |
| `amazon/nova-micro-v1` | 3.79 | 15.17 | 128000 | ✅ |
| `openai/gpt-oss-120b` | 3.25 | 16.26 | 131072 | ✅ |
| `openai/gpt-oss-120b:exacto` | 3.25 | 16.26 | 131072 | ✅ |
| `cohere/command-r7b-12-2024` | 4.06 | 16.26 | 128000 | ✅ |
| `google/gemma-4-26b-a4b-it` | 4.34 | 16.26 | 262144 | ✅ |
| `google/gemma-3-12b-it` | 5.42 | 16.26 | 131072 | ✅ |
| `ibm-granite/granite-4.2-8b` | 6.5 | 16.26 | 131072 | ✅ |
| `mistralai/ministral-8b-2512` | 16.26 | 16.26 | 262144 | ✅ |
| `google/gemma-3-27b-it` | 8.67 | 17.34 | 131072 | ✅ |
| `inclusionai/lingsante-3.1-air-vl` | 6.5 | 19.51 | 131072 | ✅ |
| `inclusionai/ling-3.0-flash-vl` | 6.83 | 20.49 | 131072 | ✅ |
| `deepseek/deepseek-v4-flash-0731` | 7.15 | 21.46 | 1048576 | ✅ |
| `tencent/hy4-flash` | 5.42 | 21.68 | 1048576 | ✅ |
| `openai/gpt-oss-safeguard-20b` | 7.59 | 21.68 | 131072 | ✅ |
| `mistralai/mistral-small-3.2-24b-instruct` | 8.13 | 21.68 | 256000 | ✅ |
| `liquid/lfm-3-1.7b` | 8.67 | 21.68 | 262144 | ✅ |
| `meta/muse-spark-1.3-contributor` | 10.84 | 21.68 | 1048576 | ✅ |
| `meta/muse-spark-1.2-contributor` | 10.84 | 21.68 | 1048576 | ✅ |
| `mistralai/ministral-14b-2512` | 21.68 | 21.68 | 262144 | ✅ |
| `amazon/nova-lite-v1` | 6.5 | 26.01 | 300000 | ✅ |
| `nvidia/nemotron-3-nano-30b-a3b` | 6.5 | 26.01 | 262144 | ✅ |
| `qwen/qwen3-14b` | 13.01 | 26.01 | 40960 | ✅ |
| `qwen/qwen4-35b-a3b` | 4.34 | 27.1 | 1048576 | ✅ |
| `qwen/qwen3.5-flash-02-23` | 7.05 | 28.18 | 1000000 | ✅ |
| `deepseek/deepseek-v4.1-flash-1017` | 3.03 | 30.35 | 1048576 | ✅ |
| `~deepseek/deepseek-v4-flash-latest` | 3.03 | 30.35 | 1048576 | ✅ |
| `qwen/qwen3-coder-30b-a3b-instruct` | 7.59 | 30.35 | 262144 | ✅ |
| `qwen/qwen3-32b` | 8.67 | 30.35 | 131072 | ✅ |
| `xiaomi/mimo-v2.6-flash` | 10.84 | 30.35 | 1048576 | ✅ |
| `deepseek/deepseek-v4.1-flash` | 7.6 | 30.41 | 1048576 | ✅ |
| `google/gemma-4-31b-it` | 10.41 | 32.08 | 262144 | ✅ |
| `minimax/minimax-m3.1-flash` | 8.13 | 32.52 | 1048576 | ✅ |
| `qwen/qwen3-30b-a3b-instruct-2507` | 9.76 | 32.52 | 262144 | ✅ |
| `meta-llama/llama-4-scout` | 10.84 | 32.52 | 1310720 | ✅ |
| `mistralai/voxtral-small-24b-2507` | 10.84 | 32.52 | 32768 | ✅ |
| `meta-llama/llama-3.3-70b-instruct` | 10.84 | 34.69 | 131072 | ✅ |
| `tencent/hy3` | 8.94 | 35.77 | 262144 | ✅ |
| `nvidia/nemotron-3.5-super-vl` | 6.5 | 37.94 | 1048576 | ✅ |
| `upstage/solar-pro-4-contributor` | 9.76 | 39.02 | 524288 | ✅ |
| `deepseek/deepseek-v3.2` | 28.18 | 41.19 | 163840 | ✅ |
| `openai/gpt-5-nano` | 5.42 | 43.36 | 400000 | ✅ |
| `z-ai/glm-4.7-flash` | 6.56 | 43.36 | 131072 | ✅ |
| `nvidia/nemotron-3-super-120b-a12b` | 8.13 | 43.36 | 262144 | ✅ |
| `bytedance-seed/seed-2.0-mini` | 10.84 | 43.36 | 262144 | ✅ |
| `google/gemini-2.5-flash-lite` | 10.84 | 43.36 | 1048576 | ✅ |
| `qwen/qwen-2.5-72b-instruct` | 39.02 | 43.36 | 32768 | ✅ |
| `deepseek/deepseek-v3.2-exp` | 29.27 | 44.44 | 163840 | ✅ |
| `qwen/qwen3.8-flash` | 16.26 | 50.94 | 1000000 | ✅ |
| `qwen/qwen3.8-omni-flash` | 16.26 | 50.94 | 1000000 | ✅ |
| `particle-ai/particle-1` | 7.59 | 54.2 | 1048576 | ✅ |
| `prism-ml/ternary-bonsai-2-27b` | 8.13 | 54.2 | 262144 | ✅ |
| `anthropic/claude-haiku-5.5` | 10.84 | 54.2 | 1000000 | ✅ |
| `openai/gpt-6-luna` | 10.84 | 54.2 | 1050000 | ✅ |
| `~anthropic/claude-haiku-latest` | 10.84 | 54.2 | 1000000 | ✅ |
| `meta/muse-ember` | 10.84 | 54.2 | 1048576 | ✅ |
| `openai/gpt-6-luna-pro` | 10.84 | 54.2 | 1050000 | ✅ |
| `qwen/qwen3-30b-a3b` | 13.01 | 54.2 | 40960 | ✅ |
| `thinkingmachines/inkling-2-small` | 16.26 | 54.2 | 1048576 | ✅ |
| `xiaomi/mimo-v2.6-flash-mopd` | 27.1 | 54.2 | 1048576 | ✅ |
| `qwen/qwen3-235b-a22b-2507` | 9.76 | 59.62 | 262144 | ✅ |
| `mistralai/mistral-small-3.1-24b-instruct` | 38.05 | 60.16 | 128000 | ✅ |
| `z-ai/glm-5.2` | 20.49 | 64.38 | 1048576 | ✅ |
| `openai/gpt-4o-mini-2024-07-18` | 16.26 | 65.03 | 128000 | ✅ |
| `openai/gpt-4o-mini` | 16.26 | 65.03 | 128000 | ✅ |
| `mistralai/mistral-small-2603` | 16.26 | 65.03 | 262144 | ✅ |
| `qwen/qwen3-vl-30b-a3b-instruct` | 16.26 | 65.03 | 262144 | ✅ |
| `upstage/solar-pro4` | 16.26 | 65.03 | 524288 | ✅ |
| `cohere/command-r-08-2024` | 16.26 | 65.03 | 128000 | ✅ |
| `deepseek/deepseek-v4-pro-0813` | 22.03 | 66.1 | 1048576 | ✅ |
| `~deepseek/deepseek-v4-pro-latest` | 22.03 | 66.1 | 1048576 | ✅ |
| `deepseek/deepseek-v4-flash-vision-exp` | 23.37 | 70.11 | 1048576 | ✅ |
| `qwen/qwen3.6-35b-a3b` | 5.42 | 75.87 | 262144 | ✅ |
| `liquid/lfm-2.5-24b-a2b` | 5.42 | 75.87 | 128000 | ✅ |
| `deepseek/deepseek-v4-pro` | 37.96 | 75.91 | 1048576 | ✅ |
| `meta-llama/llama-3.1-70b-instruct` | 78.04 | 78.04 | 131072 | ✅ |
| `qwen/qwen3.5-35b-a3b` | 7.05 | 81.29 | 262144 | ✅ |
| `qwen/qwen3-vl-8b-instruct` | 27.1 | 81.29 | 262144 | ✅ |
| `qwen/qwen-plus` | 28.18 | 84.55 | 1000000 | ✅ |
| `xiaomi/mimo-v2.6-pro` | 41.95 | 84.87 | 1048576 | ✅ |
| `qwen/qwen3-coder-next` | 13.01 | 86.71 | 262144 | ✅ |
| `kt/midm-k-3.0-pro` | 21.68 | 86.71 | 261795 | ✅ |
| `z-ai/glm-4.5-air` | 15.17 | 93.22 | 131072 | ✅ |
| `qwen/qwen3-vl-235b-a22b-instruct` | 21.68 | 95.38 | 262144 | ✅ |
| `deepseek/deepseek-chat` | 34.69 | 96.47 | 163840 | ✅ |
| `z-ai/glm-4.6v` | 32.52 | 97.55 | 131072 | ✅ |
| `mistralai/codestral-2508` | 32.52 | 97.55 | 256000 | ✅ |
| `inclusionai/ling-3.1-flash` | 32.52 | 97.55 | 1048576 | ✅ |
| `deepseek/deepseek-chat-v3.1` | 27.1 | 102.97 | 163840 | ✅ |
| `minimax/minimax-m3` | 24.93 | 104.06 | 1048576 | ✅ |
| `qwen/qwen3-coder-flash` | 21.14 | 105.68 | 1000000 | ✅ |
| `deepseek/deepseek-chat-v3-0324` | 27.1 | 108.39 | 163840 | ✅ |
| `reflection/beam-1.0-501b-a23b` | 27.1 | 108.39 | 1048576 | ✅ |
| `deepseek/deepseek-v3.1-terminus` | 29.27 | 108.39 | 163840 | ✅ |
| `deepseek/deepseek-v3.1-terminus:exacto` | 29.27 | 108.39 | 163840 | ✅ |
| `qwen/qwen3-coder` | 32.52 | 108.39 | 262144 | ✅ |
| `qwen/qwen3-coder:exacto` | 32.52 | 108.39 | 262144 | ✅ |
| `meta-llama/llama-4-maverick` | 37.94 | 108.39 | 524288 | ✅ |
| `inclusionai/ling-3.2-air` | 54.2 | 108.39 | 262144 | ✅ |
| `qwen/qwen3.8-27b` | 18.97 | 113.81 | 1024000 | ✅ |
| `qwen/qwen3-next-80b-a3b-instruct` | 9.76 | 119.23 | 262144 | ✅ |

_Сгенерировано автоматически из каталога RouterAI (routerai.ru/api/v1/models). Для обновления — повторить запрос._
