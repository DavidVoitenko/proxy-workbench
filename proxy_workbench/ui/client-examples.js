(() => {
  'use strict';
  const root = document.getElementById('client-examples');
  if (!root) return;

  // Copy only static Python. Never interpolate listener credentials, URLs
  // from settings or an API key into the DOM or clipboard.
  function node(tag, className, ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }

  function recipe(title, steps, code, result, problem) {
    const copy = node('button', 'button light chip', uiLabel('clients.copyPython'));
    copy.type = 'button';
    const status = node('span', 'hint');
    status.setAttribute('role', 'status');
    copy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(code);
        status.textContent = uiLabel('personal.copied');
      } catch {
        status.textContent = uiLabel('clients.selectAndCopyTheCodeManually');
      }
    });
    return node('details', 'advanced-accordion',
      node('summary', '', title),
      node('ol', '', ...steps.map(step => node('li', '', step))),
      node('div', 'code-snippet-box', node('pre', '', node('code', '', code))),
      node('div', 'imp-counters', copy, status),
      node('p', '', result), node('p', 'hint', problem));
  }

  function render() {
    root.replaceChildren(node('h2', '', uiLabel('clients.pythonAndTheLocalGateway')),
      node('p', 'hint', uiLabel('clients.usePython311WithThis')),
      recipe(uiLabel('clients.checkTheLocalPool'), [
        uiLabel('clients.startTheGatewayInProxyWorkbench'),
        uiLabel('clients.checkItsPortAndPasswordSettings'),
        uiLabel('clients.runTheSnippetInPython'),
      ], 'from proxy_workbench.clients import check_gateway\nprint(check_gateway())',
      uiLabel('clients.youShouldSeeAPositiveNumber'),
      uiLabel('clients.ifThePoolIsEmptyRun')),
      recipe(uiLabel('clients.createARequestsSession'), [
        uiLabel('clients.installRequestsInYourPythonEnvironment'),
        uiLabel('clients.checkThePoolUsingTheFirst'),
        uiLabel('clients.runThisCodeAndUseSession'),
      ], 'from proxy_workbench.clients import requests_session\nwith requests_session() as session:\n    print(session.proxies["https"])',
      uiLabel('clients.theSessionPrintsTheLocalGateway'),
      uiLabel('clients.ifTheImportFailsCheckWhich')),
      recipe(uiLabel('clients.createAnHttpxClient'), [
        uiLabel('clients.activateTheProjectEnvironment'),
        uiLabel('clients.checkTheLocalPool2'),
        uiLabel('clients.runThisCodeAndUseClient'),
      ], 'from proxy_workbench.clients import httpx_client\nwith httpx_client() as client:\n    print("HTTPX ready")',
      uiLabel('clients.httpxReadyConfirmsClientCreationNo'),
      uiLabel('clients.forAnAuthenticationErrorCheckThe')),
      recipe(uiLabel('clients.launchChromiumWithPlaywright'), [
        uiLabel('clients.installPlaywrightAndItsChromiumBrowser'),
        uiLabel('clients.checkTheLocalPool2'),
        uiLabel('clients.runTheExampleInASynchronous'),
      ], 'from playwright.sync_api import sync_playwright\nfrom proxy_workbench.clients import launch_chromium\nwith sync_playwright() as pw:\n    browser = launch_chromium(pw)\n    try:\n        print(browser.version)\n    finally:\n        browser.close()',
      uiLabel('clients.chromiumStartsInTheBackgroundPrints'),
      uiLabel('clients.ifChromiumIsMissingRunPython')),
      recipe(uiLabel('clients.connectAScrapyProject'), [
        uiLabel('clients.checkThePoolInTheScrapy'),
        uiLabel('clients.appendTheSnippetToYourProject'),
        uiLabel('clients.runYourExistingSpiderAgainstA'),
      ], 'DOWNLOADER_MIDDLEWARES = {\n    **globals().get("DOWNLOADER_MIDDLEWARES", {}),\n    "proxy_workbench.gateway.client_adapters.ScrapyGatewayMiddleware": 760,\n}',
      uiLabel('clients.requestsUseTheLocalGatewayAutomatic'),
      uiLabel('clients.checkForAnotherMiddlewareThatChanges')));
  }
  document.addEventListener('pwb:language', render);
  render();
})();
