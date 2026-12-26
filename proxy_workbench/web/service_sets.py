"""Service catalog, pinned presets and saved sets."""
from __future__ import annotations

import re


# The user's own service sets.  A pinned set is a snapshot of definitions
# the catalog published once: later catalog updates must not change it silently,
# so the pin lives beside the user's other documents, not in the worker runtime.
SERVICE_SETS_FILE = 'gui-service-sets.json'
SERVICE_SET_LIMIT = 64
SERVICE_SET_PAGE = 200


class ServiceSetsMixin:
    # -- service catalog ---------------------------------------------
    #
    # The catalog is a shipped manifest with an id, a version, a maintainer and
    # a real pass condition per service.  A set is a combination of services
    # with a rule, and applying one writes a complete field inventory, so no
    # judge or threshold of the previous set survives the switch.

    def catalog(self, query=None):
        """Categories, services and sets, with search and multi-selection."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        query = query or {}
        one = lambda key, default='': str((query.get(key) or [default])[0] or default)
        try:
            catalog = self.service_catalog()
            found = servicecatalog.search_presets(
                catalog, one('q')[:100], one('category') or None, one('capability') or None)
        except servicecatalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        presets = [self.preset_view(catalog, preset) for preset in found]
        stored = self.service_sets.read()
        user_sets = stored.get('sets') or {}
        pinned = stored.get('pinned') or None
        sets = []
        for item in catalog.service_sets:
            try:
                snapshot = catalog.resolve(item.set_id).to_dict()
            except servicecatalog.CatalogError:
                continue
            sets.append(self.pinned_view(snapshot, applied=bool(pinned and pinned.get('set_id') == item.set_id)))
        for set_id, snapshot in sorted(user_sets.items()):
            sets.append(self.pinned_view(snapshot, applied=bool(pinned and pinned.get('set_id') == set_id)))
        selected = [key for key in str(one('selected') or '').split(',') if key]
        # The cost line is a preview: a service the catalog no longer lists is
        # left out of it instead of turning the whole catalog view into an error.
        known = [key for key in selected if key in catalog.preset_index]
        return dict(catalog=catalog.summary(),
                    presets=presets, total=len(presets), sets=sets,
                    pinned_id=(pinned or {}).get('set_id'),
                    pinned_digest=(pinned or {}).get('set_digest'),
                    selected=known,
                    combinations=list(servicecatalog.COMBINATION_IDS),
                    cost=servicecatalog.estimated_cost(
                        servicecatalog.select_presets(catalog, known)) if known else None)

    def service_catalog(self, path=None):
        """The validated manifest, loaded once per process: it cannot change."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        cached = self._service_catalog
        if cached is None:
            cached = self._service_catalog = servicecatalog.load_catalog(path)
        return cached

    @staticmethod
    def preset_view(catalog, preset):
        """One service as the interface shows it: what it proves and what it does not."""
        payload = preset.to_dict()
        payload['capability_title'] = catalog.capability(preset.capability).title_ru
        payload['probes'] = [dict(probe.to_dict(), pass_condition=probe.pass_condition_ru(),
                                  pass_condition_en=probe.pass_condition_en())
                             for probe in preset.probes]
        payload['in_sets'] = [item.set_id for item in catalog.service_sets
                              if preset.preset_id in item.preset_ids]
        return payload

    @staticmethod
    def pinned_view(snapshot, *, applied=False):
        """A user set or a catalog set in one shape, ready for the interface.

        ``id``/``title``/``digest`` are the same three names the catalog uses,
        so a saved set and a shipped set render through one code path.
        """
        presets = snapshot.get('presets')
        if isinstance(presets, dict):
            probes = sum(len((value or {}).get('probes') or []) for value in presets.values())
        else:
            probes = sum(len((value or {}).get('probes') or []) for value in (presets or []))
        return dict(id=snapshot.get('set_id'), title=snapshot.get('title_ru'),
                    description=snapshot.get('description_ru') or '',
                    version=snapshot.get('set_version'),
                    digest=snapshot.get('set_digest'), origin=snapshot.get('origin') or 'catalog',
                    required=list(snapshot.get('required') or []),
                    optional=list(snapshot.get('optional') or []),
                    combination=snapshot.get('combination'),
                    min_passes=snapshot.get('min_passes') or 0,
                    probes=probes, applied=applied)

    def pinned_set(self):
        """The snapshot the current form was built from, if it is still readable."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        stored = self.service_sets.read()
        pinned = stored.get('pinned')
        if not isinstance(pinned, dict):
            return None
        try:
            return servicecatalog.PinnedSet.from_dict(pinned)
        except (servicecatalog.CatalogError, TypeError, ValueError):
            return None

    def service_set_detail(self, payload):
        """One set with its services, their probes, and the update diff."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        payload = payload or {}
        set_id = str(payload.get('set') or '').strip()
        if not set_id:
            raise ValueError('Укажите набор сервисов.')
        pinned = None
        for snapshot in (self.service_sets.read().get('sets') or {}).values():
            if isinstance(snapshot, dict) and snapshot.get('set_id') == set_id:
                try:
                    pinned = servicecatalog.PinnedSet.from_dict(snapshot)
                except (servicecatalog.CatalogError, TypeError, ValueError):
                    pinned = None
                break
        if pinned is None:
            try:
                pinned = self.service_catalog().resolve(set_id)
            except servicecatalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
        detail = dict(pinned.summary(), set=self.pinned_view(pinned.to_dict()),
                      applied=bool((self.service_sets.read().get('pinned') or {}).get('set_id') == set_id),
                      presets=[self.preset_view(self.service_catalog(), preset)
                               for preset in pinned.ordered_presets()])
        try:
            preview = servicecatalog.preview_update(self.service_catalog(), pinned)
            detail['update'] = preview.to_dict()
        except servicecatalog.CatalogError as exc:
            detail['update'] = {'error': str(exc), 'changes': []}
        return detail

    def apply_service_set(self, payload):
        """Apply a set: its complete field inventory plus the targets it measures."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        from .app import validate
        payload = payload or {}
        set_id = str(payload.get('set') or '').strip()
        if not set_id:
            raise ValueError('Укажите набор сервисов.')
        catalog = self.service_catalog()
        try:
            pinned = self.resolve_set(catalog, set_id, payload)
            targets = pinned.targets()
            applied = servicecatalog.apply_scenario(self.settings(), pinned.scenario,
                                                    catalog.user_fields(), targets)
        except servicecatalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        settings = validate(applied.settings)
        with self.data_lock():
            stored = self.service_sets.read()
            stored['pinned'] = pinned.to_dict()
            self.service_sets.write(stored)
        return dict(settings=settings, report=applied.report(), set=self.pinned_view(pinned.to_dict()),
                    cost=servicecatalog.estimated_cost(pinned.ordered_presets()))

    def resolve_set(self, catalog, set_id, payload):
        """A catalog set, a saved set, or a multi-selection the user named."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        stored = self.service_sets.read()
        snapshot = (stored.get('sets') or {}).get(set_id)
        if isinstance(snapshot, dict):
            try:
                return servicecatalog.PinnedSet.from_dict(snapshot)
            except (servicecatalog.CatalogError, TypeError, ValueError):
                pass
        try:
            return catalog.resolve(set_id)
        except servicecatalog.CatalogError:
            pass
        # A selection that has no name yet is a set the user is building here.
        wanted = payload.get('preset_ids') or []
        return servicecatalog.new_user_set(
            catalog, set_id, str(payload.get('title') or set_id),
            str(payload.get('title') or set_id), wanted,
            combination=str(payload.get('combination') or 'any'),
            min_passes=int(payload.get('min_passes') or 1),
            required_ids=payload.get('required_ids'))

    def save_service_set(self, payload):
        """Save the current selection as the user's own set."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        payload = payload or {}
        set_id = str(payload.get('id') or '').strip()
        title = str(payload.get('title') or '').strip()
        if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,63}', set_id or ''):
            raise ValueError('Идентификатор набора: строчные латинские буквы, цифры, точка и дефис.')
        if not title or len(title) > 120:
            raise ValueError('Название набора: от 1 до 120 символов.')
        catalog = self.service_catalog()
        try:
            pinned = servicecatalog.new_user_set(
                catalog, set_id, title, str(payload.get('title_en') or title),
                payload.get('preset_ids') or [],
                combination=str(payload.get('combination') or 'any'),
                min_passes=int(payload.get('min_passes') or 1),
                required_ids=payload.get('required_ids'),
                description_ru=str(payload.get('description') or ''))
        except (servicecatalog.CatalogError, TypeError, ValueError) as exc:
            raise ValueError(str(exc) if isinstance(exc, servicecatalog.CatalogError)
                             else 'Неверные параметры набора.') from None
        with self.data_lock():
            stored = self.service_sets.read()
            saved = dict(stored.get('sets') or {})
            if set_id not in saved and len(saved) >= SERVICE_SET_LIMIT:
                raise ValueError(f'Уже сохранено {SERVICE_SET_LIMIT} наборов. Удалите лишние.')
            saved[set_id] = pinned.to_dict()
            self.service_sets.write(dict(stored, sets=saved))
        return dict(set=self.pinned_view(pinned.to_dict()), saved=len(saved))

    def stored_set(self, set_id):
        """The user's saved snapshot of one set, or None."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        snapshot = (self.service_sets.read().get('sets') or {}).get(set_id)
        if not isinstance(snapshot, dict):
            return None
        try:
            return servicecatalog.PinnedSet.from_dict(snapshot)
        except (servicecatalog.CatalogError, TypeError, ValueError):
            raise ValueError(f'Набор {set_id} повреждён; сохраните его заново.') from None

    def update_service_set(self, payload):
        """Show the diff first, then apply it: a definition never changes silently."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        payload = payload or {}
        set_id = str(payload.get('set') or '').strip()
        pinned = self.stored_set(set_id) if set_id else None
        if payload.get('apply'):
            pinned = pinned or self.pinned_set()
            if pinned is None:
                raise ValueError('Нет сохранённого набора для обновления.')
            if not set_id:
                set_id = pinned.set_id
            try:
                catalog = self.service_catalog()
                preview = servicecatalog.preview_update(catalog, pinned)
                upgraded = servicecatalog.upgrade_set(catalog, preview)
            except servicecatalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
            if set_id != upgraded.set_id:
                raise ValueError(f'Обновление меняет набор на {upgraded.set_id}, а выбран {set_id}.')
            with self.data_lock():
                stored = self.service_sets.read()
                saved = dict(stored.get('sets') or {})
                saved[set_id] = upgraded.to_dict()
                self.service_sets.write(dict(stored, sets=saved, pinned=upgraded.to_dict()))
            return dict(set=self.pinned_view(upgraded.to_dict()),
                        changes=[change.to_dict() for change in preview.changes],
                        applied=len([change for change in preview.changes
                                     if change.state != 'unchanged']))
        if pinned is None:
            pinned = self.pinned_set()
        if pinned is None and set_id:
            # A shipped set that was never saved is diffed against itself, so
            # the answer is an honest "already current" instead of a refusal.
            try:
                pinned = self.service_catalog().resolve(set_id)
            except servicecatalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
        if pinned is None:
            raise ValueError('Сначала примените набор: обновлять нечего.')
        try:
            preview = servicecatalog.preview_update(self.service_catalog(), pinned)
        except servicecatalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        return dict(set_id=preview.set_id, update=preview.to_dict(),
                    changes=[change.to_dict() for change in preview.changes],
                    applied=len([change for change in preview.changes
                                 if change.state != 'unchanged']))

    def delete_service_set(self, payload):
        """Forget one of the user's own sets; the catalog is never touched."""
        set_id = str((payload or {}).get('set') or '').strip()
        with self.data_lock():
            stored = self.service_sets.read()
            saved = dict(stored.get('sets') or {})
            if set_id not in saved:
                raise ValueError(f'Сохранённого набора {set_id} нет.')
            saved.pop(set_id)
            pinned = stored.get('pinned')
            self.service_sets.write(dict(stored, sets=saved,
                                         pinned=None if (pinned or {}).get('set_id') == set_id else pinned))
        return dict(set=set_id, saved=len(saved))
