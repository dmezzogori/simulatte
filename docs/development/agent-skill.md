# Agent skills

Simulatte ships two skills for AI coding agents: instructions that an agent loads when you ask it to build or
debug a Simulatte model. This page says how to install them and what each covers. After it your agent can choose
policies, write models and read results with the library's own guidance.

You need an agent that reads skills in the `SKILL.md` format, such as Claude Code, Cursor or Windsurf, and
[Node.js](https://nodejs.org/) for the installer.

## Install

Install one skill or both with the [Skills CLI](https://github.com/vercel-labs/skills):

```bash
# production control: job shops, release policies, dispatching
npx skills add https://github.com/dmezzogori/simulatte/tree/main/skills/simulatte-dev

# intralogistics: pallets, AGV fleets, the plant warehouse
npx skills add https://github.com/dmezzogori/simulatte/tree/main/skills/simulatte-intralogistics
```

## Use

An agent loads a skill by itself when your request or your code concerns Simulatte: an import of `simulatte`, a
class of the library, or a question about a job shop or an AGV fleet. You can also ask for a skill by its name,
`simulatte:dev` or `simulatte-intralogistics`; in Claude Code, type the name after a slash. The two names are
written differently, the first with a colon and the second with a hyphen.

## What each skill covers

| Skill | Covers |
|---|---|
| `simulatte:dev` | choosing a release policy and its parameters; builders and shops built by hand; dispatching rules of your own; operation hooks; `Runner` and seeds; reading the results of jobs, servers and the shop floor; KPIs, events and traces; the Gymnasium wrapper; common mistakes |
| <span class="nowrap">`simulatte-intralogistics`</span> | networks and layout rules; pallets, buffers and missions; the fleet, the coordinator and the decision slots; traffic control and routing; vehicle types, speed and battery; the plant warehouse model; fleet KPIs; run failures and how to diagnose them; common mistakes |

Each skill is a directory under
[`skills/`](https://github.com/dmezzogori/simulatte/tree/main/skills) with two files:

| File | Read by the agent |
|---|---|
| `SKILL.md` | when the skill is loaded: the guidance |
| `references/api-reference.md` | when it needs an exact signature |

A skill describes the version of the library it ships with. After you upgrade Simulatte, install the skills
again.
