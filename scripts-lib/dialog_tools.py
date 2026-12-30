# -*- coding: utf-8 -*-
"""
Small settings window for the scripts, built on NSAlert. It remembers the last values used.
"""
from AppKit import (NSAlert, NSAlertFirstButtonReturn, NSButton, NSButtonCell, NSMatrix, NSPopUpButton,
                    NSTextField, NSView)
from Foundation import NSMakeRect, NSMakeSize
from GlyphsApp import Glyphs

RADIO, CHECKBOX = 4, 3          # NSButtonTypeRadio, NSButtonTypeSwitch
RADIO_MATRIX = 0                # NSRadioModeMatrix


class Dialog(object):
    """Add controls with their position from the bottom left, then ask(). Values: dialog["name"]."""

    def __init__(self, key, title, text, button, size):
        self.key, self.controls, self.values = key, {}, {}
        self.alert = NSAlert.alloc().init()
        self.alert.setMessageText_(title)
        self.alert.setInformativeText_(text)
        self.alert.addButtonWithTitle_(button)
        self.alert.addButtonWithTitle_("Cancel")
        self.view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, *size))

    def __getitem__(self, name):
        return self.values[name]

    def saved(self, name, default):
        value = Glyphs.defaults["%s.%s" % (self.key, name)]
        return default if value is None else str(value)

    def add(self, name, control, read):
        self.view.addSubview_(control)
        self.controls[name] = (control, read)

    def label(self, text, x, y, width):
        field = NSTextField.alloc().initWithFrame_(NSMakeRect(x, y, width, 18))
        field.setStringValue_(text)
        field.setEditable_(False)
        field.setBezeled_(False)
        field.setDrawsBackground_(False)
        self.view.addSubview_(field)

    def field(self, name, default, x, y, width):
        field = NSTextField.alloc().initWithFrame_(NSMakeRect(x, y - 2, width, 24))
        field.setStringValue_(self.saved(name, default))
        self.add(name, field, lambda c: str(c.stringValue()).strip().replace(",", ".").rstrip("%"))

    def popup(self, name, options, x, y, width):
        menu = NSPopUpButton.alloc().initWithFrame_pullsDown_(NSMakeRect(x, y - 4, width, 26), False)
        menu.addItemsWithTitles_(options)
        last = self.saved(name, options[0])
        menu.selectItemAtIndex_(options.index(last) if last in options else 0)
        self.add(name, menu, lambda c: options[c.indexOfSelectedItem()])

    def checkbox(self, name, title, default, x, y, width):
        box = NSButton.alloc().initWithFrame_(NSMakeRect(x, y, width, 20))
        box.setButtonType_(CHECKBOX)
        box.setTitle_(title)
        box.setState_(int(self.saved(name, default)))
        self.add(name, box, lambda c: str(int(c.state())))

    def nine_points(self, name, x, y):
        """Value: "row column", row 0 is the top one."""
        dot = NSButtonCell.alloc().init()
        dot.setButtonType_(RADIO)
        dot.setTitle_("")
        grid = NSMatrix.alloc().initWithFrame_mode_prototype_numberOfRows_numberOfColumns_(
            NSMakeRect(x, y, 72, 66), RADIO_MATRIX, dot, 3, 3)
        grid.setCellSize_(NSMakeSize(22, 20))
        grid.setIntercellSpacing_(NSMakeSize(2, 2))
        row, column = (int(v) for v in self.saved(name, "1 1").split())
        grid.selectCellAtRow_column_(row, column)
        self.add(name, grid, lambda c: "%d %d" % (c.selectedRow(), c.selectedColumn()))

    def ask(self):
        self.alert.setAccessoryView_(self.view)
        if self.alert.runModal() != NSAlertFirstButtonReturn:
            return False
        self.values = {name: read(control) for name, (control, read) in self.controls.items()}
        return True

    def remember(self):
        for name, value in self.values.items():
            Glyphs.defaults["%s.%s" % (self.key, name)] = value
