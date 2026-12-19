# Painel para telemóvel antigo

Um telemóvel Android parado transformado num painel de secretária, ao lado do computador. Mostra a hora, a agenda do
Google Calendar, o tempo, os jogos da tua equipa em direto, o gráfico de contribuições do GitHub e tem despertadores.
Também liga o computador pela rede e apaga o ecrã quando o computador está desligado.

Tudo corre **no próprio telemóvel** (Python no Termux). **No computador não se instala nada.**

> Foi feito e afinado para um **Maze Comet** (Android 7.0, ecrã 18:9 deitado, 720 × 360 px na página). Deve funcionar
> noutros telemóveis Android, mas o desenho pode precisar de ajustes e algumas partes (ver «Limitações») podem não
> funcionar em versões do Android mais recentes.

![Painel principal](imagens/principal.png)

| Computador | GitHub | Definições |
|---|---|---|
| ![Computador](imagens/computador.png) | ![GitHub](imagens/github.png) | ![Definições](imagens/definicoes.png) |

| Despertadores | Despertador a tocar |
|---|---|
| ![Despertadores](imagens/despertadores.png) | ![A tocar](imagens/despertador-a-tocar.png) |

*(As imagens usam dados de teste.)* · Versão atual: **1.1**. As alterações de cada versão estão no
[`CHANGELOG.md`](CHANGELOG.md).

---

## O que faz

- **Relógio grande** em duas linhas, com o dia, a data e o tempo ao lado.
- **Agenda** do Google Calendar: os próximos eventos numa lista compacta ("em 4 h", "faltam 20 min") e o mês inteiro à
  direita. Tocar num dia mostra os eventos desse dia.
- **Tempo** atual (Open-Meteo, sem registo).
- **Futebol em direto**: nos dias de jogo da equipa seguida aparece o jogo por cima da agenda, com o resultado, o minuto
  e um aviso de **GOLO** segundos depois de acontecer. Por omissão segue o FC Porto e a Seleção Nacional.
- **Computador**: vê pela rede se o PC está ligado e tem um botão para o **ligar à distância** (Wake-on-LAN).
- **GitHub**: o gráfico de contribuições, a sequência de dias e o total do ano. No botão aparece a tua foto de perfil.
- **Definições no próprio painel** (roda dentada ao lado do mês): horários do ecrã, brilho, localidade do tempo,
  utilizador do GitHub, equipas de futebol, despertadores, quais botões aparecem e por que ordem, etc., sem abrir o
  Termux. Também é aí que se atualizam os
  dados e se instalam versões novas do painel a partir do GitHub.
- **Despertadores**: criar, editar, ligar e desligar no próprio painel, com dias da semana, **Adiar** e **Parar**. O
  som começa baixo e vai subindo.
- **Ecrã inteligente** (com a app *Painel Ecrã*, incluída):
  - à noite (23:30–07:30) e de dia (08:00–17:00), o ecrã **apaga-se** se o computador estiver desligado e volta a
    acender quando o ligas;
  - o brilho desce aos poucos ao fim do dia;
  - o despertador acende o ecrã mesmo a meio da noite.
- **Poupado**: a página só pede dados de 30 em 30 s e o servidor só vai à internet quando é preciso (calendário de
  10 em 10 min, tempo de 30 em 30 min; durante um jogo, de 8 em 8 s).

---

## O que é preciso

| | |
|---|---|
| Telemóvel | Android 7 ou mais recente, sempre ligado ao carregador, na mesma rede (Wi-Fi) que o PC |
| [Termux](https://f-droid.org/packages/com.termux/) | do **F-Droid** (a versão da Play Store está desatualizada e não funciona bem) |
| [Termux:Boot](https://f-droid.org/packages/com.termux.boot/) | também do F-Droid, para o painel arrancar sozinho quando o telemóvel liga |
| Google Chrome | já vem no telemóvel; é onde o painel se mostra |
| App **Painel Ecrã** | está em [`app/painel-ecra.apk`](app/painel-ecra.apk); serve para apagar/acender o ecrã e mudar o brilho |
| PC (opcional) | só para o ligar à distância: tem de ter cabo de rede e o Wake-on-LAN ativo (ver secção 8) |

---

## 1. Preparar o Termux

Instala o **Termux** e o **Termux:Boot** pelo F-Droid. Abre o Termux e corre, uma linha de cada vez:

```sh
pkg update && pkg upgrade
pkg install python git openssh play-audio
pip install flask icalendar recurring-ical-events
```

`openssh` serve para atualizares o painel a partir do PC. `play-audio` é o som dos despertadores.

**Não deixes o Android adormecer o Termux:**

- vai a *Definições → Bateria → Otimização da bateria* (o caminho muda de telemóvel para telemóvel);
- põe o **Termux** e o **Termux:Boot** em **Não otimizar**.

## 2. Pôr o painel no telemóvel

**Opção A: com o git** (o mais simples para quem vem do GitHub). No Termux:

```sh
git clone https://github.com/O_TEU_UTILIZADOR/painel-maze-comet
cd painel-maze-comet
```

Para atualizar mais tarde não precisas do Termux. O painel vê uma vez por dia se há uma versão nova no GitHub e mostra
um ponto azul na roda dentada. Em **Definições → Painel**, toca em **Atualizar**: o painel instala a versão nova e
reinicia-se sozinho. Também dá com `git pull`.

**Opção B: copiar só o `painel.py` a partir do PC** (ver secção 9).

## 3. Primeiro arranque

```sh
python painel.py
```

Na primeira vez cria o `config.json`, que é onde fica a tua configuração. Deixa-o a correr e passa ao passo seguinte. A
configuração das secções 7 e 8 faz-se noutra sessão do Termux: desliza do lado esquerdo do ecrã e escolhe *New session*.

## 4. Abrir o painel no Chrome em ecrã inteiro

1. No Chrome, abre `http://localhost:8080`.
2. No menu (⋮), escolhe **Adicionar ao ecrã principal**.
3. Abre o painel a partir desse ícone: assim não aparecem as barras do Chrome.
4. Toca uma vez no relógio para pôr o painel em ecrã inteiro, deitado.

## 5. App Painel Ecrã (apagar e acender o ecrã, brilho)

1. Copia o [`app/painel-ecra.apk`](app/painel-ecra.apk) para o telemóvel e abre-o.
   - O Android vai pedir para permitir **fontes desconhecidas**: no Android 7 está em *Definições → Segurança*.
2. Abre a app **Painel Ecrã** e toca em:
   - **Dar permissão de administrador**: só é usada para apagar o ecrã;
   - **Dar permissão para mudar o brilho**.
3. Usa os dois botões **Testar** da app para confirmar.
4. Em *Definições → Segurança → Bloqueio de ecrã*, escolhe **Nenhum** ou **Deslizar**. Com PIN ou padrão, a app não
   consegue voltar a acender o painel.
5. Teste a partir do Termux:

   ```sh
   python painel.py --ecra teste
   ```

   O ecrã deve apagar ao fim de 5 s e voltar a acender 10 s depois.

> Para desinstalar a app: primeiro tira-lhe a permissão de administrador em *Definições → Segurança →
> Administradores do dispositivo*.

## 6. Arranque automático

```sh
python painel.py --arranque
```

Isto cria `~/.termux/boot/painel.sh`. Abre a app **Termux:Boot** uma vez e reinicia o telemóvel para testar.

Quando o telemóvel liga, este script:
- impede o Android de adormecer o Termux;
- arranca o servidor SSH (para as atualizações);
- arranca o painel;
- abre o painel no ecrã.

O registo fica em `~/painel-maze-comet/painel.log` (vê-o com `tail -f painel.log`).

## 7. Configurar cada parte

**Quase tudo se muda no próprio painel**: toca na **roda dentada** ao lado do nome do mês. Aí estão:
- os horários do ecrã e o brilho;
- a placa de rede do PC e a localidade do tempo;
- o utilizador do GitHub e as equipas de futebol;
- os tempos do calendário e dos despertadores.

Fica guardado logo, sem reiniciar. As alterações só se podem fazer no próprio telemóvel.

Pelo **Termux** ficam só as coisas secretas (o endereço do calendário e o token do GitHub) e os testes. Os comandos
correm-se dentro da pasta do painel.

### Google Calendar
1. No **computador**, abre o Google Calendar.
2. Vai a *Definições → (o teu calendário) → Integrar calendário* e copia o **Endereço secreto no formato iCal**.
3. No telemóvel, corre isto e cola o endereço:

   ```sh
   python painel.py --calendario
   ```

Podes ligar vários calendários. Se correres o mesmo comando outra vez, mostra os que tens e deixa apagar
(`apagar 2`). O endereço é **secreto**: fica só no `config.json`, no telemóvel.

### Tempo
```sh
python painel.py --tempo "Porto"
```

### Computador (ver se está ligado e ligá-lo)
1. No PC (Windows), corre `ipconfig /all` e procura o **Endereço físico** da placa de rede com cabo, por exemplo
   `AA-BB-CC-DD-EE-FF`.
2. No telemóvel:
   ```sh
   python painel.py --ligar AA:BB:CC:DD:EE:FF   # guarda o endereço (e envia já o sinal para ligar)
   python painel.py --testar                    # com o PC ligado: encontra-o na rede e guarda o IP
   ```

Se o IP do PC mudar, o painel volta a encontrá-lo pelo endereço físico.

### GitHub
```sh
python painel.py --github o_teu_utilizador
python painel.py --github token      # opcional: um token só de leitura (usa a API oficial)
python painel.py --github apagar
```

### Futebol
- Por omissão segue o **FC Porto** e **Portugal**.
- Nas **Definições** podes desligar uma equipa, juntar outra (até 6) e escolher as competições.
- Para juntar uma equipa precisas do **número dela na ESPN**. Aparece no endereço da página da equipa em espn.com,
  por exemplo `.../team/_/id/437/...` para o FC Porto. Depois escolhes as competições onde ela joga.

Para testar um dia:
```sh
python painel.py --futebol              # jogos de hoje
python painel.py --futebol 2026-12-13   # jogos de um dia concreto
```

### Despertadores
Criam-se no próprio painel, no botão do relógio. Para ouvir o som e acertar o volume:
```sh
python painel.py --alarme teste
```

- O som usa o **volume de multimédia** do telemóvel.
- Se ninguém o parar, o despertador cala-se ao fim de 10 min.
- O tempo do **Adiar** é `soneca_min` no `config.json` (5 min).

### Horários do ecrã e brilho
```sh
python painel.py --noite 23:30 07:30    # à noite, apaga o ecrã se o PC estiver desligado (ou: --noite desligar)
python painel.py --dia 08:00 17:00      # o mesmo de dia                                    (ou: --dia desligar)
python painel.py --tarde 21:00 20       # a partir das 21:00 o brilho desce até 20 %        (ou: --tarde desligar)
python painel.py --brilho 30            # muda o brilho agora, para testar (0-100 ou auto)
```

Estes horários também se mudam nas Definições do painel. Todas as opções estão também no `config.json`; vê o
[`config.exemplo.json`](config.exemplo.json).

## 8. Preparar o PC para ligar pela rede (Wake-on-LAN)

Só é preciso para o botão **Ligar**. O PC tem de estar ligado à rede **por cabo**.

**Na BIOS/UEFI** (os nomes mudam de marca para marca):
- ativa **Wake on LAN**, **S5 LAN Wake Up** ou **Power On by PCI-E**;
- se existir **ErP/EuP**, desativa-o (corta a energia à placa de rede).

**No Windows:**
1. *Gestor de dispositivos → Adaptadores de rede →* (a placa com cabo) *→ Propriedades → Avançadas*:
   - **Wake on Magic Packet** → Ativado;
   - **Shutdown Wake-On-Lan** → Ativado (placas Realtek);
   - se houver o separador *Gestão de energia*, marca **Permitir que este dispositivo reative o computador**.
2. *Painel de Controlo → Opções de energia → Escolher a função dos botões de energia*: desativa
   **Ativar arranque rápido**.

Teste: encerra o PC e corre `python painel.py --ligar` no telemóvel.

## 9. Atualizar o painel a partir do PC

No Termux, uma vez:
```sh
passwd     # escolhe uma palavra-passe
whoami     # o teu utilizador (algo como u0_a123)
sshd       # arranca o servidor SSH (porta 8022); o arranque automático já o faz
```

O IP do telemóvel está nas definições de Wi-Fi. No PowerShell do Windows:
```powershell
scp -P 8022 "$env:USERPROFILE\Downloads\painel.py" UTILIZADOR@IP_DO_TELEMOVEL:~/painel-maze-comet/
```

O painel vê que o ficheiro mudou e reinicia-se sozinho; a página recarrega também sozinha.

Se instalaste assim, só com o `painel.py`, podes escrever o repositório (`utilizador/nome`) em **Definições → Painel →
Repositório**. A partir daí, o painel avisa quando houver uma versão nova no GitHub e instala-a com um toque. A versão
anterior fica guardada em `painel.py.anterior`.

---

## Ficheiros que o painel cria no telemóvel

| Ficheiro | O que tem |
|---|---|
| `config.json` | a tua configuração, **incluindo endereços secretos e tokens** |
| `calendario_cache.json` | cópia dos eventos (para mostrar a agenda logo ao arrancar, mesmo sem internet) |
| `github_foto.img` | a foto de perfil do GitHub |
| `alarme_1/2/3.wav` | o som do despertador (criado na primeira vez) |
| `painel.log` | o registo |

Estão todos no [`.gitignore`](.gitignore). **Nunca partilhes o `config.json`.**

## Segurança e privacidade

- O painel só aceita ligações do **próprio telemóvel** (`"aberto_na_rede": false`). Ninguém na tua rede o consegue abrir.
- Os endereços do calendário e os tokens ficam só no telemóvel, no `config.json`. Os comandos mostram-nos meio tapados.
- O SSH do Termux fica protegido pela palavra-passe que escolheste com `passwd`.

## Resolução de problemas

| Problema | O que fazer |
|---|---|
| `scp`: *Connection refused* | o `sshd` não está a correr: abre o Termux e corre `sshd` |
| O painel para sozinho passado um tempo | põe o Termux e o Termux:Boot em **Não otimizar** na bateria |
| O ecrã não apaga/acende | corre `python painel.py --ecra teste` e confirma as permissões na app Painel Ecrã |
| O ecrã acende mas fica no bloqueio | tira o PIN/padrão do bloqueio de ecrã (secção 5) |
| O PC aparece sempre desligado | `python painel.py --testar` com o PC ligado; confirma que estão na mesma rede |
| O botão Ligar não liga o PC | revê a secção 8 (BIOS, Windows e arranque rápido) |
| O despertador não faz som | `pkg install play-audio`, `python painel.py --alarme teste` e sobe o volume de multimédia |
| A agenda diz "Liga o Google Calendar" | `python painel.py --calendario` |

## Limitações

- **Desenhado para 720 × 360** (Maze Comet deitado). Também está ajustado para 720 × 290 e funciona ao alto, mas
  noutros ecrãs pode precisar de afinação.
- **Ver se o PC está ligado** usa a tabela de vizinhos da rede (ARP). A partir do **Android 10** as apps deixaram de a
  poder ler. Nesses telemóveis o painel não sabe se o PC está ligado e o ecrã segue só os horários. O botão Ligar
  continua a funcionar.
- **Futebol**: usa dados públicos da ESPN, que não são um serviço oficial e podem mudar. A Taça da Liga não aparece.
- **Despertadores**: só tocam se o painel estiver a correr no Termux. Não substituem o despertador do telemóvel nos dias
  em que não podes mesmo falhar.

## Compilar a app Painel Ecrã (opcional)

O código está em [`app/`](app/). Para compilar num Linux (Debian/Ubuntu) com `aapt`, `android-sdk-platform-23`,
`dalvik-exchange`, `zipalign`, `apksigner` e um JDK:

```sh
cd app && ./build.sh
```

Na primeira vez cria uma chave de assinatura (`app/chave.jks`). Guarda-a bem e **não a publiques**: o
[`.gitignore`](.gitignore) já a deixa de fora. Para instalar uma versão nova por cima da antiga, a APK tem de ser
assinada com a mesma chave.

## Licença

O código deste projeto está sob a licença **MIT** (ver [`LICENSE`](LICENSE)): podes usá-lo, mudá-lo e partilhá-lo,
desde que mantenhas o aviso de copyright e a licença.

## Créditos e licenças de terceiros

- **Letra**: [Google Sans Flex](https://github.com/googlefonts/googlesans-flex), SIL Open Font License 1.1 (vai dentro do
  `painel.py`; a licença está em [`licencas/GoogleSansFlex-OFL.txt`](licencas/GoogleSansFlex-OFL.txt)).
- **Ícones**: desenhos dos [Material Icons](https://github.com/google/material-design-icons) da Google
  (Apache License 2.0).
- **Dados do tempo**: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
- **Futebol**: dados públicos da ESPN. **Agenda**: Google Calendar (iCal). **Contribuições**: GitHub.
