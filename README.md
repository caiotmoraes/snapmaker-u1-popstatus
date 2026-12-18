# PopStatus para Snapmaker U1

**Mantém o BIQU PopStatus conectado à Snapmaker U1 e apaga os LEDs dele automaticamente 30 minutos depois do fim da impressão.**

São dois pequenos serviços que rodam **dentro da própria Snapmaker U1** com o Extended Firmware [paxx12](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware). Eles não alteram o Klipper, o Moonraker nem a configuração da impressora.

## Foco do projeto

1. **Reconexão automática sem IP fixo.** O PopStatus guarda o IP da impressora à qual está vinculado. Se o roteador não permite reservar IP e a U1 recebe um IP novo, ou se o vínculo do PopStatus cai, o acessório fica desconectado da impressora. O serviço descobre o IP atual da U1 e reenvia o vínculo ao PopStatus sozinho.
2. **Desligamento automático dos LEDs.** Os LEDs do PopStatus ficam acesos enquanto a impressora está imprimindo, pausada ou em erro, e são apagados **30 minutos depois** de uma impressão concluída.

## Como funciona

| Serviço | Arquivos | O que faz |
|---|---|---|
| Reconexão | `monitorar.sh` → `checar.sh` → `reconectar.py` + `resolver.py` | Localiza o PopStatus por mDNS (`PopStatus.local`), lê o estado dele pelo WebSocket `ws://<ip>/ws` e, se o vínculo estiver desatualizado ou desconectado, envia o IP local atual da U1 (`:7125`). |
| Temporizador dos LEDs | `temporizador.py` | Consulta o Moonraker local (`http://127.0.0.1:7125`) e liga/desliga os LEDs do PopStatus pelo mesmo WebSocket. |
| Inicialização | `dhcpcd.exit-hook` → `iniciar-na-rede.sh` → `S99popstatus`, `S99popstatus-temporizador` | Sobe os dois serviços assim que o Wi-Fi (`wlan0`) recebe um endereço IPv4 pelo DHCP. |

### Reconexão (`monitorar.sh` / `reconectar.py`)

- A cada **60 s** (ou **180 s** se a última checagem falhou, por exemplo com o PopStatus desligado), o `monitorar.sh` chama o `checar.sh --apply`.
- O `resolver.py` envia uma consulta mDNS para `PopStatus.local` (multicast `224.0.0.251:5353`) e usa o IP de quem responder.
- O `reconectar.py` abre `ws://<ip-do-popstatus>/ws`, confirma que o dispositivo é mesmo um PopStatus e lê o vínculo da impressora (`host`, `port`, `state`).
- Ele descobre o IP local da U1 pela rota de rede até o PopStatus e só aceita endereços de rede local (`10/8`, `172.16/12`, `192.168/16`).
- Se o vínculo já aponta para o IP atual e está conectado, ou se o PopStatus já está tentando conectar, nada é alterado.
- Se precisar corrigir, ele confere antes se o Moonraker da U1 está pronto (`/server/info`) e então envia `{"printer": {"name": "lava", "host": "<ip da U1>", "port": 7125}}`. Depois aguarda o PopStatus confirmar a conexão.
- Por segurança, ele **não sobrescreve** um vínculo com outra impressora (nome diferente de `lava` ou porta diferente de `7125`).
- Cada checagem roda com limites de CPU, memória e tempo (`nice`, `ulimit`, `timeout` de 12 s), para não pesar na impressora.
- Mudanças de estado são registradas no log do sistema com a tag `popstatus-reconexao`.

### Temporizador dos LEDs (`temporizador.py`)

- Consulta o Moonraker a cada **10 s** (`print_stats`, `webhooks` e o último trabalho do histórico).
- **Liga** os LEDs quando o estado é `printing`, `paused` ou `error`.
- **Apaga** os LEDs quando o último trabalho do histórico terminou como `completed` há **30 minutos** ou mais.
- Nos demais casos (impressão cancelada, Klipper fora de `ready`, sem histórico) ele não mexe nos LEDs.
- Os eventos são registrados em `/run/popstatus-temporizador.log` (esse arquivo é apagado a cada reboot).

### Inicialização no boot

- O `/etc/dhcpcd.exit-hook` é chamado pelo `dhcpcd` quando a interface de rede muda de estado. Quando `wlan0` recebe IPv4 (`BOUND`, `REBOOT`, `RENEW`, `REBIND`), ele chama o `iniciar-na-rede.sh` em segundo plano.
- O `iniciar-na-rede.sh` inicia `S99popstatus` e `S99popstatus-temporizador`, que rodam `monitorar.sh` e `temporizador.py` como serviços em segundo plano (`start-stop-daemon`).
- Um lock (`flock`) evita iniciar os serviços duas vezes ao mesmo tempo.

## Arquivos

A estrutura do repositório espelha a pasta `/userdata/popstatus-reconexao/` da impressora:

```text
reconectar.py              # uma checagem/correção do vínculo do PopStatus
resolver.py                # resolve PopStatus.local por mDNS
temporizador.py            # liga/desliga os LEDs conforme o estado da impressão
monitorar.sh               # laço da reconexão (60 s / 180 s)
checar.sh                  # executa uma checagem com limites de recursos
iniciar-na-rede.sh         # inicia os dois serviços quando o Wi-Fi pega IP
dhcpcd.exit-hook           # gancho do dhcpcd (link em /etc/dhcpcd.exit-hook)
S99popstatus               # serviço init da reconexão (link em /etc/init.d/)
S99popstatus-temporizador  # serviço init do temporizador (link em /etc/init.d/)
```

## Pré-requisitos

- **Snapmaker U1** com o **Extended Firmware paxx12** e **acesso SSH** como `root` habilitado.
- **BIQU PopStatus** ligado e na **mesma rede local** (mesmo Wi-Fi/LAN) da U1, já configurado para a impressora e respondendo por `PopStatus.local`.
- PopStatus vinculado à impressora com o nome padrão `lava` e porta `7125` (veja [Personalização](#personalização)).
- Um computador para copiar os arquivos por `scp`/`ssh`.

## Instalação

> ⚠️ Leia antes a seção [Consequências e limitações](#️-consequências-e-limitações): a instalação exige criar `/oem/.debug`, que muda a aparência da tela da U1.

Os comandos abaixo são executados **no seu computador**, a partir da pasta do repositório clonado. Troque `<IP-da-U1>` pelo IP da impressora (ou pelo nome dela na rede).

1. Copie os arquivos para a impressora:

   ```bash
   ssh root@<IP-da-U1> 'mkdir -p /userdata/popstatus-reconexao'
   scp reconectar.py resolver.py temporizador.py monitorar.sh checar.sh iniciar-na-rede.sh \
       dhcpcd.exit-hook S99popstatus S99popstatus-temporizador \
       root@<IP-da-U1>:/userdata/popstatus-reconexao/
   ```

2. Entre na impressora por SSH e ajuste as permissões:

   ```bash
   ssh root@<IP-da-U1>
   ```

   ```sh
   cd /userdata/popstatus-reconexao
   chmod 755 S99popstatus S99popstatus-temporizador
   chmod 644 *.py *.sh dhcpcd.exit-hook
   ```

3. (Opcional, recomendado) Faça uma checagem de diagnóstico **sem alterar nada**:

   ```sh
   sh /userdata/popstatus-reconexao/checar.sh
   ```

   A saída esperada é algo como `Vínculo atual confirmado`, `PopStatus já está tentando conectar` ou `Vínculo precisa ser atualizado`.

4. Crie os links em `/etc/` e o arquivo `/oem/.debug`:

   ```sh
   ln -sf /userdata/popstatus-reconexao/S99popstatus /etc/init.d/S99popstatus
   ln -sf /userdata/popstatus-reconexao/S99popstatus-temporizador /etc/init.d/S99popstatus-temporizador
   ln -sf /userdata/popstatus-reconexao/dhcpcd.exit-hook /etc/dhcpcd.exit-hook
   touch /oem/.debug
   sync
   ```

   > Se já existir um `/etc/dhcpcd.exit-hook` que não seja deste projeto, faça backup antes de substituí-lo.

5. Inicie os serviços (ou simplesmente reinicie a impressora):

   ```sh
   /etc/init.d/S99popstatus start
   /etc/init.d/S99popstatus-temporizador start
   ```

6. Confira se estão rodando:

   ```sh
   ps | grep -E 'monitorar.sh|temporizador.py' | grep -v grep
   logread | grep popstatus
   cat /run/popstatus-temporizador.log
   ```

7. Reinicie a impressora e repita o passo 6, para garantir que os serviços sobem sozinhos.

## Desinstalação

Na impressora, por SSH:

```sh
/etc/init.d/S99popstatus stop
/etc/init.d/S99popstatus-temporizador stop
rm -f /etc/init.d/S99popstatus /etc/init.d/S99popstatus-temporizador /etc/dhcpcd.exit-hook
rm -rf /userdata/popstatus-reconexao
rm -f /oem/.debug
sync
reboot
```

- Remover `/oem/.debug` faz o firmware limpar o overlay de `/etc/` no próximo boot. Como os links já foram apagados, isso só garante que nada do projeto fique em `/etc/`.
- Se você usa `/oem/.debug` por outro motivo, **não** o remova.
- Depois do reboot, o IP volta a aparecer na cor normal na tela da U1.

## ⚠️ Consequências e limitações

### Por que `/oem/.debug` é necessário

No firmware paxx12 (base Buildroot), a raiz do sistema usa overlayfs: a imagem original é somente leitura e as alterações (como arquivos novos em `/etc/`) ficam na camada superior `/oem/overlay/upper`.

No boot, o script `/etc/init.d/S01aoverlayfs` faz isto:

```sh
# clear the overlayfs
if [ ! -f /oem/.debug ]; then
    echo "reset overlayfs"
    rm -rf /oem/overlay/*
fi
```

Ou seja, **se `/oem/.debug` não existir, toda alteração feita em `/etc/` é apagada a cada boot**. Os três links do projeto (`/etc/init.d/S99popstatus`, `/etc/init.d/S99popstatus-temporizador` e `/etc/dhcpcd.exit-hook`) ficam em `/etc/`, então precisam de `/oem/.debug` para sobreviver ao reboot.

O firmware **não oferece outro gancho persistente de inicialização para o usuário fora de `/etc/`**: a partição `/userdata` persiste, mas nada nela é executado automaticamente no boot. Por isso os links em `/etc/` (e o `/oem/.debug`, que os preserva) são necessários para o serviço iniciar sozinho.

A pasta `/userdata/popstatus-reconexao/` fica numa partição persistente e **não** depende de `/oem/.debug`.

### Efeito colateral na tela da U1

`/oem/.debug` também **liga o modo debug da interface da Snapmaker**. Na prática, o **endereço IP aparece em amarelo no canto inferior esquerdo da tela** e surgem **comandos/botões extras durante a impressão**.

É um efeito **puramente visual**: não altera a impressão, o Klipper nem o Moonraker.

### O que acontece se apagar `/oem/.debug`

- `/userdata/popstatus-reconexao/` **continua intacto**.
- No **próximo reboot**, o overlay é limpo e os links em `/etc/init.d/` e o `/etc/dhcpcd.exit-hook` **somem**.
- Os serviços **deixam de iniciar automaticamente**. Até a impressora reiniciar, os processos que já estavam rodando continuam.
- Para voltar a usar, é preciso recriar `/oem/.debug` e os três links (passo 4 da instalação) e reiniciar.

`/oem/.debug` também preserva **outras** alterações feitas em `/etc/` (por exemplo, chaves SSH ou outras personalizações). Se você apagá-lo, essas alterações também serão perdidas no próximo boot.

### Por que roda na própria U1 (e não na nuvem ou pela Tailscale)

- O PopStatus é um **ESP32 com firmware fechado** e **não roda Tailscale**.
- A descoberta usa **mDNS** (`PopStatus.local`), que só funciona dentro da mesma rede local, e o controle usa o **WebSocket** do próprio PopStatus na LAN.
- Por isso o serviço precisa rodar em um aparelho **na mesma rede local** do PopStatus. A própria U1 é o lugar natural: fica ligada junto com o acessório e conhece o próprio IP local.
- **Não dá para mover para um servidor na nuvem/VPS**, nem acessar o PopStatus pela Tailscale diretamente.
- Só faria sentido tirar o serviço da U1 se houvesse **outro dispositivo sempre ligado na mesma rede local** (por exemplo, um servidor ou Raspberry Pi em casa). Nesse caso seria preciso ajustar o endereço do Moonraker em `temporizador.py` e a forma como o `reconectar.py` obtém o IP da impressora.
- Se o seu roteador **permite reservar IP fixo** para a U1, a reconexão deixa de ser necessária na maioria dos casos. Ainda assim, o temporizador dos LEDs continuaria precisando de algum lugar para rodar.

### Outras limitações

- O PopStatus precisa estar ligado e na mesma rede para ser encontrado; se estiver desligado, o serviço apenas tenta de novo a cada 180 s.
- Redes que bloqueiam multicast/mDNS entre clientes (isolamento de clientes no Wi-Fi) impedem a descoberta. Nesse caso, o `reconectar.py` aceita `--accessory-ip <IP>` para uma checagem manual.
- Os scripts assumem que a U1 se conecta pelo Wi-Fi (`wlan0`), que é a interface observada pelo `dhcpcd.exit-hook`.

## Personalização

- **Tempo para apagar os LEDs:** `DELAY_SECONDS = 30 * 60` em `temporizador.py`.
- **Intervalo de consulta dos LEDs:** `POLL_SECONDS = 10` em `temporizador.py`.
- **Intervalos da reconexão:** `interval=60` e `interval=180` em `monitorar.sh`.
- **Nome da impressora:** `PRINTER_NAME = "lava"` em `reconectar.py` é o hostname padrão da U1. Se você renomeou a impressora, ou se o PopStatus mostra outro nome para ela, ajuste essa constante; caso contrário o serviço recusa alterar o vínculo ("PopStatus contém um vínculo diferente do esperado").

Depois de editar, reinicie os serviços:

```sh
/etc/init.d/S99popstatus stop; /etc/init.d/S99popstatus start
/etc/init.d/S99popstatus-temporizador stop; /etc/init.d/S99popstatus-temporizador start
```

## Solução de problemas

| Sintoma | O que verificar |
|---|---|
| `PopStatus não respondeu por mDNS` | O PopStatus está ligado e na mesma rede? Tente `sh /userdata/popstatus-reconexao/checar.sh --accessory-ip <IP-do-PopStatus>`. |
| `PopStatus contém um vínculo diferente do esperado` | O nome/porta gravados no PopStatus não batem com `PRINTER_NAME`/`PRINTER_PORT`. Veja [Personalização](#personalização). |
| `Moonraker ainda não está pronto no IP local da U1` | O Moonraker/Klipper ainda está iniciando; a próxima checagem tenta de novo. |
| Serviços não sobem depois de reiniciar | Confira se `/oem/.debug` existe e se os três links em `/etc/` continuam lá: `ls -la /oem/.debug /etc/init.d/S99popstatus* /etc/dhcpcd.exit-hook`. |
| IP amarelo na tela | Esperado: é o modo debug ligado por `/oem/.debug`. Veja [Consequências e limitações](#️-consequências-e-limitações). |

Logs:

```sh
logread | grep -E 'popstatus-reconexao|popstatus-inicializacao'
cat /run/popstatus-temporizador.log
```

## Licença

Distribuído sob a licença [MIT](LICENSE).

Projeto independente, sem vínculo com a Snapmaker ou a BIQU.
