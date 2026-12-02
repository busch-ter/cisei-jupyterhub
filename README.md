# CISEI JupyterHub

Infraestrutura JupyterHub e JupyterLab da plataforma
CISEI de planejamento de redes de comunicacao.

## Repositorio oficial

https://github.com/busch-ter/cisei-jupyterhub

Diretorio oficial na VM DEV:

    /home/ciseiadmin/JupyterHub

## Estrutura

    config/                 Configuracao e gerenciamento do Hub
    images/singleuser/      Imagem base e provisionamento
    jupyterlab-extension/   Codigo-fonte da extensao CISEI
    sdk-distribution/       Instalador, versoes e constraints
    scripts/                Automacao de construcao
    Dockerfile.hub          Imagem do JupyterHub
    compose.prod.yaml       Compose operacional atual do DEV
    compose.sdk-update.yaml Complemento de distribuicao dos SDKs

Apesar do nome compose.prod.yaml, este arquivo integra
a configuracao atualmente utilizada na VM DEV.

## Componentes validados em 02/12/2026

- JupyterHub: 5.4.5
- Single-user base: JupyterHub 5.4.3
- JupyterLab: 4.5.6
- Extensao CISEI JupyterLab: 0.1.1
- Scenario SDK: 0.1.3.dev21
- Planning SDK: 0.1.36
- Features SDK: 0.1.1

## Construcao das imagens

    ./scripts/build_images.sh

Imagens resultantes:

    cisei/jupyterhub:reconstructed
    cisei/singleuser:base
    cisei/jupyterlab-extension-builder:reconstructed
    cisei/singleuser:workspace-reconstructed

A construcao nao substitui automaticamente os containers
operacionais.

## Distribuicao dos SDKs

Os wheels sao mantidos externamente em:

    /opt/cisei/wheels

O repositorio contem:

- requirements-sdk.txt
- constraints.txt
- versions.json
- update_user_sdks.py
- wheels.sha256

Validacao dos wheels oficiais:

    cd /opt/cisei/wheels
    sha256sum -c /home/ciseiadmin/JupyterHub/sdk-distribution/wheels.sha256

A instalacao automatica utiliza --no-index e requer
a disponibilidade local das dependencias necessarias.

Os wheels e suas dependencias devem ser disponibilizados
separadamente em uma nova implantacao.

## Provisionamento

O inicializador instala a estrutura oficial:

    /home/jovyan/work/cisei_workspace/

Incluindo projetos de exemplo e os notebooks:

    CISEI_Scenario_Builder.ipynb
    CISEI_Planning_and_link_inspection.ipynb

O provisionamento depende do acesso ao network-service:

    http://cisei-planning-stack-network-service-1:8080

Rede Docker utilizada no DEV:

    cisei-planning-stack_cisei-internal

## Atualizacao automatica

O JupyterHub gerencia imagens compartilhadas com as
versoes oficiais dos SDKs.

A substituicao de containers single-user desatualizados
ocorre durante uma nova inicializacao pelo Hub.

As montagens persistentes devem ser verificadas e
integralmente preservadas durante qualquer substituicao.

## Seguranca

As credenciais devem permanecer em:

    secrets/jupyterhub.env

Utilizar .env.example como referencia.

Nao versionar:

- Credenciais
- Banco de dados e runtime do Hub
- Backups
- Dados e volumes dos usuarios
- Wheels
- Artefatos compilados
- Arquivos temporarios

## Validacao

Em 02/12/2026 foram validados:

- Reconstrucao das quatro imagens Docker.
- Compilacao da extensao JupyterLab.
- Instalacao dos SDKs oficiais.
- Consistencia das dependencias.
- Importacao das bibliotecas geoespaciais.
- Provisionamento como jovyan.
- Instalacao de 15 projetos de exemplo.
- Instalacao dos dois notebooks oficiais.

Os testes utilizaram containers descartaveis,
sem montar volumes persistentes dos usuarios.

## Implantacao

A reconstrucao foi validada no DEV.

A ativacao das imagens reconstruidas, autenticacao OAuth,
navegacao pelo navegador e substituicao automatica de
single-users ainda requerem validacao operacional.

A reproducao em PROD exige configuracao especifica
de credenciais, caminhos, redes e montagens.

A construcao nao garante imagens identicas byte a byte,
pois existem dependencias externas nao integralmente
fixadas por versao ou digest.

Nunca executar docker compose down -v, docker volume prune
ou remover volumes persistentes dos usuarios.
