# 🎬 Анимированный аватар и промо-анимация

## Важное ограничение (честно)

**Аватар бота через @BotFather — статичный** (512×512 PNG/JPG). Анимированный профиль Telegram сейчас даёт пользователям/каналам, но **не ботам**. Поэтому «живую» анимацию используем в **контенте**:

- короткий луп в **постах/сторис** группы или канала;
- **анимированный стикер (TGS)** / GIF в переписке;
- превью для ссылки/баннера.

## Сценарий анимации (2–4 сек, идеально для автоплея)

1. `0.0–0.6с` — заставка: фиолетовый фон `#6C5CE7`.
2. `0.6–1.6с` — маскот машет рукой (лёгкий bounce), появляется **«Hello!»**.
3. `1.6–2.6с` — «телефон → голосовая волна → галочка произношения 🎙✅».
4. `2.6–3.4с` — логотип **EN** + подпись `@lianalerroy_ENGLISH_BOT`.

## Форматы и инструменты

| Куда | Формат | Как |
|---|---|---|
| Пост / сторис | MP4/WebM (H.264, без звука), 512×512 или 720p, ≤3 МБ | After Effects / Canva / LottieFiles → export |
| Стикер Telegram | **TGS** (Lottie), 512×512 | LottieFiles + `@Stickers` (Animated) |
| Гифка для поста | GIF ≤1 МБ (или WebM) | Ezgif / LottieFiles |

## Промпты (видео-генераторы: Runway / Pika / Kling / Veo)

```
loop animation of a cute owl teacher mascot waving, simple flat vector style,
violet and amber palette, solid background, 3 seconds, seamless loop, square 512x512
```
```
2-second logo sting: white speech bubble with bold letters EN pops in,
amber accent dot, violet gradient background, minimal, seamless loop
```

## Если без анимации

Сойдёт и **статичный логотип** (`marketing/logo.svg` → PNG 512×512): для аватара бота он и нужен. Анимацию добавляем, когда появятся посты/канал.
