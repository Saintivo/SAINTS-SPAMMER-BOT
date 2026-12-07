import os
import hmac
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager

import psycopg2
from fastapi import FastAPI, Request, Header, HTTPException
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
)

TOKEN = os.environ["9249147316:AAHNtVVNSfSCuvfkE_VvdequealHPIB-pus"]
ADMIN_ID = int(os.environ["8362572817"])
DATABASE_URL = os.environ["DATABASE_URL"]
BASE_URL = os.environ["APP_BASE_URL"].rstrip("/")
WEBHOOK_SECRET = os.environ["07270703"]

PAYMENT_DETAILS = {
    "cashapp": os.getenv("$saintlockecon", "Contact administrator"),
    "chime": os.getenv("$saintlockbase", "Contact administrator"),
    "applepay": os.getenv("313-229-7241", "Contact administrator"),
}

PLANS = {
    "lifetime": {"name": "Lifetime", "price": "$3.00", "hours": None},
    "daily": {"name": "24-Hour Access", "price": "$7.00", "hours": 24},
    "monthly": {"name": "Monthly Access", "price": "$24.00", "hours": 720},
}

bot_app = Application.builder().token(TOKEN).build()


def db():
    return psycopg2.connect(DATABASE_URL)


def initialize_database():
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS memberships (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT,
                    plan TEXT NOT NULL,
                    expires_at TIMESTAMPTZ,
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS payment_requests (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    username TEXT,
                    plan TEXT NOT NULL,
                    method TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMPTZ DEFAULT NOW()
                )
            """)


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✉️ EMAIL TOOLS", callback_data="email")],
        [InlineKeyboardButton("👑 MEMBERSHIP", callback_data="plans")],
        [InlineKeyboardButton("👤 MY ACCOUNT", callback_data="account")],
    ])


def plan_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("♾️ Lifetime — $3", callback_data="plan:lifetime")],
        [InlineKeyboardButton("⏰ 24 Hours — $7", callback_data="plan:daily")],
        [InlineKeyboardButton("📅 30 Days — $24", callback_data="plan:monthly")],
        [InlineKeyboardButton("⬅️ Back", callback_data="home")],
    ])


def payment_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Cash App", callback_data="pay:cashapp")],
        [InlineKeyboardButton("Chime", callback_data="pay:chime")],
        [InlineKeyboardButton("Apple Pay", callback_data="pay:applepay")],
        [InlineKeyboardButton("⬅️ Back", callback_data="plans")],
    ])


def get_membership(user_id):
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT plan, expires_at FROM memberships WHERE user_id=%s",
                (user_id,)
            )
            result = cur.fetchone()

    if not result:
        return None

    plan, expires_at = result

    if expires_at and expires_at <= datetime.now(timezone.utc):
        return None

    return plan, expires_at


async def start(update: Update, context):
    user = update.effective_user
    membership = get_membership(user.id)

    greeting = (
        f"Welcome back, {user.first_name}!"
        if membership else
        f"Welcome to SAINTS SPAMMER BOT, {user.first_name}!"
    )

    await update.message.reply_text(
        f"🔴 SAINTS SPAMMER BOT 🔴\n\n"
        f"{greeting}\n\n"
        "Premium email management platform.\n"
        "Choose an option below:",
        reply_markup=main_menu()
    )


async def menu_callback(update: Update, context):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "home":
        await query.edit_message_text(
            "🔴 SAINTS SPAMMER BOT\n\nChoose an option:",
            reply_markup=main_menu()
        )

    elif data == "plans":
        await query.edit_message_text(
            "👑 CHOOSE YOUR MEMBERSHIP\n\n"
            "♾️ Lifetime: $3.00\n"
            "⏰ 24 Hours: $7.00\n"
            "📅 30 Days: $24.00",
            reply_markup=plan_menu()
        )

    elif data.startswith("plan:"):
        plan = data.split(":")[1]

        if plan not in PLANS:
            return

        context.user_data["selected_plan"] = plan

        await query.edit_message_text(
            f"Selected: {PLANS[plan]['name']}\n"
            f"Price: {PLANS[plan]['price']}\n\n"
            "Choose your payment method:",
            reply_markup=payment_menu()
        )

    elif data.startswith("pay:"):
        method = data.split(":")[1]
        plan = context.user_data.get("selected_plan")

        if method not in PAYMENT_DETAILS or not plan:
            await query.edit_message_text(
                "Please select a membership first.",
                reply_markup=plan_menu()
            )
            return

        context.user_data["selected_method"] = method

        await query.edit_message_text(
            f"PAYMENT INSTRUCTIONS\n\n"
            f"Plan: {PLANS[plan]['name']}\n"
            f"Amount: {PLANS[plan]['price']}\n"
            f"Method: {method.upper()}\n\n"
            f"Payment details:\n{PAYMENT_DETAILS[method]}\n\n"
            "After sending payment, press the button below.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "I HAVE PAID",
                    callback_data="submit_payment"
                )],
                [InlineKeyboardButton("Back", callback_data="plans")]
            ])
        )

    elif data == "submit_payment":
        plan = context.user_data.get("selected_plan")
        method = context.user_data.get("selected_method")

        if not plan or not method:
            await query.edit_message_text(
                "Please select a membership again.",
                reply_markup=plan_menu()
            )
            return

        with db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO payment_requests
                    (user_id, username, plan, method)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                """, (
                    user_id,
                    query.from_user.username or query.from_user.first_name,
                    plan,
                    method
                ))
                request_id = cur.fetchone()[0]

        await context.bot.send_message(
            ADMIN_ID,
            f"NEW PAYMENT REQUEST\n\n"
            f"Request: #{request_id}\n"
            f"User ID: {user_id}\n"
            f"Username: @{query.from_user.username or 'None'}\n"
            f"Plan: {PLANS[plan]['name']}\n"
            f"Amount: {PLANS[plan]['price']}\n"
            f"Method: {method.upper()}",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "APPROVE",
                        callback_data=f"approve:{request_id}"
                    ),
                    InlineKeyboardButton(
                        "REJECT",
                        callback_data=f"reject:{request_id}"
                    )
                ]
            ])
        )

        await query.edit_message_text(
            "Your payment request was submitted.\n"
            "Membership activates after administrator verification."
        )


async def account_callback(update: Update, context):
    query = update.callback_query
    await query.answer()

    membership = get_membership(query.from_user.id)

    if membership:
        plan, expires = membership
        expiry = (
            "Never (Lifetime)"
            if expires is None
            else expires.strftime("%Y-%m-%d %H:%M UTC")
        )
        status = f"Active\nPlan: {PLANS[plan]['name']}\nExpires: {expiry}"
    else:
        status = "No active membership."

    await query.edit_message_text(
        f"MY ACCOUNT\n\n"
        f"Name: {query.from_user.first_name}\n"
        f"Telegram ID: {query.from_user.id}\n\n"
        f"Membership: {status}",
        reply_markup=main_menu()
    )


async def email_callback(update: Update, context):
    query = update.callback_query
    await query.answer()

    membership = get_membership(query.from_user.id)

    if not membership:
        await query.edit_message_text(
            "An active membership is required.",
            reply_markup=plan_menu()
        )
        return

    await query.edit_message_text(
        "EMAIL TOOLS\n\n"
        "Authenticated email delivery for transactional messages "
        "and campaigns to recipients who opted in is supported.\n\n"
        "Unsolicited bulk sending and sender-identity rotation "
        "are not supported.",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("Back", callback_data="home")]
        ])
    )


async def admin_callback(update: Update, context):
    query = update.callback_query

    if query.from_user.id != ADMIN_ID:
        await query.answer("Administrator only.", show_alert=True)
        return

    await query.answer()

    action, request_id = query.data.split(":")
    request_id = int(request_id)

    with db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT user_id, plan, status
                FROM payment_requests
                WHERE id=%s
                FOR UPDATE
            """, (request_id,))

            result = cur.fetchone()

            if not result:
                await query.edit_message_text("Request not found.")
                return

            user_id, plan, status = result

            if status != "pending":
                await query.edit_message_text(
                    "This request was already processed."
                )
                return

            if action == "approve":
                hours = PLANS[plan]["hours"]
                expires = (
                    None if hours is None else
                    datetime.now(timezone.utc) + timedelta(hours=hours)
                )

                cur.execute("""
                    INSERT INTO memberships
                    (user_id, username, plan, expires_at)
                    SELECT user_id, username, plan, %s
                    FROM payment_requests
                    WHERE id=%s
                    ON CONFLICT (user_id)
                    DO UPDATE SET
                        plan=EXCLUDED.plan,
                        expires_at=EXCLUDED.expires_at,
                        updated_at=NOW()
                """, (expires, request_id))

                cur.execute("""
                    UPDATE payment_requests
                    SET status='approved'
                    WHERE id=%s
                """, (request_id,))

            elif action == "reject":
                cur.execute("""
                    UPDATE payment_requests
                    SET status='rejected'
                    WHERE id=%s
                """, (request_id,))

    if action == "approve":
        await context.bot.send_message(
            user_id,
            f"PAYMENT APPROVED!\n\n"
            f"Your {PLANS[plan]['name']} membership is now active."
        )
        await query.edit_message_text(
            f"Payment request #{request_id} approved."
        )

    elif action == "reject":
        await context.bot.send_message(
            user_id,
            "Your payment request was not approved. "
            "Please contact the administrator."
        )
        await query.edit_message_text(
            f"Payment request #{request_id} rejected."
        )


bot_app.add_handler(CommandHandler("start", start))

bot_app.add_handler(
    CallbackQueryHandler(
        admin_callback,
        pattern=r"^(approve|reject):"
    )
)

bot_app.add_handler(
    CallbackQueryHandler(
        account_callback,
        pattern="^account$"
    )
)

bot_app.add_handler(
    CallbackQueryHandler(
        email_callback,
        pattern="^email$"
    )
)

bot_app.add_handler(
    CallbackQueryHandler(menu_callback)
)


@asynccontextmanager
async def lifespan(app):
    initialize_database()

    await bot_app.initialize()
    await bot_app.start()

    await bot_app.bot.set_webhook(
        url=f"{BASE_URL}/telegram",
        secret_token=WEBHOOK_SECRET
    )

    yield

    await bot_app.bot.delete_webhook()
    await bot_app.stop()
    await bot_app.shutdown()


api = FastAPI(lifespan=lifespan)


@api.get("/")
async def home():
    return {"status": "SAINTS SPAMMER BOT is running"}


@api.post("/telegram")
async def telegram_webhook(
    request: Request,
    secret: str = Header(
        default="",
        alias="X-Telegram-Bot-Api-Secret-Token"
    )
):
    if not hmac.compare_digest(secret, WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Unauthorized")

    data = await request.json()
    update = Update.de_json(data, bot_app.bot)

    await bot_app.process_update(update)
