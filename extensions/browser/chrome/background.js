// SPDX-License-Identifier: AGPL-3.0-only
importScripts(
  'shared/constants.js',
  'shared/list.js',
  'shared/pac.js',
  'shared/countries.js',
  'shared/country-text.js',
  'shared/machine.js',
  'chrome/adapter.js',
  'shared/runtime.js'
);

const pwbAdapter = self.PwbChromeAdapter.createAdapter();
const pwbRuntime = self.PwbRuntime.start(pwbAdapter);
self.__pwbRuntime = pwbRuntime;
