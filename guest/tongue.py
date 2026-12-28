"""Furball in the user's language. The program is written in English; T() turns what it shows into theirs.
Rows: English | French | German | Spanish | Italian | Portuguese. {n} stands for a number, {t} for a time, {x} for anything."""
import re

TABLE = """
Home|Accueil|Start|Inicio|Home|Início
Today|Aujourd’hui|Heute|Hoy|Oggi|Hoje
Week|Semaine|Woche|Semana|Settimana|Semana
Documents|Documents|Dokumente|Documentos|Documenti|Documentos
About you|À propos de vous|Über Sie|Sobre ti|Su di te|Sobre si
Answer|Réponse|Antwort|Respuesta|Risposta|Resposta
Working now|En cours|In Arbeit|En curso|In corso|Em curso
Open the browser|Ouvrir le navigateur|Browser öffnen|Abrir el navegador|Apri il browser|Abrir o navegador
Hello|Bonjour|Hallo|Hola|Ciao|Olá
Good morning|Bonjour|Guten Morgen|Buenos días|Buongiorno|Bom dia
Good afternoon|Bon après-midi|Guten Tag|Buenas tardes|Buon pomeriggio|Boa tarde
Good evening|Bonsoir|Guten Abend|Buenas noches|Buonasera|Boa noite
I’m Furball, your assistant, powered by Claude. I keep your calendar and lists, write, look things up, and work in the apps you use. Tell me what you need in your own words. You see what I do on screen, and can step in at any time.|Je suis Furball, votre assistant, propulsé par Claude. Je tiens votre agenda et vos listes, j’écris, je cherche, et je travaille dans vos apps. Dites-moi ce qu’il vous faut, avec vos mots. Vous pouvez regarder ou reprendre la main à tout moment.|Ich bin Furball, Ihr Assistent, angetrieben von Claude. Ich führe Kalender und Listen, schreibe, recherchiere und arbeite in Ihren Apps. Sagen Sie mir in Ihren Worten, was Sie brauchen. Sie können jederzeit zusehen oder übernehmen.|Soy Furball, tu asistente, con tecnología de Claude. Llevo tu agenda y tus listas, escribo, busco y trabajo en tus apps. Dime lo que necesitas con tus palabras. Puedes mirar o tomar el control en cualquier momento.|Sono Furball, il tuo assistente, basato su Claude. Tengo agenda e liste, scrivo, cerco e lavoro nelle tue app. Dimmi cosa ti serve con parole tue. Puoi guardare o prendere il controllo in ogni momento.|Sou o Furball, o seu assistente, com tecnologia Claude. Trato da agenda e das listas, escrevo, pesquiso e trabalho nas suas apps. Diga-me do que precisa, por palavras suas. Pode ver ou assumir o controlo a qualquer momento.
{n} answer is ready for you.|{n} réponse est prête.|{n} Antwort ist fertig.|Hay {n} respuesta lista.|{n} risposta è pronta.|{n} resposta está pronta.
{n} answers are ready for you.|{n} réponses sont prêtes.|{n} Antworten sind fertig.|Hay {n} respuestas listas.|{n} risposte sono pronte.|{n} respostas estão prontas.
{n} more thing on the calendar today.|Encore {n} rendez-vous aujourd’hui.|Heute noch {n} Termin.|Queda {n} cita hoy.|Ancora {n} impegno oggi.|Mais {n} compromisso hoje.
{n} more things on the calendar today.|Encore {n} rendez-vous aujourd’hui.|Heute noch {n} Termine.|Quedan {n} citas hoy.|Ancora {n} impegni oggi.|Mais {n} compromissos hoje.
Nothing more on the calendar today.|Plus rien à l’agenda aujourd’hui.|Heute steht nichts mehr an.|Nada más en la agenda hoy.|Nient’altro in agenda oggi.|Nada mais na agenda hoje.
Your calendar is clear today.|Rien à l’agenda aujourd’hui.|Heute ist nichts geplant.|Hoy no tienes nada en la agenda.|Oggi l’agenda è libera.|Hoje a agenda está livre.
You’re in {x} until {t}.|En ce moment : {x}, jusqu’à {t}.|Gerade: {x}, bis {t}.|Ahora: {x}, hasta las {t}.|Adesso: {x}, fino alle {t}.|Agora: {x}, até às {t}.
{n} things to do, none of them today.|{n} tâches à faire, aucune pour aujourd’hui.|{n} offene Aufgaben, heute ist keine fällig.|{n} tareas pendientes, ninguna para hoy.|{n} cose da fare, nessuna per oggi.|{n} tarefas por fazer, nenhuma para hoje.
{n} thing to do, but not today.|{n} tâche à faire, pas pour aujourd’hui.|{n} offene Aufgabe, heute nicht fällig.|{n} tarea pendiente, no para hoy.|{n} cosa da fare, non per oggi.|{n} tarefa por fazer, não para hoje.
{n} thing to do.|{n} tâche à faire.|{n} offene Aufgabe.|{n} tarea pendiente.|{n} cosa da fare.|{n} tarefa por fazer.
{n} things to do.|{n} tâches à faire.|{n} offene Aufgaben.|{n} tareas pendientes.|{n} cose da fare.|{n} tarefas por fazer.
NEXT|Ensuite|Als Nächstes|Siguiente|Prossimo|A seguir
TODAY|Aujourd’hui|Heute|Hoy|Oggi|Hoje
COMING UP|À venir|Demnächst|Próximamente|In arrivo|Em breve
TO DO|À faire|Zu tun|Por hacer|Da fare|Por fazer
To do|À faire|Zu tun|Por hacer|Da fare|Por fazer
RECENT|Récent|Zuletzt|Reciente|Recenti|Recente
REQUESTS|Demandes|Anfragen|Peticiones|Richieste|Pedidos
+ ADD|+ Ajouter|+ Neu|+ Añadir|+ Aggiungi|+ Adicionar
+ NEW|+ Nouvelle|+ Neu|+ Nueva|+ Nuova|+ Nova
+ CONNECT|+ Connecter|+ Verbinden|+ Conectar|+ Collega|+ Ligar
DISCONNECT|Déconnecter|Trennen|Desconectar|Scollega|Desligar
Tomorrow|Demain|Morgen|Mañana|Domani|Amanhã
Yesterday|Hier|Gestern|Ayer|Ieri|Ontem
When someone emails me, draft a reply|Quand on m’écrit, prépare une réponse|Wenn mir jemand schreibt, entwirf eine Antwort|Cuando me escriba alguien, redacta una respuesta|Quando qualcuno mi scrive, prepara una risposta|Quando alguém me escrever, prepara uma resposta
When a price on this page drops, tell me: https://|Quand un prix baisse sur cette page, préviens-moi : https://|Wenn ein Preis auf dieser Seite fällt, sag mir Bescheid: https://|Cuando baje un precio en esta página, avísame: https://|Quando un prezzo su questa pagina scende, avvisami: https://|Quando um preço nesta página baixar, avisa-me: https://
WHAT I DID LAST|Ce que j’ai fait en dernier|Zuletzt von mir erledigt|Lo último que hice|L’ultima cosa che ho fatto|O que fiz por último
Whatever I do or remind you of shows up here.|Tout ce que je fais ou vous rappelle s’affiche ici.|Was ich tue oder woran ich Sie erinnere, steht hier.|Todo lo que hago o te recuerdo aparece aquí.|Qui compare ciò che faccio o ti ricordo.|Aqui aparece tudo o que faço ou lhe lembro.
Open the document|Ouvrir le document|Dokument öffnen|Abrir el documento|Apri il documento|Abrir o documento
All clear|Rien de prévu|Alles erledigt|Todo despejado|Tutto libero|Tudo em dia
Nothing else to do.|Rien d’autre à faire.|Sonst nichts zu tun.|Nada más que hacer.|Nient’altro da fare.|Mais nada por fazer.
Ask about it|Poser une question|Dazu fragen|Preguntar sobre esto|Chiedi in merito|Perguntar sobre isto
TO DO NEXT|À faire ensuite|Als Nächstes zu tun|Lo próximo por hacer|Prossima cosa da fare|A fazer a seguir
Late|En retard|Überfällig|Atrasado|In ritardo|Atrasado
Undo|Annuler|Rückgängig|Deshacer|Annulla|Anular
All day|Journée|Ganztägig|Todo el día|Tutto il giorno|Dia todo
all day|toute la journée|ganztägig|todo el día|tutto il giorno|dia todo
to {t}|jusqu’à {t}|bis {t}|hasta {t}|fino a {t}|até {t}
in {n} minute|dans {n} minute|in {n} Minute|en {n} minuto|tra {n} minuto|em {n} minuto
in {n} minutes|dans {n} minutes|in {n} Minuten|en {n} minutos|tra {n} minuti|em {n} minutos
in {n} hour|dans {n} heure|in {n} Stunde|en {n} hora|tra {n} ora|em {n} hora
in {n} hours|dans {n} heures|in {n} Stunden|en {n} horas|tra {n} ore|em {n} horas
in {n} h {n}|dans {n} h {n}|in {n} Std. {n}|en {n} h {n}|tra {n} h {n}|em {n} h {n}
now|maintenant|jetzt|ahora|adesso|agora
was due|c’était prévu|war fällig|estaba previsto|era previsto|estava previsto
Nothing planned.|Rien de prévu.|Nichts geplant.|Nada previsto.|Niente in programma.|Nada previsto.
Nothing planned yet.|Rien de prévu pour l’instant.|Noch nichts geplant.|Aún no hay nada previsto.|Ancora niente in programma.|Ainda nada previsto.
Nothing to do.|Rien à faire.|Nichts zu tun.|Nada por hacer.|Niente da fare.|Nada por fazer.
What you ask for is kept here.|Vos demandes sont gardées ici.|Ihre Anfragen bleiben hier.|Lo que pides se guarda aquí.|Ciò che chiedi resta qui.|O que pede fica guardado aqui.
Try “{x}”|Essayez « {x} »|Versuchen Sie „{x}“|Prueba «{x}»|Prova «{x}»|Experimente «{x}»
Dentist on Tuesday at 3|Dentiste mardi à 15 h|Zahnarzt am Dienstag um 15 Uhr|Dentista el martes a las 3|Dentista martedì alle 15|Dentista terça às 15h
Remind me on the 1st to pay the rent|Me rappeler le 1er de payer le loyer|Am 1. an die Miete erinnern|Recuérdame el día 1 pagar el alquiler|Ricordami il 1° di pagare l’affitto|Lembra-me no dia 1 de pagar a renda
Find three quiet cafés near me and compare them|Trouver trois cafés calmes près de moi et les comparer|Drei ruhige Cafés in der Nähe finden und vergleichen|Busca tres cafés tranquilos cerca y compáralos|Trova tre caffè tranquilli qui vicino e confrontali|Encontra três cafés sossegados aqui perto e compara-os
and {n} more, see all dates|et {n} autres, voir toutes les dates|und {n} weitere, alle Termine zeigen|y {n} más, ver todas las fechas|e ancora {n}, vedi tutte le date|e mais {n}, ver todas as datas
and {n} later, see all dates|et {n} plus tard, voir toutes les dates|und {n} später, alle Termine zeigen|y {n} más adelante, ver todas las fechas|e {n} più avanti, vedi tutte le date|e {n} mais tarde, ver todas as datas
and {n} more, see them all|et {n} autres, tout voir|und {n} weitere, alle zeigen|y {n} más, ver todo|e ancora {n}, vedi tutto|e mais {n}, ver tudo
and {n} more|et {n} autres|und {n} weitere|y {n} más|e ancora {n}|e mais {n}
Good to know: your calendar, notes and files are kept on this computer. What you write to me, and what I read to help you, goes to Anthropic, the company behind Claude.|Bon à savoir : agenda, notes et fichiers restent sur cet ordinateur. Ce que vous m’écrivez, et ce que je lis pour vous aider, va chez Anthropic, l’entreprise derrière Claude.|Gut zu wissen: Kalender, Notizen und Dateien bleiben auf diesem Computer. Was Sie mir schreiben und was ich dafür lese, geht an Anthropic, die Firma hinter Claude.|Conviene saberlo: agenda, notas y archivos se guardan en este ordenador. Lo que me escribes, y lo que leo para ayudarte, va a Anthropic, la empresa de Claude.|Buono a sapersi: agenda, note e file restano su questo computer. Ciò che mi scrivi, e ciò che leggo per aiutarti, va ad Anthropic, l’azienda di Claude.|Bom saber: agenda, notas e ficheiros ficam neste computador. O que me escreve, e o que leio para ajudar, vai para a Anthropic, a empresa do Claude.
My name is…|Je m’appelle…|Ich heiße …|Me llamo…|Mi chiamo…|Chamo-me…
Get to know me|Faisons connaissance|Kennenlernen|Conóceme|Conosciamoci|Conhecer-me
Connect my calendar|Connecter mon agenda|Meinen Kalender verbinden|Conectar mi calendario|Collega il mio calendario|Ligar o meu calendário
Show me what you can do|Montrez-moi ce que vous savez faire|Was können Sie alles?|Enséñame qué sabes hacer|Mostrami cosa sai fare|Mostre-me o que sabe fazer
Bigger writing|Écrire plus gros|Größere Schrift|Letra más grande|Caratteri più grandi|Letra maior
Normal writing|Taille normale|Normale Schrift|Letra normal|Caratteri normali|Letra normal
Ask Furball for anything|Demandez ce que vous voulez à Furball|Fragen Sie Furball, was Sie möchten|Pídele a Furball lo que quieras|Chiedi a Furball quello che vuoi|Peça ao Furball o que quiser
Ask for anything|Demandez ce que vous voulez|Fragen Sie, was Sie möchten|Pide lo que quieras|Chiedi quello che vuoi|Peça o que quiser
Ask Furball|Demander à Furball|Furball fragen|Preguntar a Furball|Chiedi a Furball|Perguntar ao Furball
Draft: {x}|Brouillon : {x}|Entwurf: {x}|Borrador: {x}|Bozza: {x}|Rascunho: {x}
Click to answer|Cliquez pour répondre|Zum Antworten klicken|Haz clic para responder|Clicca per rispondere|Clique para responder
One moment…|Un instant…|Einen Moment …|Un momento…|Un momento…|Um momento…
{n} of {n}|{n} sur {n}|{n} von {n}|{n} de {n}|{n} di {n}|{n} de {n}
Your shop|Votre boutique|Ihr Shop|Tu tienda|Il tuo negozio|A sua loja
Thinking it through|Je réfléchis|Ich denke nach|Lo estoy pensando|Ci sto pensando|Estou a pensar
You can go on with something else. I’ll tell you when it’s ready.|Vous pouvez faire autre chose. Je vous préviens quand c’est prêt.|Sie können etwas anderes tun. Ich melde mich, wenn es fertig ist.|Puedes seguir con otra cosa. Te aviso cuando esté listo.|Puoi fare altro. Ti avviso quando è pronto.|Pode fazer outra coisa. Aviso quando estiver pronto.
Leave {t}|Départ {t}|Abfahrt {t}|Salir {t}|Partenza {t}|Partida {t}
Bringing this up to date|Mise à jour en cours|Wird auf den neuesten Stand gebracht|Poniendo esto al día|Lo aggiorno|A atualizar isto
Print or share|Imprimer ou partager|Drucken oder teilen|Imprimir o compartir|Stampa o condividi|Imprimir ou partilhar
Thinking|Je réfléchis|Ich denke nach|Pensando|Ci penso|A pensar
I’ll go on when you’re done here|Je reprends dès que vous avez fini ici|Ich mache weiter, sobald Sie hier fertig sind|Sigo cuando termines aquí|Riprendo quando hai finito qui|Continuo quando terminar aqui
Carry on|Continuer|Weitermachen|Continuar|Continua|Continuar
Stop|Arrêter|Stopp|Parar|Ferma|Parar
{t}, {n} more after this|{t}, encore {n} ensuite|{t}, danach noch {n}|{t}, {n} más después|{t}, ancora {n} in attesa|{t}, mais {n} a seguir
Conversations|Conversations|Gespräche|Conversaciones|Conversazioni|Conversas
Close|Fermer|Schließen|Cerrar|Chiudi|Fechar
Close {x}|Fermer {x}|{x} schließen|Cerrar {x}|Chiudi {x}|Fechar {x}
Drag to move|Glisser pour déplacer|Zum Verschieben ziehen|Arrastrar para mover|Trascina per spostare|Arrastar para mover
Put something next to it|Placer autre chose à côté|Etwas daneben öffnen|Poner algo al lado|Affianca qualcosa|Pôr algo ao lado
Put it next to this|Placer à côté de cette fenêtre|Neben dieses Fenster|Poner junto a esta ventana|Affianca a questa finestra|Pôr ao lado desta janela
One above the other|L’une au-dessus de l’autre|Übereinander|Una encima de otra|Una sopra l’altra|Uma por cima da outra
{x} couldn’t be installed|{x} n’a pas pu être installé|{x} konnte nicht installiert werden|No se pudo instalar {x}|Non è stato possibile installare {x}|Não foi possível instalar {x}
Ask me to try it another way.|Demandez-moi d’essayer autrement.|Bitten Sie mich, es anders zu versuchen.|Pídeme que lo intente de otra manera.|Chiedimi di provare in un altro modo.|Peça-me para tentar de outra forma.
{x} is removed|{x} est retiré|{x} ist entfernt|{x} se ha quitado|{x} è stato rimosso|{x} foi removido
Paused, because it needs it: {x}|En pause, car l’app est nécessaire : {x}|Pausiert, weil die App dafür nötig ist: {x}|En pausa, porque necesita la app: {x}|In pausa, perché serve l’app: {x}|Em pausa, porque precisa da app: {x}
Same size|Même taille|Gleich groß|Mismo tamaño|Stessa dimensione|Mesmo tamanho
Full screen|Plein écran|Ganzer Bildschirm|Pantalla completa|Schermo intero|Ecrã inteiro
Leave full screen|Quitter le plein écran|Vollbild beenden|Salir de pantalla completa|Esci da schermo intero|Sair do ecrã inteiro
Side by side|Côte à côte|Nebeneinander|Lado a lado|Affianca|Lado a lado
One at a time|Un à la fois|Einzeln|De uno en uno|Uno alla volta|Um de cada vez
Edit|Modifier|Bearbeiten|Editar|Modifica|Editar
Save to my Mac|Vers le Mac|An den Mac|Al Mac|Al Mac|Para o Mac
Sending…|Envoi…|Wird gesendet …|Enviando…|Invio…|A enviar…
On your Mac|Sur votre Mac|Auf dem Mac|En tu Mac|Sul tuo Mac|No seu Mac
Mac not reached|Mac injoignable|Mac nicht erreicht|Mac no disponible|Mac non raggiunto|Mac indisponível
Storage nearly full|Stockage presque plein|Speicher fast voll|Almacenamiento casi lleno|Spazio quasi esaurito|Armazenamento quase cheio
Too much open, close a window|Trop de fenêtres ouvertes|Zu viel offen: Fenster schließen|Demasiadas ventanas abiertas|Troppe finestre aperte|Demasiadas janelas abertas
Reply to|Réponse à|Antwort auf|Respuesta a|Risposta a|Resposta a
Reply, or ask something new|Répondez, ou demandez autre chose|Antworten oder etwas Neues fragen|Responde o pide algo nuevo|Rispondi o chiedi altro|Responda ou peça algo novo
Copy|Copier|Kopieren|Copiar|Copia|Copiar
Copied|Copié|Kopiert|Copiado|Copiato|Copiado
Draft copied|Brouillon copié|Entwurf kopiert|Borrador copiado|Bozza copiata|Rascunho copiado
{n} drafts copied|{n} brouillons copiés|{n} Entwürfe kopiert|{n} borradores copiados|{n} bozze copiate|{n} rascunhos copiados
Copy this|Copier ce texte|Das kopieren|Copiar esto|Copia questo|Copiar isto
Remove|Supprimer|Entfernen|Quitar|Rimuovi|Remover
Click again to {x}|Cliquez encore pour confirmer|Zum Bestätigen noch einmal klicken|Haz clic otra vez para confirmar|Clicca ancora per confermare|Clique outra vez para confirmar
Open in my mail|Ouvrir dans mon mail|In meiner Mail öffnen|Abrir en mi correo|Apri nella mia posta|Abrir no meu e-mail
Opening…|Ouverture…|Wird geöffnet …|Abriendo…|Apertura…|A abrir…
Open on your Mac|Ouvert sur votre Mac|Auf dem Mac geöffnet|Abierto en tu Mac|Aperto sul tuo Mac|Aberto no seu Mac
Mac not reached. Copy it instead|Mac injoignable. Copiez plutôt le texte|Mac nicht erreicht. Bitte kopieren|Mac no disponible. Cópialo|Mac non raggiunto. Copia il testo|Mac indisponível. Copie o texto
Mail|Mail|Mail|Correo|Posta|E-mail
Messages|Messages|Nachrichten|Mensajes|Messaggi|Mensagens
Send to Mac, to print or share|Vers le Mac, pour imprimer ou partager|An den Mac, zum Drucken oder Teilen|Al Mac, para imprimir o compartir|Al Mac, per stampare o condividere|Para o Mac, para imprimir ou partilhar
Save both to my Mac|Les deux vers le Mac|Beide an den Mac|Los dos al Mac|Entrambi al Mac|Os dois para o Mac
Save all {n} to my Mac|Les {n} vers le Mac|Alle {n} an den Mac|Los {n} al Mac|Tutti e {n} al Mac|Os {n} para o Mac
On your Mac, in Downloads|Sur votre Mac, dans Téléchargements|Auf dem Mac, unter Downloads|En tu Mac, en Descargas|Sul Mac, in Download|No seu Mac, em Transferências
Mac not reached. Try again|Mac injoignable. Réessayez|Mac nicht erreicht. Noch einmal versuchen|Mac no disponible. Inténtalo otra vez|Mac non raggiunto. Riprova|Mac indisponível. Tente outra vez
Open {x}|Ouvrir {x}|{x} öffnen|Abrir {x}|Apri {x}|Abrir {x}
See the page “{x}”|Voir la page « {x} »|Seite „{x}“ zeigen|Ver la página «{x}»|Vedi la pagina «{x}»|Ver a página «{x}»
Next answer|Réponse suivante|Nächste Antwort|Siguiente respuesta|Risposta successiva|Resposta seguinte
Read it all|Tout lire|Alles lesen|Leer todo|Leggi tutto|Ler tudo
Hide|Masquer|Ausblenden|Ocultar|Nascondi|Ocultar
Done|Fait|Fertig|Hecho|Fatto|Feito
Show details|Afficher les détails|Details anzeigen|Mostrar detalles|Mostra i dettagli|Mostrar detalhes
Show less|Réduire|Weniger zeigen|Mostrar menos|Mostra meno|Mostrar menos
Show the whole text|Afficher tout le texte|Ganzen Text anzeigen|Mostrar el texto completo|Mostra tutto il testo|Mostrar o texto todo
Next: {x}|Ensuite : {x}|Als Nächstes: {x}|Siguiente: {x}|Prossima: {x}|Seguinte: {x}
Done: {x}|Fait : {x}|Fertig: {x}|Hecho: {x}|Fatto: {x}|Feito: {x}
Needs you: {x}|À vous : {x}|Braucht Sie: {x}|Te necesita: {x}|Serve una risposta: {x}|Precisa de si: {x}
Needs you|À vous|Braucht Sie|Te necesita|Serve una risposta|Precisa de si
NEEDS YOU|À vous|Braucht Sie|Te necesita|Serve una risposta|Precisa de si
READY|Prêt|Fertig|Listo|Pronto|Pronto
WORKING|En cours|In Arbeit|En curso|In corso|Em curso
STOPPED|Arrêté|Gestoppt|Parado|Fermato|Parado
Stopped|Arrêté|Gestoppt|Parado|Fermato|Parado
DONE|Fait|Erledigt|Hecho|Fatto|Feito
LATER|Plus tard|Später|Después|Dopo|Depois
Replaced|Remplacé|Ersetzt|Versión anterior|Versione precedente|Versão anterior
Paused. It does nothing until you switch it on again.|En pause. Rien ne se passe tant que vous ne la réactivez pas.|Angehalten. Es passiert nichts, bis Sie es wieder einschalten.|En pausa. No hace nada hasta que la actives de nuevo.|In pausa. Non fa nulla finché non la riattivi.|Em pausa. Não faz nada até a ativar de novo.
Running now|En cours|Läuft gerade|En marcha|In corso|Em curso
Starting|Démarre|Startet|Empezando|Si avvia|A começar
Late, still trying|En retard, j’essaie encore|Verspätet, ich versuche es noch|Con retraso, sigo intentándolo|In ritardo, sto riprovando|Atrasado, ainda a tentar
Late: it starts when I’m done here|En retard : démarre dès que j’ai fini ici|Verspätet: startet, sobald ich hier fertig bin|Con retraso: empieza cuando termine esto|In ritardo: parte appena finisco qui|Atrasado: começa quando eu acabar isto
Did not finish|Inachevé|Nicht fertig geworden|No terminó|Non finito|Não terminou
Waiting its turn|En attente|Wartet|En espera|In attesa|Em espera
Click to change it or take it off|Cliquez pour modifier ou retirer|Klicken zum Ändern oder Entfernen|Haz clic para cambiarlo o quitarlo|Clicca per cambiarlo o toglierlo|Clique para alterar ou retirar
Got it, I have your message|C’est bien arrivé|Angekommen, ich habe Ihre Nachricht|Recibido, tengo tu mensaje|Ricevuto, ho il tuo messaggio|Recebi a sua mensagem
I have it, and see to it as soon as I can|C’est bien arrivé, je m’en occupe dès que possible|Ist da, ich kümmere mich so bald wie möglich darum|Lo tengo, me ocupo en cuanto pueda|Ce l’ho, me ne occupo appena posso|Já tenho, trato disso assim que puder
Arrived|Reçu|Angekommen|Recibido|Ricevuto|Recebido
Noted. That comes after this|C’est noté, juste après ceci|Notiert, kommt danach|Anotado, va después de esto|Segnato, viene dopo questo|Anotado, vem a seguir
Working on it.|J’y travaille.|Ich bin dabei.|Estoy en ello.|Ci sto lavorando.|Estou a tratar disso.
You asked: {x}|Votre demande : {x}|Ihre Anfrage: {x}|Pediste: {x}|Hai chiesto: {x}|Pediu: {x}
Check of your change|Vérification de votre modification|Prüfung Ihrer Änderung|Revisión de tu cambio|Controllo della tua modifica|Verificação da sua alteração
This was stopped before it finished.|Arrêté avant la fin.|Das wurde vor dem Ende gestoppt.|Se paró antes de terminar.|Fermato prima della fine.|Foi parado antes de terminar.
Stopped before it finished.|Arrêté avant la fin.|Vor dem Ende gestoppt.|Parado antes de terminar.|Fermato prima della fine.|Parado antes de terminar.
Reply to pick it up from here.|Répondez pour reprendre d’ici.|Antworte, um hier weiterzumachen.|Responde para seguir desde aquí.|Rispondi per riprendere da qui.|Responda para continuar daqui.
IN LINE, AND EARLIER|En attente et précédentes|Wartend und frühere|En espera y anteriores|In attesa e precedenti|Em espera e anteriores
EARLIER|Vos demandes|Ihre Anfragen|Tus peticiones|Le tue richieste|Os seus pedidos
All dates|Toutes les dates|Alle Termine|Todas las fechas|Tutte le date|Todas as datas
MONTH|Mois|Monat|Mes|Mese|Mês
WEEK|Semaine|Woche|Semana|Settimana|Semana
ALL DATES|Toutes les dates|Alle Termine|Todas las fechas|Tutte le date|Todas as datas
THIS WEEK|Cette semaine|Diese Woche|Esta semana|Questa settimana|Esta semana
NEXT  →|Suivante  →|Nächste  →|Siguiente  →|Successiva  →|Seguinte  →
←  PREVIOUS|←  Précédente|←  Vorige|←  Anterior|←  Precedente|←  Anterior
←  BACK|←  Retour|←  Zurück|←  Atrás|←  Indietro|←  Voltar
{n} in the year ahead|{n} dans l’année à venir|{n} im kommenden Jahr|{n} en el próximo año|{n} nel prossimo anno|{n} no próximo ano
{n} more, scroll down|{n} de plus, faites défiler|{n} weitere, nach unten scrollen|{n} más, desplázate|ancora {n}, scorri|mais {n}, desça
{n}–{n} of {n}, scroll for more|{n}–{n} sur {n}, faites défiler|{n}–{n} von {n}, scrollen für mehr|{n}–{n} de {n}, desplázate|{n}–{n} di {n}, scorri|{n}–{n} de {n}, desça
{n}–{n} of {n} rows, scroll for more|rangées {n}–{n} sur {n}, faites défiler|Reihe {n}–{n} von {n}, scrollen für mehr|filas {n}–{n} de {n}, desplázate|righe {n}–{n} di {n}, scorri|linhas {n}–{n} de {n}, desça
{n} open|{n} à faire|{n} offen|{n} pendientes|{n} da fare|{n} por fazer
Nothing left to do.|Plus rien à faire.|Nichts mehr zu tun.|No queda nada por hacer.|Non resta nulla da fare.|Nada por fazer.
What you tick off is kept here.|Ce que vous cochez est gardé ici.|Abgehaktes bleibt hier.|Lo que marcas se guarda aquí.|Ciò che spunti resta qui.|O que assinala fica aqui.
Put back|Remettre|Zurückholen|Devolver|Rimetti|Repor
Reminder|Rappel|Erinnerung|Recordatorio|Promemoria|Lembrete
CALENDAR|Agenda|Kalender|Agenda|Agenda|Agenda
REMINDER|Rappel|Erinnerung|Recordatorio|Promemoria|Lembrete
SOMETHING I DO FOR YOU|Ce que je fais pour vous|Etwas, das ich für Sie tue|Algo que hago por ti|Qualcosa che faccio per te|Algo que faço por si
No date|Sans date|Kein Datum|Sin fecha|Senza data|Sem data
Change or ask about it|Modifier ou demander|Ändern oder fragen|Cambiar o preguntar|Modifica o chiedi|Mudar ou perguntar
Change or add|Modifier ou ajouter|Ändern oder ergänzen|Cambiar o añadir|Modifica o aggiungi|Mudar ou adicionar
Run it now|Lancer maintenant|Jetzt ausführen|Hacerlo ahora|Esegui ora|Fazer agora
Delete|Supprimer|Löschen|Eliminar|Elimina|Eliminar
WHAT I KNOW ABOUT YOU|Ce que je sais de vous|Was ich über Sie weiß|Lo que sé de ti|Cosa so di te|O que sei sobre si
Edit my notes|Modifier mes notes|Notizen bearbeiten|Editar mis notas|Modifica le note|Editar as notas
Nothing noted yet. When you tell me something that will still matter next month, I note it here.|Rien de noté pour l’instant. Ce qui comptera encore le mois prochain, je le note ici.|Noch nichts notiert. Was nächsten Monat noch zählt, notiere ich hier.|Nada anotado aún. Lo que siga importando el mes que viene lo apunto aquí.|Ancora nessuna nota. Ciò che conterà anche il mese prossimo lo annoto qui.|Ainda nada anotado. O que ainda importar no próximo mês, anoto aqui.
WHAT I DO ON MY OWN|Ce que je fais tout seul|Was ich von selbst tue|Lo que hago por mi cuenta|Cosa faccio da solo|O que faço sozinho
Nothing yet.|Rien encore.|Noch nichts.|Nada todavía.|Ancora niente.|Ainda nada.
CALENDARS|Agendas|Kalender|Calendarios|Calendari|Calendários
None connected.|Aucun connecté.|Keiner verbunden.|Ninguno conectado.|Nessuno collegato.|Nenhum ligado.
EMAIL|E-mail|E-Mail|Correo|E-mail|E-mail
So I can see who has replied, and chase who hasn’t.|Pour voir qui a répondu et relancer les autres.|Damit ich sehe, wer geantwortet hat, und nachhake.|Para ver quién ha respondido e insistir al resto.|Per vedere chi ha risposto e sollecitare gli altri.|Para ver quem respondeu e insistir com os outros.
READING|Lecture|Anzeige|Lectura|Lettura|Leitura
Weather|Météo|Wetter|El tiempo|Meteo|Meteorologia
Add your city|Ajouter votre ville|Ihre Stadt angeben|Añade tu ciudad|Aggiungi la tua città|Adicionar a sua cidade
Weather from Open-Meteo.com. It gets only the rough position of your city.|Météo d’Open-Meteo.com. Ce service ne reçoit que la position approximative de votre ville.|Wetter von Open-Meteo.com. Der Dienst erhält nur die ungefähre Lage Ihrer Stadt.|El tiempo es de Open-Meteo.com. Solo recibe la posición aproximada de tu ciudad.|Meteo di Open-Meteo.com. Riceve solo la posizione approssimativa della tua città.|Meteorologia de Open-Meteo.com. Recebe apenas a posição aproximada da sua cidade.
Clear|Dégagé|Klar|Despejado|Sereno|Céu limpo
Cloudy|Nuageux|Bewölkt|Nublado|Nuvoloso|Nublado
Fog|Brouillard|Nebel|Niebla|Nebbia|Nevoeiro
Rain|Pluie|Regen|Lluvia|Pioggia|Chuva
Snow|Neige|Schnee|Nieve|Neve|Neve
Rain from {t}|Pluie dès {t}|Regen ab {t}|Lluvia desde las {t}|Pioggia dalle {t}|Chuva a partir das {t}
Snow from {t}|Neige dès {t}|Schnee ab {t}|Nieve desde las {t}|Neve dalle {t}|Neve a partir das {t}
Dry from {t}|Sec dès {t}|Trocken ab {t}|Seco desde las {t}|Asciutto dalle {t}|Seco a partir das {t}
Screen|Écran|Bildschirm|Pantalla|Schermo|Ecrã
Follows the day|Suit le jour|Folgt dem Tag|Sigue el día|Segue il giorno|Segue o dia
Light|Clair|Hell|Claro|Chiaro|Claro
Dark|Sombre|Dunkel|Oscuro|Scuro|Escuro
Text size|Taille du texte|Schriftgröße|Tamaño de letra|Dimensione testo|Tamanho da letra
Larger|Plus gros|Größer|Más grande|Più grandi|Maior
Normal|Normale|Normal|Normal|Normale|Normal
Clock|Heure|Uhr|Reloj|Orologio|Relógio
Language|Langue|Sprache|Idioma|Lingua|Língua
For the curious: everything I do, step by step|Pour les curieux : tout ce que je fais, pas à pas|Für Neugierige: alles, was ich tue, Schritt für Schritt|Para curiosos: todo lo que hago, paso a paso|Per i curiosi: tutto ciò che faccio, passo passo|Para curiosos: tudo o que faço, passo a passo
Attach a file from your Mac|Joindre un fichier du Mac|Datei vom Mac anhängen|Adjuntar un archivo del Mac|Allega un file dal Mac|Anexar ficheiro do Mac
Drop it here|Déposez-le ici|Hier ablegen|Suéltalo aquí|Rilascialo qui|Largue-o aqui
What shall I do with it?|Que dois-je en faire ?|Was soll ich damit machen?|¿Qué hago con él?|Cosa devo farne?|O que faço com ele?
What shall I do with them?|Que dois-je en faire ?|Was soll ich damit machen?|¿Qué hago con ellos?|Cosa devo farne?|O que faço com eles?
Take a look at this|Regardez ceci|Sehen Sie sich das an|Échale un vistazo a esto|Dai un’occhiata a questo|Veja isto
MADE FOR YOU|Fait pour vous|Für Sie erstellt|Hecho para ti|Fatto per te|Feito para si
All files|Tous les fichiers|Alle Dateien|Todos los archivos|Tutti i file|Todos os ficheiros
Lists that stay up to date by themselves: customers, orders, who has replied.|Des listes toujours à jour : clients, commandes, qui a répondu.|Listen, die von selbst aktuell bleiben: Kunden, Aufträge, wer geantwortet hat.|Listas que se mantienen al día: clientes, pedidos, quién respondió.|Liste sempre aggiornate: clienti, ordini, chi ha risposto.|Listas sempre em dia: clientes, encomendas, quem respondeu.
Anything I make for you is kept here, ready to open. Ask for a letter, a spreadsheet or a plan.|Tout ce que je fais pour vous est gardé ici. Demandez une lettre, un tableau ou un plan.|Alles, was ich für Sie mache, liegt hier. Bitten Sie um einen Brief, eine Tabelle oder einen Plan.|Todo lo que hago para ti se guarda aquí. Pide una carta, una hoja de cálculo o un plan.|Tutto ciò che preparo per te resta qui. Chiedi una lettera, un foglio o un piano.|Tudo o que faço para si fica aqui. Peça uma carta, uma folha ou um plano.
Changed by you|Modifié par vous|Von Ihnen geändert|Cambiado por ti|Modificato da te|Alterado por si
You|Vous|Sie|Tú|Tu|Você
Take it off the list|Retirer de la liste|Von der Liste nehmen|Quitar de la lista|Togli dalla lista|Tirar da lista
Change this request|Modifier cette demande|Diese Bitte ändern|Cambiar esta petición|Cambia questa richiesta|Alterar este pedido
Do this next|Faire ensuite|Danach machen|Hacer después|Fallo dopo|Fazer a seguir
Tell Furball now|Dire à Furball maintenant|Furball jetzt sagen|Decir a Furball ahora|Dillo ora a Furball|Dizer já ao Furball
While I’m working|Pendant que je travaille|Während ich arbeite|Mientras trabajo|Mentre lavoro|Enquanto trabalho
Reply, or ask for something new|Répondez, ou demandez autre chose|Antworte oder frag etwas Neues|Responde o pide algo nuevo|Rispondi o chiedi altro|Responda ou peça algo novo
Your answer|Votre réponse|Ihre Antwort|Tu respuesta|La tua risposta|A sua resposta
Type an answer|Écrivez une réponse|Antwort eingeben|Escribe una respuesta|Scrivi una risposta|Escreva uma resposta
I need an answer from you|J’ai besoin d’une réponse|Ich brauche eine Antwort|Necesito una respuesta|Mi serve una risposta|Preciso de uma resposta
About|À propos|Dazu|Sobre|A proposito|Sobre
Your city|Votre ville|Ihre Stadt|Tu ciudad|La tua città|A sua cidade
Which city is the weather for?|La météo de quelle ville ?|Wetter für welche Stadt?|¿El tiempo de qué ciudad?|Il meteo di quale città?|A meteorologia de que cidade?
I can’t find that city. Try a bigger one nearby, or add the country|Je ne trouve pas cette ville. Essayez une plus grande à côté, ou ajoutez le pays|Diese Stadt finde ich nicht. Versuchen Sie eine größere in der Nähe oder ergänzen Sie das Land|No encuentro esa ciudad. Prueba con una más grande cercana o añade el país|Non trovo questa città. Prova con una più grande vicina o aggiungi il paese|Não encontro essa cidade. Tente uma maior por perto ou acrescente o país
No connection just now. Please try again|Pas de connexion pour l’instant. Réessayez|Gerade keine Verbindung. Bitte noch einmal versuchen|Ahora no hay conexión. Inténtalo de nuevo|Nessuna connessione al momento. Riprova|Sem ligação neste momento. Tente de novo
Furball’s notes to itself|Notes de Furball pour lui-même|Furballs Notizen für sich selbst|Notas de Furball para sí mismo|Appunti di Furball per sé|Notas do Furball para si mesmo
Show Furball’s notes|Afficher les notes de Furball|Furballs Notizen zeigen|Mostrar las notas de Furball|Mostra gli appunti di Furball|Mostrar as notas do Furball
Hide Furball’s notes|Masquer les notes de Furball|Furballs Notizen ausblenden|Ocultar las notas de Furball|Nascondi gli appunti di Furball|Ocultar as notas do Furball
WHAT IT DID|Ce qu’elle a fait|Was sie getan hat|Lo que ha hecho|Cosa ha fatto|O que fez
What Furball uses|Ce que Furball utilise|Was Furball verbraucht|Lo que usa Furball|Quanto usa Furball|O que o Furball usa
Every token Claude reads or writes for me. Most are read again from memory at each step, which costs far less than new ones.|Tous les jetons que Claude lit ou écrit pour moi. La plupart sont relus de mémoire à chaque étape, ce qui coûte bien moins que les nouveaux.|Alle Tokens, die Claude für mich liest oder schreibt. Die meisten werden bei jedem Schritt erneut aus dem Gedächtnis gelesen, das kostet viel weniger als neue.|Todos los tokens que Claude lee o escribe para mí. La mayoría se releen de memoria en cada paso, lo que cuesta mucho menos que los nuevos.|Tutti i token che Claude legge o scrive per me. La maggior parte viene riletta dalla memoria a ogni passo, e costa molto meno dei nuovi.|Todos os tokens que o Claude lê ou escreve para mim. A maioria é relida da memória a cada passo, o que custa muito menos do que os novos.
TOKENS, BY KIND|Jetons, par type|Tokens nach Art|Tokens, por tipo|Token, per tipo|Tokens, por tipo
All tokens|Tous les jetons|Alle Tokens|Todos los tokens|Tutti i token|Todos os tokens
Last 7 days|7 derniers jours|Letzte 7 Tage|Últimos 7 días|Ultimi 7 giorni|Últimos 7 dias
Two weeks|Deux semaines|Zwei Wochen|Dos semanas|Due settimane|Duas semanas
Counting…|Calcul en cours…|Wird gezählt…|Contando…|Sto contando…|A contar…
Nothing used yet.|Rien d’utilisé pour l’instant.|Noch nichts verbraucht.|Nada usado todavía.|Ancora nessun consumo.|Ainda nada usado.
Read again from memory|Relu de mémoire|Aus dem Gedächtnis gelesen|Releído de memoria|Riletto dalla memoria|Relido da memória
Newly read|Nouvellement lu|Neu gelesen|Leído por primera vez|Letto per la prima volta|Lido pela primeira vez
Written|Écrit|Geschrieben|Escrito|Scritto|Escrito
WHAT FOR, IN TWO WEEKS|Pour quoi, sur deux semaines|Wofür, in zwei Wochen|Para qué, en dos semanas|Per cosa, in due settimane|Para quê, em duas semanas
What you asked for|Vos demandes|Ihre Anfragen|Lo que has pedido|Le tue richieste|Os seus pedidos
Your routines|Vos routines|Ihre Routinen|Tus rutinas|Le tue routine|As suas rotinas
Looking for what starts a routine|Surveiller ce qui lance une routine|Nachsehen, ob eine Routine startet|Mirar si algo inicia una rutina|Controllare se parte una routine|Ver se algo inicia uma rotina
Starting up and the rest|Démarrage et le reste|Starten und Übriges|Arranque y lo demás|Avvio e il resto|Arranque e o resto
THE BIGGEST REQUESTS|Les plus grosses demandes|Die größten Anfragen|Las peticiones más grandes|Le richieste più grandi|Os maiores pedidos
Your name|Votre nom|Ihr Name|Tu nombre|Il tuo nome|O seu nome
What should I call you?|Comment vous appeler ?|Wie darf ich Sie nennen?|¿Cómo te llamo?|Come ti chiamo?|Como o devo tratar?
Add to your list|Ajouter à la liste|Zur Liste hinzufügen|Añadir a la lista|Aggiungi alla lista|Adicionar à lista
What needs doing?|Que faut-il faire ?|Was ist zu tun?|¿Qué hay que hacer?|Cosa c’è da fare?|O que é preciso fazer?
Enter to send|Entrée : envoyer|Enter: senden|Intro: enviar|Invio: manda|Enter: enviar
Enter to save|Entrée : enregistrer|Enter: speichern|Intro: guardar|Invio: salva|Enter: guardar
Shift + Enter for a new line|Maj + Entrée : nouvelle ligne|Umschalt + Enter: neue Zeile|Mayús + Intro: nueva línea|Maiusc + Invio: a capo|Shift + Enter: nova linha
Up arrow for earlier requests|Flèche haut : demandes précédentes|Pfeil hoch: frühere Fragen|Flecha arriba: anteriores|Freccia su: precedenti|Seta para cima: anteriores
Esc to close|Échap : fermer|Esc: schließen|Esc: cerrar|Esc: chiudi|Esc: fechar
I’ve paused while you type.|Je fais une pause pendant que vous écrivez.|Ich warte, während Sie schreiben.|Espero mientras escribes.|Aspetto mentre scrivi.|Espero enquanto escreve.
Enter: tell Furball now|Entrée : dire à Furball maintenant|Enter: Furball jetzt sagen|Intro: decir a Furball ahora|Invio: dillo ora a Furball|Enter: dizer já ao Furball
Ctrl + Enter: do this next|Ctrl + Entrée : faire ensuite|Strg + Enter: danach machen|Ctrl + Intro: hacer después|Ctrl + Invio: fallo dopo|Ctrl + Enter: fazer a seguir
In 10 min|Dans 10 min|In 10 Min.|En 10 min|Tra 10 min|Em 10 min
In an hour|Dans une heure|In einer Stunde|En una hora|Tra un’ora|Daqui a uma hora
OK|OK|OK|OK|OK|OK
Browser|Navigateur|Browser|Navegador|Browser|Navegador
Routines|Routines|Routinen|Rutinas|Routine|Rotinas
Apps|Apps|Apps|Apps|App|Apps
Connect my apps|Connecter mes apps|Meine Apps verbinden|Conectar mis apps|Collega le mie app|Ligar as minhas apps
ON A SCHEDULE|À heure fixe|Nach Zeitplan|A una hora fija|A orario fisso|A horas certas
WHEN SOMETHING HAPPENS|Quand quelque chose arrive|Wenn etwas passiert|Cuando pasa algo|Quando succede qualcosa|Quando algo acontece
Every weekday at 8, |Chaque jour ouvré à 8 h, |Jeden Werktag um 8 |Cada día laborable a las 8, |Ogni giorno feriale alle 8, |Todos os dias úteis às 8h, 
When |Quand |Wenn |Cuando |Quando |Quando 
Every weekday at 8, brief me on my day|Chaque jour ouvré à 8 h, résume-moi ma journée|Jeden Werktag um 8 sagen, was ansteht|Cada día laborable a las 8, resúmeme el día|Ogni giorno feriale alle 8, riassumi la mia giornata|Todos os dias úteis às 8h, resume o meu dia
Every Friday at 4, tell me what is still open|Chaque vendredi à 16 h, dites-moi ce qui reste à faire|Jeden Freitag um 16 Uhr sagen, was noch offen ist|Cada viernes a las 4, dime qué queda pendiente|Ogni venerdì alle 16, dimmi cosa resta aperto|Todas as sextas às 16h, diga-me o que falta
On the 1st, prepare my invoices|Le 1er, prépare mes factures|Bereite am 1. meine Rechnungen vor|El día 1, prepara mis facturas|Il 1°, prepara le mie fatture|No dia 1, prepara as minhas faturas
When this page changes, tell me: https://|Quand cette page change, dites-le-moi : https://|Wenn sich diese Seite ändert, Bescheid geben: https://|Cuando cambie esta página, avísame: https://|Quando cambia questa pagina, avvisami: https://|Quando esta página mudar, avise-me: https://
When something comes in from {x}|Quand quelque chose arrive de {x}|Wenn etwas aus {x} kommt|Cuando llega algo de {x}|Quando arriva qualcosa da {x}|Quando chega algo de {x}
I look at {x} every {n} minutes|Je regarde {x} toutes les {n} minutes|Ich sehe alle {n} Minuten bei {x} nach|Miro {x} cada {n} minutos|Guardo {x} ogni {n} minuti|Vejo {x} a cada {n} minutos
I look at {x} every hour|Je regarde {x} toutes les heures|Ich sehe stündlich bei {x} nach|Miro {x} cada hora|Guardo {x} ogni ora|Vejo {x} a cada hora
I look at {x} every {n} hours|Je regarde {x} toutes les {n} heures|Ich sehe alle {n} Stunden bei {x} nach|Miro {x} cada {n} horas|Guardo {x} ogni {n} ore|Vejo {x} a cada {n} horas
nothing came in yet|rien reçu pour l’instant|noch nichts gekommen|aún no ha llegado nada|ancora niente|ainda nada chegou
last time {x}|dernière fois {x}|zuletzt {x}|última vez {x}|ultima volta {x}|última vez {x}
next {x}|prochaine fois {x}|wieder {x}|próxima vez {x}|prossima volta {x}|próxima vez {x}
paused|en pause|pausiert|en pausa|in pausa|em pausa
The last look didn’t work|Le dernier passage n’a pas marché|Das letzte Nachsehen klappte nicht|La última consulta falló|L’ultimo controllo non è riuscito|A última verificação falhou
Too much came in today, so I stopped|Trop d’arrivées aujourd’hui, j’ai arrêté|Heute kam zu viel, ich habe aufgehört|Hoy llegó demasiado, he parado|Oggi troppi arrivi, mi sono fermato|Hoje chegou demasiado, parei
Routine|Routine|Routine|Rutina|Routine|Rotina
once|une fois|einmal|una vez|una volta|uma vez
daily|chaque jour|täglich|cada día|ogni giorno|todos os dias
monthly|chaque mois|monatlich|cada mes|ogni mese|todos os meses
tomorrow|demain|morgen|mañana|domani|amanhã
yesterday|hier|gestern|ayer|ieri|ontem
weekdays|jours ouvrés|werktags|días laborables|giorni feriali|dias úteis
fortnightly|toutes les deux semaines|alle zwei Wochen|cada dos semanas|ogni due settimane|quinzenalmente
yearly|chaque année|jährlich|cada año|ogni anno|todos os anos
every month on day {n}|chaque mois, le {n}|jeden Monat am {n}.|cada mes, el día {n}|ogni mese, il {n}|todos os meses, dia {n}
every Monday|chaque lundi|jeden Montag|cada lunes|ogni lunedì|todas as segundas
every Tuesday|chaque mardi|jeden Dienstag|cada martes|ogni martedì|todas as terças
every Wednesday|chaque mercredi|jeden Mittwoch|cada miércoles|ogni mercoledì|todas as quartas
every Thursday|chaque jeudi|jeden Donnerstag|cada jueves|ogni giovedì|todas as quintas
every Friday|chaque vendredi|jeden Freitag|cada viernes|ogni venerdì|todas as sextas
every Saturday|chaque samedi|jeden Samstag|cada sábado|ogni sabato|todos os sábados
every Sunday|chaque dimanche|jeden Sonntag|cada domingo|ogni domenica|todos os domingos
Lisbon|Lisbonne|Lissabon|Lisboa|Lisbona|Lisboa
Vienna|Vienne|Wien|Viena|Vienna|Viena
Zurich|Zurich|Zürich|Zúrich|Zurigo|Zurique
Brussels|Bruxelles|Brüssel|Bruselas|Bruxelles|Bruxelas
London|Londres|London|Londres|Londra|Londres
Rome|Rome|Rom|Roma|Roma|Roma
Athens|Athènes|Athen|Atenas|Atene|Atenas
Warsaw|Varsovie|Warschau|Varsovia|Varsavia|Varsóvia
Copenhagen|Copenhague|Kopenhagen|Copenhague|Copenaghen|Copenhaga
Luxembourg|Luxembourg|Luxemburg|Luxemburgo|Lussemburgo|Luxemburgo
until {x}|jusqu’au {x}|bis {x}|hasta el {x}|fino al {x}|até {x}
{n} in the year ahead; repeating dates appear once|{n} dans l’année à venir, ce qui se répète figure une fois|{n} im kommenden Jahr, Wiederholtes steht einmal|{n} en el próximo año, lo que se repite aparece una vez|{n} nel prossimo anno, ciò che si ripete compare una volta|{n} no próximo ano, o que se repete aparece uma vez
every {x}|chaque {x}|jeden {x}|cada {x}|ogni {x}|todas as {x}
You’re {x}.|Vous êtes {x}.|Sie heißen {x}.|Eres {x}.|Sei {x}.|Você é {x}.
Who can see this|Qui peut voir cela|Wer das sehen kann|Quién puede ver esto|Chi può vederlo|Quem pode ver isto
Furball is powered by Claude, the AI made by Anthropic. Anthropic neither makes nor endorses Furball.|Furball est propulsé par Claude, l’IA d’Anthropic. Anthropic ne fabrique ni ne recommande Furball.|Furball wird von Claude angetrieben, der KI von Anthropic. Anthropic stellt Furball weder her noch empfiehlt es Furball.|Furball funciona con Claude, la IA de Anthropic. Anthropic no fabrica ni avala Furball.|Furball si basa su Claude, l’IA di Anthropic. Anthropic non produce né approva Furball.|O Furball funciona com o Claude, a IA da Anthropic. A Anthropic não produz nem apoia o Furball.
These notes are stored on this computer. When you ask me something, your words, these notes and what I read for you go to Anthropic, the company behind Claude, so I can answer. Whether they may be used to improve Claude is a setting of your Claude account, under Privacy. Tell me to change or forget anything, or edit the notes yourself.|Ces notes sont gardées sur cet ordinateur. Quand vous me demandez quelque chose, vos mots, ces notes et ce que je lis pour vous vont chez Anthropic, l’entreprise derrière Claude, pour que je puisse répondre. Leur usage éventuel pour améliorer Claude se règle dans votre compte Claude, sous Confidentialité. Dites-moi de changer ou d’oublier quelque chose, ou modifiez les notes vous-même.|Diese Notizen liegen auf diesem Computer. Wenn Sie mich etwas fragen, gehen Ihre Worte, diese Notizen und was ich für Sie lese an Anthropic, die Firma hinter Claude, damit ich antworten kann. Ob sie zur Verbesserung von Claude dienen dürfen, stellen Sie in Ihrem Claude-Konto unter Datenschutz ein. Sagen Sie mir, was ich ändern oder vergessen soll, oder bearbeiten Sie die Notizen selbst.|Estas notas se guardan en este ordenador. Cuando me pides algo, tus palabras, estas notas y lo que leo para ti van a Anthropic, la empresa de Claude, para que pueda responder. Si pueden usarse para mejorar Claude se ajusta en tu cuenta de Claude, en Privacidad. Dime qué cambiar u olvidar, o edita las notas tú.|Queste note restano su questo computer. Quando mi chiedi qualcosa, le tue parole, queste note e ciò che leggo per te vanno ad Anthropic, l’azienda di Claude, perché io possa rispondere. Se possono servire a migliorare Claude si imposta nel tuo account Claude, in Privacy. Dimmi cosa cambiare o dimenticare, o modifica tu le note.|Estas notas ficam neste computador. Quando me pede algo, as suas palavras, estas notas e o que leio para si vão para a Anthropic, a empresa do Claude, para eu poder responder. Se podem servir para melhorar o Claude define-se na sua conta Claude, em Privacidade. Diga-me o que mudar ou esquecer, ou edite as notas.
12-hour (am, pm)|12 heures (am, pm)|12 Stunden (am, pm)|12 horas (am, pm)|12 ore (am, pm)|12 horas (am, pm)
Document|Document|Dokument|Documento|Documento|Documento
24-hour|24 heures|24 Stunden|24 horas|24 ore|24 horas
Looking at the screen|Je regarde l’écran|Ich sehe auf den Bildschirm|Miro la pantalla|Guardo lo schermo|A ver o ecrã
Looking closer|Je regarde de plus près|Ich sehe genauer hin|Miro de cerca|Guardo da vicino|A ver de perto
Clicking|Je clique|Ich klicke|Hago clic|Clicco|A clicar
Typing|J’écris|Ich tippe|Escribo|Scrivo|A escrever
Pressing keys|J’utilise le clavier|Ich nutze die Tastatur|Uso el teclado|Uso la tastiera|A usar o teclado
Scrolling|Je fais défiler|Ich scrolle|Me desplazo|Scorro|A percorrer
Opening an app|J’ouvre une app|Ich öffne eine App|Abro una app|Apro un’app|A abrir uma app
Reading a file|Je lis un fichier|Ich lese eine Datei|Leo un archivo|Leggo un file|A ler um ficheiro
Writing a file|J’écris un fichier|Ich schreibe eine Datei|Escribo un archivo|Scrivo un file|A escrever um ficheiro
Editing a file|Je modifie un fichier|Ich bearbeite eine Datei|Edito un archivo|Modifico un file|A editar um ficheiro
Checking your day|Je regarde votre journée|Ich sehe Ihren Tag an|Miro tu día|Guardo la tua giornata|A ver o seu dia
Adding to your day|Je complète votre agenda|Ich trage es ein|Lo apunto en tu agenda|Lo aggiungo all’agenda|A pôr na sua agenda
Updating your day|Je mets l’agenda à jour|Ich passe den Kalender an|Actualizo tu agenda|Aggiorno l’agenda|A atualizar a agenda
Updating your pages|Je mets vos pages à jour|Ich bringe Ihre Seiten auf Stand|Actualizo tus páginas|Aggiorno le tue pagine|A atualizar as páginas
Ticking it off|Je le coche|Ich hake es ab|Lo marco como hecho|Lo spunto|A assinalar
Removing it|Je l’enlève|Ich entferne es|Lo quito|Lo tolgo|A remover
Asking you|Je vous pose une question|Ich frage Sie|Te pregunto|Ti chiedo|A perguntar-lhe
Handing over a file|Je vous remets un fichier|Ich gebe Ihnen eine Datei|Te entrego un archivo|Ti consegno un file|A entregar um ficheiro
Connecting a calendar|Je connecte un agenda|Ich verbinde einen Kalender|Conecto un calendario|Collego un calendario|A ligar um calendário
Reading a web page|Je lis une page web|Ich lese eine Webseite|Leo una página web|Leggo una pagina web|A ler uma página
Taking in what you added|Je prends en compte votre ajout|Ich nehme Ihre Ergänzung auf|Tengo en cuenta lo que añadiste|Considero ciò che hai aggiunto|A ter em conta o que acrescentou
Got it, taking that in|Bien reçu|Verstanden|Entendido|Ricevuto|Entendido
Setting up an app|J’installe une app|Ich richte eine App ein|Preparo una app|Preparo un’app|A preparar uma app
Setting up a routine|Je prépare une routine|Ich richte eine Routine ein|Preparo una rutina|Preparo una routine|A preparar uma rotina
Out of date. Don’t send this one.|Dépassé. N’envoyez pas celui-ci.|Überholt. Nicht mehr senden.|Desactualizado. No envíes este.|Superato. Non inviare questo.|Desatualizado. Não envie este.
Can’t start yet: sign in to {x} first|Pas encore actif : connectez-vous d’abord à {x}|Noch nicht aktiv: erst bei {x} anmelden|Aún no funciona: inicia sesión en {x}|Non ancora attivo: accedi prima a {x}|Ainda não funciona: inicie sessão em {x}
Needs {x}: sign in first|Connectez-vous d’abord à {x}|Erst bei {x} anmelden|Inicia sesión en {x}|Accedi prima a {x}|Inicie sessão em {x}
Sign in to use it|Connectez-vous pour l’utiliser|Zum Nutzen anmelden|Inicia sesión para usarlo|Accedi per usarla|Inicie sessão para usar
next|prochaine|nächstes Mal|próxima|prossima|próxima
Reading what you wrote|Je lis votre demande|Ich lese Ihre Nachricht|Leo lo que escribiste|Leggo la tua richiesta|A ler o seu pedido
 (editing)| (modification)| (Bearbeitung)| (edición)| (modifica)| (edição)
Cancel|Annuler|Abbrechen|Cancelar|Annulla|Cancelar
Make the code|Créer le code|Code erstellen|Crear el código|Crea il codice|Criar o código
Close a document you don’t need|Fermez un document inutile|Schließen Sie ein Dokument|Cierra un documento que no uses|Chiudi un documento che non serve|Feche um documento que não usa
Sure?|Sûr ?|Sicher?|¿Seguro?|Sicuro?|Certeza?
Private. Open it to read.|Confidentiel. Ouvrez pour lire.|Vertraulich. Zum Lesen öffnen.|Privado. Ábrelo para leer.|Riservato. Aprilo per leggere.|Privado. Abra para ler.
Saved. The version from before is kept.|Enregistré. La version précédente est gardée.|Gespeichert. Die Fassung davor bleibt erhalten.|Guardado. La versión anterior se conserva.|Salvato. La versione precedente è conservata.|Guardado. A versão anterior é mantida.
You answered: {x}|Votre réponse : {x}|Ihre Antwort: {x}|Respondiste: {x}|Hai risposto: {x}|Respondeu: {x}
Any email account|Toute adresse e-mail|Jedes E-Mail-Konto|Cualquier correo|Qualsiasi e-mail|Qualquer e-mail
On this computer|Sur cet ordinateur|Auf diesem Computer|En este ordenador|Su questo computer|Neste computador
In Downloads on your Mac|Sur votre Mac, dans Téléchargements|Auf Ihrem Mac, in Downloads|En Descargas de tu Mac|In Download sul tuo Mac|Em Descargas no seu Mac
+ CONNECT CALENDAR|+ Relier un agenda|+ Kalender verbinden|+ Conectar calendario|+ Collega calendario|+ Ligar calendário
I’ll remind you at {x}.|Rappel à {x}.|Erinnerung um {x}.|Aviso a las {x}.|Promemoria alle {x}.|Aviso às {x}.
AFTER THIS WEEK|Après cette semaine|Nach dieser Woche|Después de esta semana|Dopo questa settimana|Depois desta semana
The week ahead|La semaine à venir|Die kommende Woche|La semana que viene|La settimana prossima|A próxima semana
I want to see my own calendar here as well. Tell me how to connect it.|Je veux aussi voir mon propre agenda ici. Dites-moi comment le connecter.|Ich möchte hier auch meinen eigenen Kalender sehen. Wie verbinde ich ihn?|Quiero ver aquí también mi propio calendario. Dime cómo conectarlo.|Vorrei vedere qui anche il mio calendario. Dimmi come collegarlo.|Quero ver aqui também o meu calendário. Diga-me como o ligar.
Print|Imprimer|Drucken|Imprimir|Stampa|Imprimir
Print window opened on your Mac|Impression ouverte sur votre Mac|Druckfenster auf Ihrem Mac geöffnet|Ventana de impresión abierta en tu Mac|Finestra di stampa aperta sul Mac|Janela de impressão aberta no Mac
Privacy screen|Écran discret|Sichtschutz|Pantalla privada|Schermo privato|Ecrã privado
These start only while this computer is on. What it missed in the last 12 hours, it makes up for when it’s on again.|Tout cela ne démarre que si cet ordinateur est allumé. Au rallumage, il rattrape ce qui a manqué dans les 12 dernières heures.|All das startet nur, wenn dieser Computer läuft. Beim nächsten Start holt er nach, was in den letzten 12 Stunden ausfiel.|Solo se inician con este ordenador encendido. Al encenderlo, recupera lo de las últimas 12 horas.|Partono solo con questo computer acceso. Quando si riaccende, recupera le ultime 12 ore.|Só arrancam com este computador ligado. Ao ligar, recupera as últimas 12 horas.
Hide the screen|Masquer l’écran|Bildschirm verbergen|Ocultar la pantalla|Nascondi lo schermo|Ocultar o ecrã
Hidden. Click to go on.|Masqué. Cliquez pour continuer.|Verborgen. Zum Weitermachen klicken.|Oculto. Haz clic para seguir.|Nascosto. Clicca per continuare.|Oculto. Clique para continuar.
Clock set to {x}|Heure réglée sur {x}|Uhr auf {x} gestellt|Reloj ajustado a {x}|Orologio impostato su {x}|Relógio acertado para {x}
Share|Partager|Teilen|Compartir|Condividi|Partilhar
Share…|Partager…|Teilen…|Compartir…|Condividi…|Partilhar…
Choose on your Mac|Choisissez sur votre Mac|Auf Ihrem Mac wählen|Elige en tu Mac|Scegli sul tuo Mac|Escolha no seu Mac
Now choose on your Mac: Mail, Messages, AirDrop|Choisissez sur votre Mac : Mail, Messages, AirDrop|Jetzt am Mac wählen: Mail, Nachrichten, AirDrop|Elige en tu Mac: Mail, Mensajes, AirDrop|Scegli sul Mac: Mail, Messaggi, AirDrop|Escolha no Mac: Mail, Mensagens, AirDrop
Nothing else that day.|Rien d’autre ce jour-là.|Sonst nichts an diesem Tag.|Nada más ese día.|Nient’altro quel giorno.|Mais nada nesse dia.
Bookings and payments|Réservations et paiements|Termine und Zahlungen|Reservas y pagos|Prenotazioni e pagamenti|Marcações e pagamentos
Keep it open|Garder ouvert|Offen lassen|Dejar abierto|Lascia aperto|Manter aberto
Furball is working here. This goes back to the dock when it’s done.|Furball travaille ici. Ceci retourne dans le dock une fois terminé.|Furball arbeitet hier. Danach geht dies zurück ins Dock.|Furball está trabajando aquí. Al terminar, esto vuelve al dock.|Furball sta lavorando qui. Alla fine questo torna nel dock.|O Furball está a trabalhar aqui. No fim, isto volta para a dock.
This goes back to the dock after your answer.|Ceci retourne dans le dock après votre réponse.|Nach Ihrer Antwort geht dies zurück ins Dock.|Esto vuelve al dock después de tu respuesta.|Questo torna nel dock dopo la tua risposta.|Isto volta para a dock depois da sua resposta.
Goes back to the dock|Retourne dans le dock|Geht zurück ins Dock|Vuelve al dock|Torna nel dock|Volta para a dock
Nothing is late, and nothing is due today.|Rien en retard, et rien à rendre aujourd’hui.|Nichts ist überfällig, und heute ist nichts fällig.|Nada atrasado y nada para hoy.|Niente in ritardo e niente in scadenza oggi.|Nada em atraso e nada para hoje.
This week|Cette semaine|Diese Woche|Esta semana|Questa settimana|Esta semana
Later|Plus tard|Später|Más adelante|Più avanti|Mais tarde
LISTS|Listes|Listen|Listas|Liste|Listas
Keep a list of |Tenez une liste de |Führen Sie eine Liste: |Lleva una lista de |Tieni un elenco di |Mantenha uma lista de 
Keep a list of who owes me money|Tenez une liste de qui me doit de l’argent|Führen Sie eine Liste, wer mir Geld schuldet|Lleva una lista de quién me debe dinero|Tieni un elenco di chi mi deve soldi|Mantenha uma lista de quem me deve dinheiro
All done|Tout est fait|Alles erledigt|Todo hecho|Tutto fatto|Tudo feito
FROM YOU|De votre part|Von Ihnen|De tu parte|Da te|Da sua parte
Files you give me are kept here. Drop one on the line below, or press the paperclip.|Les fichiers que vous me donnez sont gardés ici. Déposez-en un sur la ligne ci-dessous, ou appuyez sur le trombone.|Dateien, die Sie mir geben, liegen hier. Legen Sie eine unten auf die Zeile, oder drücken Sie die Büroklammer.|Aquí se guardan los archivos que me das. Suelta uno en la línea de abajo o pulsa el clip.|Qui restano i file che mi dai. Trascinane uno sulla riga in basso o premi la graffetta.|Os ficheiros que me dá ficam aqui. Largue um na linha em baixo ou prima o clipe.
See all {n} things to do|Voir les {n} choses à faire|Alle {n} Aufgaben zeigen|Ver las {n} cosas por hacer|Vedi tutte le {n} cose da fare|Ver as {n} coisas por fazer
See your lists and what is done|Voir vos listes et ce qui est fait|Ihre Listen und Erledigtes zeigen|Ver tus listas y lo hecho|Vedi le tue liste e le cose fatte|Ver as suas listas e o que está feito
Read it and answer|Lire et répondre|Lesen und antworten|Leer y responder|Leggi e rispondi|Ler e responder
No time|Sans heure|Ohne Uhrzeit|Sin hora|Senza ora|Sem hora
Does not repeat|Ne se répète pas|Wiederholt sich nicht|No se repite|Non si ripete|Não se repete
Another day…|Un autre jour…|Anderer Tag…|Otro día…|Un altro giorno…|Outro dia…
Another time…|Une autre heure…|Andere Uhrzeit…|Otra hora…|Un’altra ora…|Outra hora…
In two weeks|Dans deux semaines|In zwei Wochen|En dos semanas|Tra due settimane|Daqui a duas semanas
In four weeks|Dans quatre semaines|In vier Wochen|En cuatro semanas|Tra quattro settimane|Daqui a quatro semanas
Every day|Chaque jour|Jeden Tag|Cada día|Ogni giorno|Todos os dias
Every weekday|Chaque jour ouvré|Jeden Werktag|Cada día laborable|Ogni giorno feriale|Todos os dias úteis
Every week|Chaque semaine|Jede Woche|Cada semana|Ogni settimana|Todas as semanas
Every two weeks|Toutes les deux semaines|Alle zwei Wochen|Cada dos semanas|Ogni due settimane|De duas em duas semanas
Every month|Chaque mois|Jeden Monat|Cada mes|Ogni mese|Todos os meses
Every year|Chaque année|Jedes Jahr|Cada año|Ogni anno|Todos os anos
Your lists are in To do|Vos listes sont dans À faire|Ihre Listen stehen unter Zu tun|Tus listas están en Por hacer|Le tue liste sono in Da fare|As suas listas estão em Por fazer
Ready for you|Prêt pour vous|Fertig für Sie|Listo para ti|Pronto per te|Pronto para si
Read it|Lire|Lesen|Leer|Leggi|Ler
Ask for a change|Demander un changement|Änderung wünschen|Pedir un cambio|Chiedi una modifica|Pedir uma alteração
Starting again. Your request is kept.|Redémarrage. Votre demande est gardée.|Neustart. Ihre Anfrage bleibt erhalten.|Reiniciando. Tu petición sigue aquí.|Riavvio in corso. La richiesta resta qui.|A reiniciar. O seu pedido fica guardado.
Still on it. This takes longer than usual|Toujours dessus. C’est plus long que d’habitude|Noch dabei. Es dauert länger als sonst|Sigo en ello. Tarda más de lo normal|Ci sto ancora lavorando. Ci vuole più del solito|Ainda a tratar disso. Demora mais do que o normal
Not done|Pas fait|Nicht erledigt|Sin hacer|Non fatto|Não feito
Printing and sharing go through the Furball app on your Mac. Open it there and try again.|L’impression et le partage passent par l’app Furball sur votre Mac. Ouvrez-la et réessayez.|Drucken und Teilen laufen über die App Furball auf Ihrem Mac. Öffnen Sie sie dort und versuchen Sie es noch einmal.|Imprimir y compartir pasan por la app Furball de tu Mac. Ábrela allí y vuelve a intentarlo.|Stampa e condivisione passano dall’app Furball sul tuo Mac. Aprila lì e riprova.|A impressão e a partilha passam pela app Furball no seu Mac. Abra-a lá e tente de novo.
Your Mac isn’t connected right now|Votre Mac n’est pas connecté pour l’instant|Ihr Mac ist gerade nicht verbunden|Tu Mac no está conectado ahora|Il tuo Mac non è collegato ora|O seu Mac não está ligado agora
Present|Présenter|Vorführen|Presentar|Presenta|Apresentar
Notes|Notes|Notizen|Notas|Note|Notas
{n} slides|{n} diapositives|{n} Folien|{n} diapositivas|{n} diapositive|{n} diapositivos
Click or press an arrow to go on, Esc to end|Cliquez ou appuyez sur une flèche pour continuer, Échap pour terminer|Klick oder Pfeiltaste: weiter, Esc: beenden|Haz clic o pulsa una flecha para seguir, Esc para terminar|Clic o freccia per andare avanti, Esc per finire|Clique ou carregue numa seta para avançar, Esc para terminar
No notes in it|Aucune note|Keine Notizen|Sin notas|Nessuna nota|Sem notas
Your classes|Vos cours|Ihre Klassen|Tus clases|Le tue classi|As suas turmas
Bookkeeping|Comptabilité|Buchhaltung|Contabilidad|Contabilità|Contabilidade
Posts and messages|Publications et messages|Beiträge und Nachrichten|Publicaciones y mensajes|Post e messaggi|Publicações e mensagens
Meetings|Réunions|Besprechungen|Reuniones|Riunioni|Reuniões
Opening the share menu on your Mac…|Ouverture du menu de partage sur votre Mac…|Teilen-Menü wird am Mac geöffnet…|Abriendo el menú de compartir en tu Mac…|Si apre il menu di condivisione sul Mac…|A abrir o menu de partilha no Mac…
Design files|Fichiers de design|Designdateien|Archivos de diseño|File di design|Ficheiros de design
Opening the print window on your Mac…|Ouverture de l’impression sur votre Mac…|Druckfenster auf Ihrem Mac wird geöffnet…|Abriendo la impresión en tu Mac…|Apro la stampa sul Mac…|A abrir a impressão no Mac…
{n} pages|{n} pages|{n} Seiten|{n} páginas|{n} pagine|{n} páginas
Yes|Oui|Ja|Sí|Sì|Sim
weekly|chaque semaine|wöchentlich|cada semana|ogni settimana|todas as semanas
LATEST DOCUMENTS|Derniers documents|Neueste Dokumente|Últimos documentos|Ultimi documenti|Últimos documentos
SEE ALL|Tout voir|Alle ansehen|Ver todo|Vedi tutti|Ver tudo
Moved to {x}|Déplacé au {x}|Verschoben auf {x}|Movido al {x}|Spostato a {x}|Movido para {x}
It repeats. Move:|Cela se répète. Déplacer :|Das wiederholt sich. Verschieben:|Se repite. Mover:|Si ripete. Sposta:|Repete-se. Mover:
Only this one|Celui-ci seulement|Nur diesen|Solo esta|Solo questo|Só este
All of them|Tous|Alle|Todas|Tutti|Todos
LATELY|Dernièrement|Zuletzt|Últimamente|Di recente|Ultimamente
Edit this document|Modifier ce document|Dokument bearbeiten|Editar este documento|Modifica il documento|Editar este documento
Nothing more this week. This is the next one with something in it.|Plus rien cette semaine. Voici la prochaine où il y a quelque chose.|Diese Woche ist nichts mehr. Das ist die nächste mit Terminen.|Nada más esta semana. Esta es la próxima con algo.|Nient’altro questa settimana. Questa è la prossima con impegni.|Nada mais esta semana. Esta é a próxima com algo.
Connecting…|Connexion…|Wird verbunden…|Conectando…|Collegamento…|A ligar…
Connect|Connecter|Verbinden|Conectar|Collega|Ligar
Disconnect|Déconnecter|Trennen|Desconectar|Scollega|Desligar
Read it all, then answer|Tout lire, puis répondre|Alles lesen, dann antworten|Leer todo y luego responder|Leggi tutto, poi rispondi|Ler tudo e depois responder
Customers and deals|Clients et affaires|Kunden und Abschlüsse|Clientes y ventas|Clienti e trattative|Clientes e negócios
For hosts|Pour les hôtes|Für Gastgeber|Para anfitriones|Per chi ospita|Para anfitriões
Pause|Mettre en pause|Pausieren|Pausar|Metti in pausa|Pausar
Switch it on again|Reprendre|Fortsetzen|Reanudar|Riprendi|Retomar
YOUR APPS|Vos apps|Ihre Apps|Tus apps|Le tue app|As suas apps
ADD AN APP|Ajouter une app|App hinzufügen|Añadir una app|Aggiungi un’app|Adicionar uma app
Add|Ajouter|Hinzufügen|Añadir|Aggiungi|Adicionar
Open|Ouvrir|Öffnen|Abrir|Apri|Abrir
I listen for messages|J’écoute les messages|Ich achte auf Nachrichten|Estoy atento a los mensajes|Ascolto i messaggi|Estou atento às mensagens
A program|Un programme|Ein Programm|Un programa|Un programma|Um programa
Installing, one minute…|Installation, une minute…|Wird installiert, eine Minute …|Instalando, un minuto…|Installazione, un minuto…|A instalar, um minuto…
Add the services you work with. You sign in once, in the app’s own window, and from then on I can work in it too.|Ajoutez les services que vous utilisez. Vous vous connectez une fois, dans la fenêtre de l’app, et je peux ensuite y travailler aussi.|Fügen Sie die Dienste hinzu, mit denen Sie arbeiten. Sie melden sich einmal im Fenster der App an, danach kann auch ich darin arbeiten.|Añade los servicios que usas. Inicias sesión una vez, en la ventana de la app, y después yo también puedo trabajar en ella.|Aggiungi i servizi che usi. Accedi una volta, nella finestra dell’app, e da allora posso lavorarci anch’io.|Adicione os serviços que usa. Inicia sessão uma vez, na janela da app, e depois também posso trabalhar nela.
I ask you before I send anything in your name.|Je vous demande avant d’envoyer quoi que ce soit en votre nom.|Ich frage Sie, bevor ich etwas in Ihrem Namen sende.|Te pregunto antes de enviar nada en tu nombre.|Ti chiedo prima di inviare qualcosa a tuo nome.|Pergunto-lhe antes de enviar algo em seu nome.
Something else? Any website or program can be here. Tell me which.|Autre chose ? N’importe quel site ou programme peut être ici. Dites-moi lequel.|Etwas anderes? Jede Website oder jedes Programm kann hierher. Welche soll es sein?|¿Otra cosa? Cualquier web o programa puede estar aquí. Dime cuál.|Altro? Qualsiasi sito o programma può stare qui. Dimmi quale.|Outra coisa? Qualquer site ou programa pode estar aqui. Diga-me qual.
Add this app: |Ajoute cette app : |Füge diese App hinzu: |Añade esta app: |Aggiungi questa app: |Adiciona esta app: 
Messages at work|Messages au travail|Nachrichten bei der Arbeit|Mensajes de trabajo|Messaggi di lavoro|Mensagens de trabalho
Notes and projects|Notes et projets|Notizen und Projekte|Notas y proyectos|Note e progetti|Notas e projetos
Email and calendar|E-mail et agenda|E-Mail und Kalender|Correo y calendario|E-mail e calendario|E-mail e calendário
Email|E-mail|E-Mail|Correo|E-mail|E-mail
Calendar|Agenda|Kalender|Calendario|Calendario|Calendário
Files|Fichiers|Dateien|Archivos|File|Ficheiros
Calls and chat|Appels et messages|Anrufe und Chat|Llamadas y chat|Chiamate e chat|Chamadas e chat
Boards|Tableaux|Boards|Tableros|Bacheche|Quadros
Projects|Projets|Projekte|Proyectos|Progetti|Projetos
Issues|Tickets|Vorgänge|Incidencias|Segnalazioni|Tarefas
Communities|Communautés|Communitys|Comunidades|Comunità|Comunidades
Contacts and messages|Contacts et messages|Kontakte und Nachrichten|Contactos y mensajes|Contatti e messaggi|Contactos e mensagens
Design|Design|Design|Diseño|Grafica|Design
Messages, a Linux app|Messages, app Linux|Nachrichten, Linux-App|Mensajes, app de Linux|Messaggi, app Linux|Mensagens, app Linux
Any email account, a Linux app|Toute adresse e-mail, app Linux|Jedes E-Mail-Konto, Linux-App|Cualquier correo, app de Linux|Qualsiasi e-mail, app Linux|Qualquer e-mail, app Linux
"""
NAMES = ("fr", "de", "es", "it", "pt")
CALLED = {"": "English", "fr": "Français", "de": "Deutsch", "es": "Español", "it": "Italiano", "pt": "Português"}
DAYS = {"fr": "lundi mardi mercredi jeudi vendredi samedi dimanche", "de": "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag",
        "es": "lunes martes miércoles jueves viernes sábado domingo", "it": "lunedì martedì mercoledì giovedì venerdì sabato domenica",
        "pt": "segunda terça quarta quinta sexta sábado domingo"}
MONTHS = {"fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
          "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
          "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
          "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre",
          "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro"}
SHORT = {"fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc."}
WEEKDAY = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MONTH = "January February March April May June July August September October November December".split()
NAMED = {**{d: ("d", n, True) for n, d in enumerate(WEEKDAY)}, **{d[:3]: ("d", n, False) for n, d in enumerate(WEEKDAY)},
         **{m[:3]: ("m", n, False) for n, m in enumerate(MONTH)}, **{m: ("m", n, True) for n, m in enumerate(MONTH) if m != "May"}}
CLOCK = r"\d{1,2}:\d\d(?: ?[ap]m)?|\d{1,2} ?[ap]m"
DATE = re.compile(rf"(?:(?:{'|'.join(sorted(map(re.escape, [*NAMED, *(k.upper() for k in NAMED)]), key=len, reverse=True))}|\d{{1,2}}|\d{{4}}|{CLOCK}|[ ,–.])(?![a-z]))+")
KINDS = {"{n}": r"(\d+)", "{t}": rf"((?:{CLOCK}|\d+ s|\d+ min \d+)(?:–(?:{CLOCK}))?)", "{x}": r"(.+)"}

QUOTES = {"de": r"„\1“", "fr": "« \\1 »", "es": r"«\1»", "it": r"«\1»", "pt": r"«\1»"}
austria = False
lang, order = "", ""  # the language, and "mdy" where the month comes first
exact, patterns = {}, []


def speak(language="", region=""):
    global lang, order, exact, patterns, austria
    austria = (region or "")[-2:].upper() == "AT"
    lang, exact, patterns = (language or "")[:2].lower(), {}, []
    lang = lang if lang in NAMES else ""
    order = "mdy" if not lang and (region or "")[-2:] in ("US", "CA", "PH") else ""
    if not lang:
        return
    for row in TABLE.strip("\n").splitlines():
        cells = row.split("|")
        english, theirs = cells[0], cells[1 + NAMES.index(lang)]
        if "{" not in english:
            exact[english] = theirs
            continue
        shape = "".join(KINDS.get(part, re.escape(part)) for part in re.split(r"(\{[ntx]\})", english))
        patterns.append((re.compile(shape, re.S), re.sub(r"\{[ntx]\}", "\0", theirs)))


def date(text):
    """A date in English, in the user's words and order."""
    if order:
        text = re.sub(r"\b(\d{1,2}–\d{1,2}) ([A-Z][a-z]{2,})\b", lambda m: f"{m[2]} {m[1]}" if m[2] in NAMED and NAMED[m[2]][0] == "m" else m[0], text)
        text = re.sub(r"\b(\d{1,2}) ([A-Z][a-z]{2,})\b", lambda m: f"{m[2]} {m[1]}" if m[2] in NAMED and NAMED[m[2]][0] == "m" else m[0], text)
        return re.sub(r"^([A-Z][a-z]+day) (?=[A-Z])", r"\1, ", text)

    def one(m):
        known = NAMED.get(m[0]) or NAMED.get(m[0].capitalize())
        if not known:
            return m[0]
        kind, n, full = known
        name = (DAYS if kind == "d" else MONTHS)[lang].split()[n]
        if austria and name == "Januar":
            name = "Jänner"
        if full:
            return name
        if kind == "m" and lang in SHORT:
            return SHORT[lang].split()[n]
        return name[:2 if lang == "de" and kind == "d" else 3]
    out = re.sub(r"[A-Za-z]{3,}", one, text)
    if lang == "de":
        out = re.sub(r"\b(\d{1,2})(?=–\d{1,2} [A-Z])", r"\1.", out)
        out = re.sub(r"\b(\d{1,2})(?= [A-Z])", r"\1.", out)
        out = re.sub(r"^(\w+tag|Mittwoch|mittwoch|\w+tag) (?=\d)", r"\1, ", out)
    if lang in ("es", "pt"):
        out = re.sub(rf"(?<=\d) (?=(?:{'|'.join(MONTHS[lang].split())})\b)", " de ", out)
    return out[:1].upper() + out[1:]


def inner(part):
    """A word inside a sentence: a day is translated, a name is left alone."""
    in_line = date(part)
    return (in_line if lang == "de" else in_line[:1].lower() + in_line[1:]) if part in NAMED or DATE.fullmatch(part) and re.search(r"[A-Za-z]{3}", part) else exact.get(part, part) if part in ("tomorrow", "yesterday") else part


def T(text):
    """The text in the user's language. What can't be translated stays as it is: a word must never cost them a page."""
    try:
        out = turn(text)
        return re.sub("“([^“”„]*)”", QUOTES[lang], out) if lang in QUOTES and out != text else out
    except (KeyError, IndexError, StopIteration, RuntimeError):
        return text


def turn(text):
    if not text or not (lang or order):
        return text
    if DATE.fullmatch(text) and re.search(r"[A-Za-z]{3}", text):
        return date(text)
    if not lang:
        return "  ·  ".join(T(p) for p in text.split("  ·  ")) if "  ·  " in text else ", ".join(date(p) if DATE.fullmatch(p) else p for p in text.split(", "))
    if text in exact:
        return exact[text]
    for gap in ("  ·  ", "          "):
        if gap in text:
            return gap.join(T(p) for p in text.split(gap))
    for shape, theirs in patterns:
        m = shape.fullmatch(text)
        if m:
            got = iter(m.groups())
            return re.sub("\0", lambda _: inner(next(got)), theirs)
    low = text[:1].lower() + text[1:]
    if low != text and (low in exact and text.split()[0] in ("Daily", "Weekdays", "Fortnightly", "Monthly", "Yearly", "Once") or low.startswith(("every ", "paused"))):
        out = T(low)
        return out[:1].upper() + out[1:]
    parts = text.split(", ")
    if len(parts) > 1:
        new = [T(p) for p in parts]
        if all(n != p or not re.search(r"[A-Za-z]{3}", p) for n, p in zip(new, parts)):
            return ", ".join([new[0], *(n if re.match(r"[A-Z]", p) and lang == "de" else n[:1].lower() + n[1:] for n, p in zip(new[1:], parts[1:]))])
    return text
