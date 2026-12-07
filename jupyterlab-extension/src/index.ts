import { NotebookActions } from '@jupyterlab/notebook';
import {
  JupyterFrontEnd,
  JupyterFrontEndPlugin
} from '@jupyterlab/application';

import {
  IDefaultFileBrowser
} from '@jupyterlab/filebrowser';

import {
  PageConfig
} from '@jupyterlab/coreutils';

const NOTEBOOK =
  'cisei_workspace/notebooks/' +
  'CISEI_Planning_and_link_inspection.ipynb';

const PROJECTS = 'cisei_workspace/projects';

const plugin: JupyterFrontEndPlugin<void> = {
  id: 'cisei-jupyterlab:workflow',
  autoStart: true,
  requires: [IDefaultFileBrowser],

  activate: (
    app: JupyterFrontEnd,
    browser: IDefaultFileBrowser
  ): void => {

    const openPlanner = async (project: string): Promise<void> => {

      if (
        !/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(project) ||
        project.includes('..')
      ) {
        throw new Error('Nome de projeto invalido.');
      }

      const directory = `${PROJECTS}/${project}`;

      await app.serviceManager.contents.get(
        directory,
        { content: false }
      );

      const panel = await app.commands.execute('docmanager:open', {
        path: NOTEBOOK,
        factory: 'Notebook',
        dontShowBrowser: true
      });

      if (panel?.context?.ready) {
        await panel.context.ready;
      }

      if (panel?.revealed) {
        await panel.revealed;
      }

      await browser.model.restored;

      
      if (!panel?.content?.widgets || !panel?.sessionContext) {
        throw new Error('Painel do planejador indisponivel.');
      }

      const notebook = panel.content;

      const firstCodeIndex = notebook.widgets.findIndex(
        (cell: any) => cell.model.type === 'code'
      );

      if (firstCodeIndex < 0) {
        throw new Error('Celula de inicializacao nao encontrada.');
      }

      const source: string = notebook.widgets[
        firstCodeIndex
      ].model.sharedModel.getSource();

      const expected =
        'from cisei_scenario_sdk.notebook_app import planning_app ' +
        'planning_app.launch()';

      if (source.replace(/\s+/g, ' ').trim() !== expected) {
        throw new Error('Celula de inicializacao inesperada.');
      }

      await panel.sessionContext.ready;

      // Nunca interromper um planejamento em andamento.
      const kernel = panel.sessionContext.session?.kernel;

      if (!kernel) {
        throw new Error('Kernel do planejador indisponivel.');
      }

      if (kernel.status !== 'idle') {
        throw new Error(
          'O kernel do planejador nao esta disponivel: ' +
          kernel.status
        );
      }

      // Eliminar variaveis e estado do projeto anterior.
      console.info('[CISEI] Reiniciando kernel do planejador.');

      await kernel.restart();

      // Eliminar mapas, tabelas e demais saidas anteriores.
      NotebookActions.clearAllOutputs(notebook);

      // Persistir o notebook sem as saidas antigas.
      await panel.context.save();

      console.info('[CISEI] Notebook de planejamento limpo.');

      notebook.deselectAll();
      notebook.activeCellIndex = firstCodeIndex;

      await NotebookActions.run(
        notebook,
        panel.sessionContext
      );


      await browser.model.cd('/' + directory);

      app.shell.activateById(browser.id);

      console.info('[CISEI] Projeto ativo:', project);
    };

    app.commands.addCommand('cisei:open-planner', {
      label: 'Abrir planejador CISEI',

      execute: async args => {
        await openPlanner(String(args['project'] ?? ''));
      }
    });

    let scenarioObserver: MutationObserver | null = null;
    let lastScenarioDirectory: string | null = null;
    let navigationGeneration = 0;
    const handledPlannerRequests = new Set<string>();

    const positionScenarioBuilder = async (): Promise<void> => {
      const generation = ++navigationGeneration;

      scenarioObserver?.disconnect();
      scenarioObserver = null;
      lastScenarioDirectory = null;

      const panel = app.shell.currentWidget as any;

      const notebookPath: string =
        panel?.context?.path || '';

      const scenarioBuilderNotebooks = [
        'cisei_workspace/notebooks/CISEI_Scenario_Builder.ipynb',
        'cisei_workspace/notebooks/CISEI_Scenario_Builder_TEST.ipynb'
      ];

      if (!scenarioBuilderNotebooks.includes(notebookPath)) {
        return;
      }

      await panel.context.ready;
      await panel.revealed;
      await browser.model.restored;

      if (
        generation !== navigationGeneration ||
        app.shell.currentWidget !== panel
      ) {
        return;
      }

      const syncBrowser = async (): Promise<void> => {
        if (
          generation !== navigationGeneration ||
          app.shell.currentWidget !== panel
        ) {
          return;
        }

        const signals = panel.node.querySelectorAll(
          '[data-cisei-project]'
        );

        const signal = signals.length
          ? signals[signals.length - 1]
          : null;

        const project: string = signal?.getAttribute(
          'data-cisei-project'
        ) || '';

        if (
          project &&
          (
            project.startsWith('.') ||
            project.includes('/') ||
            project.includes(String.fromCharCode(92)) ||
            Array.from(project).some(c => c.charCodeAt(0) < 32)
          )
        ) {
          return;
        }

        const plannerRequest: string =
          signal?.getAttribute('data-cisei-open-planner') || '';

        if (
          project &&
          plannerRequest &&
          !handledPlannerRequests.has(plannerRequest)
        ) {
          handledPlannerRequests.add(plannerRequest);

          try {
            await app.commands.execute(
              'cisei:open-planner',
              {project}
            );
          } catch (error) {
            console.error(
              '[CISEI] Falha ao abrir planejador:',
              error
            );
          }

          return;
        }

        const directory = project
          ? PROJECTS + '/' + project
          : PROJECTS;

        if (directory === lastScenarioDirectory) {
          return;
        }

        lastScenarioDirectory = directory;

        try {
          await app.serviceManager.contents.get(
            directory,
            {content: false}
          );

          if (
            generation !== navigationGeneration ||
            app.shell.currentWidget !== panel ||
            lastScenarioDirectory !== directory
          ) {
            return;
          }

          await browser.model.cd('/' + directory);

          console.info(
            '[CISEI] Explorador sincronizado:',
            directory
          );
        } catch (error) {
          if (lastScenarioDirectory === directory) {
            lastScenarioDirectory = null;
          }

          console.error(
            '[CISEI] Falha na navegacao:',
            error
          );
        }
      };

      scenarioObserver = new MutationObserver(() => {
        void syncBrowser();
      });

      scenarioObserver.observe(panel.node, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: [
          'data-cisei-project',
          'data-cisei-open-planner'
        ]
      });

      await syncBrowser();
    };

    void app.restored.then(() => {
      app.shell.currentChanged?.connect(() => {
        void positionScenarioBuilder().catch(console.error);
      });

      void positionScenarioBuilder().catch(console.error);
    });

    void app.restored.then(async () => {

      const url = new URL(window.location.href);
      const project = url.searchParams.get('cisei_project');

      if (!project) {
        return;
      }

      try {
        await openPlanner(project);

        url.searchParams.delete('cisei_project');

        window.history.replaceState(
          window.history.state,
          '',
          url.toString()
        );

      } catch (error) {
        console.error('[CISEI] Falha ao abrir planejador:', error);
      }
    });

    console.info(
      '[CISEI] Extensao carregada:',
      PageConfig.getBaseUrl()
    );
  }
};

export default plugin;
