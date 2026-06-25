#!/bin/bash
set -e

# Start Xvfb (virtual display)
Xvfb :99 -screen 0 1920x1080x24 &
export DISPLAY=:99
sleep 1

# Start x11vnc (VNC server)
x11vnc -display :99 -forever -nopw -shared -bg

# Start noVNC (web-based VNC client)
/usr/share/novnc/utils/novnc_proxy --vnc localhost:5900 --listen 6080 &

echo ""
echo "============================================"
echo "  noVNC ready at: http://localhost:6080"
echo "============================================"
echo ""

# Run the agent
exec python -m mimo_agent "$@"
