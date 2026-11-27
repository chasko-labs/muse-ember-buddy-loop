#!/bin/bash
# hold the host between tracks (host_train.sh then schedules a 2 h backstop, not a 5 min stop)
mkdir -p /opt/buddy && touch /opt/buddy/keep_up && ls -la /opt/buddy/keep_up
