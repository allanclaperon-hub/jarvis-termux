"""Parseur de commandes locales rapides (zéro latence, 100 % hors-ligne)."""

from __future__ import annotations

import re
import threading
import unicodedata
import urllib.parse
from dataclasses import dataclass
from typing import Callable

import actions
from config import Config


def normalize(text: str) -> str:
    """Minuscules + suppression des accents + espaces propres."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_accents).strip()


def strip_wake_word(text: str, wake_words: tuple[str, ...]) -> str:
    """Retire un éventuel mot de réveil en début de phrase."""
    raw = text.strip()
    norm = normalize(raw)
    for wake in wake_words:
        wn = normalize(wake)
        if norm.startswith(wn):
            remainder = raw[len(wake):].lstrip(" ,:;!?.-")
            return remainder if remainder else raw
    return raw


@dataclass
class CommandResult:
    handled: bool
    reply: str = ""
    should_exit: bool = False
    action_name: str = ""


_KNOWN_SITES = {
    "youtube": "https://m.youtube.com",
    "google": "https://www.google.fr",
    "maps": "https://maps.google.com",
    "carte": "https://maps.google.com",
    "wikipedia": "https://fr.wikipedia.org",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "meteo": "https://meteofrance.com",
}


def _schedule_timer(seconds: int, label: str, cfg: Config, on_done: Callable[[str], None] | None) -> str:
    seconds = max(1, min(seconds, 86400))
    if seconds >= 3600:
        h, rem = divmod(seconds, 3600)
        m = rem // 60
        human = f"{h} h {m:02d}" if m else f"{h} h"
    elif seconds >= 60:
        m, s = divmod(seconds, 60)
        human = f"{m} min {s} s" if s else f"{m} minute{'s' if m > 1 else ''}"
    else:
        human = f"{seconds} seconde{'s' if seconds > 1 else ''}"

    def _run_timer() -> None:
        msg = f"Minuteur terminé : {label}." if label else "Votre minuteur est terminé."
        actions.vibrate(450)
        actions.notify(cfg.assistant_name, msg, notif_id="jarvis-timer")
        actions.speak(msg, cfg)
        if on_done:
            on_done(msg)

    t = threading.Timer(seconds, _run_timer)
    t.daemon = True
    t.start()
    suffix = f" pour {label}" if label else ""
    return f"Minuteur lancé pour {human}{suffix}."


def _parse_timer(norm: str, cfg: Config, on_done: Callable[[str], None] | None) -> str | None:
    if not any(kw in norm for kw in ("minuteur", "timer", "chronometre", "rappelle-moi", "rappelle moi")):
        return None
    match = re.search(r"(\d+)\s*(seconde|secondes|sec|s|minute|minutes|min|m|heure|heures|h)\b", norm)
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2)
    if unit.startswith("h"):
        seconds = amount * 3600
    elif unit.startswith("m"):
        seconds = amount * 60
    else:
        seconds = amount

    label = ""
    after = norm[match.end():].strip()
    label_match = re.match(r"^(?:de|pour|a)\s+(.+)$", after)
    if label_match:
        label = label_match.group(1).strip()
    return _schedule_timer(seconds, label, cfg, on_done)


def help_text(cfg: Config) -> str:
    return (
        f"Commandes rapides de {cfg.assistant_name} :\n"
        "- Heure / Date : « quelle heure est-il ? », « quel jour sommes-nous ? »\n"
        "- Batterie : « batterie », « niveau de charge »\n"
        "- Lampe torche : « allume la lampe », « éteins la torche »\n"
        "- Volume : « volume à 60 % », « monte le son », « baisse le son », « coupe le son »\n"
        "- Luminosité : « luminosité à 40 % »\n"
        "- Wi-Fi : « état wifi »\n"
        "- Météo : « météo » ou « météo à Lyon »\n"
        "- Minuteur : « minuteur 5 minutes », « rappelle-moi dans 30 secondes de sortir le thé »\n"
        "- Web : « ouvre youtube », « recherche recette crêpes sur google »\n"
        "- Presse-papiers : « lis le presse-papiers »\n"
        "- Diagnostic : « diagnostic »\n"
        "- Quitter : « quitter » ou « au revoir »"
    )


def handle_local_command(
    text: str,
    cfg: Config,
    on_timer_done: Callable[[str], None] | None = None,
) -> CommandResult:
    """Tente de répondre localement. Retourne handled=False si l'IA doit prendre le relais."""
    cleaned = strip_wake_word(text, cfg.wake_words)
    norm = normalize(cleaned)

    if not norm:
        return CommandResult(True, f"Oui {cfg.user_name} ? Je vous écoute.", action_name="wake")

    # Sortie
    if norm in {"quit", "exit", "quitter", "stop", "fermer", "au revoir", "a plus", "merci au revoir"}:
        return CommandResult(
            True,
            f"À votre service, {cfg.user_name}. À bientôt.",
            should_exit=True,
            action_name="exit",
        )

    # Aide
    if norm in {"aide", "help", "commandes", "que sais tu faire", "que sais-tu faire"}:
        return CommandResult(True, help_text(cfg), action_name="help")

    # Salutations simples
    if norm in {"bonjour", "salut", "bonsoir", "coucou", "hello", "hey"}:
        return CommandResult(
            True,
            f"Bonjour {cfg.user_name}. Tous les systèmes sont opérationnels. Que puis-je faire ?",
            action_name="greet",
        )

    # Heure & Date
    if any(p in norm for p in ("quelle heure", "l'heure", "heure est il", "heure est-il")) or norm == "heure":
        return CommandResult(True, actions.current_time_fr(), action_name="time")
    if any(p in norm for p in ("quel jour", "quelle date", "la date")) or norm == "date":
        return CommandResult(True, actions.current_date_fr(), action_name="date")

    # Batterie
    if any(p in norm for p in ("batterie", "niveau de charge", "autonomie", "pourcentage")):
        return CommandResult(True, actions.battery_report(), action_name="battery")

    # Lampe torche
    has_torch = any(w in norm for w in ("lampe", "torche", "flash", "lumiere"))
    if has_torch:
        if any(w in norm for w in ("allume", "active", "ouvre", "on", "mets")):
            return CommandResult(True, actions.set_torch(True), action_name="torch_on")
        if any(w in norm for w in ("eteins", "eteint", "desactive", "coupe", "ferme", "off", "stop")):
            return CommandResult(True, actions.set_torch(False), action_name="torch_off")

    # Volume
    if "volume" in norm or "son" in norm:
        num_match = re.search(r"(\d{1,3})\s*%?", norm)
        stream = "music"
        if "alarme" in norm:
            stream = "alarm"
        elif "sonnerie" in norm:
            stream = "ring"
        elif "notification" in norm:
            stream = "notification"

        if num_match and any(w in norm for w in ("volume", "son", "a ", "mets", "regle")):
            return CommandResult(
                True,
                actions.set_volume(int(num_match.group(1)), stream),
                action_name="volume",
            )
        if any(w in norm for w in ("coupe", "muet", "silence", "zero")):
            return CommandResult(True, actions.set_volume(0, stream), action_name="volume")
        if any(w in norm for w in ("monte", "augmente", "plus fort", "hausse")):
            return CommandResult(True, actions.adjust_volume(15, stream), action_name="volume")
        if any(w in norm for w in ("baisse", "diminue", "moins fort", "reduis")):
            return CommandResult(True, actions.adjust_volume(-15, stream), action_name="volume")

    # Luminosité
    if "luminosite" in norm or "ecran" in norm and "%" in text:
        num_match = re.search(r"(\d{1,3})", norm)
        if num_match:
            return CommandResult(
                True,
                actions.set_brightness(int(num_match.group(1))),
                action_name="brightness",
            )
        if "max" in norm or "fond" in norm or "augmente" in norm:
            return CommandResult(True, actions.set_brightness(100), action_name="brightness")
        if "min" in norm or "baisse" in norm or "nuit" in norm:
            return CommandResult(True, actions.set_brightness(15), action_name="brightness")

    # Wi-Fi
    if "wifi" in norm or "wi-fi" in norm or "adresse ip" in norm or "reseau" in norm:
        return CommandResult(True, actions.wifi_report(), action_name="wifi")

    # Météo
    if "meteo" in norm or "quel temps" in norm:
        city = cfg.city
        m = re.search(r"(?:meteo|temps)(?:\s+(?:fait[- ]il|qu'il fait))?\s+(?:a|pour|sur|de)\s+([a-zA-Z\-\s']{2,40})", norm)
        if m:
            candidate = m.group(1).strip(" ?.!").title()
            if candidate.lower() not in {"demain", "aujourd'hui", "aujourdhui"}:
                city = candidate
        return CommandResult(True, actions.weather_report(city), action_name="weather")

    # Minuteur
    timer_reply = _parse_timer(norm, cfg, on_timer_done)
    if timer_reply:
        return CommandResult(True, timer_reply, action_name="timer")

    # Presse-papiers
    if "presse-papier" in norm or "presse papier" in norm or "copie" in norm:
        return CommandResult(True, actions.clipboard_get(), action_name="clipboard")

    # Recherche Google
    search_match = re.match(r"^(?:recherche|cherche|trouve)\s+(.+?)(?:\s+sur\s+google)?$", norm)
    if search_match and len(search_match.group(1)) > 1:
        query = search_match.group(1).strip()
        url = "https://www.google.fr/search?q=" + urllib.parse.quote(query)
        actions.open_url(url)
        return CommandResult(True, f"Je lance la recherche « {query} » sur Google.", action_name="search")

    # Ouvrir site connu
    open_match = re.match(r"^(?:ouvre|lance|va sur)\s+([a-z0-9.\-]+)", norm)
    if open_match:
        target = open_match.group(1)
        if target in _KNOWN_SITES:
            actions.open_url(_KNOWN_SITES[target])
            return CommandResult(True, f"J'ouvre {target}.", action_name="open_url")
        if "." in target:
            actions.open_url(target)
            return CommandResult(True, f"J'ouvre {target}.", action_name="open_url")

    # Diagnostic
    if norm in {"diagnostic", "statut", "status", "check", "test"}:
        diag = actions.system_diagnostics(cfg)
        ok_count = sum(1 for v in diag["commands"].values() if v)
        total = len(diag["commands"])
        api_state = "active" if diag["termux_api_responsive"] else "non joignable"
        ai_state = (
            f"{cfg.ai_provider} ({cfg.model})"
            if diag["ai_configured"]
            else "hors-ligne (aucune clé configurée)"
        )
        return CommandResult(
            True,
            f"Diagnostic : {ok_count}/{total} commandes Termux:API détectées, "
            f"pont Android {api_state}. IA : {ai_state}.",
            action_name="diagnostic",
        )

    return CommandResult(False)


def execute_action_directive(directive: str, cfg: Config) -> str | None:
    """Exécute une directive [[ACTION:nom|arg]] émise par le LLM."""
    parts = [p.strip() for p in directive.split("|")]
    if not parts:
        return None
    name = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else ""

    if name == "torch_on":
        return actions.set_torch(True)
    if name == "torch_off":
        return actions.set_torch(False)
    if name == "battery":
        return actions.battery_report()
    if name == "wifi":
        return actions.wifi_report()
    if name == "time":
        return actions.current_time_fr()
    if name == "date":
        return actions.current_date_fr()
    if name == "weather":
        return actions.weather_report(arg or cfg.city)
    if name == "volume" and arg.isdigit():
        return actions.set_volume(int(arg))
    if name == "brightness" and arg.isdigit():
        return actions.set_brightness(int(arg))
    if name == "open_url" and arg:
        return actions.open_url(arg)
    if name == "timer" and arg.isdigit():
        label = parts[2] if len(parts) > 2 else ""
        return _schedule_timer(int(arg), label, cfg, None)
    return None
