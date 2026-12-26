# OpenOrion · International guide

[English](#english) · [Português (Brasil)](#português-brasil) · [Español](README.md)

---

## English

<div align="center">
<img src="docs/logo.png" width="96" alt="OpenOrion logo">

### Your AI assistant for Windows. Speak, and it gets things done on your PC.

**Free · MIT open source · Local-first · Windows 10/11**

[**Download ORION**](https://github.com/joakxx7/OpenOrion/releases/latest) · [Report an issue](https://github.com/joakxx7/OpenOrion/issues) · [User guide (Spanish)](GUIA.md) · [Architecture (Spanish)](ARQUITECTURA.md)

<img src="docs/inicio.png" width="860" alt="ORION desktop workspace with two monitors">
</div>

### What is OpenOrion?

ORION is the desktop assistant you install; OpenOrion is the open-source project behind it. Instead of only explaining how to complete a task, ORION is designed to take action, check the result and report what happened. You can speak or type your requests, and follow its progress on screen. The app and its detailed documentation are currently in Spanish.

- **Local-first:** run AI models with Ollama or llama.cpp. Local inference does not require a cloud account and can work offline. Optional compatible cloud models use your own API key and may incur provider costs.
- **Desktop workspace:** organize supported applications across monitors, save workspaces, find files, analyze PC memory and storage, and manage everyday tasks.
- **Voice and text:** call ORION by name, or type. Voice profiles and a local voice mixer are available. You can also use it from your phone on the same network.
- **Memory and learning:** review, correct or delete what ORION remembers. Teach it repeatable routines.
- **Control:** review task plans and permissions, inspect results and stop active work.

### What can I try?

The commands below are examples translated for readers; use the Spanish UI and Spanish prompts for the documented workflow.

| Task | Example |
|---|---|
| Desktop control | Open an application and move it to another monitor. |
| PC diagnostics | Ask which applications use the most RAM or how much storage remains. |
| Documents | Find a test document, summarize a PDF, or chart sample spreadsheet data. |
| Programming | Ask for a small Snake game; inspect its code and test the result. |
| Multi-step tasks | Organize a disposable folder; review the plan, the results and undo options. |
| Research | Find guidance on recording only a game in OBS, or public GitHub repositories. |
| Reminders and learning | Schedule a reminder or teach a repeatable routine. |
| Media creation | Optional local image/video tooling is experimental and installed separately. |

<img src="docs/chat.png" width="820" alt="ORION chat and code editor">
<img src="docs/plan.png" width="820" alt="Task plan before execution">
<img src="docs/permisos.png" width="820" alt="Permission controls">

*Official screenshots show sample requests and fictional data to illustrate the interface; they are not a live execution recording.*

### Installation and requirements

Download the installer from [GitHub Releases](https://github.com/joakxx7/OpenOrion/releases/latest). The setup program checks your system and suggests a model profile. Verify the published SHA-256 checksum before running it. The installer is currently unsigned, so Windows may warn you; only proceed if you trust the source and understand the risk.

| Local profile | Published baseline | Approximate download |
|---|---|---|
| Light | 8 GB RAM | 5 GB |
| Balanced | 16 GB RAM, or 6 GB GPU memory | 8–11 GB |
| Advanced | 16 GB RAM and 10 GB or more GPU memory | 11.5 GB |

These are model-profile recommendations, not universal minimum requirements. Smaller compatible models may need fewer resources; cloud inference shifts model computation away from your PC and needs internet access and an appropriate API key. Performance depends on your hardware and chosen model.

### Privacy, safety and limitations

Local conversations and memory are stored on your computer. Online requests and optional API models may send necessary information to external services; see [privacy documentation](GUIA.md#privacidad). Review permission settings and confirm sensitive operations only when you understand their effects. Use **Stop everything** or Ctrl + Shift + F12 to interrupt ORION. Never test destructive operations on irreplaceable data.

OpenOrion is an early-stage project by one developer, with AI-assisted development, tested mainly on Windows 10 with a Ryzen 7 5700X and RTX 3060 12 GB. The installer is unsigned and other configurations may behave differently. Independent testing and bug reports are especially welcome; use disposable files and keep backups.

### Help the project grow

If OpenOrion is useful or you want to follow its development, consider starring the repository. You can also contribute by testing it, opening an [issue](https://github.com/joakxx7/OpenOrion/issues) with your hardware, steps and actual outcome, or reading the [architecture](ARQUITECTURA.md) and suggesting improvements. Please omit credentials and private details from reports. For security issues, follow [SECURITY.md](SECURITY.md).

Inspired by [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) and [OpenUltron](https://github.com/codeWithNitish01/OpenUltron); independent and unaffiliated. See [credits](CREDITOS.md) and the [MIT license](LICENSE).

Created by [Joakxx7](https://github.com/joakxx7) · Jx7.

---

## Português (Brasil)

<div align="center">
<img src="docs/logo.png" width="96" alt="Logo do OpenOrion">

### Seu assistente de IA para Windows. Fale, e ele realiza tarefas no seu PC.

**Gratuito · Código aberto MIT · IA local · Windows 10/11**

[**Baixar ORION**](https://github.com/joakxx7/OpenOrion/releases/latest) · [Relatar um problema](https://github.com/joakxx7/OpenOrion/issues) · [Guia de uso (espanhol)](GUIA.md) · [Arquitetura (espanhol)](ARQUITECTURA.md)

<img src="docs/inicio.png" width="860" alt="Área de trabalho do ORION com dois monitores">
</div>

### O que é o OpenOrion?

ORION é o assistente que você instala; OpenOrion é o projeto de código aberto por trás dele. Em vez de apenas explicar como fazer uma tarefa, ele foi projetado para executar ações, verificar resultados e explicar o que aconteceu. Você pode falar ou digitar seus pedidos e acompanhar o progresso na tela. A interface e a documentação detalhada estão atualmente em espanhol.

- **IA local em primeiro lugar:** use modelos com Ollama ou llama.cpp. A inferência local não exige conta na nuvem e pode funcionar offline. Modelos de nuvem compatíveis são opcionais, usam sua própria chave de API e podem gerar custos do provedor.
- **Área de trabalho:** organize aplicativos compatíveis entre monitores, salve espaços de trabalho, encontre arquivos, consulte memória e armazenamento e gerencie tarefas do dia a dia.
- **Voz e texto:** chame ORION pelo nome ou digite. Há perfis de voz e um misturador local. Também é possível usar o celular na mesma rede.
- **Memória e aprendizado:** revise, corrija ou apague as informações lembradas e ensine rotinas repetíveis.
- **Controle:** revise planos e permissões, examine os resultados e interrompa tarefas em andamento.

### O que posso testar?

Os exemplos abaixo estão traduzidos para facilitar a leitura; use a interface e os comandos em espanhol para seguir o fluxo documentado.

| Tarefa | Exemplo |
|---|---|
| Controle do PC | Abra um aplicativo e mova-o para outro monitor. |
| Diagnóstico | Consulte quais programas usam mais RAM ou quanto espaço resta no disco. |
| Documentos | Encontre um arquivo de teste, resuma um PDF ou faça um gráfico com dados de exemplo. |
| Programação | Peça um jogo simples da cobrinha e confira o código e o teste. |
| Tarefas com várias etapas | Organize uma pasta descartável; confira o plano, o resultado e as opções de desfazer. |
| Pesquisa | Procure como gravar apenas um jogo no OBS ou encontre repositórios públicos no GitHub. |
| Lembretes e aprendizado | Crie um lembrete ou ensine uma rotina repetível. |
| Criação de mídia | Ferramentas locais opcionais de imagem e vídeo são experimentais e instaladas separadamente. |

<img src="docs/chat.png" width="820" alt="Chat e editor de código do ORION">
<img src="docs/plan.png" width="820" alt="Plano antes de executar uma tarefa">
<img src="docs/permisos.png" width="820" alt="Controle de permissões">

*As capturas oficiais usam pedidos de exemplo e dados fictícios para ilustrar a interface; não são uma gravação da execução ao vivo.*

### Instalação e requisitos

Baixe o instalador em [GitHub Releases](https://github.com/joakxx7/OpenOrion/releases/latest). O assistente de instalação verifica o computador e recomenda um perfil. Confira a soma SHA-256 publicada antes de executar. O instalador ainda não possui assinatura digital, portanto o Windows pode exibir um aviso; prossiga somente se confiar na origem e compreender o risco.

| Perfil local | Configuração de referência | Download aproximado |
|---|---|---|
| Leve | 8 GB de RAM | 5 GB |
| Equilibrado | 16 GB de RAM ou GPU com 6 GB | 8–11 GB |
| Avançado | 16 GB de RAM e GPU com 10 GB ou mais | 11,5 GB |

São recomendações dos perfis, não requisitos mínimos universais. Modelos menores compatíveis podem consumir menos recursos; a inferência na nuvem transfere o processamento para um serviço externo e precisa de internet e chave de API adequada. O desempenho depende do hardware e modelo selecionado.

### Privacidade, segurança e limitações

Conversas e memória locais ficam no computador. Pesquisas online e modelos de API opcionais podem enviar informações necessárias a serviços externos; veja a [documentação de privacidade](GUIA.md#privacidad). Revise as permissões e confirme operações sensíveis somente quando entender as consequências. Use **Parar tudo** ou Ctrl + Shift + F12 para interromper o assistente. Nunca teste ações destrutivas em arquivos insubstituíveis.

O OpenOrion está em fase inicial, desenvolvido por uma pessoa com auxílio de IA e testado principalmente no Windows 10, Ryzen 7 5700X e RTX 3060 de 12 GB. O instalador não é assinado e outras configurações podem apresentar falhas. Testes independentes são muito bem-vindos; use arquivos descartáveis e mantenha backups.

### Ajude o projeto a crescer

Se o OpenOrion for útil para você ou quiser acompanhar seu desenvolvimento, considere deixar uma estrela no repositório. Você também pode contribuir testando, abrindo uma [issue](https://github.com/joakxx7/OpenOrion/issues) com seu hardware, passos e resultados ou lendo a [arquitetura](ARQUITECTURA.md) para propor melhorias. Não inclua credenciais ou dados privados em relatórios. Caso encontre um problema de segurança, siga [SECURITY.md](SECURITY.md).

Inspirado por [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) e [OpenUltron](https://github.com/codeWithNitish01/OpenUltron); projeto independente, sem afiliação. Veja os [créditos](CREDITOS.md) e a [licença MIT](LICENSE).

Criado por [Joakxx7](https://github.com/joakxx7) · Jx7.
