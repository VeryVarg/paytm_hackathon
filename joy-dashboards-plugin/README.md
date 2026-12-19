# joy-dashboards

A Claude Code plugin that bundles one skill, `joy-dashboards`, for designing clean, premium product dashboards in the style of Masudur Rahman (Dribbble: Joy_7480).

## What it does

When you ask Claude to design a dashboard ("joy style", "joy dashboards", "design like Joy_7480"), the skill steers it toward:

- soft light cards, one accent hue, flat deep surfaces
- a content-first layout chosen from the dashboard's main job
- serif headlines with Inter for everything else
- HugeIcons (stroke), calm micro-interactions, realistic content

## Layout

```
joy-dashboards-plugin/
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   └── joy-dashboards/
│       └── SKILL.md
└── README.md
```

## Try it locally

From any project, start Claude Code with the plugin loaded for that session:

```bash
claude --plugin-dir "/Users/varg/Downloads/Paytm prototype/joy-dashboards-plugin"
```

Then ask for something like "Design a restaurant orders dashboard in joy style". The skill appears as `joy-dashboards:joy-dashboards`.

## Sharing it

To distribute it, put this folder in a git repo and add a marketplace that points to it (`.claude-plugin/marketplace.json`), or share the folder directly.
