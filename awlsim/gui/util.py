# -*- coding: utf-8 -*-
#
# AWL simulator - GUI utility functions
#
# Copyright 2012-2020 Michael Buesch <m@bues.ch>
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

import sys
from awlsim_loader.common import *

if isPy2Compat:
	printError("ERROR: Python 2.x is not supported by awlsim-gui. "
		   "Please use Python 3.")
	sys.exit(1)

if isPyPy or isJython:
	printError("ERROR: Running awlsim-gui on the PyPy or Jython interpreter is not supported. "
		   "Please use Python 3.")
	sys.exit(1)

from awlsim_loader.coreclient import *
import awlsim_loader.cython_helper as cython_helper
from awlsim.common.monotonic import monotonic_time #+cimport
from awlsim.common.datatypehelpers import * #+cimport
from awlsim.common.profiler import *
from awlsim.core.datatypes import AwlDataType
from awlsim.core.symbolparser import SymbolTable, Symbol, SymTabParser

import json
import os
import traceback
import xml.sax.saxutils as saxutils

if cython_helper.shouldUseCython():
	print("*** Using accelerated CYTHON core "
	      "(AWLSIM_CYTHON environment variable is set)")

from awlsim.gui.qt_bindings import *


AWLSIM_HOME_DOMAIN = "bues.ch"
AWLSIM_HOME_SUB = "/a/awlsim"
AWLSIM_HOME_URL = "https://" + AWLSIM_HOME_DOMAIN + AWLSIM_HOME_SUB


# Convert an integer to a dual-string
def intToDualString(value, bitWidth):
	string = []
	for bitnr in range(bitWidth - 1, -1, -1):
		string.append('1' if ((value >> bitnr) & 1) else '0')
		if bitnr and bitnr % 4 == 0:
			string.append('_')
	return ''.join(string)

# Get the default fixed font
def getDefaultFixedFont(pointSize=11, bold=False):
	font = QFont()
	font.setStyleHint(QFont.StyleHint.Courier)
	font.setFamily("Courier")
	font.setPointSize(pointSize)
	font.setWeight(QFont.Weight.Normal)
	font.setBold(bold)
	return font

# Global settings (JSON file)
# These are stored outside the project and override its GUI/CPU settings,
# so the editor font/options and the CPU setup survive a restart or a new project.
# Layout: { "gui": {...}, "cpu": {...}, ... }
def __getGlobalSettingsFile():
	configDir = QStandardPaths.writableLocation(
		QStandardPaths.StandardLocation.AppConfigLocation)
	return os.path.join(configDir, "settings.json")

# CPU settings that survive across restarts/projects.
_CPU_KEYS = (
	"nrAccus", "nrTimers", "nrCounters", "nrFlags",
	"nrInputs", "nrOutputs", "nrLocalbytes",
	"parenStackSize", "callStackSize",
	"clockMemByte", "mnemonics",
	"obStartinfoEn", "extInsnsEn",
	"cycleTimeLimitUs", "cycleTimeTargetUs", "runTimeLimitUs",
)

def _loadCpuSettings(data, project):
	"""Apply the 'cpu' section of the global settings to the project."""
	specs = project.getCpuSpecs()
	conf = project.getCpuConf()
	for key in _CPU_KEYS:
		if key not in data:
			continue
		value = data[key]
		if key == "nrAccus":
			specs.setNrAccus(value)
		elif key == "nrTimers":
			specs.setNrTimers(value)
		elif key == "nrCounters":
			specs.setNrCounters(value)
		elif key == "nrFlags":
			specs.setNrFlags(value)
		elif key == "nrInputs":
			specs.setNrInputs(value)
		elif key == "nrOutputs":
			specs.setNrOutputs(value)
		elif key == "nrLocalbytes":
			specs.setNrLocalbytes(value)
		elif key == "parenStackSize":
			specs.setParenStackSize(value)
		elif key == "callStackSize":
			specs.setCallStackSize(value)
		elif key == "clockMemByte":
			conf.setClockMemByte(value)
		elif key == "mnemonics":
			conf.setConfiguredMnemonics(value)
		elif key == "obStartinfoEn":
			conf.setOBStartinfoEn(value)
		elif key == "extInsnsEn":
			conf.setExtInsnsEn(value)
		elif key == "cycleTimeLimitUs":
			conf.setCycleTimeLimitUs(value)
		elif key == "cycleTimeTargetUs":
			conf.setCycleTimeTargetUs(value)
		elif key == "runTimeLimitUs":
			conf.setRunTimeLimitUs(value)

def _saveCpuSettings(project):
	"""Gather the project's CPU settings into a dict."""
	specs = project.getCpuSpecs()
	conf = project.getCpuConf()
	return {
		"nrAccus"	: specs.nrAccus,
		"nrTimers"	: specs.nrTimers,
		"nrCounters"	: specs.nrCounters,
		"nrFlags"	: specs.nrFlags,
		"nrInputs"	: specs.nrInputs,
		"nrOutputs"	: specs.nrOutputs,
		"nrLocalbytes"	: specs.nrLocalbytes,
		"parenStackSize": specs.parenStackSize,
		"callStackSize"	: specs.callStackSize,
		"clockMemByte"	: conf.clockMemByte,
		"mnemonics"	: conf.getConfiguredMnemonics(),
		"obStartinfoEn"	: conf.obStartinfoEn,
		"extInsnsEn"	: conf.extInsnsEn,
		"cycleTimeLimitUs": conf.cycleTimeLimitUs,
		"cycleTimeTargetUs": conf.cycleTimeTargetUs,
		"runTimeLimitUs"	: conf.runTimeLimitUs,
	}

def loadGlobalGuiSettings(guiSettings, project=None):
	"""Load the global settings into guiSettings (and into project's CPU
	settings, if a project is given)."""
	path = __getGlobalSettingsFile()
	try:
		with open(path, "r") as f:
			data = json.load(f)
	except FileNotFoundError:
		# Normal on first start before anything has been saved.
		printVerbose("Global settings file '%s' does not exist yet" % path)
		return
	except (OSError, ValueError) as e:
		printWarning("Failed to load global settings from '%s': %s" % (
			path, e))
		return
	if not isinstance(data, dict):
		printWarning("Global settings in '%s' are not an object" % path)
		return
	gui = data.get("gui", {})
	cpu = data.get("cpu", {})
	# Backward compatibility with the old flat gui-settings.json format.
	if not gui and not cpu and any(k in data for k in
		("editorAutoIndentEn", "editorPasteIndentEn",
		 "editorValidationEn", "editorAutoFormatEn", "editorFont")):
		gui = data
	guiSettings.setEditorAutoIndentEn(
		gui.get("editorAutoIndentEn",
			guiSettings.getEditorAutoIndentEn()))
	guiSettings.setEditorPasteIndentEn(
		gui.get("editorPasteIndentEn",
			guiSettings.getEditorPasteIndentEn()))
	guiSettings.setEditorValidationEn(
		gui.get("editorValidationEn",
			guiSettings.getEditorValidationEn()))
	guiSettings.setEditorAutoFormatEn(
		gui.get("editorAutoFormatEn",
			guiSettings.getEditorAutoFormatEn()))
	if isinstance(gui.get("editorFont"), str):
		guiSettings.setEditorFont(gui["editorFont"])
	if project is not None:
		_loadCpuSettings(cpu, project)
	printVerbose("Loaded global settings from '%s'" % path)

def saveGlobalGuiSettings(guiSettings, project=None):
	"""Save the global settings to the JSON file."""
	path = __getGlobalSettingsFile()
	data = {
		"gui": {
			"editorAutoIndentEn": guiSettings.getEditorAutoIndentEn(),
			"editorPasteIndentEn": guiSettings.getEditorPasteIndentEn(),
			"editorValidationEn": guiSettings.getEditorValidationEn(),
			"editorAutoFormatEn": guiSettings.getEditorAutoFormatEn(),
			"editorFont": guiSettings.getEditorFont(),
		},
	}
	if project is not None:
		data["cpu"] = _saveCpuSettings(project)
	try:
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "w") as f:
			json.dump(data, f, indent=4, sort_keys=True)
			f.write("\n")
	except OSError as e:
		printError("Failed to save global settings to '%s': %s" % (path, e))
		return
	printVerbose("Saved global settings to '%s'" % path)

def sleepWithEventLoop(seconds, excludeInput=True):
	"""Sleep for 'seconds', but run the Qt event loop to refresh the GUI.
	excludeInput: Do not process user input events.
	"""
	end = monotonic_time() + seconds
	eventFlags = QEventLoop.ProcessEventsFlag.AllEvents
	if excludeInput:
		eventFlags |= QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
	while monotonic_time() < end:
		QApplication.processEvents(eventFlags, 10)
		QThread.msleep(10)

# Color used for errors
def getErrorColor():
	return QColor("#FFC0C0")

def handleFatalException(parentWidget=None):
	text = str(traceback.format_exc())
	printError("Fatal exception:\n" + text)
	text = saxutils.escape(text)
	QMessageBox.critical(parentWidget,
		"A fatal exception occurred",
		"<pre>"
		"A fatal exception occurred:\n\n"
		"%s\n\n"
		"Awlsim will be terminated."
		"</pre>" % text)
	sys.exit(1)


class MessageBox(QDialog):
	def __init__(self,
		     parent,
		     title,
		     text,
		     verboseText=None,
		     icon=QMessageBox.Icon.Critical,
		     okButton=True,
		     continueButton=False,
		     cancelButton=False):
		QDialog.__init__(self, parent)
		self.setLayout(QGridLayout())
		self.setWindowTitle(title)

		self.text = "<pre>" + saxutils.escape(text) + "\n</pre>"
		self.verboseText = None
		if verboseText and verboseText.strip() != text.strip():
			self.verboseText = "<pre>" + saxutils.escape(verboseText) + "\n</pre>"

		self.textBox = QLabel(self)
		self.textBox.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |\
						     Qt.TextInteractionFlag.TextSelectableByKeyboard |\
						     Qt.TextInteractionFlag.LinksAccessibleByMouse |\
						     Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
		self.layout().addWidget(self.textBox, 0, 0, 1, 3)

		if self.verboseText:
			self.verboseCheckBox = QCheckBox("Show verbose information", self)
			self.layout().addWidget(self.verboseCheckBox, 1, 0, 1, 3)
		else:
			self.verboseCheckBox = None

		buttonsLayout = QHBoxLayout()
		if okButton:
			self.okButton = QPushButton("&Ok", self)
			buttonsLayout.addWidget(self.okButton)
		if continueButton:
			self.continueButton = QPushButton("C&ontinue", self)
			buttonsLayout.addWidget(self.continueButton)
		if cancelButton:
			self.cancelButton = QPushButton("&Cancel", self)
			buttonsLayout.addWidget(self.cancelButton)
		self.layout().addLayout(buttonsLayout, 2, 1)

		self.__updateText()

		if okButton:
			self.okButton.released.connect(self.accept)
		if continueButton:
			self.continueButton.released.connect(self.accept)
		if cancelButton:
			self.cancelButton.released.connect(self.reject)
		if self.verboseCheckBox:
			self.verboseCheckBox.stateChanged.connect(self.__updateText)

	def __updateText(self):
		if self.verboseCheckBox and\
		   self.verboseCheckBox.checkState() == Qt.CheckState.Checked:
			self.textBox.setText(self.verboseText)
		else:
			self.textBox.setText(self.text)

	@classmethod
	def error(cls, parent, text, verboseText=None, **kwargs):
		dlg = cls(parent=parent,
			  title="Awlsim - Error",
			  text=text,
			  verboseText=verboseText,
			  icon=QMessageBox.Icon.Critical,
			  **kwargs)
		res = dlg.exec()
		dlg.deleteLater()
		return res

	@classmethod
	def warning(cls, parent, text, verboseText=None, **kwargs):
		dlg = cls(parent=parent,
			  title="Awlsim - Warning",
			  text=text,
			  verboseText=verboseText,
			  icon=QMessageBox.Icon.Warning,
			  **kwargs)
		res = dlg.exec()
		dlg.deleteLater()
		return res

	awlSimErrorBlocked = Blocker()

	@classmethod
	def handleAwlSimError(cls, parent, description, exception, **kwargs):
		if exception.getSeenByUser() or cls.awlSimErrorBlocked:
			return QDialog.DialogCode.Accepted
		exception.setSeenByUser()
		# Also write it to stderr: the dialog is not visible when the
		# GUI runs remotely or its output is redirected to a log file.
		printError(exception.getReport(True))
		if description:
			printError("  " + description)
		def maketext(verbose):
			text = "An exception occurred:"
			if description:
				text += "\n"
				text += "  " + description + "."
			text += "\n\n"
			text += exception.getReport(verbose)
			return text
		return cls.error(parent=parent,
				 text=maketext(False),
				 verboseText=maketext(True),
				 **kwargs)

	@classmethod
	def handleAwlParserError(cls, parent, exception, **kwargs):
		return cls.handleAwlSimError(parent=parent,
					     description=None,
					     exception=exception,
					     **kwargs)
