"""
Telegram Bike Delivery Bot
==========================

A Telegram bot that handles bike delivery orders through a guided
multi-step conversation flow. Supports English and Amharic (አማርኛ).

Installation
------------
    pip install python-telegram-bot

Configuration
-------------
1. Get a bot token from @BotFather on Telegram and set BOT_TOKEN below.
2. Find your admin Telegram chat ID (e.g. via @userinfobot) and set ADMIN_CHAT_ID below.

Usage
-----
    python bot.py

Commands:
    /start  — Choose language and see welcome message
    /order  — Begin a new delivery order
    /cancel — Cancel the current order at any time
"""

import logging
import math
import os
import requests

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ---------------------------------------------------------------------------
# Configuration — replace these values before running the bot
# ---------------------------------------------------------------------------

# Obtain your bot token from @BotFather on Telegram
# On Render, set this as an environment variable called BOT_TOKEN
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

# Your Telegram chat ID — the admin who receives forwarded order notifications.
# On Render, set this as an environment variable called ADMIN_CHAT_ID
ADMIN_CHAT_ID = int(os.environ.get("ADMIN_CHAT_ID", "123456789"))

# ---------------------------------------------------------------------------
# Conversation state constants
# ---------------------------------------------------------------------------
LANG, NAME, PICKUP_LOCATION, DELIVERY_LOCATION, PACKAGE_DESC, PHONE, CONFIRM = range(7)

# Supported languages: "en" = English, "am" = Amharic, "or" = Afan Oromo

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# All bot messages in both languages
# Each key maps to a dict with "en" (English) and "am" (Amharic) versions.
# ---------------------------------------------------------------------------
MESSAGES = {
    "choose_language": {
        "en": "🌐 Please choose your language:\nእባክዎ ቋንቋዎን ይምረጡ:",
        "am": "🌐 Please choose your language:\nእባክዎ ቋንቋዎን ይምረጡ:",
    },
    "welcome": {
        "en": (
            "🚴 Welcome to the Bike Delivery Service!\n\n"
            "We offer fast, affordable bike deliveries across the city.\n\n"
            "To place a delivery order, send /order and follow the steps.\n"
            "To cancel an order in progress, send /cancel at any time."
        ),
        "am": (
            "🚴 እንኳን ወደ ብስክሌት ዴሊቨሪ አገልግሎት በደህና መጡ!\n\n"
            "በከተማው ውስጥ ፈጣን እና ተመጣጣኝ ዋጋ ያለው ዴሊቨሪ እናቀርባለን።\n\n"
            "ትዕዛዝ ለመስጠት /order ይላኩ እና ደረጃዎቹን ይከተሉ።\n"
            "ትዕዛዝ ለመሰረዝ /cancel ይላኩ።"
        ),
    },
    "ask_name": {
        "en": "📦 Let's set up your delivery order!\n\nFirst, please tell me your full name:",
        "am": "📦 የዴሊቨሪ ትዕዛዝዎን እናዘጋጅ!\n\nመጀመሪያ፣ እባክዎ ሙሉ ስምዎን ይንገሩኝ:",
    },
    "ask_pickup": {
        "en": (
            "Nice to meet you, {name}! 👋\n\n"
            "Now, please share your *pickup location*.\n"
            "Tap the button below to share GPS, or type your pickup address."
        ),
        "am": (
            "ደስ ብሎኛል, {name}! 👋\n\n"
            "አሁን፣ እባክዎ *የመነሻ ቦታዎን* ያጋሩ።\n"
            "ከታች ያለውን ቁልፍ ተጭነው GPS ያጋሩ፣ ወይም አድራሻዎን ይጻፉ።"
        ),
    },
    "pickup_button": {
        "en": "📍 Share Pickup Location",
        "am": "📍 የመነሻ ቦታ ያጋሩ",
    },
    "ask_delivery": {
        "en": (
            "✅ Pickup location saved!\n\n"
            "Now, please share your *delivery location*.\n"
            "Tap the button below to share GPS, or type the delivery address."
        ),
        "am": (
            "✅ የመነሻ ቦታ ተቀምጧል!\n\n"
            "አሁን፣ እባክዎ *የመድረሻ ቦታዎን* ያጋሩ።\n"
            "ከታች ያለውን ቁልፍ ተጭነው GPS ያጋሩ፣ ወይም አድራሻዎን ይጻፉ።"
        ),
    },
    "delivery_button": {
        "en": "📍 Share Delivery Location",
        "am": "📍 የመድረሻ ቦታ ያጋሩ",
    },
    "ask_package": {
        "en": (
            "✅ Delivery location saved!\n\n"
            "Please describe the package you want delivered\n"
            "(e.g. 'Small box of documents', 'Laptop bag'):"
        ),
        "am": (
            "✅ የመድረሻ ቦታ ተቀምጧል!\n\n"
            "እባክዎ ማድረስ የሚፈልጉትን ዕቃ ይግለጹ\n"
            "(ለምሳሌ: 'ትንሽ የሰነድ ሳጥን'፣ 'የላፕቶፕ ቦርሳ'):"
        ),
    },
    "ask_phone": {
        "en": "📦 Package description saved!\n\nPlease provide your phone number so the rider can contact you:",
        "am": "📦 የዕቃ መግለጫ ተቀምጧል!\n\nእባክዎ ስልክ ቁጥርዎን ያስገቡ ሾፌሩ እንዲያገኝዎ:",
    },
    "order_summary_title": {
        "en": "📋 *Order Summary*",
        "am": "📋 *የትዕዛዝ ማጠቃለያ*",
    },
    "summary_name": {
        "en": "👤 Name",
        "am": "👤 ስም",
    },
    "summary_pickup": {
        "en": "📍 Pickup",
        "am": "📍 መነሻ",
    },
    "summary_delivery": {
        "en": "🏁 Delivery",
        "am": "🏁 መድረሻ",
    },
    "summary_package": {
        "en": "📦 Package",
        "am": "📦 ዕቃ",
    },
    "summary_phone": {
        "en": "📞 Phone",
        "am": "📞 ስልክ",
    },
    "summary_distance": {
        "en": "📏 Distance",
        "am": "📏 ርቀት",
    },
    "summary_price": {
        "en": "💰 Total Price",
        "am": "💰 ጠቅላላ ዋጋ",
    },
    "confirm_question": {
        "en": "Do you want to confirm this order?",
        "am": "ይህን ትዕዛዝ ማረጋገጥ ይፈልጋሉ?",
    },
    "btn_confirm": {
        "en": "✅ Yes, Confirm",
        "am": "✅ አዎ፣ አረጋግጥ",
    },
    "btn_cancel": {
        "en": "❌ No, Cancel",
        "am": "❌ አይ፣ ሰርዝ",
    },
    "order_confirmed": {
        "en": (
            "✅ Your order has been confirmed!\n\n"
            "A rider will be assigned shortly. "
            "You will be contacted on the phone number you provided.\n\n"
            "Thank you for using our Bike Delivery Service! 🚴"
        ),
        "am": (
            "✅ ትዕዛዝዎ ተረጋግጧል!\n\n"
            "ሾፌር በቅርቡ ይመደባል። "
            "በሰጡት ስልክ ቁጥር ይደወልልዎታል።\n\n"
            "የብስክሌት ዴሊቨሪ አገልግሎታችንን ስለተጠቀሙ እናመሰግናለን! 🚴"
        ),
    },
    "order_cancelled": {
        "en": "❌ Order cancelled.\n\nNo worries! You can start a new order anytime with /order.",
        "am": "❌ ትዕዛዝ ተሰርዟል።\n\nምንም አይደለም! በ /order አዲስ ትዕዛዝ መስጠት ይችላሉ።",
    },
    "cancel_command": {
        "en": "❌ Order cancelled.\n\nYou can start a new order anytime with /order.",
        "am": "❌ ትዕዛዝ ተሰርዟል።\n\nበ /order አዲስ ትዕዛዝ መስጠት ይችላሉ።",
    },
    "admin_new_order": {
        "en": "🚴 *New Delivery Order*",
        "am": "🚴 *አዲስ የዴሊቨሪ ትዕዛዝ*",
    },
    "distance_na": {
        "en": "N/A (text address)",
        "am": "አይታወቅም (የጽሑፍ አድራሻ)",
    },
}


def t(key: str, lang: str, **kwargs) -> str:
    """
    Get a translated message by key and language code ('en' or 'am').
    Supports optional string formatting via kwargs.
    Falls back to English if the key or language is not found.
    """
    msg = MESSAGES.get(key, {}).get(lang) or MESSAGES.get(key, {}).get("en", key)
    if kwargs:
        msg = msg.format(**kwargs)
    return msg


def get_lang(context: ContextTypes.DEFAULT_TYPE) -> str:
    """Return the user's chosen language, defaulting to English."""
    return context.user_data.get("lang", "en")


# ---------------------------------------------------------------------------
# Road distance helper — uses OSRM (free, no API key needed)
# Falls back to Haversine straight-line distance if OSRM is unreachable.
# ---------------------------------------------------------------------------

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Straight-line distance fallback using the Haversine formula.
    Used only when OSRM is unreachable.
    """
    if lat1 == lat2 and lon1 == lon2:
        return 0.0
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def get_road_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple:
    """
    Get the real road distance between two GPS coordinates using OSRM.

    OSRM is a free, open-source routing engine based on OpenStreetMap.
    No API key required.

    Returns a tuple: (distance_km: float, source: str)
    - source is "road" if OSRM succeeded, "straight-line" if fallback was used.
    """
    try:
        # OSRM public API — coordinates are (longitude, latitude)
        url = (
            f"http://router.project-osrm.org/route/v1/driving/"
            f"{lon1},{lat1};{lon2},{lat2}"
            f"?overview=false"
        )
        response = requests.get(url, timeout=10)
        data = response.json()

        if data.get("code") == "Ok":
            # Distance is returned in metres — convert to km
            distance_m = data["routes"][0]["distance"]
            distance_km = distance_m / 1000.0
            logger.info("OSRM road distance: %.2f km", distance_km)
            return distance_km, "road"
        else:
            logger.warning("OSRM returned non-Ok code: %s", data.get("code"))

    except Exception as e:
        logger.warning("OSRM request failed: %s — falling back to Haversine", e)

    # Fallback to straight-line Haversine distance
    distance_km = haversine(lat1, lon1, lat2, lon2)
    return distance_km, "straight-line"


def fmt_location(loc) -> str:
    """Format a location (GPS dict or text string) for display."""
    if isinstance(loc, dict):
        return f"GPS ({loc['lat']:.5f}, {loc['lon']:.5f})"
    return str(loc)


# ---------------------------------------------------------------------------
# /start handler — ask user to choose language
# ---------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle /start. Send welcome photo (if available) then present language selection.
    Returns the LANG conversation state.
    """
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🇬🇧 English", callback_data="lang_en"),
            InlineKeyboardButton("🇪🇹 አማርኛ", callback_data="lang_am"),
        ]
    ])

    # Caption shown under the photo (or as a standalone message if no photo)
    caption = (
        "🚴 *Bike Delivery Service*\n\n"
        "✅ Fast city-wide deliveries\n"
        "✅ Real-time order tracking\n"
        "✅ GPS or address pickup & drop-off\n"
        "✅ Instant price calculation\n"
        "✅ Order confirmation to your phone\n\n"
        "🌐 Please choose your language:\nእባክዎ ቋንቋዎን ይምረጡ:"
    )

    # Path to the welcome image — place welcome.jpg in the same folder as bot.py
    image_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "welcome.jpg")

    if os.path.exists(image_path):
        # Send photo with caption and language buttons
        with open(image_path, "rb") as photo:
            await update.message.reply_photo(
                photo=photo,
                caption=caption,
                reply_markup=keyboard,
                parse_mode="Markdown",
            )
    else:
        # No image found — send text only (bot still works fine)
        await update.message.reply_text(
            caption,
            reply_markup=keyboard,
            parse_mode="Markdown",
        )

    return LANG


# ---------------------------------------------------------------------------
# LANG state handler — save language choice and show welcome
# ---------------------------------------------------------------------------

async def choose_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle the language selection callback.
    Saves the chosen language and sends the welcome message.
    Returns ConversationHandler.END (language selection is outside /order flow).
    """
    query = update.callback_query
    await query.answer()

    # Save language: "en" or "am"
    lang = "am" if query.data == "lang_am" else "en"
    context.user_data["lang"] = lang

    await query.edit_message_text(t("welcome", lang))
    return ConversationHandler.END


# ---------------------------------------------------------------------------
# /order handler — entry point for the order conversation
# ---------------------------------------------------------------------------

async def order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle /order. Clear previous order data and ask for the customer's name.
    Returns the NAME state.
    """
    lang = get_lang(context)

    # Keep language setting but clear all order data
    context.user_data.clear()
    context.user_data["lang"] = lang

    await update.message.reply_text(t("ask_name", lang))
    return NAME


# ---------------------------------------------------------------------------
# NAME state handler
# ---------------------------------------------------------------------------

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Save customer name and ask for pickup location."""
    lang = get_lang(context)
    context.user_data["name"] = update.message.text

    location_keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton(text=t("pickup_button", lang), request_location=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

    await update.message.reply_text(
        t("ask_pickup", lang, name=context.user_data["name"]),
        reply_markup=location_keyboard,
        parse_mode="Markdown",
    )
    return PICKUP_LOCATION


# ---------------------------------------------------------------------------
# PICKUP_LOCATION state handler
# ---------------------------------------------------------------------------

async def get_pickup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Save pickup location (GPS or text) and ask for delivery location."""
    lang = get_lang(context)

    if update.message.location:
        context.user_data["pickup"] = {
            "lat": update.message.location.latitude,
            "lon": update.message.location.longitude,
        }
    else:
        context.user_data["pickup"] = update.message.text

    location_keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton(text=t("delivery_button", lang), request_location=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

    await update.message.reply_text(
        t("ask_delivery", lang),
        reply_markup=location_keyboard,
        parse_mode="Markdown",
    )
    return DELIVERY_LOCATION


# ---------------------------------------------------------------------------
# DELIVERY_LOCATION state handler
# ---------------------------------------------------------------------------

async def get_delivery(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Save delivery location (GPS or text) and ask for package description."""
    lang = get_lang(context)

    if update.message.location:
        context.user_data["delivery"] = {
            "lat": update.message.location.latitude,
            "lon": update.message.location.longitude,
        }
    else:
        context.user_data["delivery"] = update.message.text

    await update.message.reply_text(
        t("ask_package", lang),
        reply_markup=ReplyKeyboardRemove(),
    )
    return PACKAGE_DESC


# ---------------------------------------------------------------------------
# PACKAGE_DESC state handler
# ---------------------------------------------------------------------------

async def get_package(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Save package description and ask for phone number."""
    lang = get_lang(context)
    context.user_data["package"] = update.message.text

    await update.message.reply_text(t("ask_phone", lang))
    return PHONE


# ---------------------------------------------------------------------------
# PHONE state handler — calculate price and show order summary
# ---------------------------------------------------------------------------

async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Save phone number, calculate distance and price, show order summary
    with Yes/No confirmation buttons.
    """
    lang = get_lang(context)
    context.user_data["phone"] = update.message.text

    pickup = context.user_data.get("pickup")
    delivery = context.user_data.get("delivery")

    # Calculate distance if both locations are GPS coordinates
    if (
        isinstance(pickup, dict) and "lat" in pickup
        and isinstance(delivery, dict) and "lat" in delivery
    ):
        distance_km, dist_source = get_road_distance(
            pickup["lat"], pickup["lon"],
            delivery["lat"], delivery["lon"],
        )
        if dist_source == "road":
            distance_note = f"{distance_km:.2f} km (by road)"
        else:
            distance_note = f"{distance_km:.2f} km (straight-line)"
    else:
        distance_km = 0
        distance_note = t("distance_na", lang)

    # Pricing: base fee 20 birr + 5 birr per km
    price = 20 + distance_km * 5

    context.user_data["distance_km"] = distance_km
    context.user_data["price"] = price

    # Build the order summary
    summary = (
        f"{t('order_summary_title', lang)}\n"
        "─────────────────────\n"
        f"{t('summary_name', lang)}:     {context.user_data.get('name', 'N/A')}\n"
        f"{t('summary_pickup', lang)}:   {fmt_location(pickup)}\n"
        f"{t('summary_delivery', lang)}: {fmt_location(delivery)}\n"
        f"{t('summary_package', lang)}:  {context.user_data.get('package', 'N/A')}\n"
        f"{t('summary_phone', lang)}:    {context.user_data.get('phone', 'N/A')}\n"
        f"{t('summary_distance', lang)}: {distance_note}\n"
        f"{t('summary_price', lang)}:    {price:.2f} ብር / birr\n"
        "─────────────────────\n"
        f"{t('confirm_question', lang)}"
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(t("btn_confirm", lang), callback_data="yes"),
            InlineKeyboardButton(t("btn_cancel", lang), callback_data="no"),
        ]
    ])

    await update.message.reply_text(summary, reply_markup=keyboard, parse_mode="Markdown")
    return CONFIRM


# ---------------------------------------------------------------------------
# CONFIRM state handler — admin forwarding
# ---------------------------------------------------------------------------

async def confirm_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle Yes/No confirmation.
    On Yes: forward order to admin, confirm to customer.
    On No: send cancellation message.
    """
    query = update.callback_query
    await query.answer()
    lang = get_lang(context)

    if query.data == "yes":
        pickup = context.user_data.get("pickup")
        delivery = context.user_data.get("delivery")

        # Admin always receives the message in both languages for clarity
        admin_message = (
            f"🚴 *New Delivery Order / አዲስ ትዕዛዝ*\n"
            "─────────────────────\n"
            f"👤 Name / ስም:       {context.user_data.get('name', 'N/A')}\n"
            f"📍 Pickup / መነሻ:    {fmt_location(pickup)}\n"
            f"🏁 Delivery / መድረሻ: {fmt_location(delivery)}\n"
            f"📦 Package / ዕቃ:    {context.user_data.get('package', 'N/A')}\n"
            f"📞 Phone / ስልክ:     {context.user_data.get('phone', 'N/A')}\n"
            f"📏 Distance / ርቀት:  {context.user_data.get('distance_km', 0):.2f} km\n"
            f"💰 Price / ዋጋ:      {context.user_data.get('price', 20):.2f} birr\n"
            "─────────────────────"
        )

        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=admin_message,
            parse_mode="Markdown",
        )

        await query.edit_message_text(t("order_confirmed", lang))
    else:
        await query.edit_message_text(t("order_cancelled", lang))

    return ConversationHandler.END


# ---------------------------------------------------------------------------
# /cancel handler
# ---------------------------------------------------------------------------

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle /cancel command — end the conversation."""
    lang = get_lang(context)
    await update.message.reply_text(t("cancel_command", lang))
    return ConversationHandler.END


# ---------------------------------------------------------------------------
# main() — wire up the Application and start polling
# ---------------------------------------------------------------------------

def main() -> None:
    """Build the Application, register handlers, and start polling."""
    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .build()
    )

    # Language selection conversation (/start → language choice)
    lang_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            LANG: [CallbackQueryHandler(choose_language, pattern="^lang_")],
        },
        fallbacks=[],
    )

    # Order conversation (/order → full flow)
    order_handler = ConversationHandler(
        entry_points=[CommandHandler("order", order)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            PICKUP_LOCATION: [
                MessageHandler(filters.LOCATION | (filters.TEXT & ~filters.COMMAND), get_pickup)
            ],
            DELIVERY_LOCATION: [
                MessageHandler(filters.LOCATION | (filters.TEXT & ~filters.COMMAND), get_delivery)
            ],
            PACKAGE_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_package)],
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)],
            CONFIRM: [CallbackQueryHandler(confirm_order)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    application.add_handler(lang_handler)
    application.add_handler(order_handler)

    logger.info("Bot is starting — polling for updates...")
    application.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
