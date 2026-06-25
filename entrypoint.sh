#!/bin/bash

# Clean up stale lock files from previous runs
rm -f /tmp/.X99-lock /tmp/.X11-unix/X99
rm -f /app/profile/SingletonLock /app/profile/SingletonSocket /app/profile/SingletonCookie

# Start Xvfb (virtual display, no access control)
Xvfb :99 -screen 0 1920x1080x24 -ac &
export DISPLAY=:99
sleep 2

# Start x11vnc (VNC server)
x11vnc -display :99 -forever -nopw -shared -bg

# Start noVNC via websockify
websockify --web /usr/share/novnc 6080 localhost:5900 &

echo ""
echo "============================================"
echo "  noVNC ready at: http://localhost:6080/vnc.html"
echo "============================================"
echo ""

# Run the agent
exec python -m mimo_agent "$@"
