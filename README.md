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
  Diz quem banir, quem pegar e qual build, bane e escolhe sozinho se você quiser,<br>
  mostra os 10 jogadores na tela de carregamento e abre o replay na hora exata de cada morte sua.
</p>

<p align="center">
  <img src="docs/demo.gif" alt="O Hydra em ação: fila, partida aceita, seleção de campeões, build e tela de carregamento" width="760">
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
      Cadastre os melhores monos de cada campeão e o Hydra calcula as runas, os itens e os feitiços que eles mais usam, a partir das partidas recentes deles. Com uma chave da API da Riot (opcional), ele lê até 100 partidas de cada mono. Se o inimigo for quase todo de um tipo de dano, entra um item de defesa como 3º item.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/partida.png" alt="Os dois times na tela de carregamento">
      <h3>Tela de carregamento: os 10 jogadores</h3>
      Assim que a partida começa a carregar, os dois times aparecem frente a frente por rota: elo e PDL, vitórias na temporada, partidas com o campeão, primeira vez no campeão, sequência de vitórias ou derrotas e quem joga em grupo. Em cima, um plano de jogo em até três frases. Ctrl+Tab mostra e esconde.
    </td>
    <td width="50%" valign="top">
      <p align="center"><img src="docs/pos-jogo.png" alt="Revisão das mortes no replay" width="260"></p>
      <h3>Revisão das mortes</h3>
      Depois da partida, a lista das suas mortes com o tempo e quem te matou. Um clique abre o replay oficial 15 segundos antes daquela morte.
    </td>
  </tr>
</table>

E mais:

- **Aceitar partida sozinho**, com alguns segundos de espera para você poder recusar.
- **Seleção automática**: deixe escolhido antes da fila com quem vai jogar e quem vai banir. Na sua vez, o Hydra marca o primeiro livre da lista e, se você quiser, confirma perto do fim do tempo.
- **Runas "Hydra - Runas"**: a página entra no cliente sozinha. Sem runas na sua build, usa as recomendadas pelo próprio cliente.
- **Atalho Ctrl+Tab** para mostrar e esconder o Hydra da seleção de campeões ao fim da partida, também em tela cheia.
- **Status no Discord**: seus amigos veem "Jogando Hydra" com a fase do draft e o campeão.
- **Seu histórico por matchup**: seu placar, KDA e farm por minuto contra cada campeão, preenchido também com as suas partidas antigas.
- **Visual Hydra no cliente**: o Hydra escolhe, entre os ícones e skins que você tem, os mais vermelhos e coloca o status "🔴 Hydra" no chat. Um clique volta tudo como era.
- **Encaixe no cliente**: a janela do Hydra gruda na lateral do cliente e acompanha quando ele se move.
- **Atualização automática**: quando sai versão nova, o Hydra avisa e se atualiza sozinho, conferindo a assinatura do arquivo.

<p align="center"><img src="docs/configuracoes.png" alt="Configurações do Hydra" width="640"></p>
<p align="center"><sub>As configurações ficam numa janela própria, em cinco abas: seleção de campeões, monos e matchups, durante a partida, Discord e visual, e sobre.</sub></p>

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

1. Baixe o **Hydra-windows.zip** da [última versão](https://github.com/screamfly/hydra/releases/latest).
2. Descompacte numa pasta só para o Hydra (por exemplo, `Documentos\Hydra`).
3. Abra o **Hydra.exe**. Não precisa instalar Python nem nada mais.

Com o cliente do LoL aberto, o Hydra conecta sozinho. As próximas versões chegam pelo próprio app: quando sair uma, aparece o aviso e um clique atualiza.

Se o Windows Defender reclamar do arquivo, é um alarme falso comum em programas novos e sem assinatura paga. O código está todo aqui no repositório.

<details>
<summary>Rodar pelo código, com Python</summary>

1. Instale o [Python 3.9 ou mais novo](https://www.python.org/downloads/) marcando **Add python.exe to PATH**.
2. Baixe o `hydra.zip` da última versão e descompacte.
3. Na pasta, rode:

```
py -m pip install pywebview
py hydra.py
```
</details>

## Primeiros passos

1. **⚙ › Seleção de campeões**: escolha com quem você vai jogar e quem vai banir, em ordem. Ligue banir, escolher e confirmar sozinho se quiser.
2. **⚙ › Monos e matchups**: cadastre 2 ou 3 monos do seu campeão principal e clique em **Atualizar builds dos monos**. Se tiver uma chave em [developer.riotgames.com](https://developer.riotgames.com/), cole em **Chave da Riot**: os monos passam a ler muito mais partidas. A chave fica só no seu PC.
3. **⚙ › Durante a partida**: confira o atalho e ligue a API de replay para a revisão de mortes.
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
| `publicar_versao.py` | Gera o `hydra.zip`, o `Hydra-windows.zip` e as assinaturas SHA-256 |
| `gerar_exe.bat` | Monta o `Hydra.exe` (pasta `dist\Hydra`) com o PyInstaller |

Abrir o `interface.html` direto no navegador mostra o **modo demonstração**, com dados de exemplo: dá para mexer no visual sem o jogo aberto. Use `#partida` no fim do endereço para ver a tela de carregamento e `#config` para as configurações.

Para lançar uma versão: mude `VERSAO` no `hydra.py` e crie uma release com a tag `vX.Y.Z`. O GitHub Actions monta e anexa os arquivos sozinho.

---

<sub>Hydra isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</sub>
