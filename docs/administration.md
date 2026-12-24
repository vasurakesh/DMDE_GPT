# Administration

Run commands in the installation directory, such as `/opt/dmdegpt-0.5.0`.

## Accounts and roles

Add people under Administration, Users. They choose their own password at the first sign-in.
Five wrong passwords lock an account for 15 minutes; an administrator can unlock it sooner.
Only a Super Administrator can create or change administrators, and the last one cannot be
removed. Nobody, whatever their role, can open another person's chats in the application.
Someone with root access to the server can read the database, so protect that access.

To add a Super Administrator from the console, for example after losing the password:

```sh
sudo docker compose exec web python manage.py create_super_admin NAME
```

## Models

- **Answers at the same time** is how many requests the engine gets at once. Others wait in line.
  For Ollama, keep it equal to `OLLAMA_NUM_PARALLEL` in `.env`.
- **Context size** decides how much of a conversation the model can read, and how much memory it
  needs. With Ollama the memory is multiplied by the number of parallel answers.
- A model that was used cannot be removed, because old answers refer to it. Turn it off instead.

- **What it does**: people talk to chat models. Embedding and reranking models only serve the
  search in documents. After choosing another embedding model, every document is indexed again in
  the background, and the old index answers until that has finished.

## Groups

Under Administration, Groups, put people together, for example by department. Libraries and single
documents can be shared with a group. Someone who leaves a group loses access at once.

## Documents

People with the permission to use Knowledge make libraries, upload files and decide who may read
them. Uploaded files are private until they are shared. Administrators do not see the contents of
other people's libraries; they see how many documents there are, and can give a library to a new
owner when its owner has left.

Administration, Knowledge shows what is waiting, what failed and why, and the search settings:

- **Passages found by a search** and **Passages given to the model**: higher finds more, and
  takes longer. On a server without a GPU, try 10 instead of 24 for the first one.
- **Lowest score of the reranker**: raise it if answers use passages that do not fit, lower it if
  the search misses passages that you know are there.

Measure before and after a change with [evaluation/evaluate.py](../evaluation/evaluate.py), which
asks a fixed set of questions about known documents.

Deleted documents disappear from searches at once, and from the disk after
`DMDEGPT_DELETED_DOCUMENT_DAYS`. A question to the model never lets it do anything: it can only
write text. Documents can still contain text that tries to mislead it, so people should open the
source of an answer that matters.

| Files | Read as |
|---|---|
| PDF, DOCX, DOC, ODT, PPTX, PPT, ODP | Pages, with the layout; scanned pages through OCR |
| PNG, JPEG, TIFF | A scanned page |
| XLSX, XLS, ODS, CSV, TSV | Tables, with the names of the sheets |
| TXT, LOG, Markdown, HTML, EPUB | Text |

## Projects

Everyone except read-only users can make projects. Members can read and chat, add contents, or
manage the project, as its managers decide. Notebooks belong to a project and follow its members. A
library that is connected to a project keeps its own access rights: members who cannot open it get
no answers from it.

Administration, Projects lists every project and its owner, but does not open them. Give a project
a new owner there when its owner has left. Chats in a project are private to whoever wrote them, and
close when that person stops being a member. A deleted project disappears at once and is removed
from the disk, with its documents, notes and chats, after `DMDEGPT_DELETED_DOCUMENT_DAYS`.

## Memory

The application never adds to a memory by itself. People keep facts about themselves under Settings,
which nobody else sees in the application, and members with the right to add contents keep facts for
their project. Administration, Memory holds facts that go into the answers of everyone. Add only
what has been checked. Longer knowledge belongs in a library, where answers can cite it.

A model gets as many entries as fit in a small part of its context, those that share words with the
question first. Temporary chats use only the facts about the organization.

## Artifacts and learning

Everyone except read-only users can make artifacts. An artifact is private until its owner moves it to
a project. Then the members of the project see it, and those who may add contents can change it. A
link to it works only for them. Two people cannot write in one artifact at the same time: the second
one is told so, and can keep their changes as a copy.

A new version begins after ten minutes of editing, or when somebody else goes on. Restoring an old
version keeps the newer ones. What is deleted is removed from the disk after `DMDEGPT_DELETED_ARTIFACT_DAYS`.

Progress with flashcards and quizzes is visible only to the person who learns, also in a project.

| Files | What to know |
|---|---|
| Opening Office files, OpenDocument, PDF, CSV, Markdown and text | Animations, SmartArt, macros and some layout are left out. The original file stays available under "More" |
| Downloading | Word, PowerPoint, Excel, CSV and PDF are made on the server by the converter, pictures of whiteboards in the browser |

The quality of what the AI writes depends on the chat model. Very small models often fail to write
slides, diagrams or apps, and the application then says that the answer was not usable.

Apps cannot load anything or send what people type into them. They can still show wrong results,
because an AI model wrote them, so check an app before others rely on it.

## Agents, skills and workflows

An agent works with the rights of the person who asks, read again before every step. Only users with
the right "Use agents" can start one. Read-only users cannot.

| What an agent wants to do | What happens |
|---|---|
| Search, read, calculate, run a script in the sandbox | It does it, and the step is logged |
| Add an artifact or a note that only the person sees | It does it |
| Add something to a project, where others see it | It asks first |
| Change or delete something that exists | It always asks first |

An approval counts once, for exactly what was shown. If the document changed in the meantime, nothing
happens. Under each answer the chat lists what was made or changed and what was not allowed. That list
comes from the server, so rely on it when the text of a small model says something else. A question
without an answer counts as a no after `DMDEGPT_APPROVAL_DAYS`. Agents cannot
send messages, publish, or reach other systems: there is no tool for it.

**Administration, Agents** changes the instructions and tools of agents, turns them off, and adds new
ones. It also shows whether the sandbox works. An agent that you changed is left alone by updates.

**Administration, Skills** lists what waits for a review. Before you approve a skill:

1. Read the instructions. They tell the model what to do, so look for orders that the description
   does not mention.
2. Open every script. It cannot reach the network or your data, but its output goes into the answer.
3. Look at "What it may use". A skill that summarizes texts does not need to delete anything.
4. Read the findings of the automatic check. It finds common signs of trouble, not every trick.

The approval belongs to exactly this package. A changed file or a new version needs a new review. You can
turn a skill off at any time, which also stops runs that are paused in it. Authors can use a skill
that they wrote in the browser before a review, but only if it has no files.

**Research on imported material.** Tick "Imported material" for a library under Administration,
Knowledge, when it holds approved documents from outside. Research on "Documents of the organization"
leaves these out, and research on imported material uses only them.

The quality depends on the chat model. A very small model often chooses wrong tools or stops too
early. The rules above hold for every model, because the server enforces them and not the model.

## Settings

Edit `.env`, then run `sudo ./install.sh`. The file explains each setting.

## Backup and restore

```sh
sudo ./backup.sh /mnt/backup-disk
sudo ./restore.sh /mnt/backup-disk/dmdegpt-20270101-020000.tar.gz --yes
```

A backup holds every conversation, every document and all keys, so store it encrypted on another
machine. The search index is included, so nothing has to be indexed again. Model files are not
included. For a nightly backup, add this to root's crontab:

```
0 2 * * * /opt/dmdegpt-0.5.0/backup.sh /mnt/backup-disk
```

## Upgrading

1. Check that 25 GB of disk space are free. If there is less, the installer stops while it loads the
   images, and the old version keeps running.
2. Unpack the new bundle next to the old one.
3. Make a backup, copy the settings, keys, certificates and models from the old directory to the new
   one, and start the installer there, without `--hostname` and `--admin`:

```sh
OLD=/opt/dmdegpt-0.4.0
NEW=/opt/dmdegpt-0.5.0
sudo "$OLD/backup.sh"
sudo cp -a "$OLD/.env" "$OLD/secrets" "$OLD/certs" "$OLD/models" "$NEW/"
sudo "$NEW/install.sh"
```

The data stays in Docker volumes and is migrated. The database keeps the passwords that it was made
with, so the new version needs the old `secrets/`. Without them the installer stops before it changes
anything. When the new version works, the old directory can be deleted, except for its `backups/`.

Upgrade the sandbox machine too, if you have one: unpack its new bundle there, copy `.env`, `secrets` and
`access` from its old directory, and run its `install.sh` with the same address.

If the old directory is lost, take the settings and keys from a backup:
`sudo tar -xzf BACKUP.tar.gz -C "$NEW" ./.env ./secrets ./certs`. To start again with an empty
system instead, `sudo docker compose down --volumes` in the new directory deletes all accounts, chats,
documents and models for good.

To go back, restore the backup with the old version's `restore.sh`.

## Audit log

Sign-ins, account and model changes, and the fact that a question was asked are recorded, but
never what was written. The application's database role can only add entries. Each entry contains
a hash of the one before it, and the scheduler checks the chain every day and logs an error if it
is broken. To check now, or to export:

```sh
sudo docker compose exec web python manage.py audit_verify
sudo docker compose exec -T web python manage.py audit_export > audit.jsonl
```

Someone with full control of the database could rebuild the whole chain. To rule that out, keep
the last hash that `audit_verify` prints on another system from time to time.

## When something is wrong

`sudo docker compose ps` shows which service is unhealthy, and
`sudo docker compose logs --tail 100 SERVICE` shows why. Services restart by themselves after a
crash and after the server restarts. An answer that was being written then starts again.

| What you see | Likely cause |
|---|---|
| "The AI model does not respond" | Ollama is loading or out of memory: see its logs |
| A model stays "Not available" | The name on the model server is not the installed name |
| Answers are cut off at the end | Raise "Longest answer" for the model |
| "Its oldest messages were left out" | Raise the context size if memory allows |
| Documents stay at "Waiting" | `ingest-worker`, `parser` or `clamav` is not running, or a large file is ahead |
| "Document search has not been set up yet" | No embedding model: see the installation manual |
| AI help or a download in an editor stays at "Waiting for a free place" | `studio-worker` or `converter` is not running, or busy: raise `DMDEGPT_STUDIO_WORKERS` |
| "Reading this file took too long" for a large Office file | Raise `DMDEGPT_CONVERTER_TIMEOUT_MINUTES` |
| Searches take many seconds | The reranker runs on the processor: find fewer passages |
| A scanned page has no or wrong text | Add its language to `DMDEGPT_OCR_LANGUAGES` and upload it again |
| Sign-in fails with status 400 | The address is not `DMDEGPT_HOSTNAME`: change it in `.env` |
