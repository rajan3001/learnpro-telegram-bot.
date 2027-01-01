# Learnpro Telegram bot

Posts to https://t.me/learnproupsc:

- each new video from YouTube channel Learnpro PCS (@learnpropcs)
- the scheduled posts in `posts.json`

## Setup

1. Create a bot with @BotFather and make it a channel admin that can post.
2. In **Settings > Secrets and variables > Actions**, add the secret `TELEGRAM_BOT_TOKEN`.
   Never put the token in a file.
3. In **Actions > Telegram bot > Run workflow**, choose `test`.
4. When the test arrives, turn on the timer in `.github/workflows/bot.yml`.

## Scheduled posts

Times are Indian time. `answer` is the number of the correct option, counting from 1.
Give every post its own `id`.

```json
[
  {"id": "2027-01-05-note", "time": "2027-01-05 08:00", "text": "Your message"},
  {"id": "2027-01-05-quiz", "time": "2027-01-05 18:00", "type": "quiz",
   "question": "Which Article provides for the Finance Commission?",
   "options": ["Article 263", "Article 280", "Article 312", "Article 324"],
   "answer": 2,
   "explanation": "Article 280: the President constitutes it every five years or earlier."}
]
```

GitHub's timer can run late. A post more than 12 hours late is skipped.
`state.json` records what has been posted; don't delete it.
