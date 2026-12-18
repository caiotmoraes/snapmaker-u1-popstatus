# PopStatus for Snapmaker U1

[Português (BR)](README.pt-BR.md)

**Two independent services for the BIQU PopStatus, running inside the Snapmaker U1:** one keeps the PopStatus connected to the printer even when the U1's IP address changes, and the other turns off the PopStatus LEDs 30 minutes after a print finishes.

The services run directly on the Snapmaker U1 (both **stock firmware v1.2.0+** with Root Access enabled and the [paxx12](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware) Extended Firmware). They do not modify Klipper, Moonraker, or the printer configuration.

You can install **both services together** or **just one of them**.

> Script file names, log messages, and error messages are in Portuguese (for example, `Vínculo atual confirmado` means "current link confirmed"). They are kept as they are on the printer.

## The two services

### Service 1 — Automatic reconnection (`S99popstatus`)

**Goal:** keep the BIQU PopStatus connected to the Snapmaker U1 even when the U1's IP address changes through DHCP.

The PopStatus stores the IP address of the printer it is linked to. If your router cannot reserve an IP address and the U1 gets a new one, or if the PopStatus link drops, the accessory loses its connection to the printer. This service discovers the U1's current IP address and sends the link back to the PopStatus on its own.

- **Files:** `S99popstatus`, `monitorar.sh`, `checar.sh`, `reconectar.py`, `resolver.py`.
- **How it works:**
  - Every **60 s** (or **180 s** if the last check failed, for example because the PopStatus is off), `monitorar.sh` runs `checar.sh --apply`.
  - `resolver.py` sends an mDNS query for `PopStatus.local` (multicast `224.0.0.251:5353`) and uses the IP address of whoever answers.
  - `reconectar.py` opens the WebSocket `ws://<popstatus-ip>/ws`, confirms that the device really is a PopStatus, and reads the printer link (`host`, `port`, `state`).
  - It finds the U1's local IP address from the network route to the PopStatus and only accepts local network addresses (`10/8`, `172.16/12`, `192.168/16`).
  - If the link already points to the current IP and is connected, or if the PopStatus is already trying to connect, nothing is changed.
  - If the link needs fixing, it first checks that the U1's Moonraker is ready (`/server/info`) and then sends `{"printer": {"name": "lava", "host": "<U1 IP>", "port": 7125}}`. It then waits for the PopStatus to confirm the connection.
  - As a safety measure, it **does not overwrite** a link to a different printer (a name other than `lava` or a port other than `7125`).
  - Each check runs with CPU, memory, and time limits (`nice`, `ulimit`, a 12 s `timeout`) so it does not load the printer.
  - State changes are written to the system log with the tag `popstatus-reconexao`.

### Service 2 — LED timer (`S99popstatus-temporizador`)

**Goal:** keep the PopStatus LEDs on while printing and turn them off automatically **30 minutes after** a print completes.

- **Files:** `S99popstatus-temporizador`, `temporizador.py`, `resolver.py`, `reconectar.py`.
- `temporizador.py` imports the mDNS lookup of the PopStatus from `resolver.py` and, from `reconectar.py`, **only the `route_address` function**, which it uses to confirm that the PopStatus is on a local network route. It does not change the printer link.
- **How it works:**
  - It queries the local Moonraker (`http://127.0.0.1:7125`) every **10 s** (`print_stats`, `webhooks`, and the latest job in the history).
  - It **turns the LEDs on** when the state is `printing`, `paused`, or `error`.
  - It **turns the LEDs off** when the latest job in the history finished as `completed` **30 minutes** ago or more.
  - In other cases (canceled print, Klipper not `ready`, no history) it leaves the LEDs alone.
  - It sends the LED command through the WebSocket `ws://<popstatus-ip>/ws`.
  - Events are logged to `/run/popstatus-temporizador.log` (this file is cleared on every reboot).

### Startup at boot (shared)

Each service has its own script in `/etc/init.d/`, so each one starts at boot independently.

There is also an optional network hook:

- `/etc/dhcpcd.exit-hook` is called by `dhcpcd` when a network interface changes state. When `wlan0` gets an IPv4 address (`BOUND`, `REBOOT`, `RENEW`, `REBIND`), it runs `iniciar-na-rede.sh` in the background.
- `iniciar-na-rede.sh` starts `S99popstatus` and `S99popstatus-temporizador` with `start-stop-daemon`. If one of them is not installed, it only logs that service's failure and continues with the other.
- A lock (`flock`) prevents the services from being started twice at the same time.

## Files

The repository layout mirrors the printer's `/userdata/popstatus-reconexao/` folder.

| File | Service 1 (reconnection) | Service 2 (LED timer) | Purpose |
|---|:---:|:---:|---|
| `S99popstatus` | ✔ | | Init script for reconnection (symlink in `/etc/init.d/`) |
| `monitorar.sh` | ✔ | | Reconnection loop (60 s / 180 s) |
| `checar.sh` | ✔ | | Runs one check with resource limits |
| `reconectar.py` | ✔ | ✔ | Checks/fixes the link; the timer only uses `route_address` |
| `resolver.py` | ✔ | ✔ | Resolves `PopStatus.local` over mDNS |
| `S99popstatus-temporizador` | | ✔ | Init script for the timer (symlink in `/etc/init.d/`) |
| `temporizador.py` | | ✔ | Turns the LEDs on/off based on the print state |
| `dhcpcd.exit-hook` | optional | optional | dhcpcd hook (symlink at `/etc/dhcpcd.exit-hook`) |
| `iniciar-na-rede.sh` | optional | optional | Starts the installed services when Wi-Fi gets an IP |

Copying extra files does no harm: each service only uses its own.

## Requirements

- **Snapmaker U1** with **SSH access** as `root` enabled:
  - **Stock firmware (v1.2.0+):** enable natively on the touchscreen via `Settings` > `Maintenance` > `Root Access` > accept > `Open`.
  - **paxx12 Extended Firmware:** enable via the touchscreen above and/or `http://<printer-ip>/firmware-config/` (SSH Access).
- **BIQU PopStatus** powered on and on the **same local network** (same Wi-Fi/LAN) as the U1, already set up for the printer and answering as `PopStatus.local`.
- For Service 1: the PopStatus linked to the printer with the default name `lava` and port `7125` (see [Customization](#customization)).
- A computer to copy the files with `scp`/`ssh`.

## Installation

> ⚠️ Read [Trade-offs & Limitations](#️-trade-offs--limitations) first: for the services to start on their own after a reboot, you need to create `/oem/.debug`, which changes how the U1 touchscreen looks.

Choose what to install:

| Option | What you get |
|---|---|
| **A — Both services** | Automatic reconnection + LEDs off 30 min after printing |
| **B — Service 1 only** | Automatic reconnection only |
| **C — Service 2 only** | LED timer only |

Steps 1 and 2 are run **on your computer**, inside the cloned repository folder (`git clone https://github.com/caiotmoraes/snapmaker-u1-popstatus.git`). Step 3 onward are run **on the printer**, after logging in over SSH. Replace `<U1-IP>` with the printer's current IP address.

### Step 1 — Create the folder on the printer (on your computer)

```bash
ssh root@<U1-IP> 'mkdir -p /userdata/popstatus-reconexao'
```

### Step 2 — Copy the files (on your computer)

Use the command for the option you chose.

**Option A — both services:**

```bash
scp reconectar.py resolver.py temporizador.py monitorar.sh checar.sh \
    S99popstatus S99popstatus-temporizador \
    iniciar-na-rede.sh dhcpcd.exit-hook \
    root@<U1-IP>:/userdata/popstatus-reconexao/
```

**Option B — Service 1 only (reconnection):**

```bash
scp reconectar.py resolver.py monitorar.sh checar.sh S99popstatus \
    iniciar-na-rede.sh dhcpcd.exit-hook \
    root@<U1-IP>:/userdata/popstatus-reconexao/
```

**Option C — Service 2 only (LED timer):**

```bash
scp temporizador.py resolver.py reconectar.py S99popstatus-temporizador \
    iniciar-na-rede.sh dhcpcd.exit-hook \
    root@<U1-IP>:/userdata/popstatus-reconexao/
```

`iniciar-na-rede.sh` and `dhcpcd.exit-hook` are optional in every option (see step 5). If you don't want them, you can leave them out of the `scp` command.

### Step 3 — Log in to the printer and make the scripts executable

```bash
ssh root@<U1-IP>
```

Once on the printer:

```sh
cd /userdata/popstatus-reconexao
chmod +x S99popstatus* 2>/dev/null
ls -la
```

- `S99popstatus` and `S99popstatus-temporizador` must be executable because they are called directly (`S99popstatus*` covers both, or just the one you copied). The other files are run through `sh` or `python3` and do not need execute permission.
- `2>/dev/null` only hides warnings about files you did not copy (for example, `S99popstatus` in option C).

### Step 4 — (Optional, recommended) Test without changing anything

Service 1 only:

```sh
sh /userdata/popstatus-reconexao/checar.sh
```

Without `--apply`, the check does not change the PopStatus. The expected output is something like `Vínculo atual confirmado` (current link confirmed), `PopStatus já está tentando conectar` (PopStatus is already trying to connect), or `Vínculo precisa ser atualizado` (link needs to be updated).

### Step 5 — Create the symlinks in `/etc/`

Create **only** the symlinks for the option you chose.

**Option A — both services:**

```sh
ln -sf /userdata/popstatus-reconexao/S99popstatus /etc/init.d/S99popstatus
ln -sf /userdata/popstatus-reconexao/S99popstatus-temporizador /etc/init.d/S99popstatus-temporizador
```

**Option B — Service 1 only:**

```sh
ln -sf /userdata/popstatus-reconexao/S99popstatus /etc/init.d/S99popstatus
```

**Option C — Service 2 only:**

```sh
ln -sf /userdata/popstatus-reconexao/S99popstatus-temporizador /etc/init.d/S99popstatus-temporizador
```

**Network hook (optional, any option):**

```sh
ls -la /etc/dhcpcd.exit-hook
ln -sf /userdata/popstatus-reconexao/dhcpcd.exit-hook /etc/dhcpcd.exit-hook
```

- The hook starts (or restarts) the installed services whenever Wi-Fi gets an IP address. It is the same whether you install one service or both.
- If the first command shows an `/etc/dhcpcd.exit-hook` that does not belong to this project, back it up before replacing it.

### Step 6 — Create `/oem/.debug` so the symlinks survive a reboot

```sh
touch /oem/.debug
sync
```

Without this file, the symlinks created in step 5 are deleted on the next boot. See [Trade-offs & Limitations](#️-trade-offs--limitations).

### Step 7 — Start the services

**Option A — both services:**

```sh
/etc/init.d/S99popstatus start
/etc/init.d/S99popstatus-temporizador start
```

**Option B — Service 1 only:**

```sh
/etc/init.d/S99popstatus start
```

**Option C — Service 2 only:**

```sh
/etc/init.d/S99popstatus-temporizador start
```

Or simply reboot the printer (`reboot`); the installed services will start on their own.

### Step 8 — Check that they are running

```sh
ps | grep popstatus | grep -v grep
logread | grep popstatus
cat /run/popstatus-temporizador.log    # Service 2 only
ls -la /oem/.debug /etc/init.d/S99popstatus* /etc/dhcpcd.exit-hook
```

What to expect from `ps`:

- Service 1 running: a line with `/bin/sh /userdata/popstatus-reconexao/monitorar.sh`.
- Service 2 running: a line with `/usr/bin/python3 /userdata/popstatus-reconexao/temporizador.py`.

Then **reboot the printer** and repeat this step to make sure the services come back on their own.

### Command summary for the printer (option A)

```sh
cd /userdata/popstatus-reconexao
chmod +x S99popstatus*
ln -sf /userdata/popstatus-reconexao/S99popstatus /etc/init.d/S99popstatus
ln -sf /userdata/popstatus-reconexao/S99popstatus-temporizador /etc/init.d/S99popstatus-temporizador
ln -sf /userdata/popstatus-reconexao/dhcpcd.exit-hook /etc/dhcpcd.exit-hook
touch /oem/.debug
sync
/etc/init.d/S99popstatus start
/etc/init.d/S99popstatus-temporizador start
ps | grep popstatus | grep -v grep
```

## Uninstall

On the printer, over SSH. Stop and remove only what you installed.

**Service 1 (reconnection):**

```sh
/etc/init.d/S99popstatus stop
rm -f /etc/init.d/S99popstatus
```

**Service 2 (LED timer):**

```sh
/etc/init.d/S99popstatus-temporizador stop
rm -f /etc/init.d/S99popstatus-temporizador
```

**To remove both (complete removal):**

```sh
rm -f /etc/dhcpcd.exit-hook
rm -rf /userdata/popstatus-reconexao
rm -f /oem/.debug
sync
reboot
```

- If you remove only one service and keep the other, do **not** delete `/userdata/popstatus-reconexao/` or `/oem/.debug`: the remaining service depends on them. Both services share `resolver.py` and `reconectar.py`.
- Removing `/oem/.debug` makes the firmware clear the `/etc/` overlay on the next boot.
- If you use `/oem/.debug` for another reason, do **not** remove it.
- After rebooting without `/oem/.debug`, the IP address goes back to its normal color on the U1 screen.

## ⚠️ Trade-offs & Limitations

### Why `/oem/.debug` is required

On the Snapmaker U1 firmware (Buildroot-based, both stock and paxx12), the system root uses overlayfs: the original image is read-only, and changes (such as new files in `/etc/`) are stored in the upper layer `/oem/overlay/upper`.

At boot, the `/etc/init.d/S01aoverlayfs` script does this:

```sh
# clear the overlayfs
if [ ! -f /oem/.debug ]; then
    echo "reset overlayfs"
    rm -rf /oem/overlay/*
fi
```

In other words, **if `/oem/.debug` does not exist, every change made in `/etc/` is wiped on every boot**. The project's symlinks (`/etc/init.d/S99popstatus`, `/etc/init.d/S99popstatus-temporizador`, and `/etc/dhcpcd.exit-hook`) live in `/etc/`, so they need `/oem/.debug` to survive a reboot. This applies whether you install both services or just one.

Neither the stock firmware nor the paxx12 Extended Firmware **has another persistent user boot hook outside `/etc/`**: the `/userdata` partition persists, but nothing in it is run automatically at boot. That is why the symlinks in `/etc/` (and the `/oem/.debug` file that preserves them) are needed for the services to start on their own.

The `/userdata/popstatus-reconexao/` folder is on a persistent partition and does **not** depend on `/oem/.debug`.

### Visual side effect on the U1 touchscreen

`/oem/.debug` also **enables the debug mode of the Snapmaker interface**. In practice, the **IP address is shown in yellow in the bottom-left corner of the screen**, and **extra debug commands/buttons appear while printing**.

This is **purely cosmetic**: it does not affect prints, Klipper, or Moonraker.

### What happens if `/oem/.debug` is removed

- `/userdata/popstatus-reconexao/` **stays intact**.
- On the **next reboot**, the overlay is cleared and the symlinks `/etc/init.d/S99popstatus*` and `/etc/dhcpcd.exit-hook` **disappear**.
- The services **stop starting automatically**. Until the printer reboots, processes that were already running keep running.
- To use them again, recreate `/oem/.debug` and the symlinks from step 5, then reboot.

`/oem/.debug` also preserves **other** changes made in `/etc/` (for example, SSH keys or other customizations). If you delete it, those changes will also be lost on the next boot.

### Why it runs on the U1 itself (not in the cloud or over Tailscale)

- The PopStatus is a **closed-firmware ESP32** and **does not run Tailscale**.
- Discovery uses **mDNS** (`PopStatus.local`), which only works within the same local network, and control uses the PopStatus's own **WebSocket** on the LAN.
- So the services must run on a device **on the same local network** as the PopStatus. The U1 itself is the natural place: it is on whenever the accessory is, and it knows its own local IP address.
- **They cannot be moved to a cloud server/VPS**, and the PopStatus cannot be reached over Tailscale directly.
- Moving the services off the U1 would only make sense if there were **another device that is always on and on the same local network** (for example, a home server or Raspberry Pi). In that case, you would need to change the Moonraker address in `temporizador.py` and the way `reconectar.py` gets the printer's IP address.
- If your router **can reserve a static IP** for the U1, Service 1 (reconnection) is no longer needed in most cases. Service 2 (LED timer) would still need somewhere to run.

### Other limitations

- The PopStatus must be on and on the same network to be found; if it is off, Service 1 simply retries every 180 s.
- Networks that block multicast/mDNS between clients (Wi-Fi client isolation) prevent discovery. In that case, `reconectar.py` accepts `--accessory-ip <IP>` for a manual check.
- The `dhcpcd.exit-hook` hook watches Wi-Fi (`wlan0`).

## Customization

- **Delay before turning the LEDs off:** `DELAY_SECONDS = 30 * 60` in `temporizador.py`.
- **LED polling interval:** `POLL_SECONDS = 10` in `temporizador.py`.
- **Reconnection intervals:** `interval=60` and `interval=180` in `monitorar.sh`.
- **Printer name:** `PRINTER_NAME = "lava"` in `reconectar.py` is the U1's default hostname. If you renamed the printer, or if the PopStatus shows a different name for it, change this constant; otherwise Service 1 refuses to change the link ("PopStatus contém um vínculo diferente do esperado", meaning "PopStatus has a link different from the expected one").

After editing, restart the corresponding service:

```sh
/etc/init.d/S99popstatus stop; /etc/init.d/S99popstatus start
/etc/init.d/S99popstatus-temporizador stop; /etc/init.d/S99popstatus-temporizador start
```

## Troubleshooting

| Symptom | What to check |
|---|---|
| `PopStatus não respondeu por mDNS` (PopStatus did not answer over mDNS) | Is the PopStatus on and on the same network? For Service 1, try `sh /userdata/popstatus-reconexao/checar.sh --accessory-ip <PopStatus-IP>`. |
| `PopStatus contém um vínculo diferente do esperado` (PopStatus has a link different from the expected one) | The name/port stored on the PopStatus do not match `PRINTER_NAME`/`PRINTER_PORT`. See [Customization](#customization). |
| `Moonraker ainda não está pronto no IP local da U1` (Moonraker is not ready yet on the U1's local IP) | Moonraker/Klipper is still starting; the next check tries again. |
| `iniciar-na-rede.sh` logs a failure for one service | Normal if you installed only the other service. |
| Services do not start after a reboot | Check that `/oem/.debug` exists and that the symlinks in `/etc/` are still there: `ls -la /oem/.debug /etc/init.d/S99popstatus* /etc/dhcpcd.exit-hook`. Also check that the `S99popstatus*` scripts are executable. |
| Yellow IP on the screen | Expected: this is debug mode enabled by `/oem/.debug`. See [Trade-offs & Limitations](#️-trade-offs--limitations). |

Logs:

```sh
logread | grep -E 'popstatus-reconexao|popstatus-inicializacao'
cat /run/popstatus-temporizador.log
```

## License

Released under the [MIT](LICENSE) license.

Independent project, not affiliated with Snapmaker or BIQU.
