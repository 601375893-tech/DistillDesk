# Security and privacy · 安全与隐私

DistillDesk is a local, single-user application. Keep it on `127.0.0.1`. Do not forward its port or run it behind a public proxy. Browser request checks are not user authentication. Other programs running on your machine may have access to your workspace.

- Use a dedicated directory on a trusted local disk. The SQLite database, originals, jobs, handoffs and exports are not encrypted by this application. Stop the server before copying the workspace. Keep backups private.
- Treat imported files and model responses as untrusted content. Review generated instructions before giving them to a tool. Do not automatically run a generated skill, agent or project task.
- A URL preview contacts external hosts, including possible redirect, media and caption hosts. Avoid signed links, private URLs and query strings containing secrets. The app does not read your browser cookies.
- Sharing a task packet with a model can disclose the selected text, even if the app runs locally. Inspect the packet and check the recipient before sharing it.
- Deleting an imported item does not erase quotations pinned to old tasks, copies in backups or exported files. Review those separately before sharing or removing a workspace.
- Import only trusted documents and keep optional parsers up to date. The core limits automatic extraction of plain text and Markdown to 8 MiB, DOCX body XML to 16 MiB and PDF input to 64 MiB. Oversized files can still be retained for manual transcripts. A file size limit does not bound all parser resource use.

## Reporting

Use the repository's **Security → Report a vulnerability** option if available. If it is unavailable, open an issue asking for a private contact channel without describing sensitive details. Include the version, platform, impact and a minimal synthetic example only in the private report. Never include credentials, real customer data or an entire workspace.

此项目供可信的单个用户在本机使用。不要公开端口或上传实际资料库。复制给模型的任务包可能含原文。删除资料后，旧任务中的引文、备份和导出物仍可能保留。涉及隐私的问题请使用私密报告渠道。若仓库暂未显示私密报告入口，可先发一个仅请求联系方式的公开问题。
