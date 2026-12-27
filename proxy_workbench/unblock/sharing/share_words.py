"""What the pages for a phone say, in the languages of the application. The phone's own language decides.

`{app}` is the name of the application. A language that lacks a line shows the English one.
"""

_KEYS = ('ask send wait ready expired wrong_code too_many_attempts already_used failed install add copy copied file manual '
         'done closed keep confirm connect strangers updates open_file profile_get profile_set profile_note other '
         'w_title w_copy_step w_copy w_copied w_set w_check_step w_check w_ok w_no w_limits w_telegram w_telegram_note '
         'w_direct w_end').split()

_TEXTS = dict(
    en=('Enter the code from the computer', 'Receive', 'One moment…', 'Received.',
        'The time is over. Create a new code on the computer.', 'Wrong code. Try again.',
        'Too many wrong codes. Create a new page on the computer.',
        'Another device or tab has already used this code. Create a new one on the computer.',
        'The computer does not answer. Check that the phone is on the same Wi-Fi.',
        'Install {app}', 'Add to {app}', 'Copy the keys', 'Copied. Open {app} and paste from the clipboard.', 'Download',
        'Select the text and copy it yourself.', 'Finish', 'Finished. The page is closed.',
        'The keys open your access. Do not send a screenshot of this page to anyone.',
        'If {app} opens a window with the new entry, save it: the tick or the button at the top.',
        'Turn the connection on in {app}. The phone asks about a VPN configuration: tap Allow.',
        'These servers belong to strangers. They see which sites you open. Do not enter bank passwords through them.',
        'The list renews itself while the computer is on and the phone is in this Wi-Fi. If {app} asks about the local '
        'network, tap Allow.',
        'Open the downloaded file and choose {app}.', 'Download the setting',
        'Open Settings and tap Profile Downloaded at the top, then Install. You have 8 minutes.',
        'This only hides the names of sites from the network. It is not a VPN.', 'If the button does nothing',
        'Internet through the computer', 'Copy the address.', 'Copy the address', 'Copied.',
        'Open Settings, then Wi-Fi. Tap the “i” next to your network. At the very bottom: Configure Proxy, Automatic. '
        'Paste the address into URL and tap Save.',
        'Come back here and check.', 'Check', 'It works. Safari and most apps now go through the computer.',
        'Not yet. Check the address in the Wi-Fi settings and try again.',
        'Calls, games, mail and some messengers go past the computer. On mobile data this setting does nothing.',
        'Connect Telegram', 'Telegram needs its own setting. If it asks about the local network, tap Allow.',
        'This works while the computer is on and connected. After that the iPhone goes online directly without '
        'telling you, and sites see your own address.',
        'When you are done, choose Off in the same place. Otherwise sites open very slowly or not at all while the '
        'computer is off.'),
    ru=('Введите код с компьютера', 'Получить', 'Секунду…', 'Получено.',
        'Время вышло. Создайте новый код на компьютере.', 'Код не подошёл. Попробуйте ещё раз.',
        'Слишком много неверных кодов. Создайте новую страницу на компьютере.',
        'Этот код уже использован другим устройством или вкладкой. Создайте новый на компьютере.',
        'Компьютер не отвечает. Проверьте, что телефон в той же сети Wi-Fi.',
        'Установить {app}', 'Добавить в {app}', 'Скопировать ключи',
        'Скопировано. Откройте {app} и вставьте из буфера обмена.', 'Скачать',
        'Выделите текст и скопируйте его вручную.', 'Готово', 'Готово. Страница закрыта.',
        'Ключи открывают ваш доступ. Никому не отправляйте снимок этой страницы.',
        'Если {app} откроет окно с новой записью, сохраните её: галочка или кнопка вверху.',
        'Включите соединение в {app}. Телефон спросит о конфигурации VPN: нажмите «Разрешить».',
        'Это серверы незнакомых людей. Им видно, какие сайты вы открываете. Не вводите через них пароли от банка.',
        'Список обновляется сам, пока компьютер включён, а телефон в этой сети Wi-Fi. Если {app} спросит о локальной '
        'сети, '
        'нажмите «Разрешить».',
        'Откройте скачанный файл и выберите {app}.', 'Скачать настройку',
        'Откройте «Настройки», вверху нажмите «Профиль загружен», затем «Установить». На это есть 8 минут.',
        'Это только скрывает от сети имена сайтов. Это не VPN.', 'Если кнопка не сработала',
        'Интернет через компьютер', 'Скопируйте адрес.', 'Скопировать адрес', 'Скопировано.',
        'Откройте «Настройки», затем Wi-Fi. Нажмите «i» рядом со своей сетью. В самом низу: «Настройка прокси», «Авто». '
        'Вставьте адрес в поле URL и нажмите «Сохранить».',
        'Вернитесь сюда и проверьте.', 'Проверить', 'Работает. Safari и большинство программ идут через компьютер.',
        'Пока нет. Проверьте адрес в настройках Wi-Fi и попробуйте снова.',
        'Звонки, игры, почта и часть мессенджеров идут мимо компьютера. В мобильной сети эта настройка не действует.',
        'Подключить Telegram', 'Telegram нужна своя настройка. Если он спросит о локальной сети, нажмите «Разрешить».',
        'Это работает, пока компьютер включён и подключён. Потом iPhone без предупреждения перейдёт на обычный '
        'интернет, и сайты увидят ваш адрес.',
        'Когда закончите, выберите там же «Выкл.». Иначе при выключенном компьютере сайты будут открываться очень '
        'медленно или не откроются.'),
    uk=('Введіть код із комп’ютера', 'Отримати', 'Секунду…', 'Отримано.',
        'Час вийшов. Створіть новий код на комп’ютері.', 'Код не підійшов. Спробуйте ще раз.',
        'Забагато неправильних кодів. Створіть нову сторінку на комп’ютері.',
        'Цей код уже використав інший пристрій або вкладка. Створіть новий на комп’ютері.',
        'Комп’ютер не відповідає. Перевірте, що телефон у тій самій мережі Wi-Fi.',
        'Установити {app}', 'Додати в {app}', 'Скопіювати ключі', 'Скопійовано. Відкрийте {app} і вставте з буфера обміну.',
        'Завантажити', 'Виділіть текст і скопіюйте його вручну.', 'Готово', 'Готово. Сторінку закрито.',
        'Ключі відкривають ваш доступ. Нікому не надсилайте знімок цієї сторінки.',
        'Якщо {app} відкриє вікно з новим записом, збережіть його: галочка або кнопка вгорі.',
        'Увімкніть з’єднання в {app}. Телефон запитає про конфігурацію VPN: дозвольте.',
        'Це сервери незнайомих людей. Їм видно, які сайти ви відкриваєте. Не вводьте через них паролі від банку.',
        'Список оновлюється сам, поки комп’ютер увімкнено, а телефон у цій мережі Wi-Fi. Якщо {app} запитає про локальну '
        'мережу, дозвольте.',
        'Відкрийте завантажений файл і виберіть {app}.', 'Завантажити налаштування',
        'Відкрийте «Параметри», угорі торкніться завантаженого профілю та встановіть його. На це є 8 хвилин.',
        'Це лише приховує від мережі імена сайтів. Це не VPN.', 'Якщо кнопка не спрацювала',
        'Інтернет через комп’ютер', 'Скопіюйте адресу.', 'Скопіювати адресу', 'Скопійовано.',
        'Відкрийте «Параметри», потім Wi-Fi. Торкніться «i» біля своєї мережі. У самому низу: налаштування проксі, '
        'автоматично. Вставте адресу в поле URL і збережіть.',
        'Поверніться сюди й перевірте.', 'Перевірити', 'Працює. Safari та більшість програм ідуть через комп’ютер.',
        'Поки ні. Перевірте адресу в параметрах Wi-Fi і спробуйте знову.',
        'Дзвінки, ігри, пошта та частина месенджерів ідуть повз комп’ютер. У мобільній мережі це не діє.',
        'Підключити Telegram', 'Telegram потребує власного налаштування. Якщо він запитає про локальну мережу, дозвольте.',
        'Це закінчиться, коли комп’ютер втратить підключення. iPhone про це не скаже: він перейде на звичайний '
        'інтернет, і сайти побачать вашу адресу. Щоб продовжити, покажіть на комп’ютері новий код.',
        'Коли закінчите, вимкніть проксі там само. Інакше з вимкненим комп’ютером сайти відкриватимуться дуже '
        'повільно або не відкриються.'),
    de=('Code vom Computer eingeben', 'Empfangen', 'Einen Moment…', 'Empfangen.',
        'Die Zeit ist um. Erstellen Sie am Computer einen neuen Code.', 'Falscher Code. Versuchen Sie es noch einmal.',
        'Zu viele falsche Codes. Erstellen Sie am Computer eine neue Seite.',
        'Ein anderes Gerät oder ein anderer Tab hat diesen Code schon benutzt. Erstellen Sie am Computer einen neuen.',
        'Der Computer antwortet nicht. Prüfen Sie, ob das Handy im selben WLAN ist.',
        '{app} installieren', 'Zu {app} hinzufügen', 'Schlüssel kopieren',
        'Kopiert. Öffnen Sie {app} und fügen Sie aus der Zwischenablage ein.', 'Laden',
        'Markieren Sie den Text und kopieren Sie ihn selbst.', 'Fertig', 'Fertig. Die Seite ist geschlossen.',
        'Die Schlüssel öffnen Ihren Zugang. Schicken Sie niemandem ein Bild dieser Seite.',
        'Öffnet {app} ein Fenster mit dem neuen Eintrag, sichern Sie ihn: das Häkchen oder der Knopf oben.',
        'Schalten Sie die Verbindung in {app} ein. Das Handy fragt nach einer VPN-Konfiguration: Tippen Sie auf '
        '„Erlauben“.',
        'Diese Server gehören Fremden. Sie sehen, welche Seiten Sie öffnen. Geben Sie darüber keine Bankpasswörter ein.',
        'Die Liste erneuert sich, solange der Computer an ist und das Handy in diesem WLAN ist. Fragt {app} nach dem '
        'lokalen '
        'Netzwerk, tippen Sie auf „Erlauben“.',
        'Öffnen Sie die geladene Datei und wählen Sie {app}.', 'Einstellung laden',
        'Öffnen Sie „Einstellungen“, tippen Sie oben auf „Profil geladen“ und dann auf „Installieren“. Sie haben 8 '
        'Minuten.',
        'Das verbirgt nur die Namen der Seiten vor dem Netz. Es ist kein VPN.', 'Wenn der Knopf nichts tut',
        'Internet über den Computer', 'Kopieren Sie die Adresse.', 'Adresse kopieren', 'Kopiert.',
        'Öffnen Sie „Einstellungen“, dann „WLAN“. Tippen Sie auf das „i“ neben Ihrem Netz. Ganz unten: „Proxy '
        'konfigurieren“, '
        '„Automatisch“. Fügen Sie die Adresse bei URL ein und sichern Sie.',
        'Kommen Sie zurück und prüfen Sie.', 'Prüfen', 'Es geht. Safari und die meisten Apps laufen über den Computer.',
        'Noch nicht. Prüfen Sie die Adresse in den WLAN-Einstellungen und versuchen Sie es noch einmal.',
        'Anrufe, Spiele, E-Mail und manche Messenger gehen am Computer vorbei. Im Mobilfunk wirkt die Einstellung nicht.',
        'Telegram verbinden', 'Telegram braucht eine eigene Einstellung. Fragt es nach dem lokalen Netzwerk, tippen Sie auf '
        '„Erlauben“.',
        'Das endet, wenn der Computer seine Verbindung verliert. Das iPhone sagt es Ihnen nicht: Es geht dann direkt '
        'ins Internet, und Websites sehen Ihre eigene Adresse. Zeigen Sie auf dem Computer einen neuen Code, um '
        'weiterzumachen.',
        'Wenn Sie fertig sind, wählen Sie dort „Aus“. Sonst öffnen Websites bei ausgeschaltetem Computer sehr langsam '
        'oder gar nicht.'),
    es=('Escriba el código del ordenador', 'Recibir', 'Un momento…', 'Recibido.',
        'Se acabó el tiempo. Cree un código nuevo en el ordenador.', 'Código incorrecto. Inténtelo otra vez.',
        'Demasiados códigos incorrectos. Cree una página nueva en el ordenador.',
        'Otro dispositivo u otra pestaña ya usó este código. Cree uno nuevo en el ordenador.',
        'El ordenador no responde. Compruebe que el teléfono está en la misma red Wi-Fi.',
        'Instalar {app}', 'Añadir a {app}', 'Copiar las claves', 'Copiado. Abra {app} y pegue desde el portapapeles.',
        'Descargar', 'Seleccione el texto y cópielo usted.', 'Terminar', 'Listo. La página está cerrada.',
        'Las claves abren su acceso. No envíe a nadie una captura de esta página.',
        'Si {app} abre una ventana con la nueva entrada, guárdela: la marca o el botón de arriba.',
        'Active la conexión en {app}. El teléfono pregunta por una configuración VPN: toque Permitir.',
        'Estos servidores son de desconocidos. Ven qué sitios abre. No escriba contraseñas del banco a través de ellos.',
        'La lista se renueva sola mientras el ordenador está encendido y el teléfono está en esta Wi-Fi. Si {app} '
        'pregunta por '
        'la red local, toque Permitir.',
        'Abra el archivo descargado y elija {app}.', 'Descargar el ajuste',
        'Abra Ajustes, toque arriba «Perfil descargado» y luego Instalar. Tiene 8 minutos.',
        'Solo oculta a la red los nombres de los sitios. No es una VPN.', 'Si el botón no hace nada',
        'Internet a través del ordenador', 'Copie la dirección.', 'Copiar la dirección', 'Copiado.',
        'Abra Ajustes y luego Wi-Fi. Toque la «i» junto a su red. Abajo del todo: Configurar proxy, Automático. Pegue la '
        'dirección en URL y guarde.',
        'Vuelva aquí y compruebe.', 'Comprobar', 'Funciona. Safari y casi todas las apps van por el ordenador.',
        'Todavía no. Revise la dirección en los ajustes de Wi-Fi e inténtelo otra vez.',
        'Las llamadas, los juegos, el correo y algunos mensajeros no pasan por el ordenador. Con datos móviles no actúa.',
        'Conectar Telegram', 'Telegram necesita su propio ajuste. Si pregunta por la red local, toque Permitir.',
        'Esto termina cuando el ordenador pierde la conexión. El iPhone no avisa: sale a internet directamente y los '
        'sitios ven su propia dirección. Para seguir, muestre un código nuevo en el ordenador.',
        'Al terminar, elija allí mismo «No». Si no, con el ordenador apagado los sitios se abrirán muy despacio o no '
        'se abrirán.'),
    fr=('Entrez le code affiché sur l’ordinateur', 'Recevoir', 'Un instant…', 'Reçu.',
        'Le temps est écoulé. Créez un nouveau code sur l’ordinateur.', 'Code incorrect. Réessayez.',
        'Trop de codes incorrects. Créez une nouvelle page sur l’ordinateur.',
        'Un autre appareil ou onglet a déjà utilisé ce code. Créez-en un nouveau sur l’ordinateur.',
        'L’ordinateur ne répond pas. Vérifiez que le téléphone est sur le même Wi-Fi.',
        'Installer {app}', 'Ajouter à {app}', 'Copier les clés', 'Copié. Ouvrez {app} et collez depuis le presse-papiers.',
        'Télécharger', 'Sélectionnez le texte et copiez-le vous-même.', 'Terminer', 'Terminé. La page est fermée.',
        'Les clés ouvrent votre accès. N’envoyez à personne une capture de cette page.',
        'Si {app} ouvre une fenêtre avec la nouvelle entrée, enregistrez-la : la coche ou le bouton en haut.',
        'Activez la connexion dans {app}. Le téléphone demande une configuration VPN : touchez Autoriser.',
        'Ces serveurs appartiennent à des inconnus. Ils voient les sites que vous ouvrez. N’y saisissez pas de mot de '
        'passe '
        'bancaire.',
        'La liste se renouvelle tant que l’ordinateur est allumé et le téléphone sur ce Wi-Fi. Si {app} demande '
        'l’accès au '
        'réseau local, touchez Autoriser.',
        'Ouvrez le fichier téléchargé et choisissez {app}.', 'Télécharger le réglage',
        'Ouvrez Réglages, touchez « Profil téléchargé » en haut, puis Installer. Vous avez 8 minutes.',
        'Cela cache seulement les noms des sites au réseau. Ce n’est pas un VPN.', 'Si le bouton ne fait rien',
        'Internet par l’ordinateur', 'Copiez l’adresse.', 'Copier l’adresse', 'Copié.',
        'Ouvrez Réglages, puis Wi-Fi. Touchez le « i » à côté de votre réseau. Tout en bas : Configurer le proxy, '
        'Automatique. '
        'Collez l’adresse dans URL et enregistrez.',
        'Revenez ici et vérifiez.', 'Vérifier', 'Cela marche. Safari et la plupart des apps passent par l’ordinateur.',
        'Pas encore. Vérifiez l’adresse dans les réglages Wi-Fi et réessayez.',
        'Les appels, les jeux, le courrier et certaines messageries ne passent pas par l’ordinateur. Sans effet en '
        'données '
        'mobiles.',
        'Connecter Telegram', 'Telegram a besoin de son propre réglage. S’il demande le réseau local, touchez Autoriser.',
        'Cela s’arrête quand l’ordinateur perd sa connexion. L’iPhone ne le dit pas : il passe alors directement par '
        'internet, et les sites voient votre adresse. Pour continuer, affichez un nouveau code sur l’ordinateur.',
        'À la fin, choisissez Désactivé au même endroit. Sinon, ordinateur éteint, les sites s’ouvrent très lentement '
        'ou pas du tout.'),
    it=('Inserisca il codice del computer', 'Ricevi', 'Un momento…', 'Ricevuto.',
        'Il tempo è scaduto. Crei un nuovo codice sul computer.', 'Codice sbagliato. Riprovi.',
        'Troppi codici sbagliati. Crei una nuova pagina sul computer.',
        'Un altro dispositivo o un’altra scheda ha già usato questo codice. Ne crei uno nuovo sul computer.',
        'Il computer non risponde. Controlli che il telefono sia nella stessa rete Wi-Fi.',
        'Installa {app}', 'Aggiungi a {app}', 'Copia le chiavi', 'Copiato. Apra {app} e incolli dagli appunti.', 'Scarica',
        'Selezioni il testo e lo copi.', 'Fine', 'Fatto. La pagina è chiusa.',
        'Le chiavi aprono il suo accesso. Non mandi a nessuno una foto di questa pagina.',
        'Se {app} apre una finestra con la nuova voce, la salvi: il segno di spunta o il pulsante in alto.',
        'Attivi la connessione in {app}. Il telefono chiede di una configurazione VPN: tocchi Consenti.',
        'Questi server sono di sconosciuti. Vedono quali siti apre. Non inserisca password della banca.',
        'L’elenco si rinnova da solo finché il computer è acceso e il telefono è in questa rete Wi-Fi. Se {app} '
        'chiede della '
        'rete locale, tocchi Consenti.',
        'Apra il file scaricato e scelga {app}.', 'Scarica l’impostazione',
        'Apra Impostazioni, tocchi in alto «Profilo scaricato», poi Installa. Ha 8 minuti.',
        'Nasconde alla rete solo i nomi dei siti. Non è una VPN.', 'Se il pulsante non fa nulla',
        'Internet tramite il computer', 'Copi l’indirizzo.', 'Copia l’indirizzo', 'Copiato.',
        'Apra Impostazioni, poi Wi-Fi. Tocchi la «i» accanto alla sua rete. In fondo: Configura proxy, Automatico. '
        'Incolli '
        'l’indirizzo in URL e salvi.',
        'Torni qui e controlli.', 'Controlla', 'Funziona. Safari e quasi tutte le app passano dal computer.',
        'Non ancora. Controlli l’indirizzo nelle impostazioni Wi-Fi e riprovi.',
        'Chiamate, giochi, posta e alcune chat non passano dal computer. Con i dati mobili non ha effetto.',
        'Collega Telegram', 'Telegram ha bisogno di una sua impostazione. Se chiede della rete locale, tocchi Consenti.',
        'Finisce quando il computer perde la connessione. L’iPhone non lo dice: va in internet direttamente e i siti '
        'vedono il suo indirizzo. Per continuare, mostri un nuovo codice sul computer.',
        'Alla fine scelga No nello stesso posto. Altrimenti, a computer spento, i siti si aprono molto lentamente o '
        'per niente.'),
    pt=('Digite o código do computador', 'Receber', 'Um momento…', 'Recebido.',
        'O tempo acabou. Crie um novo código no computador.', 'Código errado. Tente de novo.',
        'Muitos códigos errados. Crie uma nova página no computador.',
        'Outro aparelho ou outra aba já usou este código. Crie um novo no computador.',
        'O computador não responde. Veja se o celular está na mesma rede Wi-Fi.',
        'Instalar {app}', 'Adicionar ao {app}', 'Copiar as chaves', 'Copiado. Abra o {app} e cole da área de transferência.',
        'Baixar', 'Selecione o texto e copie você mesmo.', 'Concluir', 'Pronto. A página está fechada.',
        'As chaves abrem o seu acesso. Não envie a ninguém uma imagem desta página.',
        'Se o {app} abrir uma janela com a nova entrada, salve: a marca ou o botão no topo.',
        'Ligue a conexão no {app}. O telefone pergunta sobre uma configuração de VPN: toque em Permitir.',
        'Estes servidores são de estranhos. Eles veem os sites que você abre. Não digite senhas de banco por eles.',
        'A lista se renova sozinha enquanto o computador está ligado e o celular está neste Wi-Fi. Se o {app} '
        'perguntar sobre a '
        'rede local, toque em Permitir.',
        'Abra o arquivo baixado e escolha {app}.', 'Baixar o ajuste',
        'Abra Ajustes, toque em «Perfil Baixado» no topo e depois em Instalar. Você tem 8 minutos.',
        'Isto só esconde da rede os nomes dos sites. Não é uma VPN.', 'Se o botão não fizer nada',
        'Internet pelo computador', 'Copie o endereço.', 'Copiar o endereço', 'Copiado.',
        'Abra Ajustes e depois Wi-Fi. Toque no «i» ao lado da sua rede. Bem embaixo: Configurar Proxy, Automático. '
        'Cole o '
        'endereço em URL e salve.',
        'Volte aqui e verifique.', 'Verificar', 'Funciona. O Safari e a maioria dos apps passam pelo computador.',
        'Ainda não. Veja o endereço nos ajustes de Wi-Fi e tente de novo.',
        'Ligações, jogos, e-mail e alguns mensageiros não passam pelo computador. Nos dados móveis isto não vale.',
        'Conectar o Telegram', 'O Telegram precisa do próprio ajuste. Se ele perguntar sobre a rede local, toque em Permitir.',
        'Isto termina quando o computador perde a conexão. O iPhone não avisa: passa a acessar a internet '
        'diretamente, e os sites veem o seu endereço. Para continuar, mostre um novo código no computador.',
        'No fim, escolha Desativado no mesmo lugar. Senão, com o computador desligado, os sites abrem muito devagar '
        'ou não abrem.'),
    pl=('Wpisz kod z komputera', 'Odbierz', 'Chwila…', 'Odebrano.',
        'Czas minął. Utwórz nowy kod na komputerze.', 'Zły kod. Spróbuj jeszcze raz.',
        'Za dużo złych kodów. Utwórz nową stronę na komputerze.',
        'Inne urządzenie lub karta użyły już tego kodu. Utwórz nowy na komputerze.',
        'Komputer nie odpowiada. Sprawdź, czy telefon jest w tej samej sieci Wi-Fi.',
        'Zainstaluj {app}', 'Dodaj do {app}', 'Skopiuj klucze', 'Skopiowano. Otwórz {app} i wklej ze schowka.', 'Pobierz',
        'Zaznacz tekst i skopiuj go samodzielnie.', 'Zakończ', 'Gotowe. Strona jest zamknięta.',
        'Klucze otwierają twój dostęp. Nie wysyłaj nikomu zdjęcia tej strony.',
        'Jeśli {app} otworzy okno z nowym wpisem, zapisz go: znacznik lub przycisk u góry.',
        'Włącz połączenie w {app}. Telefon zapyta o konfigurację VPN: zezwól.',
        'To serwery obcych osób. Widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł do banku.',
        'Lista odnawia się sama, gdy komputer jest włączony, a telefon jest w tej sieci Wi-Fi. Jeśli {app} zapyta o sieć '
        'lokalną, zezwól.',
        'Otwórz pobrany plik i wybierz {app}.', 'Pobierz ustawienie',
        'Otwórz Ustawienia, stuknij u góry pobrany profil i zainstaluj go. Masz 8 minut.',
        'To tylko ukrywa przed siecią nazwy stron. To nie jest VPN.', 'Jeśli przycisk nie działa',
        'Internet przez komputer', 'Skopiuj adres.', 'Skopiuj adres', 'Skopiowano.',
        'Otwórz Ustawienia, potem Wi-Fi. Stuknij „i” obok swojej sieci. Na samym dole: Konfiguruj proxy, '
        'Automatycznie. Wklej '
        'adres w pole URL i zachowaj.',
        'Wróć tutaj i sprawdź.', 'Sprawdź', 'Działa. Safari i większość aplikacji idą przez komputer.',
        'Jeszcze nie. Sprawdź adres w ustawieniach Wi-Fi i spróbuj ponownie.',
        'Rozmowy, gry, poczta i część komunikatorów omijają komputer. W sieci komórkowej to nie działa.',
        'Połącz Telegram', 'Telegram potrzebuje własnego ustawienia. Jeśli zapyta o sieć lokalną, zezwól.',
        'To kończy się, gdy komputer straci połączenie. iPhone o tym nie powie: łączy się wtedy z internetem '
        'bezpośrednio, a strony widzą Twój adres. Aby kontynuować, pokaż na komputerze nowy kod.',
        'Na koniec wyłącz proxy w tym samym miejscu. Inaczej przy wyłączonym komputerze strony otwierają się bardzo '
        'wolno albo wcale.'),
    tr=('Bilgisayardaki kodu girin', 'Al', 'Bir saniye…', 'Alındı.',
        'Süre doldu. Bilgisayarda yeni bir kod oluşturun.', 'Kod yanlış. Yeniden deneyin.',
        'Çok fazla yanlış kod. Bilgisayarda yeni bir sayfa oluşturun.',
        'Bu kodu başka bir cihaz ya da sekme kullandı. Bilgisayarda yeni bir kod oluşturun.',
        'Bilgisayar yanıt vermiyor. Telefonun aynı Wi-Fi ağında olduğunu kontrol edin.',
        '{app} uygulamasını yükle', '{app} uygulamasına ekle', 'Anahtarları kopyala',
        'Kopyalandı. {app} uygulamasını açıp panodan yapıştırın.', 'İndir', 'Metni seçip kendiniz kopyalayın.', 'Bitir',
        'Tamam. Sayfa kapandı.',
        'Anahtarlar erişiminizi açar. Bu sayfanın görüntüsünü kimseye göndermeyin.',
        '{app} yeni kayıtla bir pencere açarsa kaydedin: üstteki onay işareti veya düğme.',
        '{app} uygulamasında bağlantıyı açın. Telefon VPN ayarını sorar: İzin Ver’e dokunun.',
        'Bu sunucular yabancılara ait. Hangi siteleri açtığınızı görürler. Banka parolalarınızı girmeyin.',
        'Bilgisayar açıkken ve telefon bu Wi-Fi ağındayken liste kendini yeniler. {app} yerel ağı sorarsa İzin Ver’e '
        'dokunun.',
        'İndirilen dosyayı açıp {app} uygulamasını seçin.', 'Ayarı indir',
        'Ayarlar’ı açın, üstteki indirilen profile dokunup yükleyin. 8 dakikanız var.',
        'Bu yalnızca site adlarını ağdan gizler. VPN değildir.', 'Düğme bir şey yapmazsa',
        'Bilgisayar üzerinden internet', 'Adresi kopyalayın.', 'Adresi kopyala', 'Kopyalandı.',
        'Ayarlar’ı, sonra Wi-Fi’yi açın. Ağınızın yanındaki “i” simgesine dokunun. En altta: Proxy’yi Ayarla, '
        'Otomatik. Adresi '
        'URL alanına yapıştırıp kaydedin.',
        'Buraya dönüp denetleyin.', 'Denetle', 'Çalışıyor. Safari ve çoğu uygulama bilgisayar üzerinden gidiyor.',
        'Henüz değil. Wi-Fi ayarlarındaki adresi kontrol edip yeniden deneyin.',
        'Aramalar, oyunlar, e-posta ve bazı mesajlaşma uygulamaları bilgisayardan geçmez. Mobil veride bu ayar '
        'etkisizdir.',
        'Telegram’ı bağla', 'Telegram’ın kendi ayarı gerekir. Yerel ağı sorarsa İzin Ver’e dokunun.',
        'Bu, bilgisayar bağlantısını kaybedince biter. iPhone bunu söylemez: doğrudan internete çıkar ve siteler '
        'kendi adresinizi görür. Devam etmek için bilgisayarda yeni bir kod gösterin.',
        'Bitince aynı yerde Kapalı’yı seçin. Yoksa bilgisayar kapalıyken siteler çok yavaş açılır ya da hiç açılmaz.'),
    ja=('コンピューターに表示されたコードを入力', '受け取る', 'お待ちください…', '受け取りました。',
        '時間切れです。コンピューターで新しいコードを作成してください。', 'コードが違います。もう一度お試しください。',
        '間違ったコードが多すぎます。コンピューターで新しいページを作成してください。',
        'このコードは別の端末またはタブで使用済みです。コンピューターで新しく作成してください。',
        'コンピューターが応答しません。同じ Wi-Fi に接続しているか確認してください。',
        '{app} をインストール', '{app} に追加', 'キーをコピー', 'コピーしました。{app} を開いて貼り付けてください。', 'ダウンロード',
        'テキストを選択してコピーしてください。', '完了', '完了しました。ページは閉じました。',
        'キーがあれば誰でも接続できます。この画面の画像を人に送らないでください。',
        '{app} に新しい項目の画面が出たら、上部のチェックマークかボタンで保存します。',
        '{app} で接続をオンにします。VPN 構成の追加を聞かれたら「許可」をタップします。',
        'これは知らない人のサーバーです。開いたサイトが相手に見えます。銀行のパスワードは入力しないでください。',
        'コンピューターがオンで、この Wi-Fi にいる間、リストは自動で更新されます。{app} がローカルネットワークについて聞いたら「許可」をタップします。',
        'ダウンロードしたファイルを開き、{app} を選びます。', '設定をダウンロード',
        '「設定」を開き、上部の「プロファイルがダウンロードされました」をタップしてインストールします。期限は 8 分です。',
        'サイト名をネットワークから隠すだけです。VPN ではありません。', 'ボタンが動かないとき',
        'コンピューター経由のインターネット', 'アドレスをコピーします。', 'アドレスをコピー', 'コピーしました。',
        '「設定」、「Wi-Fi」の順に開き、ネットワークの横の「i」をタップします。一番下の「プロキシを構成」で「自動」を選び、URL に貼り付けて保存します。',
        'ここに戻って確認します。', '確認', '使えます。Safari とほとんどのアプリがコンピューターを経由します。',
        'まだです。Wi-Fi 設定のアドレスを確認して、もう一度お試しください。',
        '通話、ゲーム、メール、一部のメッセージアプリは経由しません。モバイル通信では効きません。',
        'Telegram を接続', 'Telegram には専用の設定が必要です。ローカルネットワークについて聞かれたら「許可」をタップします。',
        'これはコンピューターの接続が切れたときに終わります。iPhone は知らせません。その後は直接インターネットにつ'
        'ながり、サイトにあなたのアドレスが見えます。続けるには、コンピューターで新しいコードを表示します。',
        '終わったら同じ場所で「オフ」を選びます。そのままだと、コンピューターがオフのときにサイトがとても遅くなるか、開きません。'),
    zh=('输入电脑上显示的代码', '接收', '请稍候…', '已收到。', '时间已到。请在电脑上创建新的代码。', '代码不对，请再试一次。',
        '错误次数太多。请在电脑上创建新的页面。', '这个代码已被其他设备或标签页使用。请在电脑上创建新的代码。',
        '电脑没有响应。请确认手机在同一个 Wi-Fi 中。', '安装 {app}', '添加到 {app}', '复制密钥',
        '已复制。打开 {app}，从剪贴板粘贴。', '下载', '请选中文字并自行复制。', '完成', '已完成，页面已关闭。',
        '密钥就是您的访问权限。不要把本页截图发给任何人。', '如果 {app} 打开了新条目的窗口，请点顶部的对勾或按钮保存。',
        '在 {app} 中打开连接。手机询问添加 VPN 配置时，点“允许”。',
        '这些服务器属于陌生人。他们能看到您打开哪些网站。不要通过它们输入银行密码。',
        '电脑开着且手机在这个 Wi-Fi 中时，列表会自动更新。如果 {app} 询问本地网络，请点“允许”。',
        '打开下载的文件并选择 {app}。', '下载设置', '打开“设置”，点顶部的“已下载描述文件”，再点“安装”。限时 8 分钟。',
        '这只对网络隐藏网站名称，不是 VPN。', '如果按钮没有反应',
        '通过电脑上网', '复制地址。', '复制地址', '已复制。',
        '打开“设置”，再打开“无线局域网”。点网络旁边的“i”。在最下方：“配置代理”、“自动”。把地址粘贴到 URL，然后存储。',
        '回到这里检查。', '检查', '可以用了。Safari 和大多数应用会通过电脑上网。', '还不行。请检查 Wi-Fi 设置中的地址，然后再试。',
        '通话、游戏、邮件和部分聊天应用不经过电脑。使用移动数据时此设置无效。',
        '连接 Telegram', 'Telegram 需要单独设置。如果它询问本地网络，请点“允许”。',
        '电脑断开连接时就会结束。iPhone '
        '不会提示：它会直接上网，网站会看到您自己的地址。要继续使用，请在电脑上显示新的二维码。',
        '用完后，在同一位置选择“关闭”。否则电脑关机时，网站会打开得很慢或打不开。'),
)
#: Lines that came later. Until somebody has translated one, the phone shows it in English.
_LATER = dict(
    w_allow=dict(en='Now look at the computer and press “Yes, allow”. This page then goes on by itself.',
                 ru='Теперь посмотрите на компьютер и нажмите «Да, разрешить». Эта страница откроется дальше сама.'),
    profile_vpn_note=dict(en='This profile adds a built-in IKEv2 VPN. It sends your traffic through your server. Remove it in Settings at any time.',
                          ru='Этот профиль добавляет встроенный VPN (IKEv2). Трафик пойдёт через ваш сервер. Удалить профиль можно в «Настройках» в любой момент.'),
)
WORDS = {language: {**dict(zip(_KEYS, texts, strict=True)),
                    **{key: words[language] for key, words in _LATER.items() if language in words}}
         for language, texts in _TEXTS.items()}
