#!/usr/bin/env bash
set -e

echo "=== Icerik Fabrikasi — Kurulum ==="

# 1. Python check
if ! command -v python3 &>/dev/null; then
    echo "HATA: Python 3 bulunamadi. Lutfen Python 3.12+ kurun."
    exit 1
fi
PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "[OK] Python $PY_VER"

# 2. Virtual environment
if [ ! -d ".venv" ]; then
    echo "Sanal ortam olusturuluyor..."
    python3 -m venv .venv
fi
source .venv/bin/activate
echo "[OK] Sanal ortam aktif"

# 3. Dependencies
echo "Bagimliliklar kuruluyor..."
pip install -q -r requirements.txt
echo "[OK] Bagimliliklar kuruldu"

# 4. Data directory
mkdir -p data
echo "[OK] data/ dizini hazir"

# 5. Database migration
python3 -c "import asyncio; from app.database import init_db; asyncio.run(init_db())"
echo "[OK] Veritabani tablolari olusturuldu"

# 6. Claude CLI check
if command -v claude &>/dev/null; then
    echo "[OK] Claude Code CLI kurulu"
else
    echo "[UYARI] Claude Code CLI bulunamadi — npm install -g @anthropic-ai/claude-code"
fi

# 7. Skills check
SKILLS_DIR="$HOME/.claude/skills"
for skill in blog geo seo last30days; do
    if [ -d "$SKILLS_DIR/$skill" ]; then
        echo "[OK] $skill skill kurulu"
    else
        echo "[UYARI] $skill skill eksik"
    fi
done

# 8. .env check
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "[OK] .env dosyasi olusturuldu (.env.example'dan)"
else
    echo "[OK] .env dosyasi mevcut"
fi

echo ""
echo "Kurulum tamamlandi! Baslatmak icin:"
echo "  source .venv/bin/activate"
echo "  python run.py"
