"""Cafe order bot: menu, cart, checkout, owner notification.

Run:  python bot.py   (see README.md for setup)
"""
import asyncio
import html
import json
import logging
import os

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv

import db

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))  # Telegram user id of the owner

# id -> (category, name, price)
MENU: dict[str, tuple[str, str, float]] = {
    "d1": ("Drinks", "Filter coffee", 2.8),
    "d2": ("Drinks", "Flat white", 3.4),
    "d3": ("Drinks", "Cold brew", 3.6),
    "d4": ("Drinks", "Cardamom milk", 3.0),
    "b1": ("Bakes", "Sourdough, half loaf", 2.2),
    "b2": ("Bakes", "Croissant", 2.6),
    "b3": ("Bakes", "Rye and seed roll", 1.4),
    "b4": ("Bakes", "Walnut honey bun", 2.4),
}
CATEGORIES = sorted({c for c, _, _ in MENU.values()})

# user_id -> {item_id: qty}. In memory only: a restart empties carts (orders are in SQLite).
carts: dict[int, dict[str, int]] = {}

router = Router()


class Checkout(StatesGroup):
    name = State()
    phone = State()


# ---------- helpers ----------
def money(x: float) -> str:
    return f"${x:.2f}"


def cart_lines(user_id: int) -> tuple[list[dict], float]:
    items, total = [], 0.0
    for item_id, qty in carts.get(user_id, {}).items():
        _, name, price = MENU[item_id]
        items.append({"name": name, "qty": qty, "price": price})
        total += price * qty
    return items, total


def main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Menu", callback_data="menu")],
            [InlineKeyboardButton(text="My cart", callback_data="cart")],
        ]
    )


def categories_kb() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=c, callback_data=f"cat:{c}")] for c in CATEGORIES]
    rows.append([InlineKeyboardButton(text="My cart", callback_data="cart")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def items_kb(category: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{name} - {money(price)}", callback_data=f"add:{item_id}")]
        for item_id, (cat, name, price) in MENU.items()
        if cat == category
    ]
    rows.append(
        [
            InlineKeyboardButton(text="Back", callback_data="menu"),
            InlineKeyboardButton(text="My cart", callback_data="cart"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cart_kb(has_items: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_items:
        rows.append([InlineKeyboardButton(text="Checkout", callback_data="checkout")])
        rows.append([InlineKeyboardButton(text="Clear cart", callback_data="clear")])
    rows.append([InlineKeyboardButton(text="Menu", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def render_cart(user_id: int) -> str:
    items, total = cart_lines(user_id)
    if not items:
        return "Your cart is empty."
    lines = [f"{html.escape(i['name'])} x{i['qty']} = {money(i['price'] * i['qty'])}" for i in items]
    return "<b>Your cart</b>\n" + "\n".join(lines) + f"\n\n<b>Total: {money(total)}</b>"


# ---------- user flow ----------
@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Hi! Welcome to <b>Kiln &amp; Kettle</b>.\nPre-order coffee and bakes, pick them up tomorrow.",
        reply_markup=main_kb(),
    )


@router.callback_query(F.data == "menu")
async def show_menu(call: CallbackQuery):
    await call.message.edit_text("Choose a category:", reply_markup=categories_kb())
    await call.answer()


@router.callback_query(F.data.startswith("cat:"))
async def show_category(call: CallbackQuery):
    category = call.data.split(":", 1)[1]
    if category not in CATEGORIES:
        return await call.answer("Unknown category", show_alert=True)
    await call.message.edit_text(f"<b>{html.escape(category)}</b>\nTap an item to add it:", reply_markup=items_kb(category))
    await call.answer()


@router.callback_query(F.data.startswith("add:"))
async def add_item(call: CallbackQuery):
    item_id = call.data.split(":", 1)[1]
    if item_id not in MENU:
        return await call.answer("Item not found", show_alert=True)
    cart = carts.setdefault(call.from_user.id, {})
    cart[item_id] = cart.get(item_id, 0) + 1
    await call.answer(f"Added: {MENU[item_id][1]} (x{cart[item_id]})")


@router.callback_query(F.data == "cart")
async def show_cart(call: CallbackQuery):
    items, _ = cart_lines(call.from_user.id)
    await call.message.edit_text(render_cart(call.from_user.id), reply_markup=cart_kb(bool(items)))
    await call.answer()


@router.callback_query(F.data == "clear")
async def clear_cart(call: CallbackQuery):
    carts.pop(call.from_user.id, None)
    await call.message.edit_text("Cart cleared.", reply_markup=cart_kb(False))
    await call.answer()


@router.callback_query(F.data == "checkout")
async def checkout(call: CallbackQuery, state: FSMContext):
    items, _ = cart_lines(call.from_user.id)
    if not items:
        return await call.answer("Your cart is empty", show_alert=True)
    await state.set_state(Checkout.name)
    await call.message.answer("What is your name?")
    await call.answer()


@router.message(Checkout.name, F.text)
async def got_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not 1 <= len(name) <= 60:
        return await message.answer("Please send a name up to 60 characters.")
    await state.update_data(name=name)
    await state.set_state(Checkout.phone)
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Share my phone number", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer("Send your phone number or tap the button:", reply_markup=kb)


@router.message(Checkout.phone, F.contact | F.text)
async def got_phone(message: Message, state: FSMContext, bot: Bot):
    phone = message.contact.phone_number if message.contact else message.text.strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not 7 <= len(digits) <= 15:
        return await message.answer("That does not look like a phone number. Try again, e.g. +992 90 000 0000.")

    data = await state.get_data()
    items, total = cart_lines(message.from_user.id)
    if not items:
        await state.clear()
        return await message.answer("Your cart is empty.", reply_markup=ReplyKeyboardRemove())

    order_id = db.add_order(message.from_user.id, data["name"], phone, items, total)
    carts.pop(message.from_user.id, None)
    await state.clear()
    await message.answer(
        f"Thank you, {html.escape(data['name'])}! Order <b>#{order_id}</b> is saved.\n"
        f"Total: {money(total)}. We hold it for 30 minutes after you arrive.",
        reply_markup=ReplyKeyboardRemove(),
    )

    if ADMIN_ID:
        text = format_order(order_id, data["name"], phone, items, total)
        try:
            await bot.send_message(ADMIN_ID, "New order!\n" + text)
        except Exception:  # owner may not have started the bot yet
            logging.exception("Could not notify admin")


def format_order(order_id: int, name: str, phone: str, items: list[dict], total: float) -> str:
    lines = [f"{html.escape(i['name'])} x{i['qty']}" for i in items]
    return (
        f"<b>#{order_id}</b> {html.escape(name)}, {html.escape(phone)}\n"
        + "\n".join(lines)
        + f"\n<b>Total: {money(total)}</b>"
    )


# ---------- owner command ----------
@router.message(Command("orders"))
async def orders(message: Message):
    if message.from_user.id != ADMIN_ID:
        return await message.answer("This command is for the owner only.")
    rows = db.last_orders(10)
    if not rows:
        return await message.answer("No orders yet.")
    parts = [
        format_order(r["id"], r["name"], r["phone"], json.loads(r["items"]), r["total"])
        for r in rows
    ]
    await message.answer("\n\n".join(parts))


async def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("Set BOT_TOKEN in the .env file (see README.md).")
    logging.basicConfig(level=logging.INFO)
    db.init_db()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
