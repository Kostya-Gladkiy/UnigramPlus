# -*- coding:utf-8 -*-
"""Reading a message of the official Telegram Desktop.

Telegram Desktop names a message by joining, one per line, the values of its parts: read state,
sender, reply, forward, media, text, delivery and time, reactions. Each part is also a child
of the message, a cell whose name is the part's label and whose value is that line. The labels are
in Telegram's own language and there is no id beside them, so the parts are told apart by where they
stand and by how their values look, never by their words.

The order of the parts comes from Telegram's MessageSubItem (history_inner_widget_accessibility.h):
Seen, Sender, ViaBot, Reply, Forward, the media parts, Message, Delivery, Edited, Time, then the rest.
Seen is there only for one's own messages; its value is its label when the message has been read.

This module does not import NVDA, so it can be checked on its own.
"""

from collections import namedtuple

Cell = namedtuple("Cell", ("label", "value"))
# Words of Telegram's language that the add-on learns from the chats, as it cannot know them beforehand
# from_me is the sender of one's own messages ("Me"), seen the read state of a read one ("Seen");
# the chat_ words are labels of the cells of the chat list (see telegram_desktop_chat)
Vocabulary = namedtuple(
	"Vocabulary", ("reply_label", "from_me", "seen", "chat_name_label", "chat_delivery_label", "chat_muted_label")
)
Vocabulary.__new__.__defaults__ = ("",) * len(Vocabulary._fields)

# How many cells after the sender can hold the reply: a "via @bot" cell may stand before it
_REPLY_SEARCH_SPAN = 2


def _seen_is_read(cells):
	"""The first cell is the read state of one's own message and says it has been read.
	Its value is then its label. Sender, which follows it, has another label."""
	return len(cells) > 2 and cells[0].label == cells[0].value and cells[1].label != cells[0].label


def learn_from_me(cells):
	"""The sender of one's own messages, from a message that has been read: its sender follows
	the read state. None for any other message."""
	return cells[1].value if _seen_is_read(cells) else None


def learn_seen(cells):
	"""The read state of a message that has been read ("Seen"). None for any other message."""
	return cells[0].value if _seen_is_read(cells) else None


def _is_own(cells, from_me=None):
	"""One's own message: it starts with the read state. An unread one is told by its sender."""
	if _seen_is_read(cells):
		return True
	return bool(from_me) and len(cells) > 2 and cells[1].value == from_me and cells[0].label != cells[1].label


def _sender_index(cells, from_me=None):
	return 1 if _is_own(cells, from_me) else 0


def _is_via_bot(cell):
	"""The "via @bot" cell: its label is the same phrase with the bot left out."""
	label = cell.label.strip()
	return bool(label) and "@" in cell.value and cell.value.startswith(label)


def _reply_candidates(cells):
	"""The cells right after the sender that can be the reply, with their positions."""
	start = _sender_index(cells) + 1
	found = []
	for index in range(start, min(len(cells), start + _REPLY_SEARCH_SPAN + 1)):
		if _is_via_bot(cells[index]):
			continue
		found.append(index)
		if len(found) == _REPLY_SEARCH_SPAN:
			break
	return found


def _common_prefix(values):
	first, last = min(values), max(values)
	size = 0
	while size < min(len(first), len(last)) and first[size] == last[size]:
		size += 1
	return first[:size]


def may_be_reply(cells):
	"""The message has a cell where a reply stands whose value looks like one."""
	return len(cells) > 2 and any(": " in cells[index].value for index in _reply_candidates(cells))


def learn_reply_label(rows):
	"""Finds the label of the reply cell from the messages around the focused one.

	A reply's value reads "In reply to {name}: {text}". A cell counts as a reply when it stands right
	after the sender, its value has ": " after the name of someone who wrote in the chat (or all such
	cells of the label start alike and differ after that), and what follows it is a part that starts
	other messages, such as their text. The last check keeps out the text of a message that only
	looks like a reply ("Status: ok" from a bot): the text is followed by the delivery, which never
	starts a message. Returns None when the messages give no such evidence."""
	rows = [row for row in rows if len(row) > 2]
	senders = {row[_sender_index(row)].value for row in rows}
	# Labels of the cells that start the content of some message
	openers = {row[_sender_index(row) + 1].label for row in rows}
	by_label = {}
	for row in rows:
		for index in _reply_candidates(row):
			cell = row[index]
			if ": " not in cell.value or index + 1 >= len(row):
				continue
			if row[index + 1].label not in openers or row[index + 1].label == cell.label:
				continue
			by_label.setdefault(cell.label, []).append(cell.value)
	for label, values in by_label.items():
		for value in values:
			head = value.split(": ", 1)[0]
			if any(name and head.endswith(name) and len(head) > len(name) for name in senders):
				return label
		if len(set(values)) > 1 and len(_common_prefix(values).strip()) >= 3:
			return label
	return None


class ParsedMessage:
	"""What the add-on says for a message, and the reply it keeps for the Left arrow."""

	def __init__(self, cells, raw_name, vocabulary, you=None):
		"""you: what to say instead of Telegram's "Me" for the sender of one's own messages."""
		self.cells = cells
		self.raw_name = raw_name or ""
		self.seen_read = _seen_is_read(cells)
		self.own = _is_own(cells, vocabulary.from_me)
		self.sender_index = 1 if self.own else 0
		self.reply = self._find_reply(vocabulary.reply_label)
		self.name = self._build_name(you)

	def _find_reply(self, reply_label):
		if not reply_label:
			return None
		start = self.sender_index + 1
		for cell in self.cells[start:start + _REPLY_SEARCH_SPAN + 1]:
			if cell.label == reply_label:
				return cell.value
		return None

	def _build_name(self, you):
		name = self.raw_name
		if self.own and you:
			# The sender is the first line or, under "not read", the second; the first such line is it
			sender = self.cells[self.sender_index].value
			name = _replace_line(name, sender, you, at_start=self.sender_index == 0)
		if self.seen_read:
			# Only "not read" is worth hearing; Telegram already puts it first
			name = _replace_line(name, self.cells[0].value, None, at_start=True)
		if self.reply:
			name = _replace_line(name, self.reply, None)
		return name


def _replace_line(text, line, new, at_start=False):
	"""Replaces one line of the name, or removes it when new is None. Telegram joins the parts with
	line breaks, so a part is found whole between them and the text of the message, which can have
	its own line breaks, is left as is."""
	if at_start:
		if not text.startswith(line + "\n"):
			return text
		rest = text[len(line) + 1:]
		return rest if new is None else new + "\n" + rest
	marker = "\n" + line + "\n"
	if marker in text:
		return text.replace(marker, "\n" if new is None else "\n" + new + "\n", 1)
	if text.endswith("\n" + line):
		return text[:-len(line) - 1] + ("" if new is None else "\n" + new)
	return text
