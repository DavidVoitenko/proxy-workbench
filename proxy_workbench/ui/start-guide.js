(() => {
  'use strict';
  const root = document.getElementById('start-guide');
  if (!root) return;

  const key = 'proxy-workbench-start-guide-v1';
  const routes = {
    results: [
      ['results', 'quality-dashboard', 'quality'],
      ['results', 'result-table', 'select'],
      ['results', 'compare-selected', 'compare'],
    ],
    errors: [
      ['results', 'results-view-tabs', 'failed'],
      ['help', 'diagnostics-card', 'diagnose'],
      ['results', 'export', 'export'],
    ],
    list: [
      ['sources', 'import-source-file', 'choose'],
      ['sources', 'import-mode', 'mode'],
      ['sources', 'import-preview', 'preview'],
    ],
    settings: [
      ['help', 'export-settings', 'backup'],
      ['help', 'open-settings-import', 'review'],
    ],
  };
  const labels = {
    en: {
      guide: 'Getting started', goal: 'What would you like to do?', demo: 'Interactive demo ↗',
      newTab: 'Opens in a new tab', hide: 'Hide', resume: 'Resume guide', change: 'Change task',
      back: 'Back', next: 'Next', finish: 'Finish', show: 'Show here', open: 'Go to',
      results: 'Compare saved results', errors: 'Errors and export', list: 'Import a list', settings: 'Import settings',
      quality: 'Expand the quality summary and choose a period. If you have no saved results, try the demo with sample data.',
      select: 'Tick 2 to 5 rows in the table. If rows are missing, check the selected view and filters.',
      compare: 'Use the comparison button in the selection bar to compare the rows side by side.',
      failed: 'Select “{view.failed}” and open “{results.details}” on a row to see what went wrong.',
      diagnose: 'Check the last run by stage. Expand the list of losses to see the reasons.',
      export: 'Check the view and filters before clicking “{results.export}”. Changing filters alone leaves the files intact.',
      choose: 'Choose a TXT, CSV or JSON file. The preview opens automatically and leaves the list unchanged.',
      mode: 'Check the destination list. Merge keeps existing entries. Replace overwrites the list.',
      preview: 'Check duplicates and rejected rows in the preview. Only “{imp.apply}” changes the list.',
      backup: 'To keep a copy of your current settings, save them to a JSON file first.',
      review: 'Choose a settings JSON file, review the changes and confirm or cancel. Import replaces unsaved edits.',
    },
    ru: {
      guide: 'Первые шаги', goal: 'С чего начать?', demo: 'Интерактивное демо ↗',
      newTab: 'Откроется в новой вкладке', hide: 'Скрыть', resume: 'Продолжить подсказки', change: 'Сменить задачу',
      back: 'Назад', next: 'Дальше', finish: 'Завершить', show: 'Показать здесь', open: 'Перейти в',
      results: 'Сравнить результаты', errors: 'Ошибки и экспорт', list: 'Импорт списка', settings: 'Импорт настроек',
      quality: 'Раскройте «Динамика качества проверок» и выберите период. Если сохранённых результатов ещё нет, в демо есть примеры.',
      select: 'Отметьте в таблице от 2 до 5 строк. Если строк мало, проверьте фильтры и выбранное представление.',
      compare: 'На панели выделенных строк нажмите кнопку сравнения, чтобы увидеть показатели рядом.',
      failed: 'Выберите «{view.failed}» и откройте «{results.details}» в строке, чтобы узнать причину сбоя.',
      diagnose: 'Посмотрите, на каком этапе последней проверки выбыли адреса. Раскройте список потерь с причинами.',
      export: 'Проверьте фильтры и представление перед нажатием «{results.export}». Смена фильтров сама по себе не обновляет файлы.',
      choose: 'Выберите файл TXT, CSV или JSON. Предпросмотр откроется автоматически, список останется без изменений.',
      mode: 'Проверьте, в какой список попадут данные. «Дополнить» сохраняет прежние записи, «Заменить» перезаписывает список.',
      preview: 'Проверьте дубликаты и отклонённые строки в предпросмотре. Список изменится только после нажатия «{imp.apply}».',
      backup: 'Чтобы сохранить копию текущих настроек, сначала выгрузите их в файл JSON.',
      review: 'Выберите JSON с настройками, проверьте изменения и подтвердите или отмените импорт. При импорте несохранённые правки пропадут.',
    },
    uk: {
      guide: 'Перші кроки', goal: 'З чого почати?', demo: 'Інтерактивне демо ↗',
      newTab: 'Відкриється в новій вкладці', hide: 'Сховати', resume: 'Продовжити підказки', change: 'Змінити завдання',
      back: 'Назад', next: 'Далі', finish: 'Завершити', show: 'Показати тут', open: 'Перейти до',
      results: 'Порівняти результати', errors: 'Помилки й експорт', list: 'Імпорт списку', settings: 'Імпорт налаштувань',
      quality: 'Розгорніть «Динаміка якості перевірок» і виберіть період. Якщо збережених результатів ще немає, у демо є приклади.',
      select: 'Позначте в таблиці від 2 до 5 рядків. Якщо рядків мало, перевірте фільтри й вибране подання.',
      compare: 'На панелі вибраних рядків натисніть кнопку порівняння, щоб побачити показники поруч.',
      failed: 'Виберіть «{view.failed}» і відкрийте «{results.details}» у рядку, щоб дізнатися причину збою.',
      diagnose: 'Перегляньте етапи останньої перевірки. Розгорніть перелік втрат із причинами.',
      export: 'Перевірте фільтри й подання перед натисканням «{results.export}». Зміна фільтрів сама по собі не оновлює файли.',
      choose: 'Виберіть файл TXT, CSV або JSON. Попередній перегляд відкриється автоматично, список не зміниться.',
      mode: 'Перевірте цільовий список. Об’єднання зберігає наявні записи, заміна перезаписує список.',
      preview: 'Перевірте дублікати й відхилені рядки у попередньому перегляді. Список зміниться лише після натискання «{imp.apply}».',
      backup: 'Щоб зберегти копію поточних налаштувань, спершу вивантажте їх у файл JSON.',
      review: 'Виберіть JSON із налаштуваннями, перевірте зміни та підтвердьте або скасуйте імпорт. Під час імпорту незбережені зміни буде втрачено.',
    },
    de: {
      guide: 'Erste Schritte',
      goal: 'Was möchten Sie tun?',
      demo: 'Interaktive Demo ↗',
      newTab: 'Öffnet sich in einem neuen Tab',
      hide: 'Ausblenden',
      resume: 'Hinweise fortsetzen',
      change: 'Andere Aufgabe',
      back: 'Zurück',
      next: 'Weiter',
      finish: 'Fertig',
      show: 'Hier zeigen',
      open: 'Gehe zu',
      results: 'Ergebnisse vergleichen',
      errors: 'Fehler und Export',
      list: 'Liste importieren',
      settings: 'Einstellungen importieren',
      quality: 'Klappen Sie die Übersicht zur Qualität der Prüfungen auf und wählen Sie einen Zeitraum. Ohne gespeicherte Ergebnisse hilft die Demo mit Beispieldaten.',
      select: 'Markieren Sie 2 bis 5 Zeilen in der Tabelle. Fehlen Zeilen, prüfen Sie die Ansicht und die Filter.',
      compare: 'Klicken Sie in der Leiste der ausgewählten Zeilen auf die Vergleichsschaltfläche, um die Werte nebeneinander zu sehen.',
      failed: 'Wählen Sie „{view.failed}“ und öffnen Sie in einer Zeile „{results.details}“, um den Grund des Fehlers zu sehen.',
      diagnose: 'Sehen Sie, in welchem Schritt der letzten Prüfung Adressen ausgeschieden sind. Klappen Sie die Liste mit den Gründen auf.',
      export: 'Prüfen Sie Ansicht und Filter, bevor Sie auf „{results.export}“ klicken. Andere Filter allein ändern die Dateien nicht.',
      choose: 'Wählen Sie eine TXT-, CSV- oder JSON-Datei. Die Vorschau öffnet sich von selbst, die Liste bleibt unverändert.',
      mode: 'Prüfen Sie, in welche Liste die Adressen kommen. „{imp.modeMerge}“ behält die vorhandenen Einträge, „{imp.modeReplace}“ überschreibt die Liste.',
      preview: 'Prüfen Sie Duplikate und abgelehnte Zeilen in der Vorschau. Die Liste ändert sich erst nach „{imp.apply}“.',
      backup: 'Speichern Sie Ihre jetzigen Einstellungen zuerst als JSON-Datei, damit Sie eine Kopie haben.',
      review: 'Wählen Sie eine JSON-Datei mit Einstellungen, prüfen Sie die Änderungen und bestätigen Sie sie oder brechen Sie ab. Der Import ersetzt nicht gespeicherte Änderungen.',
    },
    es: {
      guide: 'Primeros pasos',
      goal: '¿Qué quieres hacer?',
      demo: 'Demo interactiva ↗',
      newTab: 'Se abre en una pestaña nueva',
      hide: 'Ocultar',
      resume: 'Seguir con la guía',
      change: 'Cambiar de tarea',
      back: 'Atrás',
      next: 'Siguiente',
      finish: 'Terminar',
      show: 'Mostrar aquí',
      open: 'Ir a',
      results: 'Comparar resultados',
      errors: 'Errores y exportación',
      list: 'Importar una lista',
      settings: 'Importar ajustes',
      quality: 'Despliega el resumen de calidad de las comprobaciones y elige un periodo. Si aún no hay resultados guardados, la demo tiene datos de ejemplo.',
      select: 'Marca de 2 a 5 filas en la tabla. Si faltan filas, revisa la vista elegida y los filtros.',
      compare: 'En la barra de filas seleccionadas, pulsa el botón de comparación para ver los datos uno al lado del otro.',
      failed: 'Elige «{view.failed}» y abre «{results.details}» en una fila para ver la causa del fallo.',
      diagnose: 'Mira en qué etapa de la última comprobación se perdieron direcciones. Despliega la lista con los motivos.',
      export: 'Revisa la vista y los filtros antes de pulsar «{results.export}». Cambiar los filtros no modifica los archivos.',
      choose: 'Elige un archivo TXT, CSV o JSON. La vista previa se abre sola y la lista no cambia.',
      mode: 'Comprueba a qué lista irán los datos. «{imp.modeMerge}» conserva las entradas anteriores y «{imp.modeReplace}» sobrescribe la lista.',
      preview: 'Revisa los duplicados y las filas rechazadas en la vista previa. La lista solo cambia al pulsar «{imp.apply}».',
      backup: 'Para conservar una copia de los ajustes actuales, guárdalos antes en un archivo JSON.',
      review: 'Elige un archivo JSON de ajustes, revisa los cambios y confirma o cancela. La importación sustituye los cambios sin guardar.',
    },
    fr: {
      guide: 'Premiers pas',
      goal: 'Que voulez-vous faire ?',
      demo: 'Démo interactive ↗',
      newTab: 'S’ouvre dans un nouvel onglet',
      hide: 'Masquer',
      resume: 'Reprendre le guide',
      change: 'Changer de tâche',
      back: 'Retour',
      next: 'Suivant',
      finish: 'Terminer',
      show: 'Montrer ici',
      open: 'Aller à',
      results: 'Comparer les résultats',
      errors: 'Erreurs et export',
      list: 'Importer une liste',
      settings: 'Importer les réglages',
      quality: 'Dépliez le résumé de la qualité des vérifications et choisissez une période. Sans résultats enregistrés, la démo contient des exemples.',
      select: 'Cochez de 2 à 5 lignes du tableau. S’il manque des lignes, vérifiez la vue choisie et les filtres.',
      compare: 'Dans la barre des lignes sélectionnées, cliquez sur le bouton de comparaison pour voir les valeurs côte à côte.',
      failed: 'Choisissez « {view.failed} » et ouvrez « {results.details} » sur une ligne pour connaître la cause de l’échec.',
      diagnose: 'Regardez à quelle étape de la dernière vérification les adresses ont été écartées. Dépliez la liste des raisons.',
      export: 'Vérifiez la vue et les filtres avant de cliquer sur « {results.export} ». Changer les filtres ne modifie pas les fichiers.',
      choose: 'Choisissez un fichier TXT, CSV ou JSON. L’aperçu s’ouvre tout seul et la liste reste inchangée.',
      mode: 'Vérifiez la liste de destination. « {imp.modeMerge} » garde les entrées existantes, « {imp.modeReplace} » écrase la liste.',
      preview: 'Vérifiez les doublons et les lignes refusées dans l’aperçu. La liste ne change qu’après « {imp.apply} ».',
      backup: 'Pour garder une copie des réglages actuels, enregistrez-les d’abord dans un fichier JSON.',
      review: 'Choisissez un fichier JSON de réglages, vérifiez les changements, puis confirmez ou annulez. L’import remplace les modifications non enregistrées.',
    },
    pt: {
      guide: 'Primeiros passos',
      goal: 'O que quer fazer?',
      demo: 'Demonstração interativa ↗',
      newTab: 'Abre num novo separador',
      hide: 'Ocultar',
      resume: 'Continuar o guia',
      change: 'Mudar de tarefa',
      back: 'Voltar',
      next: 'Seguinte',
      finish: 'Concluir',
      show: 'Mostrar aqui',
      open: 'Ir para',
      results: 'Comparar resultados',
      errors: 'Erros e exportação',
      list: 'Importar uma lista',
      settings: 'Importar definições',
      quality: 'Abra o resumo da qualidade das verificações e escolha um período. Se ainda não há resultados guardados, a demonstração tem dados de exemplo.',
      select: 'Marque 2 a 5 linhas na tabela. Se faltarem linhas, verifique a vista escolhida e os filtros.',
      compare: 'Na barra das linhas selecionadas, clique no botão de comparação para ver os valores lado a lado.',
      failed: 'Escolha «{view.failed}» e abra «{results.details}» numa linha para ver a causa da falha.',
      diagnose: 'Veja em que etapa da última verificação se perderam endereços. Abra a lista com os motivos.',
      export: 'Verifique a vista e os filtros antes de clicar em «{results.export}». Mudar os filtros não altera os ficheiros.',
      choose: 'Escolha um ficheiro TXT, CSV ou JSON. A pré-visualização abre sozinha e a lista não muda.',
      mode: 'Verifique a lista de destino. «{imp.modeMerge}» mantém as entradas existentes e «{imp.modeReplace}» substitui a lista.',
      preview: 'Verifique os duplicados e as linhas rejeitadas na pré-visualização. A lista só muda depois de «{imp.apply}».',
      backup: 'Para ter uma cópia das definições atuais, guarde-as primeiro num ficheiro JSON.',
      review: 'Escolha um ficheiro JSON de definições, reveja as mudanças e confirme ou cancele. A importação substitui as alterações não guardadas.',
    },
    it: {
      guide: 'Primi passi',
      goal: 'Che cosa vuoi fare?',
      demo: 'Demo interattiva ↗',
      newTab: 'Si apre in una nuova scheda',
      hide: 'Nascondi',
      resume: 'Riprendi la guida',
      change: 'Cambia attività',
      back: 'Indietro',
      next: 'Avanti',
      finish: 'Fine',
      show: 'Mostra qui',
      open: 'Vai a',
      results: 'Confronta i risultati',
      errors: 'Errori ed esportazione',
      list: 'Importa un elenco',
      settings: 'Importa le impostazioni',
      quality: 'Apri il riepilogo della qualità dei controlli e scegli un periodo. Se non ci sono ancora risultati salvati, la demo contiene dati di esempio.',
      select: 'Seleziona da 2 a 5 righe nella tabella. Se mancano righe, controlla la vista scelta e i filtri.',
      compare: 'Nella barra delle righe selezionate premi il pulsante di confronto per vedere i valori affiancati.',
      failed: 'Scegli «{view.failed}» e apri «{results.details}» su una riga per vedere la causa dell’errore.',
      diagnose: 'Guarda in quale fase dell’ultimo controllo sono stati scartati gli indirizzi. Apri l’elenco con i motivi.',
      export: 'Controlla la vista e i filtri prima di premere «{results.export}». Cambiare i filtri non modifica i file.',
      choose: 'Scegli un file TXT, CSV o JSON. L’anteprima si apre da sola e l’elenco non cambia.',
      mode: 'Controlla l’elenco di destinazione. «{imp.modeMerge}» conserva le voci esistenti, «{imp.modeReplace}» sovrascrive l’elenco.',
      preview: 'Controlla i duplicati e le righe rifiutate nell’anteprima. L’elenco cambia solo dopo «{imp.apply}».',
      backup: 'Per tenere una copia delle impostazioni attuali, salvale prima in un file JSON.',
      review: 'Scegli un file JSON di impostazioni, controlla le modifiche e conferma o annulla. L’importazione sostituisce le modifiche non salvate.',
    },
    pl: {
      guide: 'Pierwsze kroki',
      goal: 'Co chcesz zrobić?',
      demo: 'Interaktywne demo ↗',
      newTab: 'Otwiera się w nowej karcie',
      hide: 'Ukryj',
      resume: 'Wznów wskazówki',
      change: 'Zmień zadanie',
      back: 'Wstecz',
      next: 'Dalej',
      finish: 'Zakończ',
      show: 'Pokaż tutaj',
      open: 'Przejdź do',
      results: 'Porównaj wyniki',
      errors: 'Błędy i eksport',
      list: 'Importuj listę',
      settings: 'Importuj ustawienia',
      quality: 'Rozwiń podsumowanie jakości sprawdzeń i wybierz okres. Jeśli nie ma jeszcze zapisanych wyników, demo zawiera przykładowe dane.',
      select: 'Zaznacz w tabeli od 2 do 5 wierszy. Jeśli brakuje wierszy, sprawdź wybrany widok i filtry.',
      compare: 'Na pasku zaznaczonych wierszy kliknij przycisk porównania, aby zobaczyć wartości obok siebie.',
      failed: 'Wybierz „{view.failed}” i otwórz „{results.details}” w wierszu, aby poznać przyczynę błędu.',
      diagnose: 'Zobacz, na którym etapie ostatniego sprawdzenia odpadły adresy. Rozwiń listę z przyczynami.',
      export: 'Sprawdź widok i filtry, zanim klikniesz „{results.export}”. Sama zmiana filtrów nie zmienia plików.',
      choose: 'Wybierz plik TXT, CSV lub JSON. Podgląd otworzy się sam, a lista się nie zmieni.',
      mode: 'Sprawdź listę docelową. „{imp.modeMerge}” zachowuje dotychczasowe wpisy, „{imp.modeReplace}” nadpisuje listę.',
      preview: 'Sprawdź w podglądzie duplikaty i odrzucone wiersze. Lista zmieni się dopiero po kliknięciu „{imp.apply}”.',
      backup: 'Aby mieć kopię obecnych ustawień, najpierw zapisz je do pliku JSON.',
      review: 'Wybierz plik JSON z ustawieniami, sprawdź zmiany i potwierdź je lub anuluj. Import zastąpi niezapisane zmiany.',
    },
    tr: {
      guide: 'İlk adımlar',
      goal: 'Ne yapmak istiyorsunuz?',
      demo: 'Etkileşimli demo ↗',
      newTab: 'Yeni sekmede açılır',
      hide: 'Gizle',
      resume: 'Rehbere devam et',
      change: 'Görevi değiştir',
      back: 'Geri',
      next: 'İleri',
      finish: 'Bitir',
      show: 'Burada göster',
      open: 'Şuraya git:',
      results: 'Sonuçları karşılaştır',
      errors: 'Hatalar ve dışa aktarma',
      list: 'Liste içe aktar',
      settings: 'Ayarları içe aktar',
      quality: 'Denetim kalitesi özetini açın ve bir dönem seçin. Henüz kayıtlı sonuç yoksa demoda örnek veriler var.',
      select: 'Tabloda 2 ile 5 arasında satır işaretleyin. Satır eksikse seçili görünümü ve filtreleri denetleyin.',
      compare: 'Değerleri yan yana görmek için seçili satırlar çubuğundaki karşılaştırma düğmesine basın.',
      failed: '“{view.failed}” görünümünü seçin ve hatanın nedenini görmek için satırda “{results.details}” açın.',
      diagnose: 'Son denetimin hangi aşamasında adreslerin elendiğine bakın. Nedenlerin listesini açın.',
      export: '“{results.export}” düğmesine basmadan önce görünümü ve filtreleri denetleyin. Yalnızca filtreleri değiştirmek dosyaları değiştirmez.',
      choose: 'Bir TXT, CSV veya JSON dosyası seçin. Önizleme kendiliğinden açılır, liste değişmez.',
      mode: 'Hedef listeyi denetleyin. “{imp.modeMerge}” var olan kayıtları korur, “{imp.modeReplace}” listenin üzerine yazar.',
      preview: 'Önizlemede yinelenen ve reddedilen satırları denetleyin. Liste yalnızca “{imp.apply}” ile değişir.',
      backup: 'Geçerli ayarların bir kopyası kalsın diye önce onları JSON dosyasına kaydedin.',
      review: 'Ayar içeren bir JSON dosyası seçin, değişiklikleri inceleyin, onaylayın veya iptal edin. İçe aktarma, kaydedilmemiş değişikliklerin yerine geçer.',
    },
    zh: {
      guide: '入门指南',
      goal: '您想做什么？',
      demo: '互动演示 ↗',
      newTab: '在新标签页中打开',
      hide: '隐藏',
      resume: '继续指南',
      change: '更换任务',
      back: '上一步',
      next: '下一步',
      finish: '完成',
      show: '在此显示',
      open: '前往',
      results: '比较结果',
      errors: '错误与导出',
      list: '导入列表',
      settings: '导入设置',
      quality: '展开检查质量摘要并选择时间段。如果还没有保存的结果，演示中有示例数据。',
      select: '在表格中勾选 2 到 5 行。如果行数不够，请检查所选视图和筛选条件。',
      compare: '在已选行的工具栏中点击比较按钮，并排查看数据。',
      failed: '选择“{view.failed}”，并在某一行打开“{results.details}”，查看失败原因。',
      diagnose: '查看上次检查中地址在哪个阶段被淘汰。展开列表查看原因。',
      export: '点击“{results.export}”之前，请检查视图和筛选条件。只更改筛选条件不会改动文件。',
      choose: '选择 TXT、CSV 或 JSON 文件。预览会自动打开，列表不会改变。',
      mode: '检查目标列表。“{imp.modeMerge}”会保留现有条目，“{imp.modeReplace}”会覆盖列表。',
      preview: '在预览中检查重复项和被拒绝的行。只有点击“{imp.apply}”后列表才会改变。',
      backup: '如需保留当前设置的副本，请先将其保存为 JSON 文件。',
      review: '选择包含设置的 JSON 文件，检查更改，然后确认或取消。导入会替换未保存的更改。',
    },
    ja: {
      guide: 'はじめに',
      goal: '何をしますか？',
      demo: 'インタラクティブデモ ↗',
      newTab: '新しいタブで開きます',
      hide: '隠す',
      resume: 'ガイドを再開',
      change: '別の作業を選ぶ',
      back: '戻る',
      next: '次へ',
      finish: '完了',
      show: 'ここに表示',
      open: '移動先:',
      results: '結果を比較',
      errors: 'エラーとエクスポート',
      list: 'リストをインポート',
      settings: '設定をインポート',
      quality: '確認品質の概要を開き、期間を選んでください。保存した結果がまだない場合は、デモにサンプルデータがあります。',
      select: '表で2～5行にチェックを入れてください。行が足りない場合は、表示とフィルターを確認してください。',
      compare: '選択した行のバーにある比較ボタンを押すと、値を並べて見られます。',
      failed: '「{view.failed}」を選び、行の「{results.details}」を開くと失敗の理由がわかります。',
      diagnose: '前回の確認のどの段階でアドレスが除外されたかを確認してください。一覧を開くと理由が表示されます。',
      export: '「{results.export}」を押す前に、表示とフィルターを確認してください。フィルターを変えただけではファイルは変わりません。',
      choose: 'TXT、CSV、JSONのいずれかのファイルを選んでください。プレビューは自動で開き、リストは変わりません。',
      mode: '追加先のリストを確認してください。「{imp.modeMerge}」は既存の項目を残し、「{imp.modeReplace}」はリストを上書きします。',
      preview: 'プレビューで重複と拒否された行を確認してください。「{imp.apply}」を押すまでリストは変わりません。',
      backup: '現在の設定のコピーを残すには、先にJSONファイルに保存してください。',
      review: '設定のJSONファイルを選び、変更を確認して、確定またはキャンセルしてください。インポートすると未保存の変更は置き換えられます。',
    },
  };

  let route = '', step = 0, hidden = false;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    hidden = saved?.hidden === true;
    if (typeof saved?.route === 'string' && Object.hasOwn(routes, saved.route) &&
        Number.isInteger(saved.step) && routes[saved.route][saved.step]) {
      route = saved.route;
      step = saved.step;
    }
  } catch { /* The guide also works in memory when storage is blocked. */ }

  function button(action, label, style = 'light') {
    return `<button type="button" class="button compact ${style}" data-guide="${action}">${esc(label)}</button>`;
  }

  function render() {
    const copy = labels[lang] || labels.en;
    const demo = `<a class="button compact light" href="/demo.html?lang=${lang === 'ru' ? 'ru' : 'en'}"
      target="_blank" rel="noopener noreferrer" title="${esc(copy.newTab)}">${esc(copy.demo)}</a>`;
    root.setAttribute('role', 'region');
    root.setAttribute('aria-label', copy.guide);
    if (hidden) {
      root.innerHTML = button('resume', route ? copy.resume : copy.guide, 'text');
      return;
    }
    const hide = button('hide', copy.hide, 'text');
    if (!route) {
      root.innerHTML = `<strong>${esc(copy.goal)}</strong>${demo}
        ${Object.keys(routes).map(name => button(name, copy[name])).join('')}${hide}`;
      return;
    }

    const [page, , hint] = routes[route][step];
    const total = routes[route].length;
    const jump = currentTab === page ? copy.show : `${copy.open} ${t('nav.' + page)}`;
    const instruction = copy[hint].replace(/\{([\w.]+)\}/g, (_, name) => t(name));
    root.innerHTML = `<div class="guide-step" aria-live="polite">
        <strong>${esc(copy[route])} · ${step + 1}/${total}</strong>
        <span>${esc(instruction)}</span>
        ${hint === 'export' ? '<span id="guide-busy"></span>' : ''}
      </div>
      ${button('jump', jump)}${hint === 'quality' ? demo : ''}
      ${step ? button('back', copy.back) : ''}
      ${button('next', step + 1 === total ? copy.finish : copy.next, 'primary')}
      ${button('change', copy.change, 'text')}${hide}`;
    updateBusy();
  }

  function updateBusy() {
    const message = $('guide-busy');
    if (!message) return;
    const text = state.running ? t('results.exportRunning') : '';
    if (message.textContent !== text) message.textContent = text;
  }

  function jump() {
    const [page, id] = routes[route][step];
    if (currentTab !== page) showTab(page);
    if (currentTab !== page) return;
    let target = $(id);
    if (id === 'quality-dashboard') target = target?.querySelector('summary') || target;
    if (id === 'results-view-tabs') target = target?.querySelector('[data-view="failed"]') || target;
    if (!target || target.disabled || target.closest('[hidden], .hidden')) {
      // An empty selection hides comparison. A running job disables export.
      if (id === 'compare-selected') target = $('result-table');
      else if (page === 'results') target = $('result-search');
      else target = $('page-' + page);
    }
    if (!target) return;
    if (target.id === 'result-table') target = target.querySelector('.proxy-select-box') || target;
    if (typeof revealToolTarget === 'function') revealToolTarget(target);
    if (!target.matches('button, input, select, summary, [tabindex]')) target.tabIndex = -1;
    target.focus({preventScroll: true});
    target.scrollIntoView({block: 'center', behavior: 'instant'});
  }

  root.addEventListener('click', event => {
    const action = event.target.closest('[data-guide]')?.dataset.guide;
    if (!action) return;
    if (action === 'jump') return jump();
    if (Object.hasOwn(routes, action)) {
      route = action;
      step = 0;
    } else if (action === 'hide' || action === 'resume') {
      hidden = action === 'hide';
    } else if (action === 'change') {
      route = '';
      step = 0;
    } else if (action === 'back' && step) {
      step--;
    } else if (action === 'next') {
      step++;
      if (step === routes[route].length) {
        route = '';
        step = 0;
        hidden = true;
      }
    }
    try { localStorage.setItem(key, JSON.stringify({route, step, hidden})); } catch {}
    render();
    root.querySelector('[data-guide], a')?.focus({preventScroll: true});
  });
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => { if (route && !hidden) render(); });
  document.addEventListener('pwb:state', updateBusy);
  render();
})();
