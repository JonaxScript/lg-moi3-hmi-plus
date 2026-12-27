# Ubuntu 16.04 has the head unit's glibc 2.23.
FROM ubuntu:16.04
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends python python3 iproute2 attr >/dev/null && rm -rf /var/lib/apt/lists/*
RUN useradd -r -M sint_sec_carplay_display
