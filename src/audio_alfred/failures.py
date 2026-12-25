"""Fehlermeldungen von YouTube einordnen: Was ist los, und was hilft?"""

from __future__ import annotations

import re

# YouTube bremst uns aus: aufhören statt weiter anklopfen.
_BLOCKED = re.compile(r"not a bot|HTTP Error 429|too many requests|rate.?limited|try again later", re.IGNORECASE)
# Mit den Browser-Cookies könnte es klappen.
_NEEDS_LOGIN = re.compile(
    r"not a bot|confirm your age|age.restricted|sign in|log ?in|private video|members.only|join this channel",
    re.IGNORECASE,
)
# Dieses Video bekommen wir auch später nicht. Bewusst genaue Formulierungen: „Requested format
# is not available“ zum Beispiel bedeutet nur, dass yt-dlp veraltet ist.
_UNAVAILABLE = re.compile(
    r"video unavailable|video is (?:not|no longer) available|not made this video available"
    r"|video has been removed|removed by the|account .{0,60}terminated|private video|members.only"
    r"|join this channel|copyright",
    re.IGNORECASE,
)


def is_blocked(message: str) -> bool:
    return bool(_BLOCKED.search(message))


def needs_login(message: str) -> bool:
    return bool(_NEEDS_LOGIN.search(message))


def is_unavailable(message: str) -> bool:
    return bool(_UNAVAILABLE.search(message)) and not is_blocked(message)


def explain(message: str | None) -> str:
    """Der Grund in einem Satz für die Oberfläche."""
    if not message:
        return "Unbekannter Fehler."
    if is_unavailable(message):
        return "YouTube zeigt dieses Video nicht mehr. Es wurde entfernt oder ist in deinem Land gesperrt."
    if needs_login(message):
        return "YouTube zeigt dieses Video nur angemeldeten Nutzern."
    return message if message.endswith((".", "!", "?")) else f"{message}."
