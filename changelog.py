# A fake funct so that Gettext can search this file.
def _(t): return t

value = _(
	"""- Ctrl+Shift+R is a new shortcut that moves the focus to the record button and switches it between voice and video messages.
- Removed Alt+P and Alt+E: use Unigram's own Ctrl+Shift+Space to play or pause the audio player in Unigram 13.0 and later, and Ctrl+Shift+W to close it in Unigram 11.14.1 and later.
- The "Attach file" shortcut is now Alt+Shift+A, because Unigram 13.0 and later use Ctrl+Shift+A to play the previous voice message or song in the audio player.
- The "Interface language in Unigram" list now has Portuguese (Brazil), Portuguese (Portugal) and Nepali, and a Portuguese choice saved before carries over.
- In Unigram 13.0 and later, a message whose file is downloading or uploading again starts with how far it is, such as "5.0 / 50.0 MB", or with a percentage for photos and streamed videos.
- The progress of a download started with Space is announced while the focus stays on the message, and the file transfer progress interval now counts from the last percentage announced.
- In Unigram 13.3 and later, Space on a message goes to Unigram, which plays or opens its media itself and opens the link of a link preview; UnigramPlus still handles Space on albums and round video messages.
- The message edit field is now announced with the chat or forum topic the message will be sent to, such as "Message to Alice"; this can be turned off in the UnigramPlus settings.
- Alt+M (navigation menu), Alt+Shift+M (Unigram settings), Alt+1 in the settings and other shortcuts that look for Unigram's buttons, such as Ctrl+Shift+R and Alt+Shift+A, now also work in Unigram 13.3 and later.
- Updated the Polish and Vietnamese translations."""
)
