// SPDX-License-Identifier: AGPL-3.0-only
const pwbAdapter = self.PwbFirefoxAdapter.createAdapter();
const pwbRuntime = self.PwbRuntime.start(pwbAdapter);
self.__pwbRuntime = pwbRuntime;
