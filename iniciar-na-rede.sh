#!/bin/sh
# Called asynchronously by dhcpcd when wlan0 receives an IPv4 lease.
set -eu
dir=/userdata/popstatus-reconexao
logger -t popstatus-inicializacao "wlan0 com IPv4 (DHCP: $1)"
for service in S99popstatus S99popstatus-temporizador; do
    if output=$("$dir/$service" start 2>&1); then
        logger -t popstatus-inicializacao "$service: partida solicitada"
    else
        logger -t popstatus-inicializacao "$service: falha na partida: $output"
    fi
done
