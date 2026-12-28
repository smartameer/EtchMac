---
name: macos-app-design
description: Mac app UI design rules for PyQt6 and AppKit apps: toolbars, icon buttons, SF Symbols, system colours, spacing, alignment, light and dark mode, and popup menus. Use when designing or reviewing any window, toolbar, button, panel or menu in EtchMac.
---

# macOS app design

Based on Apple's Human Interface Guidelines (developer.apple.com/design/human-interface-guidelines). Apply these rules to every UI change, then verify with a real screenshot of the running app.

## Toolbars
- Place the toolbar at the top of the window, under or integrated with the title bar. Toolbar items have no bezel.
- Use a toolbar background that matches the window background (`NSColor.windowBackgroundColor`). Do not add custom coloured backgrounds.
- Group items by function and frequency. Aim for no more than three groups. Separate groups with a thin divider or fixed space.
- Pin items to the leading edge for tools and mode switches, and the trailing edge for primary actions. Use a flexible space between them.
- Every toolbar command must also exist in the menu bar or a keyboard shortcut, because the toolbar can be hidden.
- Keep text-labelled buttons apart from symbol buttons with fixed spacing, so their labels don't run together.

## Buttons and icons
- Use SF Symbols in the outline variant for toolbars. Use the fill variant only to show selection.
- Icon buttons have no border or bezel. Show hover and pressed feedback with a subtle fill, and checked state with an accent-coloured icon.
- Use text labels only where a symbol is unclear, such as Edit. Show a tooltip with the action name on every icon-only button.
- Hit regions are at least 28 by 28 pt on macOS, and icon buttons have about 8 to 10 pt of padding around the glyph.
- Use a primary button style (accent fill) for at most one or two actions per view. Destructive actions use the system red and never the primary role.
- A popup or dropdown needs a visible chevron or indicator. Use icons next to menu items where the action has a symbol.
- Give every button a press state. Never use text as a substitute for an available symbol in a toolbar.

## Symbols
- Choose symbols by meaning, not by look: pick the standard symbol for the action (`cursorarrow` for select, `textformat` for text, `trash` for delete, `plus` for add). Check the SF Symbols app before using a symbol.
- Match symbol size to the text it sits beside. Toolbar symbols are about 16 to 20 pt.
- Keep one symbol weight and scale across a toolbar.
- Use monochrome or hierarchical rendering. Avoid multicolour symbols in tool groups.

## Colour
- Use system semantic colours (`labelColor`, `secondaryLabelColor`, `controlAccentColor`, `windowBackgroundColor`, `separatorColor`). Never hard-code hex values for UI chrome.
- Use the accent colour for the active or checked state only. Do not use it for decoration.
- Text and icons need at least 4.5:1 contrast against their background in both appearances.
- Test light, dark, and Increase Contrast. Do not rely on colour alone to show state; combine it with shape, label or tooltip.
- Resolve colours for the current appearance when drawing custom UI, and refresh them on palette change.

## Layout and spacing
- Align edges: toolbar items share one left edge with the content they control, and a common top margin.
- Use one spacing scale: 4, 8, 12, 16 pt. Use the same gap between sibling items, and larger gaps only between groups.
- Keep consistent margins between the window edge and content (about 12 to 20 pt).
- Order by importance from the top-left, following the reading order.
- Group related controls visually with spacing or a container, not with borders on each item.
- Avoid placing controls at the bottom edge of a window.

## Dark mode
- Verify every screen in both appearances.
- Use dynamic system colours so the UI adapts without code changes.
- Icons and images need a check on dark backgrounds: thin dark-on-dark lines disappear.

## Verification
- Check the running app with a real screenshot of the macOS display, not an offscreen Qt render. Capture with `screencapture -x <file>` after granting Screen Recording permission to the app that runs the terminal.
- Check each changed screen for: alignment, spacing consistency, icon clarity, checked and hover states, light and dark appearance, and tooltips.
