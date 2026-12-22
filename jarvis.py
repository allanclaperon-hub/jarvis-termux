#!/usr/bin/env python3
"""Point d'entrée J.A.R.V.I.S. pour Termux (Xiaomi Redmi Note 7)."""

from __future__ import annotations

import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import actions
from brain import JarvisBrain
from commands import handle_local_command
from config import Config, load_config

CYAN = "\033[96m"
DIM = "\033[90m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BOLD = "\033[1m"
RESET = "\033[0m"

WEB_INDEX = Path(__file__).resolve().parent / "web" / "index.html"


def print_banner(cfg: Config, brain: JarvisBrain) -> None:
    mode = f"{cfg.ai_provider} ({cfg.model})" if brain.is_configured() else "hors-ligne"
    tts = "ON" if (cfg.tts_enabled and actions.has_cmd("termux-tts-speak")) else "OFF"
    print(
        f"""{CYAN}{BOLD}
      ╭──────────────────────────────────╮
      │       J . A . R . V . I . S      │
      │      Termux Edition · Note 7     │
      ╰──────────────────────────────────╯{RESET}
{DIM}  IA : {mode}  |  Voix : {tts}  |  Ville : {cfg.city}{RESET}
"""
    )


def process_input(
    text: str,
    cfg: Config,
    brain: JarvisBrain,
    on_timer_done=None,
) -> tuple[str, bool, str]:
    """Traite une entrée utilisateur. Retourne (réponse, quitter, source)."""
    res = handle_local_command(text, cfg, on_timer_done=on_timer_done)
    if res.handled:
        return res.reply, res.should_exit, "local"
    reply = brain.ask(text)
    return reply, False, "ai"


def print_jarvis(cfg: Config, text: str) -> None:
    print(f"{CYAN}{BOLD}{cfg.assistant_name} >{RESET} {text}")


def run_check(cfg: Config) -> int:
    diag = actions.system_diagnostics(cfg)
    print(f"{CYAN}{BOLD}=== Diagnostic {cfg.assistant_name} ==={RESET}")
    for name, present in diag["commands"].items():
        badge = f"{GREEN}OK{RESET}" if present else f"{RED}MANQUANT{RESET}"
        print(f"  {name:<28} {badge}")
    print()
    api_badge = (
        f"{GREEN}OPÉRATIONNEL{RESET}"
        if diag["termux_api_responsive"]
        else f"{YELLOW}NON JOIGNABLE (installe l'app Termux:API depuis F-Droid){RESET}"
    )
    print(f"  Pont Termux:API Android     : {api_badge}")
    if diag["battery"]:
        print(f"  Batterie                    : {diag['battery'].get('percentage', '?')} %")
    ai_badge = (
        f"{GREEN}{cfg.ai_provider} ({cfg.model}){RESET}"
        if diag["ai_configured"]
        else f"{YELLOW}Mode hors-ligne (commandes locales actives){RESET}"
    )
    print(f"  Cerveau IA                  : {ai_badge}")
    return 0


def run_text_loop(cfg: Config, brain: JarvisBrain) -> int:
    print_banner(cfg, brain)
    greeting = f"Systèmes prêts, {cfg.user_name}. Tape « aide » ou parle librement."
    print_jarvis(cfg, greeting)
    actions.speak(greeting, cfg)

    def on_timer_done(msg: str) -> None:
        print(f"\n{YELLOW}{BOLD}⏰ {cfg.assistant_name} >{RESET} {msg}")

    try:
        while True:
            try:
                user_text = input(f"\n{GREEN}{BOLD}Vous >{RESET} ").strip()
            except EOFError:
                break
            if not user_text:
                continue
            if user_text.lower() == "/reset":
                brain.reset_history()
                print_jarvis(cfg, "Mémoire de conversation effacée.")
                continue
            reply, should_exit, _ = process_input(user_text, cfg, brain, on_timer_done)
            print_jarvis(cfg, reply)
            actions.speak(reply, cfg)
            if should_exit:
                break
    except KeyboardInterrupt:
        print(f"\n{DIM}Arrêt de {cfg.assistant_name}.{RESET}")
    return 0


def run_voice_loop(cfg: Config, brain: JarvisBrain) -> int:
    print_banner(cfg, brain)
    if not actions.has_cmd("termux-speech-to-text"):
        print(f"{RED}termux-speech-to-text est absent. Installe : pkg install termux-api{RESET}")
        return 1

    actions.set_wake_lock(True)
    greeting = f"Écoute vocale activée, {cfg.user_name}."
    print_jarvis(cfg, greeting)
    actions.speak(greeting, cfg, blocking=True)

    try:
        while True:
            print(f"\n{DIM}Appuie sur Entrée pour parler (ou 'q' pour quitter)...{RESET}")
            try:
                trigger = input(f"{GREEN}[Micro]{RESET} ").strip().lower()
            except EOFError:
                break
            if trigger in {"q", "quit", "exit"}:
                break

            actions.vibrate(50)
            print(f"{CYAN}Écoute en cours...{RESET}")
            ok, heard = actions.listen()
            if not ok:
                print(f"{YELLOW}Micro : {heard}{RESET}")
                continue
            if not heard:
                print(f"{DIM}Rien entendu.{RESET}")
                continue

            print(f"{GREEN}{BOLD}Vous >{RESET} {heard}")
            reply, should_exit, _ = process_input(heard, cfg, brain)
            print_jarvis(cfg, reply)
            actions.speak(reply, cfg, blocking=should_exit)
            if should_exit:
                break
    except KeyboardInterrupt:
        print(f"\n{DIM}Mode vocal arrêté.{RESET}")
    finally:
        actions.set_wake_lock(False)
    return 0


def run_server(cfg: Config, brain: JarvisBrain) -> int:
    if not WEB_INDEX.exists():
        print(f"{RED}Interface web introuvable : {WEB_INDEX}{RESET}")
        return 1

    lock = threading.Lock()
    html_bytes = WEB_INDEX.read_bytes()

    class JarvisHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0 or length > 65536:
                return {}
            body = self.rfile.read(length)
            try:
                parsed = json.loads(body.decode("utf-8"))
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}

        def do_GET(self) -> None:
            if self.path in {"/", "/index.html"}:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html_bytes)
                return

            if self.path == "/api/status":
                diag = actions.system_diagnostics(cfg)
                self._send_json(
                    200,
                    {
                        "assistant_name": cfg.assistant_name,
                        "user_name": cfg.user_name,
                        "city": cfg.city,
                        "tts_enabled": cfg.tts_enabled,
                        "ai_provider": cfg.ai_provider,
                        "ai_configured": diag["ai_configured"],
                        "model": cfg.model,
                        "termux_api_responsive": diag["termux_api_responsive"],
                        "battery": diag["battery"],
                        "wifi": diag["wifi"],
                        "has_mic": diag["commands"].get("termux-speech-to-text", False),
                        "has_tts": diag["commands"].get("termux-tts-speak", False),
                    },
                )
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if self.path == "/api/ask":
                body = self._read_json()
                text = str(body.get("text", "")).strip()
                do_speak = bool(body.get("speak", True))
                if not text:
                    self._send_json(400, {"error": "Texte vide."})
                    return
                with lock:
                    reply, should_exit, source = process_input(text, cfg, brain)
                if do_speak:
                    actions.speak(reply, cfg)
                self._send_json(
                    200,
                    {"reply": reply, "source": source, "should_exit": should_exit},
                )
                return

            if self.path == "/api/listen":
                ok, heard = actions.listen()
                self._send_json(200, {"ok": ok, "text": heard if ok else "", "error": "" if ok else heard})
                return

            if self.path == "/api/action":
                body = self._read_json()
                name = str(body.get("name", "")).strip().lower()
                action_map = {
                    "torch_on": lambda: actions.set_torch(True),
                    "torch_off": lambda: actions.set_torch(False),
                    "battery": actions.battery_report,
                    "weather": lambda: actions.weather_report(cfg.city),
                    "time": actions.current_time_fr,
                    "wifi": actions.wifi_report,
                }
                fn = action_map.get(name)
                if not fn:
                    self._send_json(400, {"error": "Action inconnue."})
                    return
                reply = fn()
                if body.get("speak", True):
                    actions.speak(reply, cfg)
                self._send_json(200, {"reply": reply, "action": name})
                return

            if self.path == "/api/reset":
                with lock:
                    brain.reset_history()
                self._send_json(200, {"ok": True})
                return

            self._send_json(404, {"error": "Not found"})

    url = f"http://{cfg.server_host}:{cfg.server_port}"
    print_banner(cfg, brain)
    print(f"{GREEN}HUD web actif sur : {BOLD}{url}{RESET}")
    print(f"{DIM}Ouvre cette adresse dans Chrome sur ton Redmi Note 7 (Ctrl+C pour arrêter).{RESET}\n")

    if actions.has_cmd("termux-open-url") and cfg.server_host in {"127.0.0.1", "localhost"}:
        actions.open_url(url)

    server = ThreadingHTTPServer((cfg.server_host, cfg.server_port), JarvisHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\n{DIM}Serveur HUD arrêté.{RESET}")
    finally:
        server.server_close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="J.A.R.V.I.S. pour Termux (Redmi Note 7)")
    parser.add_argument("--voice", action="store_true", help="Mode vocal avec termux-speech-to-text")
    parser.add_argument("--server", action="store_true", help="Lance l'interface web HUD locale")
    parser.add_argument("--check", action="store_true", help="Diagnostique Termux:API et la config IA")
    parser.add_argument("--cmd", type=str, help="Exécute une seule commande et quitte")
    parser.add_argument("--no-tts", action="store_true", help="Désactive la voix pour cette session")
    args = parser.parse_args()

    cfg = load_config()
    if args.no_tts:
        cfg.tts_enabled = False
    brain = JarvisBrain(cfg)

    if args.check:
        return run_check(cfg)
    if args.cmd:
        reply, _, _ = process_input(args.cmd, cfg, brain)
        print(reply)
        actions.speak(reply, cfg, blocking=True)
        return 0
    if args.server:
        return run_server(cfg, brain)
    if args.voice:
        return run_voice_loop(cfg, brain)
    return run_text_loop(cfg, brain)


if __name__ == "__main__":
    sys.exit(main())
