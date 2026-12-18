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

## find-responsibilities

A title says "Sales Manager". The page often says more: "Sales Manager, Sweden and Norway, spare parts", or the person is
the named contact at the bottom of the page "Facility maintenance".

Say: **"What is each person in results.ndjson responsible for?"** or **"Who decides on purchasing at these companies?"**

Your agent then:

1. opens the page where each person was found (3 pages per person at most, public pages only, robots.txt respected),
2. reads the text around each name, also the headings and the contact block at the end of the page,
3. writes each duty with the exact words of the page as proof (the script drops a duty whose words are not on the page),
4. writes what each person decides on: company leader, the areas they decide (IT, finance, HR, marketing, sales,
   facilities, purchasing, production), the areas they only influence.

Output: a CSV with one row per person and duty, and the columns `decision_maker_for` (readable) and `decision_areas`
(fixed keys for filters, for example `decides:purchasing`). Input: Contact Fox results (NDJSON or JSON), or any CSV with
a name and a source page URL.

No API key. No packages. The script fetches the public pages listed in your results; your agent reads them.

## Install

**Easiest: paste this to your agent**

```
Install this skill for me: https://github.com/contactfox-io/contact-fox-skills/tree/main/skills/pick-contacts
Copy the whole folder, with scripts and references, into my skills folder.
```

For find-responsibilities, use the same text with `skills/find-responsibilities` at the end of the link.

```
```

Then start a new session and ask for your contacts.

**Claude Code**

```
/plugin marketplace add contactfox-io/contact-fox-skills
/plugin install contact-fox@contact-fox-skills
```

**Claude.ai and the Claude desktop app**

1. Download [pick-contacts.zip](https://github.com/contactfox-io/contact-fox-skills/raw/main/pick-contacts.zip) or
   [find-responsibilities.zip](https://github.com/contactfox-io/contact-fox-skills/raw/main/find-responsibilities.zip).
2. Open Customize > Skills > + > Create skill > Upload a skill. Choose the zip.
3. "Code execution and file creation" must be on in Settings > Capabilities.

**Codex**

```
$skill-installer install https://github.com/contactfox-io/contact-fox-skills/tree/main/skills/pick-contacts
$skill-installer install https://github.com/contactfox-io/contact-fox-skills/tree/main/skills/find-responsibilities
```

**Gemini CLI**

```
gemini skills install https://github.com/contactfox-io/contact-fox-skills.git --path skills/pick-contacts
gemini skills install https://github.com/contactfox-io/contact-fox-skills.git --path skills/find-responsibilities
```

**GitHub CLI (Copilot, Cursor and more)**

```
gh skill install contactfox-io/contact-fox-skills pick-contacts
gh skill install contactfox-io/contact-fox-skills find-responsibilities
```

**Any other agent:** copy the folder `skills/pick-contacts` (or `skills/find-responsibilities`) to `~/.agents/skills/`.

## Good to know

- A title, or a page, does not prove that a person decides. In our test a "decides" label was right about 7 times in 10;
  the rest were mostly people who influence. Check before you buy or send anything important.
- find-responsibilities opens public web pages. A page that blocks robots or cannot be read is counted, not guessed.
- Emails are not verified. Guessed emails are marked.
- Needs Python 3.9 or newer. Without Python the agent can still do short lists by reading the file itself.
- You decide how you use people's contact details. Follow the privacy and marketing laws that apply to you.

## Credits and licence

MIT licence. This service uses the ESCO classification of the European Commission. The title words in
`skills/pick-contacts/references/titles.json` are our own selection: ESCO titles helped to choose and test them. It is not
an official version of ESCO.

Help: support@contactfox.io
