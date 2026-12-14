# -*- coding:utf-8 -*-
"""Reading a chat of the chat list of the official Telegram Desktop.

Telegram Desktop names a chat by joining its parts with ", ": type, name, flags (premium, verified,
online, muted, pinned, draft), unread count, mention, then the last message: its status, the message
with its sender, reactions, the "received" status and the time. Each part is also a cell of the row,
labelled in Telegram's own language, so, as for messages (see telegram_desktop_message), the parts are
told apart by where they stand and by how their values look.

The order of the cells comes from Telegram's Dialogs::SubItem (dialogs_inner_widget_accessibility.h):
Type, Name, Warning, Premium, Verified, Activity, Muted, Pinned, Draft, Unread, Mention, Sender,
Message, Delivery, Reactions, Time, then the rest. In the name the status of one's own last message
("Seen", "Not seen", "Sending") stands before the message and "Received" after it.

This module does not import NVDA, so it can be checked on its own.
"""

import re
from collections import Counter

# A time of the day in any locale ("19:27", "7:27 PM", "19.27"); the date of an older message has it too
_TIME = re.compile(r"\d{1,2}[:.]\d{2}")
# Fewer rows do not tell the cells apart
_MIN_ROWS = 3

# Where the type of the chat ("Group") goes, the values of the add-on's voiceTypeAfterChatName setting
TYPE_BEFORE_NAME = "beforeName"
TYPE_AFTER_NAME = "afterName"
TYPE_NOT_SAID = "don'tVoice"


def _learn_name_label(rows):
	"""The label of the chat's name. It is in every row, first or after the type. When every row
	has a type, the type is always first and the name second."""
	first_two = [{cell.label for cell in row[:2]} for row in rows]
	candidates = set.intersection(*first_two)
	if len(candidates) == 1:
		return candidates.pop()
	never_first = [label for label in candidates if all(row[0].label != label for row in rows)]
	return never_first[0] if len(never_first) == 1 else None


def _learn_time_label(rows):
	"""The label of the time of the last message: its every value has a time of the day, and most
	rows have it."""
	seen, timed = Counter(), Counter()
	for row in rows:
		for cell in row:
			seen[cell.label] += 1
			if _TIME.search(cell.value):
				timed[cell.label] += 1
	found = [label for label, count in seen.items() if count == timed[label] and count * 2 >= len(rows)]
	return max(found, key=seen.get) if found else None


def _learn_delivery_label(rows, time_label):
	"""The label of the delivery status: the cell before the time in most rows (reactions, the other
	cell that can stand there, are rarer)."""
	before_time = Counter()
	for row in rows:
		for index in range(1, len(row)):
			if row[index].label == time_label:
				before_time[row[index - 1].label] += 1
	if not before_time:
		return None
	label, count = before_time.most_common(1)[0]
	return label if count >= 2 else None


def _learn_muted_label(rows, name_label):
	"""The label of "Muted". It is one of the marks after the name, cells whose value is the same in
	every row (premium, verified, online, muted, pinned, draft); the marks end where a cell with
	changing values (the unread count, the sender, the message) begins. Premium and online are
	marks of people, so only the rows of groups, channels and bots, which start with their type,
	are counted. Pinned chats are a block at the top of the list, so a mark that only the first rows
	have is left out. Of the rest the most common one is taken.
	rows must be the rows of the list from its top."""
	values = {}
	for row in rows:
		for cell in row:
			values.setdefault(cell.label, set()).add(cell.value)
	constant = {label for label, found in values.items() if len(found) == 1}
	counts = Counter()
	for row in rows:
		if len(row) < 2 or row[1].label != name_label or row[0].label == name_label:
			continue
		for cell in row[2:]:
			if cell.label not in constant:
				break
			counts[cell.label] += 1
	positions = {}
	for position, row in enumerate(rows):
		for cell in row:
			positions.setdefault(cell.label, []).append(position)
	for label in list(counts):
		found = positions[label]
		if found == list(range(len(found))) and len(found) < len(rows):
			# Only the first rows have it: the pinned chats
			del counts[label]
	ranked = counts.most_common(2)
	if not ranked or ranked[0][1] < 2 or (len(ranked) > 1 and ranked[1][1] == ranked[0][1]):
		return None
	return ranked[0][0]


def learn_chat_labels(rows):
	"""The labels of the name, of the delivery status and of "Muted", from the rows of the list from
	its top. Returns (name_label, delivery_label, muted_label), any None when the rows do not show it."""
	rows = [row for row in rows if len(row) >= 2]
	if len(rows) < _MIN_ROWS:
		return None, None, None
	name_label = _learn_name_label(rows)
	with_message = [row for row in rows if len(row) > 2]
	time_label = _learn_time_label(with_message) if len(with_message) >= _MIN_ROWS else None
	delivery_label = _learn_delivery_label(with_message, time_label) if time_label else None
	muted_label = _learn_muted_label(rows, name_label) if name_label else None
	return name_label, delivery_label, muted_label


class ParsedChat:
	"""What the add-on says for a chat: without "Received" and "Seen", and with the type where the
	settings put it."""

	def __init__(
		self, cells, raw_name, name_label, delivery_label, seen, type_position=TYPE_BEFORE_NAME,
		muted_label=None,
	):
		"""muted_label: given when "Muted" is not to be said."""
		self.cells = cells
		self.raw_name = raw_name or ""
		name = self.raw_name
		name = self._drop_status(name, delivery_label, seen)
		name = self._drop_muted(name, name_label, muted_label)
		name = self._place_type(name, name_label, type_position)
		self.name = name

	def _drop_status(self, name, delivery_label, seen):
		"""Drops "Received", which follows the message, and "Seen", which comes before it. The other
		statuses (not seen, sending, failed) stay."""
		if not delivery_label:
			return name
		index = next((i for i, cell in enumerate(self.cells) if cell.label == delivery_label), None)
		# The message is right before the status; a chat whose last message has no text has none
		if not index:
			return name
		status, message = self.cells[index].value, self.cells[index - 1].value
		message_at = name.find(message)
		if not status or not message or message_at < 0:
			return name
		part = ", " + status
		# "Received": a whole part after the message
		after = name.find(part, message_at + len(message))
		end = after + len(part)
		if after >= 0 and (end == len(name) or name.startswith(", ", end)):
			return name[:after] + name[end:]
		# "Seen": the part right before the message (one's own, so with no sender before the text)
		if seen and status == seen and name[:message_at].endswith(part + ", "):
			start = message_at - len(part) - 2
			return name[:start] + name[start + len(part):]
		return name

	def _drop_muted(self, name, name_label, muted_label):
		"""Drops "Muted", a part after the chat's name."""
		if not muted_label or not name_label:
			return name
		title = next((cell.value for cell in self.cells if cell.label == name_label), None)
		muted = next((cell.value for cell in self.cells if cell.label == muted_label), None)
		title_at = name.find(title) if title else -1
		if not muted or title_at < 0:
			return name
		part = ", " + muted
		at = name.find(part, title_at + len(title))
		end = at + len(part)
		if at >= 0 and (end == len(name) or name.startswith(", ", end)):
			return name[:at] + name[end:]
		return name

	def _place_type(self, name, name_label, type_position):
		cells = self.cells
		if type_position == TYPE_BEFORE_NAME or not name_label or len(cells) < 2:
			return name
		if cells[0].label == name_label or cells[1].label != name_label:
			return name
		chat_type, title = cells[0].value, cells[1].value
		head = chat_type + ", " + title
		if not name.startswith(head):
			return name
		rest = name[len(head):]
		if type_position == TYPE_AFTER_NAME:
			return title + ", " + chat_type + rest
		return title + rest
