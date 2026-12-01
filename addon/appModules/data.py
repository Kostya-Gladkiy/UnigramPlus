# Phrase indicating whether the message has been read
# Phrase indicating message not read
# Phrase indicating that the message has been sent
# The phrase that precedes the text of the message in sent messages
# The phrase that precedes the message text in received messages
keywordsInMessages = {
    "ar": (". تم قرائتها", ". غير مقروءة", ", تم الإرسال ⁨الساعة ⁨", ", تم التسليم ⁨الساعة ⁨", ", تم الإرسال ⁨الساعة ⁨", ", تم التسليم ⁨الساعة ⁨"),
    "en": (". Seen", ". Not seen", ", Sent at ", ", Received at ", ", Sent at ", ", Received at "),
    "cs": (". Viděno", ". Neviděno", ", Odesláno v ", ", Přijato v ", ", Odesláno v ", ", Přijato v "),
    "fr": (". Vu", ". Non vu", ", Envoyé à ", ", Reçu à ", ", Envoyé à ", ", Reçu à "),
    "de": (". Gesehen", ". Noch nicht gesehen", ", Gesendet um ", ", Empfangen um ", ", Gesendet um ", ", Empfangen um "),
    "it": (". Visto", ". Non visto", ", Inviato alle ", ", Ricevuto alle ", ", Inviato alle ", ", Ricevuto alle "),
    "fa": (". دیده شده", ". دیده نشده", ", ⁨در ⁨", ", ⁨در ⁨", ", ⁨در ⁨", ", ⁨در ⁨"),
    "fi": (". Nähty", ". Ei nähty", ", Lähetetty klo ", ", Vastaanotettu klo ", ", Lähetetty klo ", ", Vastaanotettu klo "),
    "sl": (". Videné", ". Nevidené", ", Odoslať o ", ", Prijaté o ", ", Odoslať o ", ", Prijaté o "),
    "nb": (". Sett", ". Ikke sett", ", Sendt ", ", Mottatt ", ", Sendt ", ", Mottatt "),
    "pl": (". Wyświetlono", ". Nie wyświetlono", ", Wysłana o ", ", Odebrane o ", ", Wysłana o ", ", Odebrane o "),
    "pt": (". Visto", ". Não visto", ", Enviado às ", ", Recebido às ", ", Enviado às ", ", Recebido às "),
    "ru": (". Прочитано", ". Не прочитано", ", Отправлено в ", ", Получено в ", ", Отправлено в ", ", Получено в "),
    "es": (". Visto", ". No visto", ", Enviado a las ", ", Recibido el a las ", ", Enviado a las ", ", Recibido el a las "),
    "tr": (". Görüldü", ". Görülmedi", "tarihinde gönderildi.", "tarihinde alındı.", ", bugün ", ", bugün "),
    "uk": (". Прочитане", ". Непрочитане", ", Надіслано ", ", Отримано ", ", Надіслано ", ", Отримано "),
    "be": (". Прагледжана", ". Не прагледжана", ", Адпраўлена а ", ", Атрымана а ", ", Адпраўлена а ", ", Атрымана а "),
    "zh": (". 已讀", ". 未讀", ", 傳了  今天", ", 收到了  今天", ", 傳了  今天", ", 收到了  今天"),
    "sr": (". Viđeno", ". Nije viđeno", ", Poslato u ", ", Primljeno u ", ", Poslato u ", ", Primljeno u "),
    "hr": (". Viđeno", ". Nije viđeno", ", Poslano u ", ", Primljeno u ", ", Poslano u ", ", Primljeno u "),
    "ro": (". Citit", ". Necitit.", ", Trimis la ", ", Primit la ", ", Trimis la ", ", Primit la "),
}

# Icons on the audio player header. Current Unigram gives its close button no
# automation id and a localized name, so its glyph is what identifies it (from PR #20).
icons_in_audio_player = {
    "close": "\ue711",
}

icons_from_context_menu = {
    "attach": "\ue840",
    "unpin": "\ue77a",
    "reply": "\ue248",
    "copy": "\ue8c8",
    "edit": "\ue104",
    "forward": "\ue72d",
    "delete": "\ue74d",
    "save_as": "\ue792",
    "select": "\ue97e",
    "read": "\ue91d",
    "unread": "\ue91c"
}

labels_for_buttons = {
    "Back": _("Back"),
    "Menu": _("Menu"),
    "Pin": _("Attach"),
    "Edit": _("Edit"),
    "Photo": _("Photo"),
    "Image": _("Image"),
    "InviteLink": _("Invite link"),
    "FieldSeconds": _("Choose time"),
    "TitleField": _("Title field"),
}

labels_in_buttons = {
    "\ue987": _("Go to next reaction"),
    "\ue76e": _("Insert emojis"),
    "\ue10b": _("Done"),
    "\ue722": _("Next"),
    "\ue90c": _("Merge files"),
    "\ue721": _("Search"),
    "\ue74d": _("Delete"),
    "\ue711": _("Close"),
    "\ue7ed": _("Muted"),  # Muted icon
}

# Parts of the status line under the chat name that Unigram shows while the other side
# is typing, recording or sending something (taken from PR #18, plus Ukrainian "\u0434\u0440\u0443\u043a\u0443\u0454"
# and "\u043d\u0430\u0434\u0441\u0438\u043b\u0430\u0454"). While one of them is in the status line, Typing.wav plays in a loop.
typing_keywords = (
    "typing",       # en
    "\u8f38\u5165",          # zh (Traditional & Simplified)
    "\u8f93\u5165",
    "\u0434\u0440\u0443\u043a\u0443",        # uk: \u0434\u0440\u0443\u043a\u0443\u0454, \u0434\u0440\u0443\u043a\u0443\u044e\u0442\u044c
    "\u043f\u0438\u0448\u0435",         # uk
    "\u043f\u0435\u0447\u0430\u0442",        # ru: \u043f\u0435\u0447\u0430\u0442\u0430\u0435\u0442, \u043f\u0435\u0447\u0430\u0442\u0430\u044e\u0442
    "\u043d\u0430\u0431\u0438\u0440\u0430",       # ru: \u043d\u0430\u0431\u0438\u0440\u0430\u0435\u0442
    "schreibt",     # de
    "\u00e9crit",        # fr
    "escribiend",   # es
    "scriv",        # it: sta scrivendo
    "digitando",    # pt
    "pisze",        # pl
    "\u064a\u0643\u062a\u0628",         # ar
    "p\u00ed\u0161e",         # cs
    "yaz\u0131yor",      # tr
    "kirjoittaa",   # fi
    "skriver",      # nb
    "\uc785\ub825",          # ko
    "\u5165\u529b",          # ja
    "\u043f\u0438\u0448\u0430",         # be / sr
    "kuca",         # sr-Latn / hr / bs
    "tipkati",      # hr
    "scrie",        # ro
    # Other chat actions that also play the sound
    "recording",
    "sending",
    "uploading",
    "\u5f55\u5236",
    "\u9304\u88fd",
    "\u4e0a\u50b3",
    "\u4e0a\u4f20",
    "\u50b3\u9001",
    "\u53d1\u9001",
    "\u0437\u0430\u043f\u0438\u0441",       # uk, ru: \u0437\u0430\u043f\u0438\u0441\u0443\u0454, \u0437\u0430\u043f\u0438\u0441\u044b\u0432\u0430\u0435\u0442
    "\u043d\u0430\u0434\u0441\u0438\u043b\u0430",      # uk: \u043d\u0430\u0434\u0441\u0438\u043b\u0430\u0454
    "\u0432\u0456\u0434\u043f\u0440\u0430\u0432",
    "\u043e\u0442\u043f\u0440\u0430\u0432",
    "\u043f\u0435\u0440\u0435\u0441\u0438\u043b",
    "\u0437\u0430\u0433\u0440\u0443\u0436",
)

phrase_administrator_in_message = {
    "uk": ("Адміністратор", "Власник"),
    "fr": ("Administrateur", "Propriétaire"),
    "en": ("Admin", "Owner"),
    "zh": ("管理員", "擁有者"),
    "hr": ("Administrator", "Vlasnik"),
    "ar": ("مشرف", "المالك"),
    "sr": ("Administrator", "Vlasnik"),
    "it": ("Proprietario", "Amministratore"),
    "ne": ("मालिक", "प्रसाशक"),
    "es": ("Administrador", "Propietario"),
    "cs": ("Správce", "Vlastník"),
    "ru": ("Администратор", "Владелец"),
}

# Dictionary for "More options" button labels in different languages
labels_for_button_more_options = {
    "en": ["More options", "Options"],
    "ru": ["Ещё", "Опции"],
    "uk": ["Ще", "Опції"],
    # Add more languages as needed
}

# TRANSLATORS: Label for online status in chat list
online_status_label = _("online")