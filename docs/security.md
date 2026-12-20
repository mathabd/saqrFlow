# Security

SaqrFlow runs commands: that is its job. Read this page before giving other people access.

## Before you open it to others

- It listens on `127.0.0.1` by default. For other devices, use an HTTPS proxy and set `https = true`. **Never expose the port directly to the Internet.**
- A pipeline runs your project's code with the rights of its agent. On the local agent, that is the user who started SaqrFlow, who can also read SaqrFlow's data folder and secrets. For code you trust less, use a dedicated SSH or Docker agent.
- A project owner writes commands that agents execute. Give that role as carefully as you would give shell access to the agent.
- Docker access is equivalent to administrator rights on the host. The Docker page is for administrators only, and can be turned off (`integrations.docker = "no"`).

To report a vulnerability, see [SECURITY.md](../SECURITY.md).

## What is in place

**Accounts.** Passwords are hashed with scrypt, 10 characters at least. Ten failures in 15 minutes from one address block sign-in for a while. Sessions use an `HttpOnly`, `SameSite=Strict` cookie, `Secure` behind HTTPS; only a digest of the token is stored. The first account can only be created from the host itself or its console.

**Rights.** Checked by the server on every call, from the account's role and its role in the project. Hiding a button is only a convenience.

**Pipelines.** A suggested pipeline, or a `.saqrflow.toml` file from the repository, never runs before an owner approves it. If the file changes, the approved version keeps running until someone reviews the new one. A protected environment can only be started by an owner.

**Automatic runs.** Off by default, with the rights of the person who turned them on. They switch off if someone who may not run the environment changes what it executes.

**Secrets.** Kept in `secrets.json` (mode 0600), outside the database and the repository. They are **not encrypted at rest**. The API only returns their names, and their exact value is masked in logs. A value such as `hote:NAME`, which reads a variable of the host, can only be set by an administrator.

**Evidence of a failure.** Screenshots and traces are kept only if a step asks for it, within limits of number and size. Secrets cannot be masked in them: only the project's contributors can download them.

**Added test tools.** Read from the data folder only, never from a project. They are descriptions, with no code loaded by SaqrFlow; their command is suggested, then approved by an owner.

**Web page.** Strict content security policy, no external script, font or image. Actions need a header that another site cannot add, and unexpected host names are refused (DNS rebinding).

**Detection.** Reads files tracked by Git and runs nothing. `.env` files are not read.

**Docker page.** Deletions are made by hand, one confirmation at a time, only on unused items and never with "force". A volume is deleted alone, after typing its name.

**Log of sensitive changes.** Sign-ins and refusals, accounts, roles, members, approvals, secrets, environments.

## Known limits

- Secrets are masked by exact value: one that the pipeline encodes or splits is not recognised.
- Stopping a step on an SSH agent closes the connection; a command already started there may keep going.
- Behind a proxy, every sign-in attempt seems to come from the proxy: the failure counter is shared.
- A person allowed to choose the branch of a run can send that branch's code the environment's secrets. Protect the environment to prevent it.
- SaqrFlow has not been audited by an independent party.
