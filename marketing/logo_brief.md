# 🎨 Бриф на логотип + промпты для генерации

## Концепт

Аватар должен читаться **в маленьком круге чата (512×512)**. Варианты концепта:

1. **Маскот-репетитор** (дружелюбная девушка) — узнаваемо, но «как у конкурентов» (Chatty).
2. **Отличающийся маскот**: совёнок-учитель / книга-персонаж / улыбающийся глобус — сильнее выделяет в списке чатов.
3. **Монограмма + символ**: «EN» в речевом пузыре + акцентная точка. Чисто, масштабируется, отличается.

**Рекомендация:** вариант **3** (уже готов — `marketing/logo.svg`) как базовый аватар, а маскота (1/2) — позже для постов/канала.

## Палитра (отличаемся от «розового» конкурента)

- Основной: фиолетовый `#6C5CE7` → глубокий `#4834D4` (градиент);
- Акцент: янтарный `#FFB020`;
- Текст/иконки: `#2D3436`.

## Форматы

| Назначение | Размер | Формат |
|---|---|---|
| Аватар бота (BotFather `/setuserpic`) | 512×512 | PNG/JPG |
| Обложка поста/канала | 1280×720 | PNG |
| Стикер | 512×512 | PNG/TGS |

## Промпты (EN — Midjourney / DALL·E / Ideogram / SDXL)

**Маскот-репетитор:**
```
friendly young female English tutor, warm smile, waving hand, flat vector illustration,
soft shading, violet #6C5CE7 and amber #FFB020 palette, solid dark background,
centered bust portrait, mascot for a Telegram bot, clean lines, square --ar 1:1
```

**Совёнок-учитель:**
```
cute owl teacher mascot with graduation cap and a speech bubble, flat vector,
violet and amber palette, solid background, sticker-style, square --ar 1:1
```

**Монограмма (как logo.svg):**
```
minimal app icon, rounded square, white speech bubble with bold letters EN,
violet gradient background, amber accent dot, flat, modern, square --ar 1:1
```

## Чего избегать

- мелких деталей и текста меньше ~40pt — на аватаре не читается;
- фото и «стоковых улыбок» — выглядят неживо;
- тяжёлых теней/градиентных блёсток — плохо сжимается в маленький круг.

## Файл

`marketing/logo.svg` — готовый вектор (монограмма). Экспорт в PNG 512×512: Inkscape/`rsvg-convert`/любой онлайн-конвертер.
