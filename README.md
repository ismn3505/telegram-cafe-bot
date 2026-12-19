# Cafe order bot (Telegram)

A Telegram bot for a small cafe: customers browse the menu, fill a cart,
leave their name and phone, and the owner gets the order in Telegram.
Orders are stored in SQLite.

Built with Python, aiogram 3 and SQLite. Demo project for a fictional cafe.

## Features
- Menu with categories (inline buttons)
- Cart: add items, clear, total price
- Checkout with name and phone (contact button or typed number, validated)
- Order saved to `orders.db`
- Instant notification to the owner
- `/orders` command for the owner: last 10 orders

## Setup
1. Create a bot in Telegram with @BotFather and copy the token.
2. Find your own Telegram user id (for example with @userinfobot).
3. Install and run:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

4. Open `.env` and set `BOT_TOKEN` and `ADMIN_ID`.
5. Start the bot:

```powershell
python bot.py
```

6. Open your bot in Telegram, send `/start`. The owner must press Start in the
   bot once, otherwise Telegram does not allow it to message the owner.

## Customize
Edit the `MENU` dictionary at the top of `bot.py` to change items and prices.

## Notes
- Carts are kept in memory, so a restart empties them. Saved orders stay in SQLite.
- Never publish your `.env` file or bot token.
