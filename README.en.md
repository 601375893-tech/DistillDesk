![DistillDesk](docs/images/distilldesk.svg)

[简体中文](README.md) · [Demo](docs/demo.md#english-quick-start) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)

DistillDesk is a local workbench for turning source material into standard operating procedures, agent skills and project briefs. Every knowledge card has a quote you can open in its original context. The interface and built-in examples are currently in Simplified Chinese.

## One meeting, three reusable outputs

A Friday review ends with everyone expecting someone else to deliver a proposal. Use the [same meeting notes](showcase/meeting/minutes.txt) to create a handoff checklist, define the first release of a tracking board, and document who can move a customer deadline. Open the cited passage before approving each result.

[60-second demo in Mandarin](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-60s.mp4) · [v0.10.0 release](https://github.com/601375893-tech/DistillDesk/releases/tag/v0.10.0) · [Offline guide](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-0.10.0-Guide.zip) · [13 skills](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-Skills.zip)

The [Mac desktop build](desktop/README.md) targets Apple Silicon and macOS 13+. It is ad hoc signed and has not been notarized by Apple. You can also use the source on macOS or Linux. The 10 [task templates](community/README.md) have matching skills. Three general skills cover knowledge, projects and enterprise decisions. A separate worked example checks a release archive against its source.

The demo uses fictional materials and prefilled examples. To work with your own sources, prepare a result manually or give a redacted packet to a model of your choice. Check citations and review the result before export.

## Try the offline demo

Use Python 3.11+ on macOS or Linux. The core runs on the Python standard library.

```sh
git clone https://github.com/601375893-tech/DistillDesk.git
cd DistillDesk
python3 server.py --demo
```

Open [Tasks](http://127.0.0.1:8796/#tasks). Select **从反馈到复现** and click **核对原文** underneath a card. The highlighted text comes from the exact version used by the task. Press Escape to return to the result.

![A knowledge card opens its source with the quoted words highlighted](docs/images/evidence.png)

In the fictional example a reader sees one exported note where they expected three. The demo deliberately submits a false quote about data loss and checks that the workbench rejects it. The supplied comparison shows the difference between exporting with and without a filter. The same notes support a troubleshooting SOP and a separate project proposal for an export preview.

No API key, model download, Node.js or external service is needed for the demo. Its responses are hand-written. The program actually imports the files, validates quotes, simulates human approval on the first task, and writes reviewed artifacts to `.demo/exports/`. The second task awaits review.

## Bring your own sources

Stop the demo with `Ctrl+C`. Run `python3 server.py` to open a separate personal workspace at [localhost](http://127.0.0.1:8796/). Pass `--port 0` for an available port or `--data /path/to/workspace` for a dedicated workspace.

| UI label | Workflow | Output |
| --- | --- | --- |
| 资料库 | Import text, Markdown, DOCX, public links or a folder. Add transcripts or optional [OCR and ASR](docs/media.md). | Source files, hashes and versioned passages |
| 知识蒸馏 | Choose what someone should be able to do with the material. | Knowledge cards, SOP, `SKILL.md` and `AGENT.md` |
| 项目蒸馏 | Plan, document an existing system, design from references or propose an upgrade. | [Project brief](docs/images/project.png), traceable requirements, tests, handoff and rollback steps as applicable |
| 企业能力蒸馏 | Capture how teams make decisions and when a person must take over. | Candidate rules and trial records across [13 categories](docs/capabilities.md) |
| 蒸馏任务 | Download a task packet, return the structured JSON, verify references and review the draft. | Approved version and export manifest |

Use Codex, another tool that can follow the packet's JSON template, or fill it in by hand. There is no automatic model call. The app validates the source text and identifiers. A human must check the interpretation. Exports do not install a skill, execute an agent or deploy anything.

Text PDFs need the optional `pypdf` package. Public link previews make network requests and may fail on restricted or dynamic pages. The app is for one trusted local user. Keep the server on loopback, stop it before copying the whole workspace, and check packets and exports before sharing. See [security and privacy](SECURITY.md), [release notes](CHANGELOG.md) and [third-party notices](THIRD_PARTY_NOTICES.md).
