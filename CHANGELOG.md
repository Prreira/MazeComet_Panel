# Registo de alterações

O número da versão instalada aparece no painel, em **Definições → Painel → Versão instalada**.

## 1.1 — 19/12/2026

### Novidades
- **Definições no próprio painel** (roda dentada ao lado do nome do mês): horários do ecrã, brilho, placa de rede do
  PC, localidade do tempo, calendário, utilizador do GitHub, futebol e despertadores, sem abrir o Termux. Fica tudo
  guardado logo, sem reiniciar.
- **Escolher os botões**: em Definições → Botões escolhes quais aparecem e por que ordem. Com o botão do GitHub
  escondido, o painel deixa de ir buscar os dados ao GitHub.
- **Atualizações pelo GitHub**: o painel vê uma vez por dia se há uma versão nova, mostra um ponto azul na roda
  dentada e instala-a com um toque (Definições → Painel → Atualizar). Funciona com `git clone` ou, para quem copiou só
  o `painel.py`, escrevendo o repositório nas Definições. A versão anterior fica guardada em `painel.py.anterior`.
- **Equipas de futebol nas Definições**: ligar ou desligar cada equipa, juntar outras (até 6) e escolher as
  competições.

### Mudanças
- O botão de atualizar saiu do cabeçalho do mês e passou para **Definições → Painel → Atualizar os dados**.
- Ao tocar num dia do calendário, os eventos desse dia aparecem **no lugar dos próximos eventos**, com o relógio
  sempre à vista. Já não há X: volta-se aos próximos eventos tocando outra vez no dia ou esperando 1 minuto.
- O **computador** aparece no lugar dos próximos eventos, em vez de tapar o calendário. Nos dias sem jogo ocupa o
  espaço todo; nos dias de jogo fica por baixo do jogo.

## 1.0 — 18/12/2026

Primeira versão publicada.

- Relógio grande em duas linhas, no estilo do Pixel (Material 3), tema escuro com azul de destaque.
- Agenda do Google Calendar (um ou mais calendários): mês com pontos, próximos eventos numa lista compacta e os
  eventos de cada dia.
- Tempo atual (Open-Meteo).
- Futebol em direto (ESPN) para o FC Porto e a Seleção: resultado, minuto e aviso de golo segundos depois.
- Computador: ver pela rede se está ligado e ligá-lo à distância (Wake-on-LAN).
- GitHub: gráfico de contribuições, dias seguidos e foto de perfil no botão.
- Despertadores com som pelo Termux (`play-audio`), a subir de volume, com Adiar e Parar.
- App **Painel Ecrã**: apaga o ecrã à noite e de dia quando o PC está desligado, acende-o quando o PC liga ou toca um
  despertador, e baixa o brilho ao fim do dia.
- Arranque automático com o Termux:Boot e reinício sozinho quando o `painel.py` é atualizado.
