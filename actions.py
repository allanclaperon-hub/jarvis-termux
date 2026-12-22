"""Pont vers les commandes Termux:API et utilitaires système du Redmi Note 7."""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from typing import Any

from config import Config

DAYS_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MONTHS_FR = (
    "",
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)

_STATUS_FR = {
    "CHARGING": "en charge",
    "DISCHARGING": "sur batterie",
    "FULL": "chargée à fond",
    "NOT_CHARGING": "branchée sans charger",
    "UNKNOWN": "état inconnu",
}

_PLUGGED_FR = {
    "UNPLUGGED": "débranché",
    "PLUGGED_AC": "secteur",
    "PLUGGED_USB": "USB",
    "PLUGGED_WIRELESS": "sans fil",
}


def has_cmd(name: str) -> bool:
    return shutil.which(name) is not None


def _run(cmd: list[str], timeout: float = 8.0) -> tuple[bool, str]:
    if not has_cmd(cmd[0]):
        return False, f"Commande introuvable : {cmd[0]}"
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout).strip()
            return False, err or f"Code erreur {res.returncode}"
        return True, res.stdout.strip()
    except subprocess.TimeoutExpired:
        return False, f"Délai dépassé ({cmd[0]}). Vérifie les autorisations Termux:API et la batterie MIUI."
    except OSError as exc:
        return False, str(exc)


def clean_for_tts(text: str) -> str:
    """Nettoie le Markdown et les emojis superflus pour une voix TTS naturelle."""
    cleaned = re.sub(r"```.*?```", " ", text, flags=re.S)
    cleaned = re.sub(r"\[\[ACTION:[^\]]+\]\]", "", cleaned)
    cleaned = re.sub(r"[*_`#>|~]", "", cleaned)
    cleaned = re.sub(r"https?://\S+", "un lien", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def speak(text: str, cfg: Config, blocking: bool = False) -> bool:
    """Lit un texte à haute voix via Android TTS (termux-tts-speak)."""
    if not cfg.tts_enabled or not has_cmd("termux-tts-speak"):
        return False
    spoken = clean_for_tts(text)
    if not spoken:
        return False
    cmd = [
        "termux-tts-speak",
        "-l",
        cfg.tts_lang,
        "-r",
        str(cfg.tts_rate),
        "-p",
        str(cfg.tts_pitch),
        "-s",
        cfg.tts_stream,
        spoken[:900],
    ]
    if blocking:
        ok, _ = _run(cmd, timeout=45.0)
        return ok
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True
    except OSError:
        return False


def listen(timeout: float = 25.0) -> tuple[bool, str]:
    """Écoute une phrase via la reconnaissance vocale Android (termux-speech-to-text)."""
    if not has_cmd("termux-speech-to-text"):
        return False, "termux-speech-to-text indisponible. Installe le paquet termux-api."
    ok, out = _run(["termux-speech-to-text"], timeout=timeout)
    if not ok:
        return False, out
    return True, out.strip()


def vibrate(duration_ms: int = 120) -> bool:
    ok, _ = _run(["termux-vibrate", "-d", str(max(20, min(duration_ms, 2000)))], timeout=4.0)
    return ok


def toast(message: str, short: bool = True) -> bool:
    cmd = ["termux-toast"]
    if short:
        cmd.append("-s")
    cmd.append(message[:200])
    ok, _ = _run(cmd, timeout=4.0)
    return ok


def notify(title: str, content: str, notif_id: str = "jarvis") -> bool:
    ok, _ = _run(
        [
            "termux-notification",
            "--id",
            notif_id,
            "--title",
            title,
            "--content",
            content,
            "--priority",
            "high",
        ],
        timeout=5.0,
    )
    return ok


def set_wake_lock(enabled: bool) -> bool:
    cmd = "termux-wake-lock" if enabled else "termux-wake-unlock"
    ok, _ = _run([cmd], timeout=4.0)
    return ok


def battery_raw() -> dict[str, Any] | None:
    ok, out = _run(["termux-battery-status"], timeout=6.0)
    if not ok or not out:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def battery_report() -> str:
    data = battery_raw()
    if not data:
        return "Je ne peux pas lire la batterie pour l'instant. Vérifie Termux:API."
    pct = data.get("percentage", "?")
    status = _STATUS_FR.get(str(data.get("status", "UNKNOWN")), "état inconnu")
    plugged = _PLUGGED_FR.get(str(data.get("plugged", "UNPLUGGED")), "")
    temp = data.get("temperature")
    parts = [f"La batterie est à {pct} %, {status}"]
    if plugged and plugged != "débranché":
        parts.append(f"({plugged})")
    sentence = " ".join(parts) + "."
    if isinstance(temp, (int, float)):
        sentence += f" Température : {temp:.1f} degrés."
    return sentence


def set_torch(state: bool) -> str:
    mode = "on" if state else "off"
    ok, err = _run(["termux-torch", mode], timeout=5.0)
    if not ok:
        return f"Impossible de piloter la lampe torche : {err}"
    vibrate(60)
    return "Lampe torche allumée." if state else "Lampe torche éteinte."


def get_volumes() -> list[dict[str, Any]] | None:
    ok, out = _run(["termux-volume"], timeout=5.0)
    if not ok or not out:
        return None
    try:
        data = json.loads(out)
        return data if isinstance(data, list) else None
    except json.JSONDecodeError:
        return None


def set_volume(percent: int, stream: str = "music") -> str:
    """Règle le volume (0 à 100 %) sur le flux Android demandé."""
    percent = max(0, min(100, int(percent)))
    stream_key = stream.lower()
    volumes = get_volumes()
    max_vol = 15
    if volumes:
        for entry in volumes:
            if str(entry.get("stream", "")).lower() == stream_key:
                try:
                    max_vol = int(entry.get("max_volume", 15))
                except (TypeError, ValueError):
                    max_vol = 15
                break
    target = round((percent / 100.0) * max_vol)
    ok, err = _run(["termux-volume", stream_key, str(target)], timeout=5.0)
    if not ok:
        return f"Impossible de régler le volume : {err}"
    label = {
        "music": "média",
        "ring": "sonnerie",
        "alarm": "alarme",
        "notification": "notification",
    }.get(stream_key, stream_key)
    return f"Volume {label} réglé à {percent} % ({target}/{max_vol})."


def adjust_volume(delta_percent: int, stream: str = "music") -> str:
    volumes = get_volumes()
    if not volumes:
        return "Impossible de lire le volume actuel via Termux:API."
    stream_key = stream.lower()
    for entry in volumes:
        if str(entry.get("stream", "")).lower() == stream_key:
            cur = int(entry.get("volume", 0))
            max_vol = max(1, int(entry.get("max_volume", 15)))
            cur_pct = round((cur / max_vol) * 100)
            return set_volume(cur_pct + delta_percent, stream_key)
    return set_volume(50 + delta_percent, stream_key)


def set_brightness(percent: int) -> str:
    percent = max(5, min(100, int(percent)))
    level = round((percent / 100.0) * 255)
    ok, err = _run(["termux-brightness", str(level)], timeout=5.0)
    if not ok:
        return f"Impossible de régler la luminosité : {err}"
    return f"Luminosité réglée à {percent} %."


def wifi_raw() -> dict[str, Any] | None:
    ok, out = _run(["termux-wifi-connectioninfo"], timeout=5.0)
    if not ok or not out:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def wifi_report() -> str:
    data = wifi_raw()
    if not data:
        return "Informations Wi-Fi indisponibles. Vérifie Termux:API."
    ssid = data.get("ssid", "")
    ip = data.get("ip", "")
    rssi = data.get("rssi")
    supplicant = str(data.get("supplicant_state", "")).upper()
    if supplicant != "COMPLETED" and not ip:
        return "Le téléphone n'est pas connecté à un réseau Wi-Fi."
    ssid_label = ssid if ssid and ssid != "<unknown ssid>" else "réseau connecté"
    parts = [f"Wi-Fi : {ssid_label}"]
    if ip:
        parts.append(f"adresse IP {ip}")
    if isinstance(rssi, (int, float)):
        parts.append(f"signal {rssi} dBm")
    return ", ".join(parts) + "."


def clipboard_get() -> str:
    ok, out = _run(["termux-clipboard-get"], timeout=5.0)
    if not ok:
        return f"Presse-papiers indisponible : {out}"
    if not out:
        return "Le presse-papiers est vide."
    preview = out[:400] + ("..." if len(out) > 400 else "")
    return f"Contenu du presse-papiers : {preview}"


def clipboard_set(text: str) -> bool:
    if not has_cmd("termux-clipboard-set"):
        return False
    try:
        res = subprocess.run(
            ["termux-clipboard-set"],
            input=text,
            text=True,
            timeout=5.0,
            check=False,
        )
        return res.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def open_url(url: str) -> str:
    if not url.startswith(("http://", "https://", "geo:", "tel:", "mailto:")):
        url = "https://" + url
    ok, err = _run(["termux-open-url", url], timeout=5.0)
    if not ok:
        return f"Impossible d'ouvrir le lien : {err}"
    return "C'est ouvert."


def weather_report(city: str) -> str:
    """Récupère la météo en français via wttr.in (aucune clé API requise)."""
    encoded = urllib.parse.quote(city.strip() or "Paris")
    url = f"https://wttr.in/{encoded}?format=j1&lang=fr"
    req = urllib.request.Request(url, headers={"User-Agent": "JARVIS-Termux/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        current = data["current_condition"][0]
        temp = current.get("temp_C", "?")
        feels = current.get("FeelsLikeC", temp)
        humidity = current.get("humidity", "?")
        wind = current.get("windspeedKmph", "?")
        desc_fr = current.get("lang_fr")
        if desc_fr and isinstance(desc_fr, list):
            desc = desc_fr[0].get("value", "")
        else:
            desc_en = current.get("weatherDesc", [{}])
            desc = desc_en[0].get("value", "") if desc_en else ""
        return (
            f"À {city}, il fait {temp} degrés (ressenti {feels}), "
            f"{desc.lower().strip()}. Humidité {humidity} %, vent {wind} km/h."
        )
    except Exception:
        return f"Impossible de récupérer la météo pour {city} (vérifie la connexion Internet)."


def current_time_fr() -> str:
    now = dt.datetime.now()
    return f"Il est {now.hour} heures {now.minute:02d}."


def current_date_fr() -> str:
    now = dt.datetime.now()
    day_name = DAYS_FR[now.weekday()]
    month_name = MONTHS_FR[now.month]
    return f"Nous sommes le {day_name} {now.day} {month_name} {now.year}."


def send_sms(number: str, message: str) -> str:
    clean_num = re.sub(r"[^\d+]", "", number)
    if not clean_num:
        return "Numéro de téléphone invalide."
    ok, err = _run(["termux-sms-send", "-n", clean_num, message], timeout=10.0)
    if not ok:
        return f"Échec de l'envoi du SMS : {err}"
    return f"SMS envoyé à {clean_num}."


def system_diagnostics(cfg: Config) -> dict[str, Any]:
    """Diagnostique l'environnement Termux / Termux:API."""
    checks = {
        "termux-tts-speak": has_cmd("termux-tts-speak"),
        "termux-speech-to-text": has_cmd("termux-speech-to-text"),
        "termux-battery-status": has_cmd("termux-battery-status"),
        "termux-torch": has_cmd("termux-torch"),
        "termux-volume": has_cmd("termux-volume"),
        "termux-brightness": has_cmd("termux-brightness"),
        "termux-wifi-connectioninfo": has_cmd("termux-wifi-connectioninfo"),
        "termux-notification": has_cmd("termux-notification"),
        "termux-open-url": has_cmd("termux-open-url"),
    }
    battery = battery_raw() if checks["termux-battery-status"] else None
    wifi = wifi_raw() if checks["termux-wifi-connectioninfo"] else None
    return {
        "commands": checks,
        "termux_api_responsive": battery is not None,
        "battery": battery,
        "wifi": wifi,
        "ai_provider": cfg.ai_provider,
        "ai_configured": (
            cfg.ai_provider == "ollama"
            or (cfg.ai_provider in {"gemini", "groq", "openai"} and bool(cfg.api_key))
        ),
        "model": cfg.model,
    }
