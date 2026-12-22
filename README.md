# J.A.R.V.I.S. pour Termux (Xiaomi Redmi Note 7)

Assistant vocal et interface HUD légère conçue pour **Termux + Termux:API** (installés depuis **F-Droid**), avec **zéro dépendance Python externe** (`pip install` inutile — idéal pour le Snapdragon 660 / Android 9–10).

## Contenu du projet

- `jarvis.py` — Lancement en mode texte, vocal (`--voice`), commande unique (`--cmd`), diagnostic (`--check`) ou interface web HUD (`--server`)
- `actions.py` — Contrôle matériel via `termux-api` (voix TTS, micro, lampe torche, batterie, volume, luminosité, Wi-Fi, presse-papiers, notifications, météo gratuite `wttr.in`)
- `commands.py` — Commandes locales instantanées en français + minuteurs en arrière-plan
- `brain.py` — Cerveau IA multi-fournisseurs en HTTP pur (`gemini`, `groq`, `openai`, `ollama`, ou `none` hors-ligne)
- `config.py` — Lecture de `.env` sans dépendance externe
- `web/index.html` — HUD mobile futuriste (100 % hors-ligne, adapté à l'écran du Redmi Note 7)
- `setup.sh` — Installation rapide Termux + création des raccourcis `Termux:Widget`

## 1. Installation dans Termux

Ouvre Termux sur ton Redmi Note 7 et lance :

```bash
pkg update -y && pkg upgrade -y
pkg install -y python termux-api jq curl
```

Une fois le dossier `jarvis-termux` copié sur le téléphone (ex. dans `~/jarvis-termux`), lance :

```bash
cd ~/jarvis-termux
chmod +x setup.sh jarvis.py
./setup.sh
```

> **Important :** Installe toujours **Termux** et **Termux:API** depuis **la même source (F-Droid)**, jamais en mélangeant Play Store et F-Droid.

## 2. Réglages indispensables sur Xiaomi Redmi Note 7 (MIUI)

1. **Batterie** : `Paramètres > Applications > Gérer les applications > Termux` (et fais pareil pour **Termux:API**) :
   - *Économiseur de batterie* → **Aucune restriction**
   - *Démarrage automatique* → **Activé**
   - *Autres autorisations* → autorise l'affichage en arrière-plan / pop-up si proposé.
2. **Autorisations** : dans **Termux:API**, autorise **Microphone** (et Localisation pour le nom du réseau Wi-Fi sous Android 9/10).
3. **Voix française** : `Paramètres > Paramètres supplémentaires > Langue et saisie > Sortie de synthèse vocale` → sélectionne **Moteur vocal Google** et télécharge la voix **Français (France)**.

## 3. Modes d'utilisation

```bash
python jarvis.py                  # Mode texte interactif + réponse vocale
python jarvis.py --voice          # Mode vocal (Entrée pour déclencher le micro)
python jarvis.py --server         # Interface web HUD sur http://127.0.0.1:8080
python jarvis.py --cmd "batterie" # Exécute une commande directe et quitte
python jarvis.py --check          # Diagnostic complet Termux:API & IA
python jarvis.py --no-tts         # Désactive la synthèse vocale
```

## 4. Activer l'IA conversationnelle (optionnel)

Par défaut (`AI_PROVIDER=none`), toutes les commandes locales fonctionnent hors-ligne (heure, date, batterie, lampe torche, volume, luminosité, Wi-Fi, météo, minuteurs, recherche Google).

Pour activer une vraie conversation type JARVIS, édite `.env` :

### Option A — Gemini (recommandé, gratuit pour démarrer)
```ini
AI_PROVIDER=gemini
AI_API_KEY=ta_cle_google_ai_studio
AI_MODEL=gemini-2.5-flash
```

### Option B — Groq (ultra rapide)
```ini
AI_PROVIDER=groq
AI_API_KEY=ta_cle_groq
AI_MODEL=llama-3.3-70b-versatile
```

### Option C — Ollama (100 % local sur un PC du réseau Wi-Fi)
```ini
AI_PROVIDER=ollama
OLLAMA_URL=http://192.168.1.25:11434
AI_MODEL=llama3.2:3b
```

## 5. Raccourci sur l'écran d'accueil

Installe **Termux:Widget** depuis F-Droid : `setup.sh` crée automatiquement `~/.shortcuts/JARVIS` et `~/.shortcuts/JARVIS_HUD` pour lancer l'assistant en un tap depuis l'écran d'accueil de ton Redmi Note 7.
