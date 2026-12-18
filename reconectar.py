"""One bounded check of a BIQU PopStatus, intended to run on the U1."""

import argparse
import asyncio
import ipaddress
import json
import socket
import sys

from resolver import resolve
from tornado.httpclient import AsyncHTTPClient, HTTPClientError
from tornado.websocket import WebSocketError, websocket_connect


ACCESSORY_NAME = "PopStatus"
PRINTER_NAME = "lava"
PRINTER_PORT = 7125
CONNECTED = 3
CONNECTING = 2
LAN_RANGES = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def lan_ip(address):
    ip = ipaddress.IPv4Address(address)
    return any(ip in network for network in LAN_RANGES)


def route_address(accessory_ip):
    if not lan_ip(accessory_ip):
        raise ValueError("PopStatus fora da rede local")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((accessory_ip, 80))
        address = sock.getsockname()[0]
    if not lan_ip(address) or address == accessory_ip:
        raise ValueError("Endereço local da U1 indisponível")
    return address


async def read_state(connection, *, identify=False):
    while (message := await connection.read_message()) is not None:
        data = json.loads(message)
        if not isinstance(data, dict):
            continue
        printer = data.get("printer", {})
        if not isinstance(printer, dict) or "state" not in printer:
            continue
        if identify:
            station = data.get("sta", {})
            settings = data.get("settings", {})
            if not isinstance(station, dict) or not isinstance(settings, dict):
                continue
            if str(station.get("hostname", "")).casefold() != ACCESSORY_NAME.casefold():
                continue
            if "fw_version" not in settings or not isinstance(data.get("printer_effect"), dict):
                continue
        return printer
    raise ConnectionError("PopStatus encerrou a conexão")


async def reconcile(connection, printer_ip, apply):
    printer = await read_state(connection, identify=True)
    if printer.get("name") not in (None, "", PRINTER_NAME) or printer.get("port") not in (None, 0, PRINTER_PORT):
        raise ValueError("PopStatus contém um vínculo diferente do esperado")
    matches = printer.get("host") == printer_ip and printer.get("port") == PRINTER_PORT
    if matches and printer["state"] == CONNECTED:
        return False, "Vínculo atual confirmado"
    if matches and printer["state"] == CONNECTING:
        return False, "PopStatus já está tentando conectar"
    if not apply:
        return False, "Vínculo precisa ser atualizado"
    response = await AsyncHTTPClient().fetch(
        f"http://{printer_ip}:{PRINTER_PORT}/server/info", request_timeout=2
    )
    if not json.loads(response.body).get("result", {}).get("klippy_connected"):
        raise ConnectionError("Moonraker ainda não está pronto no IP local da U1")
    await connection.write_message(json.dumps({
        "printer": {"name": PRINTER_NAME, "host": printer_ip, "port": PRINTER_PORT}
    }))
    return True, f"{printer.get('host') or '(vazio)'} → {printer_ip}:{PRINTER_PORT}"


async def check(accessory_ip, apply):
    printer_ip = route_address(accessory_ip)
    async with asyncio.timeout(8):
        connection = await websocket_connect(
            f"ws://{accessory_ip}/ws", connect_timeout=3, max_message_size=32768
        )
        try:
            updated, result = await reconcile(connection, printer_ip, apply)
        finally:
            connection.close()
        if not updated:
            return result
        while True:
            await asyncio.sleep(1)
            connection = await websocket_connect(f"ws://{accessory_ip}/ws", connect_timeout=2)
            try:
                printer = await read_state(connection, identify=True)
                if (printer.get("host"), printer.get("port"), printer["state"]) == (
                    printer_ip, PRINTER_PORT, CONNECTED
                ):
                    return f"PopStatus confirmou a reconexão: {result}"
            finally:
                connection.close()



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accessory-ip", help="IPv4 do PopStatus, se o nome local não resolver")
    parser.add_argument("--apply", action="store_true", help="Permite atualizar o vínculo quando necessário")
    args = parser.parse_args()
    try:
        accessory_ip = args.accessory_ip or resolve()
        print(asyncio.run(check(accessory_ip, args.apply)))
    except TimeoutError:
        print("PopStatus não confirmou a conexão dentro do prazo", file=sys.stderr)
        return 1
    except (OSError, ValueError, HTTPClientError, WebSocketError) as exc:
        print(f"Checagem interrompida: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
