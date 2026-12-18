# PopStatus para Snapmaker U1

[English](README.md)

**Dois serviços independentes para o BIQU PopStatus, rodando dentro da Snapmaker U1:** um mantém o PopStatus conectado à impressora mesmo quando o IP da U1 muda, e o outro apaga os LEDs do PopStatus 30 minutos depois do fim da impressão.

Os serviços rodam direto na Snapmaker U1 (tanto no **firmware stock v1.2.0+** com Root Access habilitado quanto no Extended Firmware [paxx12](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware)). Eles não alteram o Klipper, o Moonraker nem a configuração da impressora.

Você pode instalar **os dois serviços juntos** ou **apenas um deles**.

## Os dois serviços

### Serviço 1 — Reconexão automática (`S99popstatus`)

**Foco:** manter o BIQU PopStatus conectado à Snapmaker U1 mesmo quando o IP da U1 muda no DHCP.

O PopStatus guarda o IP da impressora à qual está vinculado. Se o roteador não permite reservar IP e a U1 recebe um IP novo, ou se o vínculo do PopStatus cai, o acessório fica desconectado da impressora. Este serviço descobre o IP atual da U1 e reenvia o vínculo ao PopStatus sozinho.

- **Arquivos:** `S99popstatus`, `monitorar.sh`, `checar.sh`, `reconectar.py`, `resolver.py`.
- **Como funciona:**
  - A cada **60 s** (ou **180 s** se a última checagem falhou, por exemplo com o PopStatus desligado), o `monitorar.sh` chama o `checar.sh --apply`.
  - O `resolver.py` envia uma consulta mDNS para `PopStatus.local` (multicast `224.0.0.251:5353`) e usa o IP de quem responder.
  - O `reconectar.py` abre o WebSocket `ws://<ip-do-popstatus>/ws`, confirma que o dispositivo é mesmo um PopStatus e lê o vínculo da impressora (`host`, `port`, `state`).
  - Ele descobre o IP local da U1 pela rota de rede até o PopStatus e só aceita endereços de rede local (`10/8`, `172.16/12`, `192.168/16`).
  - Se o vínculo já aponta para o IP atual e está conectado, ou se o PopStatus já está tentando conectar, nada é alterado.
  - Se precisar corrigir, ele confere antes se o Moonraker da U1 está pronto (`/server/info`) e então envia `{"printer": {"name": "lava", "host": "<ip da U1>", "port": 7125}}`. Depois aguarda o PopStatus confirmar a conexão.
  - Por segurança, ele **não sobrescreve** um vínculo com outra impressora (nome diferente de `lava` ou porta diferente de `7125`).
  - Cada checagem roda com limites de CPU, memória e tempo (`nice`, `ulimit`, `timeout` de 12 s), para não pesar na impressora.
  - Mudanças de estado são registradas no log do sistema com a tag `popstatus-reconexao`.

### Serviço 2 — Temporizador dos LEDs (`S99popstatus-temporizador`)

**Foco:** deixar os LEDs do PopStatus acesos durante a impressão e apagá-los automaticamente **30 minutos depois** de uma impressão concluída.

- **Arquivos:** `S99popstatus-temporizador`, `temporizador.py`, `resolver.py`, `reconectar.py`.
- O `temporizador.py` importa de `resolver.py` a busca do PopStatus por mDNS e de `reconectar.py` **apenas a função `route_address`**, usada para confirmar que o PopStatus está numa rota de rede local. Ele não altera o vínculo da impressora.
- **Como funciona:**
  - Consulta o Moonraker local (`http://127.0.0.1:7125`) a cada **10 s** (`print_stats`, `webhooks` e o último trabalho do histórico).
  - **Liga** os LEDs quando o estado é `printing`, `paused` ou `error`.
  - **Apaga** os LEDs quando o último trabalho do histórico terminou como `completed` há **30 minutos** ou mais.
  - Nos demais casos (impressão cancelada, Klipper fora de `ready`, sem histórico) ele não mexe nos LEDs.
  - Envia o comando dos LEDs pelo WebSocket `ws://<ip-do-popstatus>/ws`.
  - Os eventos são registrados em `/run/popstatus-temporizador.log` (esse arquivo é apagado a cada reboot).

### Inicialização no boot (comum aos dois)

Cada serviço tem seu próprio script em `/etc/init.d/`, então cada um inicia no boot de forma independente.

Além disso, há um gancho opcional de rede:

- O `/etc/dhcpcd.exit-hook` é chamado pelo `dhcpcd` quando a interface de rede muda de estado. Quando `wlan0` recebe IPv4 (`BOUND`, `REBOOT`, `RENEW`, `REBIND`), ele chama o `iniciar-na-rede.sh` em segundo plano.
- O `iniciar-na-rede.sh` inicia `S99popstatus` e `S99popstatus-temporizador` com `start-stop-daemon`. Se um dos dois não estiver instalado, ele apenas registra a falha desse serviço no log e segue com o outro.
- Um lock (`flock`) evita iniciar os serviços duas vezes ao mesmo tempo.

## Arquivos

A estrutura do repositório espelha a pasta `/userdata/popstatus-reconexao/` da impressora.

| Arquivo | Serviço 1 (reconexão) | Serviço 2 (temporizador) | Função |
|---|:---:|:---:|---|
| `S99popstatus` | ✔ | | Script init da reconexão (link em `/etc/init.d/`) |
| `monitorar.sh` | ✔ | | Laço da reconexão (60 s / 180 s) |
| `checar.sh` | ✔ | | Executa uma checagem com limites de recursos |
| `reconectar.py` | ✔ | ✔ | Checagem/correção do vínculo; o temporizador usa só `route_address` |
| `resolver.py` | ✔ | ✔ | Resolve `PopStatus.local` por mDNS |
| `S99popstatus-temporizador` | | ✔ | Script init do temporizador (link em `/etc/init.d/`) |
| `temporizador.py` | | ✔ | Liga/desliga os LEDs conforme o estado da impressão |
| `dhcpcd.exit-hook` | opcional | opcional | Gancho do dhcpcd (link em `/etc/dhcpcd.exit-hook`) |
| `iniciar-na-rede.sh` | opcional | opcional | Inicia os serviços instalados quando o Wi-Fi pega IP |

Copiar arquivos a mais não causa problema: cada serviço só usa os seus.

## Pré-requisitos

- **Snapmaker U1** com **acesso SSH** como `root` habilitado:
  - **Firmware stock (v1.2.0+):** habilite nativamente na tela em `Settings` > `Maintenance` > `Root Access` > aceitar > `Open`.
  - **Extended Firmware paxx12:** habilite pela tela acima e/ou em `http://<IP-da-U1>/firmware-config/` (seção SSH Access).
- **BIQU PopStatus** ligado e na **mesma rede local** (mesmo Wi-Fi/LAN) da U1, já configurado para a impressora e respondendo por `PopStatus.local`.
- Para o Serviço 1: PopStatus vinculado à impressora com o nome padrão `lava` e porta `7125` (veja [Personalização](#personalização)).
- Um computador para copiar os arquivos por `scp`/`ssh`.

## Instalação

> ⚠️ Leia antes a seção [Consequências e limitações](#️-consequências-e-limitações): para os serviços iniciarem sozinhos depois de reiniciar, é preciso criar `/oem/.debug`, que muda a aparência da tela da U1.

Escolha o que vai instalar:

| Opção | O que você ganha |
|---|---|
| **A — Os dois serviços** | Reconexão automática + desligamento dos LEDs após 30 min |
| **B — Só o Serviço 1** | Só a reconexão automática |
| **C — Só o Serviço 2** | Só o temporizador dos LEDs |

Os passos 1 e 2 são feitos **no seu computador**, dentro da pasta do repositório clonado (`git clone https://github.com/caiotmoraes/snapmaker-u1-popstatus.git`). Os passos 3 em diante são feitos **dentro da impressora**, depois de entrar por SSH. Troque `<IP-da-U1>` pelo IP atual da impressora.

### Passo 1 — Criar a pasta na impressora (no computador)

```bash
ssh root@<IP-da-U1> 'mkdir -p /userdata/popstatus-reconexao'
```

### Passo 2 — Copiar os arquivos (no computador)

Use o comando da opção escolhida.

**Opção A — os dois serviços:**

```bash
scp reconectar.py resolver.py temporizador.py monitorar.sh checar.sh \
    S99popstatus S99popstatus-temporizador \
    iniciar-na-rede.sh dhcpcd.exit-hook \
    root@<IP-da-U1>:/userdata/popstatus-reconexao/
```

**Opção B — só o Serviço 1 (reconexão):**

```bash
scp reconectar.py resolver.py monitorar.sh checar.sh S99popstatus \
    iniciar-na-rede.sh dhcpcd.exit-hook \
    root@<IP-da-U1>:/userdata/popstatus-reconexao/
```

**Opção C — só o Serviço 2 (temporizador dos LEDs):**

```bash
scp temporizador.py resolver.py reconectar.py S99popstatus-temporizador \
    iniciar-na-rede.sh dhcpcd.exit-hook \
    root@<IP-da-U1>:/userdata/popstatus-reconexao/
```

`iniciar-na-rede.sh` e `dhcpcd.exit-hook` são opcionais em todas as opções (veja o passo 5). Se não quiser usá-los, pode tirá-los do comando `scp`.

### Passo 3 — Entrar na impressora e dar permissão de execução

```bash
ssh root@<IP-da-U1>
```

Já dentro da impressora:

```sh
cd /userdata/popstatus-reconexao
chmod +x S99popstatus* 2>/dev/null
ls -la
```

- Os scripts `S99popstatus` e `S99popstatus-temporizador` precisam ser executáveis, porque são chamados diretamente (o `S99popstatus*` cobre os dois, ou só o que você copiou). Os demais arquivos são chamados por `sh` ou `python3` e não precisam de permissão de execução.
- As mensagens `2>/dev/null` só escondem avisos de arquivos que você não copiou (por exemplo, `S99popstatus` na opção C).

### Passo 4 — (Opcional, recomendado) Testar sem alterar nada

Só para o Serviço 1:

```sh
sh /userdata/popstatus-reconexao/checar.sh
```

Sem `--apply`, a checagem não altera o PopStatus. A saída esperada é algo como `Vínculo atual confirmado`, `PopStatus já está tentando conectar` ou `Vínculo precisa ser atualizado`.

### Passo 5 — Criar os links em `/etc/`

Crie **somente** os links da opção escolhida.

**Opção A — os dois serviços:**

```sh
ln -sf /userdata/popstatus-reconexao/S99popstatus /etc/init.d/S99popstatus
ln -sf /userdata/popstatus-reconexao/S99popstatus-temporizador /etc/init.d/S99popstatus-temporizador
```

**Opção B — só o Serviço 1:**

```sh
ln -sf /userdata/popstatus-reconexao/S99popstatus /etc/init.d/S99popstatus
```

**Opção C — só o Serviço 2:**

```sh
ln -sf /userdata/popstatus-reconexao/S99popstatus-temporizador /etc/init.d/S99popstatus-temporizador
```

**Gancho de rede (opcional, qualquer opção):**

```sh
ls -la /etc/dhcpcd.exit-hook
ln -sf /userdata/popstatus-reconexao/dhcpcd.exit-hook /etc/dhcpcd.exit-hook
```

- O gancho faz os serviços instalados serem iniciados (ou iniciados de novo) sempre que o Wi-Fi recebe IP. Ele é o mesmo para um ou dois serviços.
- Se o primeiro comando mostrar um `/etc/dhcpcd.exit-hook` que não seja deste projeto, faça backup antes de substituí-lo.

### Passo 6 — Criar `/oem/.debug` para os links sobreviverem ao reboot

```sh
touch /oem/.debug
sync
```

Sem esse arquivo, os links criados no passo 5 são apagados no próximo boot. Veja [Consequências e limitações](#️-consequências-e-limitações).

### Passo 7 — Iniciar os serviços

**Opção A — os dois serviços:**

```sh
/etc/init.d/S99popstatus start
/etc/init.d/S99popstatus-temporizador start
```

**Opção B — só o Serviço 1:**

```sh
/etc/init.d/S99popstatus start
```

**Opção C — só o Serviço 2:**

```sh
/etc/init.d/S99popstatus-temporizador start
```

Ou simplesmente reinicie a impressora (`reboot`); os serviços instalados sobem sozinhos.

### Passo 8 — Conferir se estão rodando

```sh
ps | grep popstatus | grep -v grep
logread | grep popstatus
cat /run/popstatus-temporizador.log    # só para o Serviço 2
ls -la /oem/.debug /etc/init.d/S99popstatus* /etc/dhcpcd.exit-hook
```

O que esperar no `ps`:

- Serviço 1 rodando: uma linha com `/bin/sh /userdata/popstatus-reconexao/monitorar.sh`.
- Serviço 2 rodando: uma linha com `/usr/bin/python3 /userdata/popstatus-reconexao/temporizador.py`.

Depois, **reinicie a impressora** e repita este passo, para garantir que os serviços voltam sozinhos.

### Resumo dos comandos dentro da impressora (opção A)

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

## Desinstalação

Na impressora, por SSH. Pare e remova apenas o que você instalou.

**Serviço 1 (reconexão):**

```sh
/etc/init.d/S99popstatus stop
rm -f /etc/init.d/S99popstatus
```

**Serviço 2 (temporizador):**

```sh
/etc/init.d/S99popstatus-temporizador stop
rm -f /etc/init.d/S99popstatus-temporizador
```

**Se for remover os dois (remoção completa):**

```sh
rm -f /etc/dhcpcd.exit-hook
rm -rf /userdata/popstatus-reconexao
rm -f /oem/.debug
sync
reboot
```

- Se você remover só um serviço e mantiver o outro, **não** apague `/userdata/popstatus-reconexao/` nem `/oem/.debug`: o serviço que ficou depende deles. Os dois serviços compartilham `resolver.py` e `reconectar.py`.
- Remover `/oem/.debug` faz o firmware limpar o overlay de `/etc/` no próximo boot.
- Se você usa `/oem/.debug` por outro motivo, **não** o remova.
- Depois do reboot sem `/oem/.debug`, o IP volta a aparecer na cor normal na tela da U1.

## ⚠️ Consequências e limitações

### Por que `/oem/.debug` é necessário

No firmware da Snapmaker U1 (base Buildroot, tanto stock quanto paxx12), a raiz do sistema usa overlayfs: a imagem original é somente leitura e as alterações (como arquivos novos em `/etc/`) ficam na camada superior `/oem/overlay/upper`.

No boot, o script `/etc/init.d/S01aoverlayfs` faz isto:

```sh
# clear the overlayfs
if [ ! -f /oem/.debug ]; then
    echo "reset overlayfs"
    rm -rf /oem/overlay/*
fi
```

Ou seja, **se `/oem/.debug` não existir, toda alteração feita em `/etc/` é apagada a cada boot**. Os links do projeto (`/etc/init.d/S99popstatus`, `/etc/init.d/S99popstatus-temporizador` e `/etc/dhcpcd.exit-hook`) ficam em `/etc/`, então precisam de `/oem/.debug` para sobreviver ao reboot. Isso vale tanto para quem instala os dois serviços quanto para quem instala só um.

O firmware **não oferece outro gancho persistente de inicialização para o usuário fora de `/etc/`**: a partição `/userdata` persiste, mas nada nela é executado automaticamente no boot. Por isso os links em `/etc/` (e o `/oem/.debug`, que os preserva) são necessários para os serviços iniciarem sozinhos.

A pasta `/userdata/popstatus-reconexao/` fica numa partição persistente e **não** depende de `/oem/.debug`.

### Efeito colateral na tela da U1

`/oem/.debug` também **liga o modo debug da interface da Snapmaker**. Na prática, o **endereço IP aparece em amarelo no canto inferior esquerdo da tela** e surgem **comandos/botões extras durante a impressão**.

É um efeito **puramente visual**: não altera a impressão, o Klipper nem o Moonraker.

### O que acontece se apagar `/oem/.debug`

- `/userdata/popstatus-reconexao/` **continua intacto**.
- No **próximo reboot**, o overlay é limpo e os links em `/etc/init.d/` e o `/etc/dhcpcd.exit-hook` **somem**.
- Os serviços **deixam de iniciar automaticamente**. Até a impressora reiniciar, os processos que já estavam rodando continuam.
- Para voltar a usar, é preciso recriar `/oem/.debug` e os links do passo 5 e reiniciar.

`/oem/.debug` também preserva **outras** alterações feitas em `/etc/` (por exemplo, chaves SSH ou outras personalizações). Se você apagá-lo, essas alterações também serão perdidas no próximo boot.

### Por que roda na própria U1 (e não na nuvem ou pela Tailscale)

- O PopStatus é um **ESP32 com firmware fechado** e **não roda Tailscale**.
- A descoberta usa **mDNS** (`PopStatus.local`), que só funciona dentro da mesma rede local, e o controle usa o **WebSocket** do próprio PopStatus na LAN.
- Por isso os serviços precisam rodar em um aparelho **na mesma rede local** do PopStatus. A própria U1 é o lugar natural: fica ligada junto com o acessório e conhece o próprio IP local.
- **Não dá para mover para um servidor na nuvem/VPS**, nem acessar o PopStatus pela Tailscale diretamente.
- Só faria sentido tirar os serviços da U1 se houvesse **outro dispositivo sempre ligado na mesma rede local** (por exemplo, um servidor ou Raspberry Pi em casa). Nesse caso seria preciso ajustar o endereço do Moonraker em `temporizador.py` e a forma como o `reconectar.py` obtém o IP da impressora.
- Se o seu roteador **permite reservar IP fixo** para a U1, o Serviço 1 (reconexão) deixa de ser necessário na maioria dos casos. O Serviço 2 (temporizador dos LEDs) continuaria precisando de algum lugar para rodar.

### Outras limitações

- O PopStatus precisa estar ligado e na mesma rede para ser encontrado; se estiver desligado, o Serviço 1 apenas tenta de novo a cada 180 s.
- Redes que bloqueiam multicast/mDNS entre clientes (isolamento de clientes no Wi-Fi) impedem a descoberta. Nesse caso, o `reconectar.py` aceita `--accessory-ip <IP>` para uma checagem manual.
- O gancho `dhcpcd.exit-hook` observa o Wi-Fi (`wlan0`).

## Personalização

- **Tempo para apagar os LEDs:** `DELAY_SECONDS = 30 * 60` em `temporizador.py`.
- **Intervalo de consulta dos LEDs:** `POLL_SECONDS = 10` em `temporizador.py`.
- **Intervalos da reconexão:** `interval=60` e `interval=180` em `monitorar.sh`.
- **Nome da impressora:** `PRINTER_NAME = "lava"` em `reconectar.py` é o hostname padrão da U1. Se você renomeou a impressora, ou se o PopStatus mostra outro nome para ela, ajuste essa constante; caso contrário o Serviço 1 recusa alterar o vínculo ("PopStatus contém um vínculo diferente do esperado").

Depois de editar, reinicie o serviço correspondente:

```sh
/etc/init.d/S99popstatus stop; /etc/init.d/S99popstatus start
/etc/init.d/S99popstatus-temporizador stop; /etc/init.d/S99popstatus-temporizador start
```

## Solução de problemas

| Sintoma | O que verificar |
|---|---|
| `PopStatus não respondeu por mDNS` | O PopStatus está ligado e na mesma rede? Para o Serviço 1, tente `sh /userdata/popstatus-reconexao/checar.sh --accessory-ip <IP-do-PopStatus>`. |
| `PopStatus contém um vínculo diferente do esperado` | O nome/porta gravados no PopStatus não batem com `PRINTER_NAME`/`PRINTER_PORT`. Veja [Personalização](#personalização). |
| `Moonraker ainda não está pronto no IP local da U1` | O Moonraker/Klipper ainda está iniciando; a próxima checagem tenta de novo. |
| `iniciar-na-rede.sh` registra falha de um serviço | Normal se você instalou só o outro serviço. |
| Serviços não sobem depois de reiniciar | Confira se `/oem/.debug` existe e se os links em `/etc/` continuam lá: `ls -la /oem/.debug /etc/init.d/S99popstatus* /etc/dhcpcd.exit-hook`. Confira também se os `S99popstatus*` estão executáveis. |
| IP amarelo na tela | Esperado: é o modo debug ligado por `/oem/.debug`. Veja [Consequências e limitações](#️-consequências-e-limitações). |

Logs:

```sh
logread | grep -E 'popstatus-reconexao|popstatus-inicializacao'
cat /run/popstatus-temporizador.log
```

## Licença

Distribuído sob a licença [MIT](LICENSE).

Projeto independente, sem vínculo com a Snapmaker ou a BIQU.
