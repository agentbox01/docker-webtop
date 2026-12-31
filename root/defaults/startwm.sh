#!/bin/bash

# the desktop owns its cursor and Qt theme, not the base defaults
unset XCURSOR_THEME QT_QPA_PLATFORMTHEME

# Default settings. Initialize the user's XFCE configuration once.
if [ ! -d "${HOME}"/.config/xfce4/xfconf/xfce-perchannel-xml ]; then
  mkdir -p \
    "${HOME}"/.config/xfce4/panel \
    "${HOME}"/.config/xfce4/xfconf/xfce-perchannel-xml
  cp /defaults/xfce/*.xml \
    "${HOME}"/.config/xfce4/xfconf/xfce-perchannel-xml/
  cp -a /defaults/xfce/panel/. "${HOME}"/.config/xfce4/panel/
fi

# Start DE
exec dbus-launch --exit-with-session /usr/bin/xfce4-session > /dev/null 2>&1
