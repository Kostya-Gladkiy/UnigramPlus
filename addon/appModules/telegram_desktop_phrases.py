# -*- coding:utf-8 -*-
"""Commands of the context menu of a message in the official Telegram Desktop, in its languages.

The menu has nothing but the words of a command to tell it by, and a command's place in the menu
changes with the message (Edit is there only for one's own recent messages, so the item after Reply
may be Pin), so the add-on finds a command by its words. They are Telegram's translations of
lng_context_reply_msg and lng_context_edit_msg, taken from https://translations.telegram.org/<lang>/tdesktop/export
for every language that has them; None where a language has no translation (Telegram then shows English).
"""

# Language of Telegram -> (Reply, Edit)
_MENU_COMMANDS = {
	'ar': ('\u200eرد', 'تحرير'),
	'az': ('Cavab ver', 'Redaktə et'),
	'be': ('Адказаць', 'Рэдагаваць'),
	'bg': ('Отговори', 'Редактирай'),
	'ca': ('Respon', 'Edita'),
	'cs': ('Odpovědět', 'Upravit'),
	'da': ('Svar', 'Rediger'),
	'de': ('Antworten', 'Bearbeiten'),
	'el': ('Απάντηση', 'Επεξεργασία'),
	'en': ('Reply', 'Edit'),
	'es': ('Responder', 'Editar'),
	'et': ('Vasta', 'Muuda'),
	'fa': ('پاسخ', 'ویرایش'),
	'fi': ('Vastaa', 'Muokkaa'),
	'fr': ('Répondre', 'Modifier'),
	'he': ('השב', 'ערוך'),
	'hi': ('जवाब दें', None),
	'hr': ('Odgovori', 'Uredi'),
	'hu': ('Válasz', 'Szerkesztés'),
	'hy': ('Պատասխանել', 'Խմբագրել'),
	'id': ('Balas', 'Ubah'),
	'it': ('Rispondi', 'Modifica'),
	'ja': ('返信', '編集'),
	'ka': ('პასუხი', 'რედაქტირება'),
	'kk': ('Жауап', 'Өңдеу'),
	'ko': ('답장', '수정'),
	'lt': ('Atsakyti', 'Redaguoti'),
	'lv': ('Atbildēt', 'Rediģēt'),
	'ms': ('Balas', 'Sunting'),
	'nb': ('Svar', 'Rediger'),
	'ne': ('जवाफ दिनुहोस्', 'सम्पादन गर्नुहोस्'),
	'nl': ('Antwoorden', 'Wijzig'),
	'pl': ('Odpowiedz', 'Edytuj'),
	'pt-br': ('Responder', 'Editar'),
	'ro': ('Răspunde', 'Editează'),
	'ru': ('Ответить', 'Изменить'),
	'sk': ('Odpovedať', 'Upraviť'),
	'sl': ('Odgovori', 'Uredi'),
	'sr': ('Одговори', 'Уреди'),
	'sv': ('Svara', 'Redigera'),
	'th': ('ตอบกลับ', 'แก้ไข'),
	'tr': ('Yanıtla', 'Düzenle'),
	'uk': ('Відповісти', 'Змінити'),
	'uz': ('Javob yozish', 'Tahrirlash'),
	'vi': ('Trả lời', 'Sửa'),
	'zh-hans': ('回复', '编辑'),
	'zh-hant': ('回覆', '編輯'),
}

# Marks of text direction that some translations start with
_DIRECTION_MARKS = dict.fromkeys(map(ord, "\u200e\u200f\u2066\u2067\u2068\u2069\u202a\u202b\u202c"))


def normalize(text):
	"""A menu item's name as the phrases are kept: without direction marks, spaces and case."""
	return (text or "").translate(_DIRECTION_MARKS).strip().casefold()


def _phrases(index):
	return frozenset(normalize(pair[index]) for pair in _MENU_COMMANDS.values() if pair[index])


REPLY = _phrases(0)
EDIT = _phrases(1)
