"""Cerveau IA multi-fournisseurs 100 % stdlib (zéro pip install requis sur Termux)."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from commands import execute_action_directive
from config import Config

_ACTION_RE = re.compile(r"\[\[ACTION:([^\]]+)\]\]")


def _system_prompt(cfg: Config) -> str:
    return (
        f"Tu es {cfg.assistant_name}, un assistant personnel inspiré de J.A.R.V.I.S., "
        f"exécuté sur le téléphone Android Xiaomi Redmi Note 7 de {cfg.user_name}.\n"
        "Règles :\n"
        "- Réponds toujours en français, de manière concise, calme, élégante et naturelle à l'oral.\n"
        "- Évite le Markdown lourd (pas de titres #, pas de tableaux, pas d'emojis superflus).\n"
        "- En général, limite tes réponses à 1 à 3 phrases claires, sauf si l'utilisateur demande des détails.\n"
        f"- Appelle l'utilisateur « {cfg.user_name} » occasionnellement, sans excès.\n"
        "- Si la demande nécessite une action matérielle sur le téléphone, tu peux inclure UNE balise exacte "
        "en fin de réponse :\n"
        "  [[ACTION:torch_on]], [[ACTION:torch_off]], [[ACTION:battery]], [[ACTION:wifi]], "
        "[[ACTION:time]], [[ACTION:date]], [[ACTION:weather|Ville]], [[ACTION:volume|0-100]], "
        "[[ACTION:brightness|5-100]], [[ACTION:open_url|https://...]], "
        "[[ACTION:timer|secondes|libellé]]."
    )


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float = 25.0) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class JarvisBrain:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.history: list[dict[str, str]] = []

    def is_configured(self) -> bool:
        if self.cfg.ai_provider == "ollama":
            return True
        return self.cfg.ai_provider in {"gemini", "groq", "openai"} and bool(self.cfg.api_key)

    def reset_history(self) -> None:
        self.history.clear()

    def ask(self, user_text: str) -> str:
        """Interroge le modèle configuré et exécute une éventuelle directive d'action."""
        if not self.is_configured():
            return (
                "Mode hors-ligne actif. Je gère l'heure, la batterie, la lampe torche, "
                "le volume, la luminosité, le Wi-Fi, la météo et les minuteurs. "
                "Tape « aide » pour la liste, ou configure AI_PROVIDER dans .env pour activer l'IA."
            )

        self.history.append({"role": "user", "content": user_text})
        max_msgs = self.cfg.history_limit * 2
        if len(self.history) > max_msgs:
            self.history = self.history[-max_msgs:]

        try:
            if self.cfg.ai_provider == "gemini":
                reply = self._ask_gemini()
            elif self.cfg.ai_provider == "groq":
                reply = self._ask_openai_compat("https://api.groq.com/openai/v1/chat/completions")
            elif self.cfg.ai_provider == "openai":
                reply = self._ask_openai_compat("https://api.openai.com/v1/chat/completions")
            elif self.cfg.ai_provider == "ollama":
                reply = self._ask_ollama()
            else:
                reply = "Fournisseur IA non reconnu."
        except urllib.error.HTTPError as exc:
            self.history.pop()
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="ignore")[:180]
            except Exception:
                pass
            return f"Erreur API ({exc.code}). Vérifie ta clé ou le modèle configuré. {detail}".strip()
        except urllib.error.URLError:
            self.history.pop()
            return "Impossible de joindre le serveur IA. Vérifie la connexion réseau."
        except Exception as exc:
            self.history.pop()
            return f"Erreur inattendue du module IA : {exc}"

        reply = self._apply_actions(reply)
        self.history.append({"role": "assistant", "content": reply})
        return reply

    def _apply_actions(self, text: str) -> str:
        results: list[str] = []
        for directive in _ACTION_RE.findall(text):
            outcome = execute_action_directive(directive, self.cfg)
            if outcome:
                results.append(outcome)
        cleaned = _ACTION_RE.sub("", text).strip()
        if results:
            joined = " ".join(results)
            return f"{cleaned} {joined}".strip() if cleaned else joined
        return cleaned or "C'est fait."

    def _ask_gemini(self) -> str:
        contents = []
        for msg in self.history:
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.cfg.model}:generateContent?key={self.cfg.api_key}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": _system_prompt(self.cfg)}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.6, "maxOutputTokens": 400},
        }
        data = _post_json(url, payload, headers={})
        candidates = data.get("candidates") or []
        if not candidates:
            return "Je n'ai pas reçu de réponse exploitable."
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()

    def _ask_openai_compat(self, url: str) -> str:
        messages = [{"role": "system", "content": _system_prompt(self.cfg)}, *self.history]
        payload = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": 0.6,
            "max_tokens": 400,
        }
        headers = {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "User-Agent": "JARVIS-Termux/1.0",
        }
        data = _post_json(url, payload, headers=headers)
        choices = data.get("choices") or []
        if not choices:
            return "Je n'ai pas reçu de réponse exploitable."
        return str(choices[0].get("message", {}).get("content", "")).strip()

    def _ask_ollama(self) -> str:
        messages = [{"role": "system", "content": _system_prompt(self.cfg)}, *self.history]
        url = f"{self.cfg.ollama_url}/api/chat"
        payload = {
            "model": self.cfg.model,
            "messages": messages,
            "stream": False,
        }
        data = _post_json(url, payload, headers={}, timeout=60.0)
        return str(data.get("message", {}).get("content", "")).strip()
