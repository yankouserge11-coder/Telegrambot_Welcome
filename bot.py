import logging
import os
import threading
import time
import urllib.error
import urllib.request

from pathlib import Path
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    ChatJoinRequestHandler,
    CommandHandler,
    ContextTypes,
)


# ---------------------------------------------------------
# Configuration des journaux affichés dans le terminal
# ---------------------------------------------------------

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# Chargement du token depuis le fichier .env
# ---------------------------------------------------------

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
RENDER_EXTERNAL_URL = os.getenv("RENDER_EXTERNAL_URL")
PORT = int(os.getenv("PORT", "10000"))

# Lien de la conversation privée (OnlyChat).
TELEGRAM_PRIVATE_LINK = "https://t.me/Valentinabennz"
WELCOME_IMAGE = Path(__file__).parent / "assets" / "welcome.jpg"


# ---------------------------------------------------------
# Commande /start
# ---------------------------------------------------------

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Répond lorsqu'un utilisateur démarre le bot."""

    user = update.effective_user

    if user is None or update.message is None:
        return

    first_name = user.first_name or "toi"

    message = (
        f"Coucou {first_name} 💕\n\n"
        "Bienvenue dans mon univers ✨\n\n"
        "Sur mon canal Telegram, je partage régulièrement des photos, "
        "des vidéos, des coulisses et différents moments de mon quotidien. 🌸\n\n"
        "Et si tu veux me parler, écris-moi en privé : "
        "touche le bouton juste en dessous 👇💖"
    )

    keyboard = [
        [
            InlineKeyboardButton(
                "💌 M'écrire en privé",
                url=TELEGRAM_PRIVATE_LINK,
            )
        ],
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        text=message,
        reply_markup=reply_markup,
    )


# ---------------------------------------------------------
# Nouvelle demande d'adhésion au canal
# ---------------------------------------------------------

async def welcome_new_member(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Accueille et accepte automatiquement une demande d'adhésion."""

    join_request = update.chat_join_request

    if join_request is None:
        return

    user = join_request.from_user
    first_name = user.first_name or "toi"

    welcome_message = (
        f"💕 Bienvenue dans mon petit univers, {first_name} ! 🌸\n\n"
        "Je suis vraiment heureuse de t'accueillir ici. Merci d'avoir rejoint mon canal Telegram. 🥰\n\n"
        "✨ Ici, tu découvriras chaque jour un aperçu de mon quotidien : selfies, photos inédites, petites vidéos, coulisses du bureau et bien d'autres surprises. 💖\n\n"
        "💌 Et si tu veux me parler, écris-moi en privé : touche le bouton juste en dessous 👇\n\n"
        "💖 Passe régulièrement sur le canal, de nouvelles publications arrivent très souvent… 😉✨"
    )

    keyboard = [
        [
            InlineKeyboardButton(
                "💌 M'écrire en privé",
                url=TELEGRAM_PRIVATE_LINK,
            )
        ],
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    # 1. Message de bienvenue en privé. Telegram ne permet de l'envoyer
    #    qu'AVANT d'accepter la demande (et dans les 5 minutes). S'il ne part
    #    pas (bot réveillé trop tard...), on accepte quand même le fan.
    try:
        if WELCOME_IMAGE.exists():
            with WELCOME_IMAGE.open("rb") as image_file:
                await context.bot.send_photo(
                    chat_id=join_request.user_chat_id,
                    photo=image_file,
                )
        else:
            logger.warning(
                "Image de bienvenue introuvable : %s",
                WELCOME_IMAGE,
            )

        await context.bot.send_message(
            chat_id=join_request.user_chat_id,
            text=welcome_message,
            reply_markup=reply_markup,
        )
    except TelegramError as error:
        logger.warning(
            "Message de bienvenue non envoyé à %s : %s",
            first_name,
            error,
        )

    # 2. Acceptation de la demande, TOUJOURS, même si le message n'est
    #    pas parti (avant, une erreur d'envoi bloquait l'entrée du fan).
    try:
        await context.bot.approve_chat_join_request(
            chat_id=join_request.chat.id,
            user_id=user.id,
        )
        logger.info(
            "Demande acceptée : %s, identifiant %s",
            first_name,
            user.id,
        )
    except TelegramError as error:
        logger.exception(
            "Impossible d'accepter la demande de %s : %s",
            first_name,
            error,
        )


# ---------------------------------------------------------
# Gestion générale des erreurs
# ---------------------------------------------------------

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    logger.exception(
        "Une erreur non gérée est survenue :",
        exc_info=context.error,
    )


# ---------------------------------------------------------
# Réveil automatique : Render endort le bot après 15 minutes
# sans visite. Le bot visite sa propre adresse toutes les
# 10 minutes pour ne jamais s'endormir.
# ---------------------------------------------------------

KEEP_AWAKE_INTERVAL = 600  # secondes (10 minutes)


def keep_awake(url: str) -> None:
    while True:
        time.sleep(KEEP_AWAKE_INTERVAL)
        try:
            urllib.request.urlopen(url, timeout=30)
            logger.info("Réveil automatique : OK")
        except urllib.error.HTTPError:
            # Réponse 405 attendue : le bot a répondu, il est éveillé.
            logger.info("Réveil automatique : OK")
        except Exception as exc:
            logger.warning("Réveil automatique : échec (%s)", exc)


# ---------------------------------------------------------
# Démarrage du bot
# ---------------------------------------------------------

def main() -> None:
    if not BOT_TOKEN:
        raise ValueError(
            "Le token est introuvable. Vérifie la variable BOT_TOKEN."
        )

    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        ChatJoinRequestHandler(welcome_new_member)
    )
    application.add_error_handler(error_handler)

    if RENDER_EXTERNAL_URL:
        webhook_url = f"{RENDER_EXTERNAL_URL}/telegram"

        print("✅ Démarrage du bot en mode webhook.")
        print(f"Webhook : {webhook_url}")

        threading.Thread(
            target=keep_awake, args=(webhook_url,), daemon=True
        ).start()

        application.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path="telegram",
            webhook_url=webhook_url,
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=False,
        )

    else:
        print("✅ Démarrage local en mode polling.")
        print("Appuie sur Ctrl + C pour arrêter le bot.")

        application.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=False,
        )


if __name__ == "__main__":
    main()
