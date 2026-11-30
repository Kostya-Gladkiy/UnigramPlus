# Unigram Plus

* Autor: Kostya Gladkiy (Ukrajina)
* [Telegram kanal](https://t.me/unigramPlus)
* Telegram: @unigramPlus
* Poveznica za donacije: [https://unigramplus.diaka.ua/donate](https://unigramplus.diaka.ua/donate)
* PayPal: gladkiy.kostya@gmail.com


Koristite Unigram na udobniji i produktivniji način. Ovaj dodatak nudi mnogo prečica za brzu i udobnu upotrebu Unigrama i dodaje puno malih poboljšanja.
## Neka od glavnih poboljšanja su:

* Dodaje značajno poboljšanje prikaza poruka kao što su ankete, poveznice ili poruke s priloženim datotekama.
* Uklanjaju se izrazi kao što su "popis", "odabrano" i "nije odabrano", "kartica" i tako dalje.
* Naziv i veličina datoteke će se izgovoriti kada je kursor fokusiran na dugme "Otvori datoteku" ili dugme "Preuzmi datoteku", a kada je kursor fokusiran na dugme za reprodukovanje zvučne datoteke, čut ćete njen naziv i trajanje.
* Kada se fokus premjesti na glasovnu poruku koja se trenutno reprodukuje, prvo se izgovori informacija o vremenu njene reprodukcije, a zatim sve ostale informacije.
* Kada je fokus na poruci koja sadrži informacije o pozivu, najavljuje se trajanje tog poziva.
* Prilikom fokusiranja na odabranu poruku u razgovoru prvo ćete čuti informaciju da je odabrana, a zatim sadržaj poruke.
* Sada, kada se krećete u razgovoru, izraz "Viđeno" se uopće neće izgovarati, a izraz "Nije viđeno" izgovarat će se prije sadržaja poruke. Ova funkcija trenutno radi samo na engleskom, ruskom, ukrajinskom, španskom, portugalskom, poljskom, hrvatskom, turskom i perzijskom jeziku.
* Značajno je poboljšana funkcija snimanja glasovnih poruka. Snimanje, slanje i otkazivanje snimanja glasovne poruke popraćeni su karakterističnim zvukovima. Također, prilikom izvođenja ovih funkcija fokus ostaje na svom mjestu i ne premiješta se niti na dugme za snimanje niti na polje za unos teksta.
* Ako se datoteka priložena poruci otvori pomoću tastera `razmak`, tada će se nakon zatvaranja fokus vratiti na zadnji element koji je bio u fokusu.
* Dodatak vam omogućava da u potpunosti onemogućite najavljivanje traka napretka, kao i da onemogućite samo najavu trake napretka za reprodukovanje glasovnih poruka.

## Informacije o donacijama
Ako vam se jako sviđa ovaj dodatak i imate želju, a što je najvažnije priliku, finansijski podržati programera i time ga motivisati za daljnji razvoj ovog dodatka, to možete učiniti prijenosom manjeg iznosa na sljedeće bankovne podatke: [poveznica za donacije](https://unigramplus.diaka.ua/donate), ili broj kartice 5169360009004502(Ukrajina).
I zapamtite da su svi koji su pročitali ovaj red mislili da će neko sigurno podržati programera, ali to neću biti ja.

## Popis prečica:
* ALT+1: Move focus to chat list;
* ALT+2: Move focus to the last message in an open chat;
* ALT+3: Move focus to "unread messages" label;
* ALT+D: Move the focus to the edit field. If the focus is already in the edit field, then after pressing the hotkey, it will move to where it was before;
* ALT+T: Announce the name and status of an open chat;
* space: Play/stop the focused voice or video message, or open a media file attached to the current message;
* ALT+P: Play/pause the voice message currently playing;
* ALT+S: Increase/decrease the playback speed of voice messages;
* ALT+E: Close audio player;
* control+C: Copy the message if it contains text. If the focus is on a link, the link will be copied.
* ALT+shift+C: Call if it's a contact, or enter a voice chat if it's a group;
* ALT+shift+V: Press the video call button;
* ALT+Y: Accept call;
* ALT+N: Press the \"Decline call\" button if there is an incoming call, the \"End call\" button if the call is in progress, or leave the voice chat if it is active;
* ALT+A: Press \"Mute/unmute microphone\" button;
* ALT+V: Press "Enable/disable camera" button;
* ALT+Q: Press \"Instant view\" button, if it is included in the current message;
* ALT+M: Open navigation menu;
* control+R: Start/stop voice message recording;
* control+D: If pressed once, cancels the recording of a voice message. If pressed twice, changes the notification type when starting, sending, or canceling a voice message recording;
* ALT+U: Toggle progress bar announcements;
* ALT+shift+P: Open current chat profile;
* delete: Delete a message or chat;
* shift+delete: Delete message or chat from both sides;
* control+ALT+C: Open comments;
* enter: Reply to message;
* ALT+F: Forward message;
* backspace: Edit message;
* ALT+shift+R: Mark a chat as read;
* control+space: Switch to selection mode;
* ALT+shift+L: Copy data for broadcasting to the clipboard;
* ALT+C: Show message text in popup window.
* NVDA+ALT+U: Open UnigramPlus settings window
* ALT+4: Move focus to list of chat folders.
* alt+shift+A: Press "Attach file" button.
* control+N: Press "New chat" button.
* Unassigned: Pin a message or chat.
* ALT+5: Move focus to open profile.
* ALT+L: Enable automatic reading of new messages in the current chat.
* NVDA+ALT+R: Convert voice message to text.
* Left arrow: Announce the original message, the message that was replied to. Double-pressing moves focus to that message.
* ALT+6: Move focus to the list of group threads.
* ALT+H: Show a list of all UnigramPlus shortcuts.
* ALT+I: Open a list of chat search results.
* shift+F3: Go to the previous search result in the chat.
* F3: Go to the next search result in the chat.
* ALT+W: Announces the time a message was sent or received, as well as a list of reactions. Double-clicking toggles the announcement mode for this information.

## Popis promjena

### Verzija 6.0.0

* Osigurana je kompatibilnost s NVDA 2026.1 verzijom.
* Dodane su opcije u postavke dodatka koje određuju hoće li se na popisu razgovora izgovarati stavke kao što su Premium "isključeno", "prikvačeno", "Premium račun", "Potvrđeno", i "na mreži".
* Dodana je podrška za preuzimanje i otvaranje datoteka direktno iz liste datoteka uz tipku Space.
* Popravljena je skripta za kopiranje poruka.
* Popravljeno je izgovaranje fraza "Administrator" i "Vlasnik".
* Popravljeno je ubrzavanje i premotavanje glasovnih poruka.
* NVDA sada vraća fokus na originalnu poruku nakon što se komentari za tu poruku u kanalu zatvore.
* NVDA više nepotrebno ne izgovara "nije odabrano" ili "odabrano" na listi razgovora.
* NVDA sada ispravno čita stavke za Telegram Premium pretplatu.
* NVDA izgovara nazive razgovora prilikom kretanja između njih sa Alt+Strelica gore i Alt+Strelica dolje.
* Dodan je bosanski jezik.
* Ažurirani su prijevodi.
