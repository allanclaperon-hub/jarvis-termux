#!/data/data/com.termux/files/usr/bin/bash
# Script d'installation J.A.R.V.I.S. pour Termux (Xiaomi Redmi Note 7)
set -e

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RESET='\033[0m'

echo -e "${CYAN}=== Installation de J.A.R.V.I.S. (Termux) ===${RESET}"

if command -v pkg >/dev/null 2>&1; then
    echo -e "${CYAN}[1/4] Mise à jour et installation des paquets...${RESET}"
    pkg update -y && pkg upgrade -y
    pkg install -y python termux-api jq curl
else
    echo -e "${YELLOW}Environnement non-Termux détecté : paquets Termux ignorés.${RESET}"
fi

echo -e "${CYAN}[2/4] Création de la configuration .env...${RESET}"
if [ ! -f .env ]; then
    cp .env.example .env
    echo -e "${GREEN}Fichier .env créé.${RESET}"
    echo "Choisis ton mode IA :"
    echo "  1) Hors-ligne / commandes locales uniquement (défaut)"
    echo "  2) Gemini (Google AI Studio - clé gratuite)"
    echo "  3) Groq (Llama ultra rapide - clé gratuite)"
    echo "  4) OpenAI"
    echo "  5) Ollama (serveur local sur le Wi-Fi)"
    read -r -p "Choix [1-5] : " choice

    provider="none"
    api_key=""
    ollama_url="http://192.168.1.100:11434"
    case "$choice" in
        2)
            provider="gemini"
            read -r -p "Colle ta clé API Gemini : " api_key
            ;;
        3)
            provider="groq"
            read -r -p "Colle ta clé API Groq : " api_key
            ;;
        4)
            provider="openai"
            read -r -p "Colle ta clé API OpenAI : " api_key
            ;;
        5)
            provider="ollama"
            read -r -p "URL Ollama (ex: http://192.168.1.25:11434) : " input_url
            [ -n "$input_url" ] && ollama_url="$input_url"
            ;;
    esac

    read -r -p "Ta ville pour la météo (défaut: Paris) : " city
    [ -z "$city" ] && city="Paris"
    read -r -p "Comment JARVIS doit-il t'appeler ? (défaut: Monsieur) : " user_name
    [ -z "$user_name" ] && user_name="Monsieur"

    sed -i "s|^AI_PROVIDER=.*|AI_PROVIDER=${provider}|" .env
    sed -i "s|^AI_API_KEY=.*|AI_API_KEY=${api_key}|" .env
    sed -i "s|^OLLAMA_URL=.*|OLLAMA_URL=${ollama_url}|" .env
    sed -i "s|^CITY=.*|CITY=${city}|" .env
    sed -i "s|^USER_NAME=.*|USER_NAME=${user_name}|" .env
else
    echo -e "${YELLOW}.env existe déjà, conservé tel quel.${RESET}"
fi

echo -e "${CYAN}[3/4] Création du raccourci de lancement...${RESET}"
mkdir -p ~/.shortcuts
cat > ~/.shortcuts/JARVIS << EOF
#!/data/data/com.termux/files/usr/bin/bash
cd "$(pwd)" && python jarvis.py --voice
EOF
chmod +x ~/.shortcuts/JARVIS

cat > ~/.shortcuts/JARVIS_HUD << EOF
#!/data/data/com.termux/files/usr/bin/bash
cd "$(pwd)" && python jarvis.py --server
EOF
chmod +x ~/.shortcuts/JARVIS_HUD

echo -e "${CYAN}[4/4] Vérification du système...${RESET}"
python3 jarvis.py --check || true

echo ""
echo -e "${GREEN}Installation terminée !${RESET}"
echo "Commandes disponibles :"
echo "  python jarvis.py           -> Mode texte + voix"
echo "  python jarvis.py --voice   -> Mode vocal continu"
echo "  python jarvis.py --server  -> Interface web HUD (http://127.0.0.1:8080)"
echo "  python jarvis.py --check   -> Diagnostic Termux:API"
echo ""
echo -e "${YELLOW}Rappel Xiaomi Redmi Note 7 (MIUI) :${RESET}"
echo "  1. Paramètres > Applications > Termux & Termux:API :"
echo "     - Économiseur de batterie : Aucune restriction"
echo "     - Démarrage automatique : Activé"
echo "     - Autorisations : Microphone (+ SMS/Appels si souhaité)"
echo "  2. Paramètres > Langue et saisie > Synthèse vocale : français (fr-FR)"
