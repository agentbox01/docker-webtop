FROM ghcr.io/linuxserver/baseimage-selkies:ubunturesolute

# set version label
ARG BUILD_DATE
ARG VERSION
LABEL build_version="Linuxserver.io version:- ${VERSION} Build-date:- ${BUILD_DATE}"
LABEL maintainer="thelamer"

# title
ENV TITLE="Ubuntu XFCE" \
    LANG=zh_CN.UTF-8 \
    LANGUAGE=zh_CN:zh \
    LC_ALL=zh_CN.UTF-8

RUN \
  echo "**** add icon ****" && \
  curl -o \
    /usr/share/selkies/www/icon.png \
    https://raw.githubusercontent.com/linuxserver/docker-templates/master/linuxserver.io/img/webtop-logo.png && \
  echo "**** install packages ****" && \
  curl -o \
    /tmp/google-chrome.deb -L \
    https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb && \
  apt-get update && \
  DEBIAN_FRONTEND=noninteractive \
  apt-get install --no-install-recommends -y \
    /tmp/google-chrome.deb \
    7zip \
    atril \
    gvfs \
    labwc \
    language-pack-zh-hans \
    mousepad \
    pavucontrol \
    ristretto \
    thunar-archive-plugin \
    tumbler \
    unzip \
    xarchiver \
    xdg-user-dirs \
    xfce4 \
    xfce4-notifyd \
    xfce4-screenshooter \
    xfce4-taskmanager \
    xfce4-terminal \
    xubuntu-default-settings \
    xubuntu-icon-theme \
    xwayland \
    zip && \
  echo "**** xfce tweaks ****" && \
  sed -i \
    's#^Exec=.*#Exec=/usr/local/bin/wrapped-chrome %U#g' \
    /usr/share/applications/google-chrome.desktop && \
  mv \
    /usr/bin/exo-open \
    /usr/bin/exo-open-real && \
  mv \
    /usr/bin/thunar \
    /usr/bin/thunar-real && \
  rm -f \
    /etc/xdg/autostart/xscreensaver.desktop \
    /usr/share/dbus-1/services/org.knopwob.dunst.service && \
  echo "**** cleanup ****" && \
  apt-get autoclean && \
  rm -rf \
    /config/.cache \
    /config/.launchpadlib \
    /var/lib/apt/lists/* \
    /var/tmp/* \
    /tmp/*

# add local files
COPY /root /

# ports and volumes
EXPOSE 3000
# VOLUME /config
