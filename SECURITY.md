# Security

RidgePrint is an offline parser and renderer. Please report a reproducible security issue privately to the repository maintainers before public disclosure.

The GPX reader rejects DTD declarations, does not resolve external entities, has bounded input, point and XML nesting limits, and does not fetch URLs. Do not open untrusted SVGs in an application that executes scripts; RidgePrint emits no script, event handler, external image or external stylesheet.
