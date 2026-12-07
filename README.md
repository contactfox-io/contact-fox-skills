# Contact Fox skills

Skills for your AI agent (Claude, Codex, Gemini CLI, Copilot, Cursor and others).

## pick-contacts

You have a long list of people from company websites. You want the right ones.

Say: **"Give me the IT decision makers from results.ndjson."**

Your agent then:

1. looks at the titles in your list,
2. asks up to 4 short questions (IT only or cyber security too? managers and above, or specialists too? ...),
3. shows a few hard cases and lets you decide,
4. reads every title and role description,
5. gives you a shortlist with a reason for each person, a "maybe" list, the people over your limit, and the companies with no match.

It works for any area: IT, security, sales, marketing, HR, finance, operations, legal, owners. It has title guides for 32
languages. Input: [Contact Fox](https://contactfox.io) results (NDJSON or JSON), or any CSV with a company and a title column.

No API key. No packages. The script runs on your computer and sends nothing anywhere. Your agent reads the titles and
descriptions, as it does with any file you give it.

## Install

**Easiest: paste this to your agent**

```
Install this skill for me: https://github.com/contactfox-io/contact-fox-skills/tree/main/skills/pick-contacts
Copy the whole folder, with scripts and references, into my skills folder.
```

Then start a new session and ask for your contacts.

**Claude Code**

```
/plugin marketplace add contactfox-io/contact-fox-skills
/plugin install contact-fox@contact-fox-skills
```

**Claude.ai and the Claude desktop app**

1. Download [pick-contacts.zip](https://github.com/contactfox-io/contact-fox-skills/raw/main/pick-contacts.zip).
2. Open Customize > Skills > + > Create skill > Upload a skill. Choose the zip.
3. "Code execution and file creation" must be on in Settings > Capabilities.

**Codex**

```
$skill-installer install https://github.com/contactfox-io/contact-fox-skills/tree/main/skills/pick-contacts
```

**Gemini CLI**

```
gemini skills install https://github.com/contactfox-io/contact-fox-skills.git --path skills/pick-contacts
```

**GitHub CLI (Copilot, Cursor and more)**

```
gh skill install contactfox-io/contact-fox-skills pick-contacts
```

**Any other agent:** copy the folder `skills/pick-contacts` to `~/.agents/skills/pick-contacts`.

## Good to know

- A title does not prove that a person decides. Check before you buy or send anything important.
- Emails are not verified. Guessed emails are marked.
- Needs Python 3.9 or newer. Without Python the agent can still do short lists by reading the file itself.
- You decide how you use people's contact details. Follow the privacy and marketing laws that apply to you.

## Credits and licence

MIT licence. This service uses the ESCO classification of the European Commission. The title words in
`skills/pick-contacts/references/titles.json` are our own selection: ESCO titles helped to choose and test them. It is not
an official version of ESCO.

Help: support@contactfox.io
