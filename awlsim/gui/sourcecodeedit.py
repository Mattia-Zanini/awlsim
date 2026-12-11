# -*- coding: utf-8 -*-
#
# AWL simulator - Generic source code edit widget
#
# Copyright 2014-2018 Michael Buesch <m@bues.ch>
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program; if not, write to the Free Software Foundation, Inc.,
# 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#

from __future__ import division, absolute_import, print_function, unicode_literals
#from awlsim.common.cython_support cimport * #@cy
from awlsim.common.compat import *

from awlsim.gui.finddialog import *
from awlsim.gui.util import *

from awlsim.common.awlformatter import formatAwlText


class AwlCommentHighlighter(QSyntaxHighlighter):
	"""Highlight // comments in green."""

	def __init__(self, document):
		QSyntaxHighlighter.__init__(self, document)
		self.__commentFormat = QTextCharFormat()
		self.__commentFormat.setForeground(QColor("green"))

	def highlightBlock(self, text):
		# Purely cosmetic: the tokenizer stays the authority.
		# shortcut: the parens state is per line, so a '//' inside a
		# parenthesis list continued from the previous line may still be
		# colored; revisit if that ever shows up in practice.
		inSingle = inDouble = False
		parens = 0
		for i, c in enumerate(text):
			if c == "'" and not inDouble:
				inSingle = not inSingle
			elif c == '"' and not inSingle:
				inDouble = not inDouble
			elif inSingle or inDouble:
				continue
			elif c == '(':
				parens += 1
			elif c == ')':
				parens = max(0, parens - 1)
			elif c == '/' and text[i + 1:i + 2] == '/' and not parens:
				# Same rules as the tokenizer: // outside quotes
				# and outside parentheses starts a comment.
				self.setFormat(i, len(text) - i, self.__commentFormat)
				return


class SourceCodeEdit(QPlainTextEdit):
	# Signal: Change the font size.
	#         If the parameter is True, increase font size.
	resizeFont = Signal(bool)

	# Signal: Validation request.
	#	  A code validation should take place.
	#	  In case of validation failure, call setErraticLine().
	#	  The parameter is self.
	validateDocument = Signal(QObject)

	__findDialog = None

	@classmethod
	def initFindDialog(cls, parent):
		cls.__findDialog = FindReplaceDialog(parent)

	@classmethod
	def getFindDialog(cls):
		return cls.__findDialog

	def __init__(self, parent=None):
		QPlainTextEdit.__init__(self, parent)

		self.__commentHighlighter = AwlCommentHighlighter(self.document())

		self.__errLineBrushBg = QBrush(getErrorColor())
		self.__errLineBrushFg = QBrush(QColor("black"))

		self.__wheelSteps = 0.0

		self.__undoIsAvailable = False
		self.__redoIsAvailable = False
		self.__copyIsAvailable = False

		self.__prevLineNr = self.textCursor().blockNumber()
		self.__prevColumnNr = self.textCursor().columnNumber()
		self.__columnChange = False

		self.enableAutoIndent()
		self.enablePasteIndent()
		self.enableAutoFormat()
		self.__autoFormatBlocked = False
		self.__validateEn = True
		self.__errLineNr = None
		self.__errLineMsg = None

		self.cursorPositionChanged.connect(self.__handleCursorChange)
		self.textChanged.connect(self.__handleTextChange)
		self.undoAvailable.connect(self.__handleUndoAvailableChange)
		self.redoAvailable.connect(self.__handleRedoAvailableChange)
		self.copyAvailable.connect(self.__handleCopyAvailableChange)

	def __handleUndoAvailableChange(self, available):
		self.__undoIsAvailable = available

	def undoIsAvailable(self):
		return self.__undoIsAvailable

	def __handleRedoAvailableChange(self, available):
		self.__redoIsAvailable = available

	def redoIsAvailable(self):
		return self.__redoIsAvailable

	def __handleCopyAvailableChange(self, available):
		self.__copyIsAvailable = available

	def copyIsAvailable(self):
		return self.__copyIsAvailable

	def enableAutoIndent(self, enable=True):
		self.__autoIndentEn = enable

	def enablePasteIndent(self, enable=True):
		self.__pasteIndentEn = enable

	def enableAutoFormat(self, enable=False):
		self.__autoFormatEn = enable

	def enableValidation(self, enable=True):
		self.__validateEn = enable
		if not enable:
			QToolTip.hideText()
		self.setErraticLine(None)
		self.__validate()

	def __getLineIndent(self, cursor):
		cursor.select(QTextCursor.SelectionType.LineUnderCursor)
		line = cursor.selectedText()
		if not line:
			return ""
		# Get the indent-string (that is the whitespace line prefix)
		for i, c in enumerate(line):
			if not c.isspace():
				break
		else:
			i += 1
		return line[:i]

	def __autoIndentHandleNewline(self):
		if not self.__autoIndentEn:
			return
		# Move cursor to previous line and get its indent string.
		cursor = self.textCursor()
		if not cursor.movePosition(QTextCursor.MoveOperation.Up,
					   QTextCursor.MoveMode.MoveAnchor, 1):
			return
		indentStr = self.__getLineIndent(cursor)
		# Insert the indent string into the current line
		cursor = self.textCursor()
		cursor.insertText(indentStr)
		self.setTextCursor(cursor)
		# Remove any old indent (righthand of the cursor)
		cursor = self.textCursor()
		if not cursor.movePosition(QTextCursor.MoveOperation.EndOfLine,
					   QTextCursor.MoveMode.KeepAnchor, 1):
			return
		selText = cursor.selectedText()
		stripCount = len(selText) - len(selText.lstrip())
		if stripCount > 0:
			cursor = self.textCursor()
			if not cursor.movePosition(QTextCursor.MoveOperation.Right,
						   QTextCursor.MoveMode.KeepAnchor,
						   stripCount):
				return
			cursor.deleteChar()

	def __doBlockComment(self):
		"""Comment or uncomment the selected lines of text.
		"""
		try:
			if self.isReadOnly():
				return
			cursor = self.textCursor()
			if not cursor or cursor.isNull():
				return

			text = str(self.toPlainText())
			origStart, origEnd = cursor.selectionStart(), cursor.selectionEnd()

			# Extend the cursor to whole lines
			cursor.setPosition(origStart, QTextCursor.MoveMode.MoveAnchor)
			cursor.movePosition(QTextCursor.MoveOperation.StartOfLine, QTextCursor.MoveMode.MoveAnchor)
			cursor.setPosition(origEnd, QTextCursor.MoveMode.KeepAnchor)
			cursor.movePosition(QTextCursor.MoveOperation.EndOfLine, QTextCursor.MoveMode.KeepAnchor)
			self.setTextCursor(cursor)
			adjustedStart, adjustedEnd = cursor.selectionStart(), cursor.selectionEnd()

			selectedText = str(cursor.selectedText())
			if selectedText:
				lines = selectedText.splitlines()
				if (adjustedEnd > adjustedStart and
				    adjustedEnd > 0 and
				    adjustedEnd <= len(text) and
				    text[adjustedEnd - 1] in "\r\n" and
				    (adjustedEnd == len(text) or text[adjustedEnd] in "\r\n")):
					# Last empty line is not returned by selectedText()
					# Explicitly add it.
					lines.append("")

				nrCommented = sum(1 if self._lineIsCommented(line) else 0
						  for line in lines)
				if nrCommented >= len(lines) and lines:
					# Uncomment all lines
					newText = "\n".join(self._uncommentLine(line)
							    for line in lines)
				else:
					# Comment all lines
					newText = "\n".join(self._commentLine(line)
							    for line in lines)
			else:
				newText = self._commentLine("")

			# Replace the selected text
			cursor.insertText(newText)
			# Re-select the new text
			cursor.setPosition(adjustedStart, QTextCursor.MoveMode.MoveAnchor)
			cursor.setPosition(adjustedStart + len(newText), QTextCursor.MoveMode.KeepAnchor)
			self.setTextCursor(cursor)
		except NotImplementedError as e:
			return

	def __deleteToLineStart(self):
		"""Delete all characters left of the text cursor on its line.
		A line that becomes empty is joined with the next line.
		At the line start, the line is joined with the previous line.
		"""
		if self.isReadOnly():
			return
		cursor = self.textCursor()
		cursor.movePosition(QTextCursor.MoveOperation.StartOfLine,
				    QTextCursor.MoveMode.KeepAnchor)
		if not cursor.hasSelection():
			# Cursor is at the line start: join with the previous line.
			if cursor.position() > 0:
				cursor.deletePreviousChar()
				self.setTextCursor(cursor)
				self.__validate()
			return
		cursor.beginEditBlock()
		cursor.removeSelectedText()
		# The line is gone: also remove the line break.
		# (Qt handles '\n' and '\r\n' internally.)
		if not cursor.block().text() and cursor.block().next().isValid():
			cursor.deleteChar()
		cursor.endEditBlock()
		self.setTextCursor(cursor)
		self.__validate()

	def _lineIsCommented(self, lineText):
		raise NotImplementedError

	def _commentLine(self, lineText):
		raise NotImplementedError

	def _uncommentLine(self, lineText):
		raise NotImplementedError

	def keyPressEvent(self, ev):
		if ev.matches(QKeySequence.StandardKey.Find):
			self.findText()
			ev.accept()
			return
		elif ev.matches(QKeySequence.StandardKey.Replace):
			self.findReplaceText()
			ev.accept()
			return

		key = ev.key()
		mods = ev.modifiers()

		if key == Qt.Key.Key_Slash and (mods & Qt.KeyboardModifier.ControlModifier):
			self.__doBlockComment()
			ev.accept()
			return

		lineDeleteMods = (Qt.KeyboardModifier.ControlModifier |
				  Qt.KeyboardModifier.MetaModifier)
		if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and\
		   (mods & lineDeleteMods):
			printVerbose("SourceCodeEdit: delete to line start "
				     "(key=%s, mods=%s)" % (key, mods))
			self.__deleteToLineStart()
			ev.accept()
			return

		isEnterKey = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
		# Do not auto-format while these edits are in progress: the
		# cursor change they cause is not the user leaving a line.
		blockFormat = isEnterKey or\
			      ev.matches(QKeySequence.StandardKey.Undo) or\
			      ev.matches(QKeySequence.StandardKey.Redo)
		self.__autoFormatBlocked = blockFormat
		try:
			QPlainTextEdit.keyPressEvent(self, ev)
		finally:
			self.__autoFormatBlocked = False

		if isEnterKey:
			self.__autoIndentHandleNewline()
			if self.__autoFormatEn:
				self.__formatPreviousLine()
		elif key == Qt.Key.Key_Delete:
			self.__validate()

	def wheelEvent(self, ev):
		if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
			# Ctrl + Scroll-wheel: Font resizing
			numDegrees = ev.angleDelta().y() / 8
			numSteps = numDegrees / 15
			self.__wheelSteps += numSteps
			if self.__wheelSteps >= 1.0:
				while self.__wheelSteps >= 1.0:
					self.resizeFont.emit(False)
					self.__wheelSteps -= 1.0
			elif self.__wheelSteps <= -1.0:
				while self.__wheelSteps <= -1.0:
					self.resizeFont.emit(True)
					self.__wheelSteps += 1.0
			ev.accept()
			return
		else:
			self.__wheelSteps = 0.0
			ev.ignore()

		QPlainTextEdit.wheelEvent(self, ev)

	# Add the current indent to all lines (except the first) in 'text'.
	def __makeSeamlessIndent(self, text):
		indentStr = self.__getLineIndent(self.textCursor())
		lines = []
		for i, line in enumerate(text.splitlines()):
			if i == 0:
				lines.append(line)
			else:
				lines.append(indentStr + line)
		return "\n".join(lines)

	def pasteText(self, text):
		if self.__autoIndentEn:
			text = self.__makeSeamlessIndent(text)
		self.__autoFormatBlocked = True
		try:
			self.insertPlainText(text)
		finally:
			self.__autoFormatBlocked = False

	def insertFromMimeData(self, mimeData):
		if mimeData.hasText() and self.__pasteIndentEn:
			# Replace the mimeData by a re-indented mimeData.
			newText = self.__makeSeamlessIndent(mimeData.text())
			mimeData = QMimeData()
			mimeData.setText(newText)
		self.__autoFormatBlocked = True
		try:
			QPlainTextEdit.insertFromMimeData(self, mimeData)
		finally:
			self.__autoFormatBlocked = False

	def __handleCursorChange(self):
		cursor = self.textCursor()
		columnNr = cursor.columnNumber()
		lineNr = cursor.blockNumber()

		if lineNr != self.__prevLineNr and\
		   self.__autoFormatEn and\
		   not self.__autoFormatBlocked:
			# The user left a line: format it, like on Enter.
			self.__formatLine(self.__prevLineNr)

		if columnNr != self.__prevColumnNr:
			self.__columnChange = True

		if lineNr == self.__errLineNr or\
		   (lineNr != self.__prevLineNr and\
		    self.__columnChange):
			self.__validate()
			self.__columnChange = False

		self.__prevColumnNr = columnNr
		self.__prevLineNr = lineNr

	def __handleTextChange(self):
		QToolTip.hideText()
		if self.__errLineNr is not None:
			self.__validate()

	def setPlainText(self, text):
		self.__errLineNr = None
		self.__errLineMsg = None
		self.__autoFormatBlocked = True
		try:
			QPlainTextEdit.setPlainText(self, text)
		finally:
			self.__autoFormatBlocked = False
		self.__validate()

	@staticmethod
	def __makeExtraSel(cursor, format):
		sel = QTextEdit.ExtraSelection()
		sel.cursor = cursor
		sel.format = format
		return sel

	@staticmethod
	def __makeTextCursorLineSel(cursor, lineNr):
		cursor.movePosition(QTextCursor.MoveOperation.Start,
				    QTextCursor.MoveMode.MoveAnchor, 1)
		cursor.movePosition(QTextCursor.MoveOperation.Down,
				    QTextCursor.MoveMode.MoveAnchor, lineNr)
		cursor.select(QTextCursor.SelectionType.LineUnderCursor)
		return cursor

	def __validate(self):
		if not self.__validateEn:
			return

		# Validate the current document
		text = self.toPlainText()
		if text.strip():
			# Run the validator.
			self.validateDocument.emit(self)
		else:
			# No text. Mark everything as ok.
			self.setErraticLine(None)

	def __tryShowValidateErrToolTip(self, lineNr, globalPos):
		errLineNr = self.__errLineNr
		errLineMsg = self.__errLineMsg
		if self.__validateEn and\
		   not self.textCursor().hasSelection() and\
		   errLineNr is not None and\
		   errLineMsg:
			errLineNr += 1
			if lineNr in {errLineNr - 1, errLineNr, errLineNr + 1}:
				lines = []
				for line in errLineMsg.splitlines():
					# Limit line length.
					if len(line) > 237:
						line = line[:237] + "..."
					# Enforce line breaks.
					while len(line) > 80:
						lines.append(line[:80] + " \\")
						line = line[80:]
					lines.append(line)
				errLineMsg = "\n".join(lines)
				# Show the validation result.
				QToolTip.showText(globalPos, errLineMsg,
						  self, QRect())
				return True
		return False

	# Mark an erratic line
	def setErraticLine(self, lineNr, errMsg=None):
		if lineNr is None:
			self.setExtraSelections(())
		else:
			cursor = self.textCursor()
			fmt = self.currentCharFormat()
			fmt.setBackground(self.__errLineBrushBg)
			fmt.setForeground(self.__errLineBrushFg)
			extraSel = self.__makeExtraSel(
				self.__makeTextCursorLineSel(cursor, lineNr),
				fmt)
			self.setExtraSelections((extraSel,))

		self.__errLineNr = lineNr
		self.__errLineMsg = errMsg

		if errMsg:
			mouseCursorPos = QCursor.pos()
			cursor = self.cursorForPosition(self.mapFromGlobal(mouseCursorPos))
			self.__tryShowValidateErrToolTip(cursor.blockNumber(),
							 mouseCursorPos)

	def __toolTipEvent(self, ev):
		cursor = self.cursorForPosition(ev.pos())
		globalPos = ev.globalPos()
		if not self.__tryShowValidateErrToolTip(cursor.blockNumber(),
							 globalPos):
			QToolTip.hideText()

	def event(self, ev):
		if ev.type() == QEvent.Type.ToolTip:
			self.__toolTipEvent(ev)
		return super(SourceCodeEdit, self).event(ev)

	def __createContextMenu(self):
		menu = self.createStandardContextMenu()
		if not self.isReadOnly():
			formatAction = QAction("Format Code", menu)
			formatAction.triggered.connect(self.__formatCode)
			actions = menu.actions()
			menu.insertAction(actions[0] if actions else None, formatAction)
		return menu

	def contextMenuEvent(self, ev):
		self.__createContextMenu().exec(ev.globalPos())

	def __formatPreviousLine(self):
		"""Format the line above the cursor."""
		block = self.textCursor().block().previous()
		if block.isValid():
			self.__formatLine(block.blockNumber())

	def __formatLine(self, blockNr):
		"""Format one document line, keeping the cursor in place.
		The formatter never changes the line count.
		"""
		if self.isReadOnly():
			return
		block = self.document().findBlockByNumber(blockNr)
		if not block.isValid():
			return
		line = block.text()
		if not line.startswith("\t"):
			# Only tab-indented code body lines are reformatted.
			# shortcut: trailing whitespace on other lines is not
			# stripped here; 'Format Code' still strips it.
			return
		# shortcut: rescans the text up to this line on every line
		# change; revisit if very large sources show typing lag.
		# The formatter is a line-by-line state machine, so formatting
		# the text up to this line yields the formatted line as last line.
		end = block.position() + len(line)
		formatted = formatAwlText(self.toPlainText()[:end])
		newLine = formatted.rsplit("\n", 1)[-1]
		if newLine == line:
			return
		cursor = self.textCursor()
		curBlockNr = cursor.blockNumber()
		column = cursor.positionInBlock()
		self.__autoFormatBlocked = True
		try:
			editCursor = QTextCursor(block)
			editCursor.beginEditBlock()
			editCursor.movePosition(QTextCursor.MoveOperation.EndOfBlock,
						QTextCursor.MoveMode.KeepAnchor)
			editCursor.insertText(newLine)
			editCursor.endEditBlock()
			cursor = QTextCursor(
				self.document().findBlockByNumber(curBlockNr))
			cursor.setPosition(cursor.position() + column)
			self.setTextCursor(cursor)
		finally:
			self.__autoFormatBlocked = False
		printVerbose("SourceCodeEdit: formatted line %d" % (blockNr + 1))

	def __formatCode(self):
		"""Reformat the whole source. This is a single undo step."""
		if self.isReadOnly():
			return
		oldText = self.toPlainText()
		newText = formatAwlText(oldText)
		if newText == oldText:
			printVerbose("SourceCodeEdit: code already formatted")
			return
		pos = self.textCursor().position()
		cursor = QTextCursor(self.document())
		self.__autoFormatBlocked = True
		try:
			cursor.beginEditBlock()
			cursor.select(QTextCursor.SelectionType.Document)
			cursor.insertText(newText)
			cursor.endEditBlock()
			cursor = self.textCursor()
			cursor.setPosition(min(pos, len(newText)))
			self.setTextCursor(cursor)
		finally:
			self.__autoFormatBlocked = False
		printVerbose("SourceCodeEdit: formatted code")

	def __findText(self, replace=False):
		if self.isReadOnly() and replace:
			return
		dlg = self.getFindDialog()
		if dlg:
			dlg.hide()
			dlg.setReplaceMode(replace)
			dlg.show()

	def findText(self):
		self.__findText(False)

	def findReplaceText(self):
		self.__findText(True)
