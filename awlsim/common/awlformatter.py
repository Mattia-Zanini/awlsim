# -*- coding: utf-8 -*-
#
# AWL simulator - AWL/STL source code formatter
#
# Copyright 2026 Mattia Zanini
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


# AWL/STL code formatter.
#
# Instruction lines inside code block bodies are normalized to:
#
#	[LABEL:] MNEMONIC OPERAND        // comment
#
# One leading tab, the mnemonic in a 6 character field and the comment
# aligned at column 26 (column 32 when a label is present).
#
# Everything that is not a tab-indented line inside a FUNCTION,
# FUNCTION_BLOCK or ORGANIZATION_BLOCK body is left untouched, except
# that trailing whitespace is removed from every line.
# shortcut: CALL parameter lines ('name := value') keep their original
# indentation; revisit if they need normalizing.

_LABEL_FIELD = 6
_MNEMONIC_FIELD = 6
_COMMENT_COL = 26

_BLOCK_START = frozenset(("FUNCTION",
			  "FUNCTION_BLOCK",
			  "ORGANIZATION_BLOCK"))
_BLOCK_END = frozenset(("END_FUNCTION",
			"END_FUNCTION_BLOCK",
			"END_ORGANIZATION_BLOCK"))
_QUOTES = "\"'"


def _splitComment(line):
	"""Split a line into (code, comment).
	The comment starts at '//' outside quotes and parentheses.
	"""
	quote = None
	parens = 0
	i = 0
	while i < len(line):
		c = line[i]
		if quote:
			if c == quote:
				quote = None
		elif c in _QUOTES:
			quote = c
		elif c == "(":
			parens += 1
		elif c == ")":
			if parens:
				parens -= 1
		elif c == "/" and line[i + 1:i + 2] == "/" and not parens:
			return line[:i], line[i:]
		i += 1
	return line, ""

def _squeeze(text):
	"""Collapse whitespace runs to one space, outside quotes."""
	out = []
	quote = None
	space = False
	for c in text:
		if quote:
			out.append(c)
			if c == quote:
				quote = None
		elif c in _QUOTES:
			quote = c
			out.append(c)
			space = False
		elif c in " \t":
			if not space:
				out.append(" ")
			space = True
		else:
			out.append(c)
			space = False
	return "".join(out).strip()

def _isCallParam(code):
	"""Check whether code looks like a CALL parameter ('name := value').
	Those lines keep their original indentation.
	"""
	idx = code.find(":=")
	if idx < 1:
		return False
	name = code[:idx].strip()
	if not name or not (name[0].isalpha() or name[0] == "_"):
		return False
	for c in name:
		if not (c.isalnum() or c == "_"):
			return False
	return True

def _splitLabel(text):
	"""Split a leading 'LABEL:' off text. Labels are at most 4 chars.
	Returns (label or None, rest).
	"""
	colon = text.find(":")
	if colon < 1 or colon > 4:
		return None, text
	label = text[:colon]
	if not (label[0].isalpha() or label[0] == "_"):
		return None, text
	for c in label:
		if not (c.isalnum() or c == "_"):
			return None, text
	if colon + 1 < len(text) and text[colon + 1] not in " \t":
		return None, text
	return label, text[colon + 1:].lstrip()

def _formatInsn(line):
	"""Format one tab-indented instruction line.
	Returns the formatted line, or None to leave the line untouched.
	"""
	text = line.lstrip("\t ")
	if not text or text.startswith("//"):
		return None
	code, comment = _splitComment(text)
	if _isCallParam(code.strip()):
		return None
	label, rest = _splitLabel(code.strip())
	parts = _squeeze(rest).split(None, 1)
	if not parts:
		return None
	mnemonic = parts[0]
	operand = parts[1] if len(parts) > 1 else ""

	body = "\t"
	if label:
		body += (label + ":").ljust(_LABEL_FIELD)
	body += mnemonic.ljust(max(_MNEMONIC_FIELD, len(mnemonic) + 1))
	body += operand

	if comment:
		col = _COMMENT_COL + (_LABEL_FIELD if label else 0)
		pad = col - (len(body) - 1)
		body += " " * max(1, pad) + comment.strip()
	return body.rstrip()

def formatAwlText(text):
	"""Format an AWL/STL source text. Returns the new text."""
	lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
	inCode = inBody = False
	out = []
	for line in lines:
		stripped = line.strip()
		head = stripped.split(None, 1)[0].upper() if stripped else ""
		if head in _BLOCK_START:
			inCode, inBody = True, False
			out.append(line.rstrip())
		elif head in _BLOCK_END:
			inCode, inBody = False, False
			out.append(line.rstrip())
		elif inCode and head == "BEGIN":
			inBody = True
			out.append(line.rstrip())
		elif inBody and stripped and line[:1] == "\t":
			newLine = _formatInsn(line)
			out.append(newLine if newLine is not None else line.rstrip())
		else:
			# Trailing whitespace is removed from every line,
			# including blank and comment-only lines.
			out.append(line.rstrip())
	return "\n".join(out)
