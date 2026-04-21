#!/bin/bash
# AmazingRS - Render.com startup script
# Run as start command: bash _render_start.sh
gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 120
