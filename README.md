<p align="center">
  <img src="docs/banner.png" alt="Hydra" width="100%">
</p>

<p align="center">
  <a href="https://github.com/screamfly/hydra/releases/latest"><img alt="Versão" src="https://img.shields.io/github/v/release/screamfly/hydra?label=vers%C3%A3o&color=d7263d&style=flat-square"></a>
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-1c1114?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-1c1114?style=flat-square">
  <img alt="Sem chave da Riot" src="https://img.shields.io/badge/chave%20da%20Riot-n%C3%A3o%20precisa-5ad08a?style=flat-square">
</p>

<p align="center">
  <b>O Hydra acompanha seu League of Legends do draft ao pós-jogo.</b><br>
  Diz quem banir, quem pegar e qual build, lê as duas composições, mostra quem são os 10 jogadores<br>
  e abre o replay na hora exata de cada morte sua.
</p>

<p align="center">
  <img src="docs/demo.gif" alt="O Hydra em ação: fila, partida encontrada, seleção de campeões e build" width="320">
</p>

---

## As três cabeças

Cada cabeça da hidra é uma decisão da seleção de campeões. No emblema, a cabeça da vez acende em vermelho e fica branca quando a decisão está feita.

| | O que o Hydra faz |
| --- | --- |
| **Banir** | Sugere a maior ameaça da sua lista que ainda está livre, pulando quem já foi banido e o que seu time está mostrando. |
| **Pegar** | Sugere o melhor pick contra o inimigo e para o que falta no seu time: dano mágico, linha de frente ou iniciação. |
| **Build** | Monta runas e itens, ajusta ao dano do time inimigo e manda tudo para o cliente quando você trava o campeão. |

## Funções

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/draft.png" alt="Seleção de campeões em janela larga">
      <h3>Seleção de campeões</h3>
      Na seleção, o Hydra abre largo: seu time e os inimigos à esquerda, o campeão sugerido com a nota Hydra no centro e a build à direita. A nota junta o matchup, o seu histórico, o que falta no time e em que fase do jogo o campeão fica forte.
    </td>
    <td width="50%" valign="top">
      <img src="docs/build.png" alt="Campeão travado e build dos monos">
      <h3>Build dos monos e build adaptativa</h3>
      Cadastre os melhores monos de cada campeão e o Hydra calcula as runas, os itens e os feitiços que eles mais usam, a partir das partidas recentes deles. Se o inimigo for quase todo de um tipo de dano, entra um item de defesa como 3º item.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/partida.png" alt="Plano de jogo e ficha dos jogadores">
      <h3>Plano de jogo e ficha dos 10 jogadores</h3>
      Quando a partida começa: elo, partidas com o campeão, primeira vez no campeão, fora da rota principal, sequência de vitórias ou derrotas e quem joga em grupo. Tudo resumido em até três frases de plano.
    </td>
    <td width="50%" valign="top">
      <img src="docs/pos-jogo.png" alt="Revisão das mortes no replay">
      <h3>Revisão das mortes</h3>
      Depois da partida, a lista das suas mortes com o tempo e quem te matou. Um clique abre o replay oficial 15 segundos antes daquela morte.
    </td>
  </tr>
</table>

E mais:

- **Aceitar partida sozinho**, com alguns segundos de espera para você poder recusar.
- **Seleção automática**: deixe escolhido antes da fila com quem vai jogar e quem vai banir. Na sua vez, o Hydra marca o primeiro livre da lista e, se você quiser, confirma perto do fim do tempo.
- **Runas "Hydra - Runas"**: a página entra no cliente sozinha. Sem runas na sua build, usa as recomendadas pelo próprio cliente.
- **Atalho Ctrl+Tab** para mostrar e esconder o Hydra da seleção de campeões ao fim da partida.
- **Seu histórico por matchup**: seu placar, KDA e farm por minuto contra cada campeão, preenchido também com as suas partidas antigas.
- **Visual Hydra no cliente**: o Hydra escolhe, entre os ícones e skins que você tem, os mais vermelhos e coloca o status "🔴 Hydra" no chat. Um clique volta tudo como era.
- **Encaixe no cliente**: a janela do Hydra gruda na lateral do cliente e acompanha quando ele se move.
- **Atualização automática**: quando sai versão nova, o Hydra avisa e se atualiza sozinho, conferindo a assinatura do arquivo.

<p align="center"><img src="docs/configuracoes.png" alt="Configurações do Hydra" width="640"></p>

## Seguro por escolha

O Hydra conversa com o LoL só pelos caminhos que o próprio jogo oferece no seu computador: a API local do cliente, a API da partida e a API de replay. É o mesmo tipo de acesso que apps conhecidos de LoL usam.

| O Hydra faz | O Hydra nunca faz |
| --- | --- |
| Lê a seleção de campeões e o histórico público pelo cliente | Ler a memória do jogo |
| Sugere ban, pick e build antes da partida | Jogar, mirar, usar habilidade ou Golpear por você |
| Manda runas e itens para o cliente quando você trava | Modificar arquivos do jogo ou injetar código no cliente |
| Abre replays pela API de replay oficial | Mostrar tempo de feitiços ou de objetivos durante a partida |

A única alteração em arquivo do LoL é opcional e oficial: ligar `EnableReplayApi` no `game.cfg` para a revisão de mortes, só quando você pedir, com cópia de segurança do arquivo original.

Nenhum programa de terceiros tem garantia oficial da Riot. O Hydra é feito para ficar dentro das regras, mas use por sua conta.

## Instalação

1. Instale o [Python 3.9 ou mais novo](https://www.python.org/downloads/). No instalador, marque **Add python.exe to PATH**.
2. Baixe a [última versão](https://github.com/screamfly/hydra/releases/latest) e descompacte numa pasta só para o Hydra.
3. Na barra de endereço dessa pasta, digite `cmd` e aperte Enter. No terminal:

```
py -m pip install pywebview
py hydra.py
```

Com o cliente do LoL aberto, o Hydra conecta sozinho. Um instalador `.exe` que dispensa o Python está a caminho.

## Primeiros passos

1. **Engrenagem ⚙ › Monos**: cadastre 2 ou 3 monos do seu campeão principal e clique em **Atualizar builds dos monos**.
2. **Engrenagem ⚙ › Replay**: clique em **Ligar API de replay** para a revisão de mortes funcionar.
3. **Seus bans, pool e dicas por matchup** ficam no `meus_matchups.json`. Abra pela engrenagem.
4. Entre na fila. O resto aparece sozinho.

## Seus dados ficam no seu PC

Configurações, histórico, monos e o registro de uso (`hydra.log`) ficam na pasta do Hydra e não são enviados para lugar nenhum. A única conexão com a internet é a consulta de versão nova no GitHub.

## Comunidade

Dúvidas, bugs e sugestões: [servidor do Hydra no Discord](https://discord.gg/fNArWKVAxn) e as [issues](https://github.com/screamfly/hydra/issues) deste repositório. Ao relatar um erro, anexe o `hydra.log`.

## Para quem desenvolve

| Arquivo | Para que serve |
| --- | --- |
| `hydra.py` | Conexão com o cliente, análises, importação e atualização |
| `interface.html` | A janela do Hydra (HTML, CSS e JavaScript, sem dependências) |
| `meus_matchups.json` | Exemplo de bans, pool, builds e dicas |
| `publicar_versao.py` | Gera o `hydra.zip` e a assinatura SHA-256 para uma versão nova |

Abrir o `interface.html` direto no navegador mostra o **modo demonstração**, com dados de exemplo: dá para mexer no visual sem o jogo aberto.

Para lançar uma versão: mude `VERSAO` no `hydra.py`, rode `py publicar_versao.py` e crie uma release com a tag `vX.Y.Z`, anexando `hydra.zip` e `hydra.zip.sha256`.

---

<sub>Hydra isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</sub>
