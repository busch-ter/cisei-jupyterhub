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

      // Reconhecer os formatos anterior e multilingue.
      const initializationCells: number[] = [];

      const normalizedSource = (cell: any): string => {
        if (!cell || cell.model.type !== 'code') {
          return '';
        }

        return cell.model.sharedModel
          .getSource()
          .replace(/\s+/g, ' ')
          .trim();
      };

      const legacyExpected =
        'from cisei_scenario_sdk.notebook_app import planning_app ' +
        'planning_app.launch()';

      const introExpected =
        'from cisei_scenario_sdk.notebook_app.notebook_intro ' +
        'import launch_intro intro = launch_intro("planner")';

      const multilingualExpected =
        'from cisei_scenario_sdk.notebook_app import planning_app ' +
        'planning_app.launch(intro=intro)';

      const firstCodeIndex = notebook.widgets.findIndex(
        (cell: any) => cell.model.type === 'code'
      );

      if (firstCodeIndex < 0) {
        throw new Error('Celula de inicializacao nao encontrada.');
      }

      const source = normalizedSource(
        notebook.widgets[firstCodeIndex]
      );

      if (source === legacyExpected) {

        initializationCells.push(firstCodeIndex);

        console.info('[CISEI] Notebook no formato anterior.');

      } else if (
        firstCodeIndex === 0 &&
        source === introExpected &&
        normalizedSource(notebook.widgets[1]) === multilingualExpected
      ) {

        initializationCells.push(0, 1);

        console.info('[CISEI] Notebook no formato multilingue.');

      } else {

        throw new Error('Celulas de inicializacao inesperadas.');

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

      // Executar somente as celulas de inicializacao.
      for (const index of initializationCells) {

        notebook.deselectAll();
        notebook.activeCellIndex = index;

        const succeeded = await NotebookActions.run(
          notebook,
          panel.sessionContext
        );

        if (!succeeded) {
          throw new Error(
            'Falha na celula de inicializacao: ' + (index + 1)
          );
        }

        console.info(
          '[CISEI] Celula de inicializacao executada:',
          index + 1
        );

      }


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


    // Language changes are scoped to the active Planner notebook.
    // This bridge never executes cells or calls planning services.

    let languageObserver: MutationObserver | null = null;
    let languagePanel: any = null;

    const deliveredLanguages = new WeakMap<
      HTMLIFrameElement, string
    >();

    const observedFrames = new WeakSet<HTMLIFrameElement>();

    const syncPlannerLanguage = (): void => {

      const panel = languagePanel;

      if (!panel || app.shell.currentWidget !== panel) {
        return;
      }

      const signals = panel.node.querySelectorAll(
        '[data-cisei-language][data-cisei-notebook-kind="planner"]'
      );

      const signal = signals.length
        ? signals[signals.length - 1]
        : null;

      const language = signal?.getAttribute(
        'data-cisei-language'
      ) || '';

      if (!['pt', 'en', 'es'].includes(language)) {
        return;
      }

      const frames = panel.node.querySelectorAll(
        'iframe[data-cisei-view]'
      ) as NodeListOf<HTMLIFrameElement>;

      for (const frame of Array.from(frames)) {

        const viewId = frame.getAttribute(
          'data-cisei-view'
        ) || '';

        if (!/^[a-f0-9]{32}$/.test(viewId)) {
          continue;
        }

        if (
          !frame.hasAttribute('srcdoc') ||
          frame.getAttribute('sandbox') !== 'allow-scripts'
        ) {
          continue;
        }

        if (!observedFrames.has(frame)) {

          observedFrames.add(frame);

          frame.addEventListener('load', () => {
            deliveredLanguages.delete(frame);
            syncPlannerLanguage();
          });
        }

        if (
          deliveredLanguages.get(frame) === language ||
          !frame.contentWindow
        ) {
          continue;
        }

        // Sandboxed srcdoc documents have an opaque origin.
        // Only the language and view identifier are transmitted.
        frame.contentWindow.postMessage(
          {
            type: 'cisei:set-language',
            view_id: viewId,
            language
          },
          '*'
        );

        deliveredLanguages.set(frame, language);
      }
    };

    const connectPlannerLanguage = (): void => {

      languageObserver?.disconnect();
      languageObserver = null;
      languagePanel = null;

      const panel = app.shell.currentWidget as any;

      if (
        !panel ||
        panel.context?.path !== NOTEBOOK ||
        !panel.node
      ) {
        return;
      }

      languagePanel = panel;

      languageObserver = new MutationObserver(() => {
        syncPlannerLanguage();
      });

      languageObserver.observe(panel.node, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: [
          'data-cisei-language',
          'data-cisei-view',
          'srcdoc'
        ]
      });

      syncPlannerLanguage();
    };

    void app.restored.then(() => {

      app.shell.currentChanged?.connect(() => {
        connectPlannerLanguage();
      });

      connectPlannerLanguage();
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
