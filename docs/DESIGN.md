# Auto Guard desktop design system

The main window is a vehicle inspection workspace. Keep the existing silver vehicle mark and bundled Arabic fonts. Session data and available actions take visual priority.

## Surfaces and colour

Use the tokens in `app/theme.py`. Graphite anchors the navigation and connection panel. Pale blue marks the active tab, keyboard focus on dark surfaces and the connection action. Use dark blue for links on light surfaces. Content sits on cool grey paper with flat white panels, a fine border and a 6 px corner radius. Keep status colours for actual findings and source indicators. Show recording indicators only during recording.

## Composition

- Home starts with the connection action and current vehicle profile. Session history and offline recording sources follow. When history is empty, show how to create a session and hide history actions.
- Replay gives measured values and plots the most space. Preserve units and unavailable states.
- Results places the analysis action before technical or experimental routes. Keep confidence, data origin and limitations visible to the reader.
- Report names the current session and export choices. An empty session links back to Home.
- Mirror layout order for Arabic and English through Qt layout direction. Keep technical units and model identifiers intact.

## Components

Use IBM Plex Sans Arabic for controls and reading text, Archivo for the wordmark, and the shared heading, button, table and card helpers in `app/widgets/common.py`. Keep one visually prominent action per task. Prefer a quiet divider between related controls to a card within another card. Use the source SVG of the diagnostic port only to identify the OBD connection area.

## Verification

Exercise the four screens, Arabic/English switching, simulated connection and a reportable session using `tests/test_ui_smoke.py`. Compare the actual Qt window to the [Arabic](design-preview/home-ar.png) and [English](design-preview/home-en.png) reference captures after changing shared styles. Captures are from an isolated, empty session history.
